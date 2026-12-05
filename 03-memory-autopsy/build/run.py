"""Run setups on trips: write memory session by session (snapshot after each),
plan, grade, label and assign first failures.

    python -m build.run pilot                  # every setup on the pilot trip, 2 reps
    python -m build.run pilot --setups log,oracle --reps 1
    python -m build.run pilot --haiku-planner  # also the Haiku planner arm
    python -m build.run main --estimate        # projected cost of the main run, from the pilot's ledger

Results: data/runs/<kind>/<trip>__<setup>__r<rep>.json (resumable: finished runs
are skipped). Cost: data/runs/<kind>/ledger.json. The run stops before any call
once --max-dollars is spent.
"""

import argparse
import json
import traceback
from concurrent.futures import ThreadPoolExecutor

from . import autopsy, config, llm, planner, recall, sessions, trips
from .grade import grade
from .systems import MEMORY_SYSTEMS, REFERENCES, SYSTEMS


def fit_context(sysm):
    """The system's planner memory text, shrunk until it is within the token
    budget by the token-counting endpoint. Long context has no budget."""
    from .systems.base import BUDGET_CHARS
    budget = BUDGET_CHARS
    text = sysm.context(config.PLANNING_REQUEST, budget)
    tokens = llm.count_tokens(text) if text else 0
    if setup_has_budget(sysm):
        while tokens > config.PLANNER_MEMORY_TOKENS and budget > 200:
            budget = int(budget * config.PLANNER_MEMORY_TOKENS / tokens * 0.97)
            text = sysm.context(config.PLANNING_REQUEST, budget)
            tokens = llm.count_tokens(text) if text else 0
    return text, tokens, budget


def setup_has_budget(sysm):
    return sysm.name != "long_context"


def run_one(trip, chats, setup, rep, out_dir, haiku_planner=False, with_recall=True):
    from .systems.base import BUDGET_CHARS
    path = out_dir / f"{trip['trip_id']}__{setup}__r{rep}.json"
    if path.exists():
        return json.loads(path.read_text())
    sysm = SYSTEMS[setup](trip)
    snaps, snap_texts, recalls = [], [], []
    for s, chat in zip(trip["sessions"], chats):
        sess = {"n": s["n"], "traveler": s["traveler"], "turns": chat["turns"]}
        sysm.write(sess)
        snaps.append(sysm.snapshot())
        snap_texts.append(sysm.snapshot_text())
        if with_recall and s["n"] < trip["length"]:   # before each next chat; the final plan covers the end
            recalls.append(recall.check(trip, sysm, s["n"], BUDGET_CHARS))
    memory_text, mem_tokens, budget = fit_context(sysm)
    plan, plan_rec = planner.plan(memory_text)
    g = grade(trip, plan)

    final_items = autopsy.items_at(trip, trip["length"])
    if setup == "oracle":
        ctx_labels = {it["key"]: "current" for it in final_items}
    elif setup == "no_memory":
        ctx_labels = {it["key"]: "absent" for it in final_items}
    else:
        ctx_labels = autopsy.label(memory_text, final_items, "label_context")
    snap_labels = {} if setup in REFERENCES else autopsy.label_snapshots(trip, setup, snap_texts)
    fails = autopsy.first_failures(trip, setup, snap_labels, ctx_labels, g["satisfied"])
    result = {"trip_id": trip["trip_id"], "setup": setup, "rep": rep, "length": trip["length"],
              "grade": g, "plan": plan, "plan_call": plan_rec, "memory_text": memory_text,
              "memory_tokens": mem_tokens, "memory_budget_chars": budget, "snapshots": snaps, "snapshot_texts": snap_texts,
              "snapshot_labels": snap_labels, "context_labels": ctx_labels, "first_failures": fails,
              "stale_kept": autopsy.stale_kept(trip, snap_labels[trip["length"]]) if snap_labels else [],
              "events": sysm.events,
              "recall": recalls,
              "recall_failures": recall.failures(trip, setup, recalls, snap_labels) if recalls else []}
    if haiku_planner:
        hplan, hrec = planner.plan(memory_text, model=config.ALT_PLANNER_MODEL, purpose="plan_haiku")
        hg = grade(trip, hplan)
        result["haiku_planner"] = {"grade": hg, "plan": hplan, "plan_call": hrec,
                                   "first_failures": autopsy.first_failures(trip, setup, snap_labels,
                                                                            ctx_labels, hg["satisfied"])}
    path.write_text(json.dumps(result, indent=1))
    return result


def estimate_main(out_dir, src="pilot"):
    """Scale the pilot's measured cost per session and per plan to the main run."""
    led = json.loads((config.OUT / "runs" / src / "ledger.json").read_text())
    pilot = trips.load(src)[0]
    runs = [json.loads(p.read_text()) for p in (config.OUT / "runs" / src).glob("*__r*.json")]
    reps = max(r["rep"] for r in runs) + 1
    sess_pilot = pilot["length"] * reps
    sess_main = sum(L * k for L, k in config.TRIP_LENGTHS.items())
    trips_main = sum(config.TRIP_LENGTHS.values())
    bp = led["by_purpose"]
    per_session = {p: v["dollars"] / sess_pilot for p, v in bp.items()
                   if p.startswith(("mem0", "memgpt", "memtool", "label_snapshot"))}
    per_trip = {p: v["dollars"] / reps for p, v in bp.items() if p.startswith(("plan", "label_context"))}
    # Longer trips mean longer prompts for snapshot labels and long context; scale by average length.
    scale = (sess_main / trips_main) / pilot["length"]
    est = {p: d * sess_main * scale for p, d in per_session.items()}
    est.update({p: d * trips_main * (scale if p == "label_context" else 1) for p, d in per_trip.items()})
    sl = config.OUT / f"ledger_sessions_{src}.json"
    gen = sum(v["dollars"] for p, v in json.loads(sl.read_text())["by_purpose"].items()) if sl.exists() else 0.0
    est["sessions"] = gen / pilot["length"] * sess_main
    for p, d in sorted(est.items()):
        print(f"  {p:18s} ${d:6.2f}")
    total = sum(est.values())
    print(f"  {'total, standard':18s} ${total:6.2f}")
    batchable = est.get("plan", 0) + est.get("plan_haiku", 0) + est.get("sessions", 0)
    print(f"  {'total, batched':18s} ${total - batchable / 2:6.2f}   (planning and session writing batched at 50%)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["pilot", "long", "main"])   # long: one 10-session main trip (t13)
    ap.add_argument("--setups", default=",".join(MEMORY_SYSTEMS + REFERENCES))
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--max-dollars", type=float, default=1.5)
    ap.add_argument("--haiku-planner", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--trips", default="", help="comma-separated trip ids (default: all)")
    ap.add_argument("--no-recall", action="store_true", help="skip the per-chat recall check")
    ap.add_argument("--from-kind", default="pilot", help="which pilot ledger the estimate scales from")
    a = ap.parse_args()
    out_dir = config.OUT / "runs" / a.kind
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.estimate:
        return estimate_main(out_dir, a.from_kind)
    led_path = out_dir / "ledger.json"
    if led_path.exists():
        llm.LEDGER.rows = json.loads(led_path.read_text())["rows"]
    llm.LEDGER.cap_dollars = a.max_dollars
    all_trips = trips.load(a.kind)
    if a.trips:
        all_trips = [t for t in all_trips if t["trip_id"] in a.trips.split(",")]
    chats = sessions.load(a.kind)
    jobs = [(t, s, r) for t in all_trips for s in a.setups.split(",") for r in range(a.reps)]

    def go(job):
        t, s, r = job
        try:
            res = run_one(t, chats[t["trip_id"]], s, r, out_dir, a.haiku_planner, not a.no_recall)
            fails = {}
            for f in res["first_failures"]:
                fails[f["step"]] = fails.get(f["step"], 0) + 1
            print(f"{t['trip_id']} {s:13s} r{r}: satisfaction {res['grade']['satisfaction']:.0%}, "
                  f"valid {res['grade']['valid']}, memory {res['memory_tokens']} tokens, failures {fails}")
        except llm.SpendingCapReached as e:
            print(f"{t['trip_id']} {s} r{r}: stopped, {e}")
        except Exception:
            print(f"{t['trip_id']} {s} r{r}: error")
            traceback.print_exc()
        finally:
            llm.dump_ledger(led_path)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(go, jobs))
    llm.dump_ledger(led_path)
    print(f"\nspent ${llm.LEDGER.dollars():.3f} (ledger: {led_path})")


if __name__ == "__main__":
    main()

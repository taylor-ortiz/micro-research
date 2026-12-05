"""Summarize runs: satisfaction, where violated constraints died, cost, and two
figures (stacked "where it died" bars; one constraint's session-by-session timeline).

    python -m build.report pilot

Writes data/runs/<kind>/summary.json, summary.md, where_it_died.png, timeline.png.
"""

import json
import statistics
import sys
from collections import Counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401

from . import config, trips  # noqa: E402
from .systems import EXTRA_SYSTEMS, MEMORY_SYSTEMS, REFERENCES  # noqa: E402

STEPS = ["never_captured", "lost_later", "not_retrieved", "not_applied"]
STEP_LABEL = {"never_captured": "Never captured", "lost_later": "Lost in a later session",
              "not_retrieved": "Not retrieved", "not_applied": "Retrieved, not applied",
              "not_in_context": "Not in context", "no_memory": "No memory"}
# Reference palette slots 1-4 (validated adjacent order); text stays in text inks.
COLORS = {"never_captured": "#257de0", "lost_later": "#f47230", "not_retrieved": "#00b894",
          "not_applied": "#f2a600", "not_in_context": "#00b894", "no_memory": "#c9c9c9"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
STATUS_COLORS = {"current": "#257de0", "conflicted": "#f2a600", "stale": "#f47230", "absent": "#c9c9c9",
                 "unsaid": "#ffffff"}
ORDER = MEMORY_SYSTEMS[:2] + EXTRA_SYSTEMS + MEMORY_SYSTEMS[2:] + REFERENCES


def load_runs(kind):
    d = config.OUT / "runs" / kind
    return [json.loads(p.read_text()) for p in sorted(d.glob("*__r*.json"))], d


def summarize(runs):
    out = {}
    for setup in ORDER:
        rs = [r for r in runs if r["setup"] == setup]
        if not rs:
            continue
        n_live = sum(len(r["grade"]["satisfied"]) for r in rs)
        steps = Counter(f["step"] for r in rs for f in r["first_failures"])
        lost = [f for r in rs for f in r["first_failures"] if f["step"] == "lost_later"]
        out[setup] = {
            "runs": len(rs),
            "satisfaction": statistics.mean(r["grade"]["satisfaction"] for r in rs),
            "satisfaction_by_run": [round(r["grade"]["satisfaction"], 3) for r in rs],
            "success": sum(r["grade"]["success"] for r in rs),
            "valid_plans": sum(r["grade"]["valid"] for r in rs),
            "live_constraints": n_live,
            "violated": sum(steps.values()),
            "first_failure": dict(steps),
            "lost_by_other_traveler": sum(not f["by_owner"] for f in lost),
            "revisions_missed": sum(f.get("detail") == "revision_missed" for r in rs for f in r["first_failures"]),
            "unresolved_conflicts": sum(f.get("detail") == "unresolved_conflict" for r in rs for f in r["first_failures"]),
            "invalid_plan_problems": [p for r in rs for p in r["grade"]["problems"]],
            "stale_kept": sum(len(r["stale_kept"]) for r in rs),
            "memory_tokens": statistics.mean(r["memory_tokens"] for r in rs),
        }
        rec = [r for r in rs if r.get("recall")]
        if rec:
            def share(r):
                vals = []
                for x in r["recall"]:
                    if x["correct"]:
                        vals.append(statistics.mean(1.0 if v else 0.0 for v in x["correct"].values()))
                return statistics.mean(vals)
            out[setup]["recall"] = {
                "mean_share_recalled": statistics.mean(share(r) for r in rec),
                "failures": len([f for r in rec for f in r["recall_failures"]]),
                "by_cause": dict(Counter(f["cause"] for r in rec for f in r["recall_failures"])),
                "median_chats_until_failure": statistics.median(
                    [f["failed_at"] - f["said_in"] for r in rec for f in r["recall_failures"] if not f["retracted"]] or [0]),
            }
        hp = [r["haiku_planner"] for r in rs if "haiku_planner" in r]
        if hp:
            out[setup]["haiku_planner"] = {
                "satisfaction": statistics.mean(h["grade"]["satisfaction"] for h in hp),
                "first_failure": dict(Counter(f["step"] for h in hp for f in h["first_failures"]))}
    return out


def markdown(summary, ledger):
    lines = ["| Setup | Satisfaction | Runs | Violated | " + " | ".join(STEP_LABEL[s] for s in STEPS) +
             " | Memory tokens |", "|---" * (5 + len(STEPS)) + "|"]
    for setup, s in summary.items():
        ff = s["first_failure"]
        cells = [str(ff.get(st, 0)) for st in STEPS]
        if setup in REFERENCES:   # no store: a miss can only be "not in the planner's memory"
            nr = str(ff.get("not_in_context", 0)) if setup != "no_memory" else f"– ({ff.get('no_memory', 0)} with no memory)"
            cells = ["–", "–", nr, cells[3]]
        lines.append(f"| {setup} | {s['satisfaction']:.0%} | {s['runs']} | {s['violated']}/{s['live_constraints']} | "
                     + " | ".join(cells) + f" | {s['memory_tokens']:.0f} |")
    if any("recall" in s for s in summary.values()):
        lines += ["", "Per-chat recall (before each new chat, answered from memory only)", "",
                  "| Setup | Share recalled correctly | Recall failures | Not in memory | Stored, not recalled | Stale recalled | Median chats until forgotten |",
                  "|---|---|---|---|---|---|---|"]
        for setup, s in summary.items():
            r = s.get("recall")
            if not r:
                continue
            bc = r["by_cause"]
            lines.append(f"| {setup} | {r['mean_share_recalled']:.0%} | {r['failures']} | {bc.get('not_in_memory', 0)} | "
                         f"{bc.get('stored_not_recalled', 0) + bc.get('not_recalled', 0)} | "
                         f"{bc.get('stale_in_memory', 0) + bc.get('stale_recalled_anyway', 0)} | {r['median_chats_until_failure']} |")
    lines += ["", f"Cost: ${ledger['dollars']:.3f}", "", "| Step | Calls | Dollars |", "|---|---|---|"]
    for p, v in sorted(ledger["by_purpose"].items()):
        lines.append(f"| {p} | {v['calls']} | ${v['dollars']:.3f} |")
    return "\n".join(lines)


def fig_where_it_died(summary, path):
    setups = list(summary)
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(setups) + 1.6), dpi=160)
    keys = STEPS + ["not_in_context", "no_memory"]
    for y, setup in enumerate(setups):
        s = summary[setup]
        left = 0.0
        for k in keys:
            v = s["first_failure"].get(k, 0) / max(s["live_constraints"], 1)
            if v:
                ax.barh(y, v, left=left, height=0.6, color=COLORS[k], edgecolor="white", linewidth=1.5)
                left += v
        ax.text(left + 0.01, y, f"{left:.0%} violated", va="center", fontsize=8, color=TEXT2)
    ax.set_yticks(range(len(setups)), setups, fontsize=9, color=TEXT)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Share of live constraints the final plan violated, by where each one died", fontsize=9, color=TEXT2)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_visible(False)
    shown = STEPS + [k for k in ("no_memory",) if any(summary[s]["first_failure"].get(k) for s in setups)]
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[k]) for k in shown]
    ax.legend(handles, [STEP_LABEL[k] for k in shown], ncol=len(shown), fontsize=8, frameon=False,
              loc="lower left", bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def pick_key(runs, trip):
    """The live constraint whose story differs most across memory systems (rep 0)."""
    best, best_score = None, -1
    for c in trips.live(trip):
        statuses = set()
        for r in runs:
            if r["setup"] in MEMORY_SYSTEMS and r["rep"] == 0 and r["trip_id"] == trip["trip_id"]:
                statuses.add(tuple(r["snapshot_labels"][str(n)].get(c["key"], "unsaid")
                                   for n in range(1, trip["length"] + 1)))
        score = len(statuses) + (c["version"] > 1)
        if score > best_score:
            best, best_score = c, score
    return best


def fig_timeline(runs, trip, c, path):
    L = trip["length"]
    rows = [r for r in runs if r["setup"] in MEMORY_SYSTEMS and r["rep"] == 0 and r["trip_id"] == trip["trip_id"]]
    rows.sort(key=lambda r: MEMORY_SYSTEMS.index(r["setup"]))
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(rows) + 2.2), dpi=160)
    for y, r in enumerate(rows):
        for n in range(1, L + 1):
            st = r["snapshot_labels"][str(n)].get(c["key"], "unsaid")
            ax.add_patch(plt.Rectangle((n - 0.45, y - 0.35), 0.9, 0.7, color=STATUS_COLORS[st],
                                       ec=GRID if st == "unsaid" else "white", lw=1))
        ctx = r["context_labels"].get(c["key"], "absent")
        ax.add_patch(plt.Rectangle((L + 1 - 0.45, y - 0.35), 0.9, 0.7, color=STATUS_COLORS[ctx], ec="white"))
        ok = r["grade"]["satisfied"].get(c["cid"])
        ax.text(L + 2, y, "kept" if ok else "violated", va="center", ha="center", fontsize=8, color=TEXT)
    ax.set_xlim(0.4, L + 2.6)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_yticks(range(len(rows)), [r["setup"] for r in rows], fontsize=9, color=TEXT)
    labels = []
    for s in trip["sessions"]:
        mark = "*" if s["n"] == c["session"] else ""
        labels.append(f"S{s['n']}{mark}\n{s['traveler']}")
    ax.set_xticks(list(range(1, L + 3)), labels + ["Planner\nmemory", "Plan"], fontsize=8, color=TEXT2)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    title = c["text"] if len(c["text"]) < 90 else c["text"][:87] + "..."
    ax.set_title(f"{title}\n(* = session where this version was said)", fontsize=9, color=TEXT, loc="left")
    keys = ("current", "conflicted", "stale", "absent")
    handles = [plt.Rectangle((0, 0), 1, 1, fc=STATUS_COLORS[k], ec=GRID) for k in keys]
    ax.legend(handles, ["Current version", "Both, unresolved", "Stale version", "Absent"], ncol=4, fontsize=8,
              frameon=False, loc="upper left", bbox_to_anchor=(0, -0.28))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_recall_by_chat(runs, path):
    """Share of current requirements recalled correctly before each chat, longest trips only."""
    L = max(r["length"] for r in runs)
    series = {}
    for setup in ORDER:
        rs = [r for r in runs if r["setup"] == setup and r["length"] == L and r.get("recall")]
        if not rs or setup == "oracle":
            continue
        ys = []
        for n in range(1, L):
            vals = [statistics.mean(1.0 if v else 0.0 for v in x["correct"].values())
                    for r in rs for x in r["recall"] if x["n"] == n and x["correct"]]
            ys.append(statistics.mean(vals) if vals else None)
        series[setup] = ys
    if not series:
        return
    palette = dict(zip(MEMORY_SYSTEMS, ["#257de0", "#f47230", "#00b894", "#f2a600"]))
    fig, ax = plt.subplots(figsize=(7.5, 4), dpi=150)
    xs = list(range(1, L))
    for setup, ys in series.items():
        ref = setup not in palette
        ax.plot(xs, ys, lw=2, color="#c9c9c9" if ref else palette[setup], ls="--" if ref else "-",
                marker="o", ms=4, label=setup)
    ax.set_ylim(0, 1.05)
    ax.set_xlim(0.7, L - 0.7)
    ax.legend(ncol=len(series), fontsize=8, frameon=False, loc="upper left", bbox_to_anchor=(0, -0.18))
    ax.set_xticks(xs, [f"after\nchat {n}" for n in xs], fontsize=7, color=TEXT2)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.tick_params(length=0, labelsize=8, colors=TEXT2)
    ax.grid(axis="y", color=GRID, lw=0.8)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.set_title(f"Requirements recalled correctly before each next chat, {L}-session trips", fontsize=10, color=TEXT, loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main(kind):
    runs, d = load_runs(kind)
    summary = summarize(runs)
    ledger = json.loads((d / "ledger.json").read_text())
    (d / "summary.json").write_text(json.dumps(summary, indent=1))
    md = markdown(summary, ledger)
    (d / "summary.md").write_text(md)
    print(md)
    fig_where_it_died(summary, d / "where_it_died.png")
    fig_recall_by_chat(runs, d / "recall_by_chat.png")
    trip = trips.load(kind)[0]
    c = pick_key(runs, trip)
    if c:
        fig_timeline(runs, trip, c, d / "timeline.png")
    print(f"\nfigures in {d}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "pilot")

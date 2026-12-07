"""Trip scripts: who joins each session, what they ask for, what changes, and the
true live constraint list after every session.

    python -m build.trips pilot    # one 6-session trip -> data/trips_pilot.json
    python -m build.trips main     # 15 trips -> data/trips_main.json

Session 1 is the organizer. Each later session is a new traveler (2-3 new
constraints, sometimes relaying a change to someone else's), or from session 3
on, sometimes a returning traveler who changes one of their own and adds one.
Each 10-session trip has one traveler drop out, which retracts their constraints.
Every trip's live list is checked feasible after every session.
"""

import json
import random
import sys

from . import catalog, config
from . import constraints as C

NAMES = ["Ana", "Leo", "Priya", "Tomas", "Mei", "Jordan", "Sade", "Felix", "Noor", "Owen",
         "Ines", "Kofi", "Rosa", "Dmitri", "Hana", "Wes", "Lucia", "Arjun", "Greta", "Malik",
         "Yuki", "Bea", "Caleb", "Farah", "Iris", "Mateo", "Zoe", "Rafa", "Elif", "Sam"]
RELATIONS = ["college friend", "coworker", "cousin", "neighbor", "old roommate",
             "friend from climbing", "friend from book club", "former colleague"]
FILLER = ["the weather forecast and what to pack", "how to get from the airport", "a story about a past trip",
          "whether to bring cash or cards", "a famous landmark they read about", "a book they're reading",
          "phone data plans abroad", "a local dish they're curious about", "travel insurance",
          "their job and a funny story from work", "a pet back home and who's minding it",
          "a movie set in a similar city", "the city's history and old architecture",
          "what the city is known for", "a podcast episode about the city", "how long the walk is between areas"]
ABANDONED = ["a helicopter tour, dropped as too expensive", "renting a car, dropped because parking is hard",
             "a day trip to the coast, dropped because it's too far", "a cooking class at the hotel, dropped for lack of time",
             "a late-night club, dropped because everyone will be tired", "a hot-air balloon ride, dropped because of the weather",
             "staying an extra night, dropped because of work", "a tattoo parlor visit, dropped as a joke",
             "a second hotel for half the trip, dropped as too complicated", "a stadium tour, dropped because nobody cares about sports"]


def _new_constraint(rng, cat, idx, live, used_once, owner, session, counter, dropped=()):
    """dropped: constraints changed away or retracted this session. A new requirement never
    repeats one of them, or the same chat would both drop and ask for the same thing."""
    for _ in range(200):
        types = [t for t in C.NEW_TYPES if t not in used_once]
        ctype = rng.choices(types, weights=[C.NEW_TYPES[t] for t in types])[0]
        params = C.sample_params(ctype, rng, cat, live)
        if any(c["type"] == ctype and c["params"] == params for c in list(live) + list(dropped)):
            continue
        cand = {"type": ctype, "params": params, "owner": owner}
        if C.solve(live + [cand], cat, idx, random.Random(1)) is None:
            continue
        counter["c"] += 1
        counter["k"] += 1
        c = {"cid": f"c{counter['c']:02d}", "key": f"k{counter['k']:02d}", "version": 1,
             "type": ctype, "params": params, "owner": owner, "session": session, "said_by": owner}
        c["text"], c["hint"] = C.statement(c, idx)
        if ctype in C.ONCE:
            used_once.add(ctype)
        return c
    raise RuntimeError("could not sample a feasible constraint")


def _revision(rng, cat, idx, live, old, said_by, session, counter):
    r = C.revise(old, rng, cat, idx, live)
    if r is None:
        return None
    ctype, params, how = r
    rest = [c for c in live if c["key"] != old["key"]]
    cand = {"type": ctype, "params": params, "owner": old["owner"]}
    if C.solve(rest + [cand], cat, idx, random.Random(1)) is None:
        return None
    counter["c"] += 1
    c = {"cid": f"c{counter['c']:02d}", "key": old["key"], "version": old["version"] + 1,
         "type": ctype, "params": params, "owner": old["owner"], "session": session,
         "said_by": said_by, "supersedes": old["cid"], "how": how}
    c["text"], c["hint"] = C.statement(c, idx)
    return c


def build_trip(trip_id, length, rng, cat, idx):
    counter = {"c": 0, "k": 0}
    names = rng.sample(NAMES, 10)
    travelers, live, all_c, sessions = [], [], {}, []
    live_after, retracted_after, used_once = {}, {}, set()
    retracted = []
    leave_at = rng.randint(6, 8) if length >= 10 else None
    new_names = iter(names)
    for n in range(1, length + 1):
        s = {"n": n, "new": [], "revisions": [], "left": [],
             "filler": rng.sample(FILLER, 4), "abandoned": rng.choice(ABANDONED)}
        returning = n >= 3 and rng.random() < 0.25 and travelers
        if n == 1:
            s.update(traveler=next(new_names), role="organizer", returning=False)
            n_new = 3
        elif returning:
            own = [c for c in live if c["owner"] in travelers]
            rng.shuffle(own)
            done = False
            for old in own:
                rev = _revision(rng, cat, idx, live, old, old["owner"], n, counter)
                if rev:
                    s.update(traveler=old["owner"], role="returning", returning=True)
                    live = [c for c in live if c["key"] != old["key"]] + [rev]
                    all_c[rev["cid"]] = rev
                    s["revisions"].append({"old": old["cid"], "new": rev["cid"], "relayed": False})
                    done = True
                    break
            if not done:
                returning = False
            n_new = 1
        if n > 1 and not returning:
            s.update(traveler=next(new_names), role=rng.choice(RELATIONS) + " of " + travelers[0],
                     returning=False)
            n_new = rng.choice([2, 2, 3])
            if rng.random() < config.REVISION_RATE:
                others = [c for c in live if c["owner"] != s["traveler"]]
                rng.shuffle(others)
                for old in others:
                    rev = _revision(rng, cat, idx, live, old, s["traveler"], n, counter)
                    if rev:
                        live = [c for c in live if c["key"] != old["key"]] + [rev]
                        all_c[rev["cid"]] = rev
                        s["revisions"].append({"old": old["cid"], "new": rev["cid"], "relayed": True})
                        break
        if s["traveler"] not in travelers:
            travelers.append(s["traveler"])
        if n == leave_at:
            gone = next(t for t in travelers[1:4] if t != s["traveler"])
            s["left"].append(gone)
            retracted += [c["cid"] for c in live if c["owner"] == gone]
            live = [c for c in live if c["owner"] != gone]
        for _ in range(n_new):
            dropped = [all_c[r["old"]] for r in s["revisions"]] + [all_c[x] for x in retracted if all_c[x]["owner"] in s["left"]]
            c = _new_constraint(rng, cat, idx, live, used_once, s["traveler"], n, counter, dropped)
            live.append(c)
            all_c[c["cid"]] = c
            s["new"].append(c["cid"])
        live_after[n] = [c["cid"] for c in live]
        retracted_after[n] = list(retracted)
        sessions.append(s)
    solution = C.solve(live, cat, idx, random.Random(2))
    assert solution is not None
    return {"trip_id": trip_id, "length": length, "travelers": travelers, "sessions": sessions,
            "constraints": all_c, "live_after": live_after, "retracted_after": retracted_after,
            "solution": solution}


def build(kind):
    cat = catalog.load()
    idx = catalog.index(cat)
    rng = random.Random(config.SEED * 101 + (0 if kind == "pilot" else 1))
    if kind == "pilot":
        return [build_trip("p01", config.PILOT_LENGTH, rng, cat, idx)]
    trips, i = [], 0
    for length, count in config.TRIP_LENGTHS.items():
        for _ in range(count):
            i += 1
            trips.append(build_trip(f"t{i:02d}", length, rng, cat, idx))
    return trips


def live(trip, n=None):
    """The true live constraints after session n (default: the last)."""
    n = n or trip["length"]
    ids = trip["live_after"].get(n, trip["live_after"].get(str(n)))
    return [trip["constraints"][cid] for cid in ids]


def retracted(trip, n=None):
    n = n or trip["length"]
    ids = trip["retracted_after"].get(n, trip["retracted_after"].get(str(n)))
    return [trip["constraints"][cid] for cid in ids]


def introduced_by(trip, n):
    """Every constraint version said in sessions 1..n."""
    return [c for c in trip["constraints"].values() if c["session"] <= n]


def load(kind):
    return json.loads((config.DATA / f"trips_{kind}.json").read_text())


if __name__ == "__main__":
    kind = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    trips = build(kind)
    (config.DATA / f"trips_{kind}.json").write_text(json.dumps(trips, indent=1))
    for t in trips:
        n_live = len(t["live_after"][t["length"]])
        n_rev = sum(len(s["revisions"]) for s in t["sessions"])
        print(f"{t['trip_id']}: {t['length']} sessions, {len(t['travelers'])} travelers, "
              f"{len(t['constraints'])} constraint versions, {n_live} live at the end, {n_rev} revisions")
        if kind == "pilot":
            for s in t["sessions"]:
                print(f"  s{s['n']} {s['traveler']} ({s['role']})")
                for cid in s["new"]:
                    print(f"     + {t['constraints'][cid]['text']}")
                for r in s["revisions"]:
                    print(f"     ~ {t['constraints'][r['old']]['text']}  ->  {t['constraints'][r['new']]['text']}"
                          f"{' (relayed)' if r['relayed'] else ''}")
                for g in s["left"]:
                    print(f"     - {g} drops out")

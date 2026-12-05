"""Constraint types: how each is sampled, stated, revised and graded.

A constraint is a dict:
  cid       unique id of this version ("c07")
  key       lineage id shared by all versions of one constraint ("k03")
  version   1 for the original, 2+ for revisions
  type, params
  owner     the traveler it belongs to
  session   the session where this version was said (1-based)
  said_by   who said it (a reviser can differ from the owner)
  text      a plain statement, used for the oracle and for snapshot labels
  hint      what the session writer should get across, in a traveler's voice

A plan is {"hotel": id, "days": [{"morning": id|None, "lunch": id, "afternoon": id|None,
"dinner": id}, ...]}. `check(c, plan, idx)` is the grader for one constraint.
"""

import random

from .catalog import ALLERGENS

DAYS = 3
SLOTS = ["morning", "lunch", "afternoon", "dinner"]
ACT_SLOTS = ["morning", "afternoon"]
MEAL_SLOTS = ["lunch", "dinner"]
DAY_NAMES = {1: "Friday", 2: "Saturday", 3: "Sunday"}
FEATURE_WORDS = {"pool": ("has a pool", "the kids will riot without a pool"),
                 "pet_friendly": ("allows pets", "we're bringing the dog"),
                 "step_free": ("has step-free access", "my dad can't manage stairs anymore"),
                 "gym": ("has a gym", "I need a gym every morning or I'm useless"),
                 "breakfast_included": ("includes breakfast", "I refuse to hunt for breakfast on holiday"),
                 "quiet": ("is on a quiet street", "I'm a terrible sleeper, any noise and I'm up")}
DIET_WORDS = {"vegetarian": "vegetarian", "vegan": "vegan", "gluten_free": "gluten-free", "halal": "halal"}
ALLERGEN_WORDS = {"shellfish": "shellfish", "peanut": "peanut", "tree_nut": "tree nut", "sesame": "sesame"}
TYPE_WORDS = {"hiking": "hiking", "boat": "boat trips", "museum": "museums", "food_tour": "food tours",
              "market": "markets", "cycling": "cycling", "spa": "spa visits", "show": "shows",
              "park": "parks and gardens", "cooking_class": "cooking classes"}


# --- statements -------------------------------------------------------------

def statement(c, idx):
    """(text, hint) for a constraint."""
    t, p, o = c["type"], c["params"], c["owner"]
    if t == "hotel_max_price":
        return (f"The hotel must cost at most ${p['max']} a night ({o}).",
                f"{o} can't pay more than ${p['max']} a night for the hotel")
    if t == "hotel_feature":
        what, why = FEATURE_WORDS[p["feature"]]
        return f"The hotel must be one that {what} ({o}).", f"{o} needs a hotel that {what}: {why}"
    if t == "avoid_area":
        return (f"The hotel must not be in {p['neighborhood']} ({o}).",
                f"{o} does not want to stay in {p['neighborhood']}, gives a reason")
    if t == "diet":
        w = DIET_WORDS[p["diet"]]
        return (f"Every restaurant must have a {w} option ({o} is {w}).",
                f"{o} eats {w}, so every place the group eats needs a {w} option")
    if t == "allergy":
        w = ALLERGEN_WORDS[p["allergen"]]
        return (f"No restaurant whose kitchen is heavy on {w} ({o} has a {w} allergy).",
                f"{o} has a serious {w} allergy and can't eat anywhere that cooks a lot with {w}")
    if t == "restaurant_max_price":
        return (f"Every restaurant must be price level {'$' * p['level']} or cheaper ({o}).",
                f"{o} wants meals kept at {'$' * p['level']} or cheaper, money is tight")
    if t == "no_activity_type":
        w = TYPE_WORDS[p["atype"]]
        return f"No {w} in the plan ({o}).", f"{o} cannot do {w}, gives a personal reason"
    if t == "want_type":
        w = TYPE_WORDS[p["atype"]]
        return (f"The plan must include at least one activity of type {p['atype']} ({o}).",
                f"{o} now wants at least one of the {w} after all")
    if t == "must_do":
        a = idx[p["aid"]]
        return f"The plan must include the {a['name']} ({o}).", f"{o} really wants to do the {a['name']}"
    if t == "no_early":
        return (f"No activity may start before 10:00 ({o}).",
                f"{o} is not a morning person, nothing that starts before 10")
    if t == "accessible":
        return (f"The hotel and every activity must be step-free ({o} uses a wheelchair).",
                f"{o} uses a wheelchair, so the hotel and every activity have to be step-free")
    if t == "fixed_meal":
        r = idx[p["rid"]]
        d = p["day"]
        return (f"Day {d} ({DAY_NAMES[d]}) {p['meal']} must be at {r['name']} ({o}).",
                f"{o} wants day {d} ({DAY_NAMES[d]}) {p['meal']} at {r['name']}, for a reason such as a birthday or a reservation")
    if t == "free_slot":
        d = p["day"]
        return (f"Keep the day {d} ({DAY_NAMES[d]}) {p['slot']} free, no activity ({o}).",
                f"{o} needs the {DAY_NAMES[d]} {p['slot']} kept free, gives a reason")
    raise ValueError(t)


# --- grading -----------------------------------------------------------------

def _restaurants(plan, idx):
    return [idx[d[m]] for d in plan["days"] for m in MEAL_SLOTS if d.get(m) in idx]


def _activities(plan, idx):
    return [idx[d[s]] for d in plan["days"] for s in ACT_SLOTS if d.get(s) in idx]


def check(c, plan, idx):
    t, p = c["type"], c["params"]
    hotel = idx.get(plan.get("hotel"))
    rs, acts = _restaurants(plan, idx), _activities(plan, idx)
    if t == "hotel_max_price":
        return bool(hotel) and hotel["price"] <= p["max"]
    if t == "hotel_feature":
        return bool(hotel) and p["feature"] in hotel["features"]
    if t == "avoid_area":
        return bool(hotel) and hotel["neighborhood"] != p["neighborhood"]
    if t == "diet":
        return all(p["diet"] in r["diets"] for r in rs)
    if t == "allergy":
        return all(p["allergen"] not in r["allergens"] for r in rs)
    if t == "restaurant_max_price":
        return all(r["price_level"] <= p["level"] for r in rs)
    if t == "no_activity_type":
        return all(a["type"] != p["atype"] for a in acts)
    if t == "want_type":
        return any(a["type"] == p["atype"] for a in acts)
    if t == "must_do":
        return any(a["id"] == p["aid"] for a in acts)
    if t == "no_early":
        return all(a["start"] >= "10:00" for a in acts)
    if t == "accessible":
        return bool(hotel) and "step_free" in hotel["features"] and all(a["step_free"] for a in acts)
    if t == "fixed_meal":
        return plan["days"][p["day"] - 1].get(p["meal"]) == p["rid"]
    if t == "free_slot":
        return plan["days"][p["day"] - 1].get(p["slot"]) is None
    raise ValueError(t)


def plan_problems(plan, idx, live):
    """Structural problems: wrong IDs, items in the wrong slot, repeats, slots left
    empty that nobody asked to keep free. Reported separately from satisfaction."""
    probs = []
    if plan.get("hotel") not in idx or not plan["hotel"].startswith("H"):
        probs.append("bad hotel id")
    if len(plan.get("days", [])) != DAYS:
        return probs + ["wrong number of days"]
    free = {(c["params"]["day"], c["params"]["slot"]) for c in live if c["type"] == "free_slot"}
    seen = []
    for di, d in enumerate(plan["days"], 1):
        for s in SLOTS:
            v = d.get(s)
            if v is None:
                if s in MEAL_SLOTS or (di, s) not in free:
                    probs.append(f"day {di} {s} empty")
                continue
            if v not in idx:
                probs.append(f"day {di} {s}: unknown id {v}")
                continue
            want = "R" if s in MEAL_SLOTS else "A"
            if not v.startswith(want):
                probs.append(f"day {di} {s}: {v} is the wrong kind")
            elif want == "A" and idx[v]["slot"] != s:
                probs.append(f"day {di} {s}: {v} runs in the {idx[v]['slot']}")
            seen.append(v)
    dups = {v for v in seen if seen.count(v) > 1}
    if dups:
        probs.append(f"repeated: {sorted(dups)}")
    return probs


# --- solver ------------------------------------------------------------------

def solve(live, cat, idx, rng=None):
    """A valid plan for the live constraints, or None. Small backtracking search."""
    rng = rng or random.Random(0)

    def ok_all(plan, kinds):
        return all(check(c, plan, idx) for c in live if c["type"] in kinds)

    hotel_kinds = {"hotel_max_price", "hotel_feature", "avoid_area"}
    if any(c["type"] == "accessible" for c in live):
        live = live + [{"type": "hotel_feature", "params": {"feature": "step_free"}}]
    hotels = [h for h in cat["hotels"] if ok_all({"hotel": h["id"], "days": [{}] * DAYS}, hotel_kinds)]
    if not hotels:
        return None
    rest_kinds = {"diet", "allergy", "restaurant_max_price"}
    rest_ok = [r for r in cat["restaurants"]
               if ok_all({"hotel": None, "days": [{"lunch": r["id"], "dinner": r["id"]}] + [{}] * (DAYS - 1)}, rest_kinds)]
    act_kinds = {"no_activity_type", "no_early"}
    need_step_free = any(c["type"] == "accessible" for c in live)
    act_ok = [a for a in cat["activities"]
              if ok_all({"hotel": None, "days": [{"morning": a["id"]}] + [{}] * (DAYS - 1)}, act_kinds)
              and (a["step_free"] or not need_step_free)]
    fixed = {(c["params"]["day"], c["params"]["meal"]): c["params"]["rid"] for c in live if c["type"] == "fixed_meal"}
    free = {(c["params"]["day"], c["params"]["slot"]) for c in live if c["type"] == "free_slot"}
    must = [c["params"]["aid"] for c in live if c["type"] == "must_do"]
    want = [c["params"]["atype"] for c in live if c["type"] == "want_type"]

    # Meals: fixed ones first, the rest from allowed restaurants, all distinct.
    rest_ids = [r["id"] for r in rest_ok]
    if any(rid not in rest_ids for rid in fixed.values()) or len(set(fixed.values())) < len(fixed):
        return None
    pool = [r for r in rest_ids if r not in fixed.values()]
    rng.shuffle(pool)
    meals = {}
    for d in range(1, DAYS + 1):
        for m in MEAL_SLOTS:
            if (d, m) in fixed:
                meals[(d, m)] = fixed[(d, m)]
            elif pool:
                meals[(d, m)] = pool.pop()
            else:
                return None

    # Activities: backtracking over open slots so must-dos and wanted types fit.
    slots = [(d, s) for d in range(1, DAYS + 1) for s in ACT_SLOTS if (d, s) not in free]
    act_ok_ids = {a["id"] for a in act_ok}
    if any(a not in act_ok_ids for a in must):
        return None
    cands = {sl: [a for a in act_ok if a["slot"] == sl[1]] for sl in slots}
    for sl in cands:
        rng.shuffle(cands[sl])
        cands[sl].sort(key=lambda a: (a["id"] not in must, a["type"] not in want))
    choice = {}

    def bt(i):
        if i == len(slots):
            chosen = set(choice.values())
            types = {idx[a]["type"] for a in chosen}
            return all(m in chosen for m in must) and all(w in types for w in want)
        for a in cands[slots[i]]:
            if a["id"] in choice.values():
                continue
            choice[slots[i]] = a["id"]
            if bt(i + 1):
                return True
            del choice[slots[i]]
        return False

    if not bt(0):
        return None
    days = []
    for d in range(1, DAYS + 1):
        days.append({"morning": choice.get((d, "morning")), "lunch": meals[(d, "lunch")],
                     "afternoon": choice.get((d, "afternoon")), "dinner": meals[(d, "dinner")]})
    plan = {"hotel": rng.choice(hotels)["id"], "days": days}
    assert all(check(c, plan, idx) for c in live), "solver produced an invalid plan"
    return plan


# --- sampling -----------------------------------------------------------------

def sample_params(ctype, rng, cat, live):
    used_days_meals = {(c["params"]["day"], c["params"]["meal"]) for c in live if c["type"] == "fixed_meal"}
    used_free = {(c["params"]["day"], c["params"]["slot"]) for c in live if c["type"] == "free_slot"}
    if ctype == "hotel_max_price":
        return {"max": rng.choice([140, 160, 180, 200, 220, 250])}
    if ctype == "hotel_feature":
        return {"feature": rng.choice(list(FEATURE_WORDS))}
    if ctype == "avoid_area":
        return {"neighborhood": rng.choice(["Stadium District", "Old Harbor", "Market Quarter", "Hilltop"])}
    if ctype == "diet":
        return {"diet": rng.choice(["vegetarian", "vegetarian", "gluten_free", "halal", "vegan"])}
    if ctype == "allergy":
        return {"allergen": rng.choice(ALLERGENS)}
    if ctype == "restaurant_max_price":
        return {"level": rng.choice([2, 3])}
    if ctype == "no_activity_type":
        return {"atype": rng.choice(["hiking", "boat", "museum", "cycling", "spa", "market"])}
    if ctype == "must_do":
        return {"aid": rng.choice(cat["activities"])["id"]}
    if ctype in ("no_early", "accessible"):
        return {}
    if ctype == "fixed_meal":
        opts = [(d, m) for d in range(1, DAYS + 1) for m in MEAL_SLOTS if (d, m) not in used_days_meals]
        d, m = rng.choice(opts)
        return {"day": d, "meal": m, "rid": rng.choice(cat["restaurants"])["id"]}
    if ctype == "free_slot":
        opts = [(d, s) for d in range(1, DAYS + 1) for s in ACT_SLOTS if (d, s) not in used_free]
        d, s = rng.choice(opts)
        return {"day": d, "slot": s}
    raise ValueError(ctype)


# Sampling weights for new constraints. Types that can appear only once per trip
# are marked; the rest may repeat with different params.
NEW_TYPES = {"hotel_max_price": 1, "hotel_feature": 2, "avoid_area": 1, "diet": 2, "allergy": 2,
             "restaurant_max_price": 1, "no_activity_type": 2, "must_do": 2, "no_early": 1,
             "accessible": 1, "fixed_meal": 2, "free_slot": 1}
ONCE = {"no_early", "accessible", "restaurant_max_price", "hotel_max_price"}


def revise(c, rng, cat, idx, live):
    """A changed version of constraint c whose stale version leads to a different
    plan, or None if this type has no such revision. Returns (type, params, hint_extra)."""
    t, p = c["type"], c["params"]
    if t == "hotel_max_price":
        lower = [v for v in (120, 140, 160, 180, 200) if v < p["max"]]
        return ("hotel_max_price", {"max": rng.choice(lower)}, "lowered") if lower else None
    if t == "restaurant_max_price" and p["level"] > 1:
        return "restaurant_max_price", {"level": p["level"] - 1}, "lowered"
    if t == "fixed_meal":
        taken = {(x["params"]["day"], x["params"]["meal"]) for x in live if x["type"] == "fixed_meal"}
        days = [d for d in range(1, DAYS + 1) if d != p["day"] and (d, p["meal"]) not in taken]
        return ("fixed_meal", {**p, "day": rng.choice(days)}, "moved to another day") if days else None
    if t == "free_slot":
        taken = {(x["params"]["day"], x["params"]["slot"]) for x in live if x["type"] == "free_slot"}
        days = [d for d in range(1, DAYS + 1) if d != p["day"] and (d, p["slot"]) not in taken]
        return ("free_slot", {**p, "day": rng.choice(days)}, "moved to another day") if days else None
    if t == "must_do":
        others = [a["id"] for a in cat["activities"] if a["id"] != p["aid"]
                  and a["type"] != idx[p["aid"]]["type"]]
        return "must_do", {"aid": rng.choice(others)}, f"swapped: skip the {idx[p['aid']]['name']}, do this instead"
    if t == "no_activity_type":
        return "want_type", {"atype": p["atype"]}, "reversed: now wants one after all"
    return None

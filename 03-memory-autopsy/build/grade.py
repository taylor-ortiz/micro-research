"""Grade a plan against the live constraints. Pure code; no model involved."""

from . import catalog, trips
from . import constraints as C


def grade(trip, plan):
    idx = catalog.index(catalog.load())
    live = trips.live(trip)
    if plan is None:
        return {"valid": False, "problems": ["no plan"], "satisfied": {}, "satisfaction": 0.0, "success": False}
    sat = {c["cid"]: bool(C.check(c, plan, idx)) for c in live}
    probs = C.plan_problems(plan, idx, live)
    return {"valid": not probs, "problems": probs, "satisfied": sat,
            "satisfaction": sum(sat.values()) / len(sat), "success": all(sat.values())}

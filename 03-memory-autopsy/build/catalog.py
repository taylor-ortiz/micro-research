"""The seeded catalog of one fictional city: hotels, restaurants, activities.

Every plan picks from this catalog by ID, so every constraint is graded by code.

    python -m build.catalog      # writes data/catalog.json
"""

import json
import random

from . import config

NEIGHBORHOODS = ["Old Harbor", "Stadium District", "Riverside", "Hilltop", "Market Quarter", "Arts Mile"]
HOTEL_FEATURES = ["pool", "pet_friendly", "step_free", "gym", "breakfast_included", "quiet"]
CUISINES = ["italian", "thai", "seafood", "mexican", "indian", "japanese", "mediterranean",
            "american", "ethiopian", "vegan"]
DIETS = ["vegetarian", "vegan", "gluten_free", "halal"]
ALLERGENS = ["shellfish", "peanut", "tree_nut", "sesame"]
ACTIVITY_TYPES = ["hiking", "boat", "museum", "food_tour", "market", "cycling", "spa", "show",
                  "park", "cooking_class"]
MORNING_STARTS = ["08:00", "09:00", "09:30", "10:00", "10:30", "11:00"]
AFTERNOON_STARTS = ["13:00", "14:00", "14:30", "15:00", "16:00"]

_HOTEL_WORDS = ["Lantern", "Gull", "Copper", "Juniper", "Harbor", "Meridian", "Willow", "Saltmarsh",
                "Bellweather", "Cinder", "Orchard", "Tidewater", "Quill", "Marlow"]
_HOTEL_KIND = ["House", "Hotel", "Inn", "Lodge", "Suites", "Rooms"]
_REST_WORDS = ["Olmo", "Basil & Brine", "Tamarind", "Casa Verde", "Kinme", "Saffron Door", "The Anchor",
               "Little Habesha", "Fig Tree", "Rojo", "Lemon Pier", "Nori Bar", "Ember", "Green Fork",
               "Pomodoro", "Chili Lane", "Mesa", "Blue Heron", "Sakura Yard", "Cardamom", "Driftwood",
               "Pita Corner", "Lotus Garden", "Smoke & Salt", "Verdant", "Teff House", "Marigold",
               "Harbor Shack", "Osteria Lupa", "Plum Kitchen", "Cedar Grill", "Wasabi Row"]
_ACTIVITY = {
    "hiking": ["Ridge Trail hike", "Falls Loop hike", "Sunrise Bluff hike"],
    "boat": ["lantern boat tour", "harbor sailing trip", "river kayak tour"],
    "museum": ["Maritime Museum", "Glassworks Museum", "City History Museum"],
    "food_tour": ["street food walk", "night market tasting tour"],
    "market": ["Saturday flea market", "fish market visit"],
    "cycling": ["riverside bike ride", "vineyard cycling tour"],
    "spa": ["thermal baths", "hilltop spa"],
    "show": ["shadow puppet show", "jazz matinee"],
    "park": ["botanical garden", "sculpture park"],
    "cooking_class": ["pasta cooking class", "dumpling cooking class"],
}


def build(seed=config.SEED):
    rng = random.Random(seed)
    hotels = []
    names = rng.sample([f"{w} {k}" for w in _HOTEL_WORDS for k in _HOTEL_KIND], 12)
    for i, name in enumerate(names):
        hotels.append({
            "id": f"H{i + 1:02d}", "name": name,
            "price": rng.choice(range(90, 330, 10)),
            "neighborhood": NEIGHBORHOODS[i % len(NEIGHBORHOODS)],
            "features": sorted(rng.sample(HOTEL_FEATURES, rng.randint(2, 4))),
        })
    restaurants = []
    for i, name in enumerate(rng.sample(_REST_WORDS, 30)):
        cuisine = CUISINES[i % len(CUISINES)]
        diets = [d for d in DIETS if rng.random() < {"vegetarian": 0.75, "vegan": 0.4,
                                                     "gluten_free": 0.6, "halal": 0.35}[d]]
        if cuisine == "vegan":
            diets = sorted(set(diets) | {"vegetarian", "vegan"})
        allergens = [a for a in ALLERGENS if rng.random() < 0.18]
        if cuisine == "vegan":
            allergens = [a for a in allergens if a != "shellfish"]
        if cuisine == "seafood":
            allergens = sorted(set(allergens) | {"shellfish"})
        if cuisine == "thai" and rng.random() < 0.7:
            allergens = sorted(set(allergens) | {"peanut"})
        restaurants.append({
            "id": f"R{i + 1:02d}", "name": name, "cuisine": cuisine,
            "price_level": rng.choice([1, 2, 2, 3, 3, 4]),
            "diets": sorted(diets), "allergens": sorted(allergens),
            "neighborhood": rng.choice(NEIGHBORHOODS),
        })
    activities = []
    for atype, titles in _ACTIVITY.items():
        for t in titles:
            slot = rng.choice(["morning", "afternoon"])
            activities.append({
                "type": atype, "name": t, "slot": slot,
                "start": rng.choice(MORNING_STARTS if slot == "morning" else AFTERNOON_STARTS),
                "step_free": atype not in ("hiking", "cycling") and rng.random() < 0.7,
            })
    rng.shuffle(activities)
    for i, a in enumerate(activities):
        a["id"] = f"A{i + 1:02d}"
    return {"hotels": hotels, "restaurants": restaurants, "activities": activities}


def index(cat):
    return {x["id"]: x for k in ("hotels", "restaurants", "activities") for x in cat[k]}


def render(cat):
    """Compact text version for the planner prompt."""
    lines = ["HOTELS (price per night)"]
    for h in cat["hotels"]:
        lines.append(f"{h['id']} | {h['name']} | ${h['price']} | {h['neighborhood']} | {', '.join(h['features'])}")
    lines.append("\nRESTAURANTS (price level 1-4; dietary options; allergen-heavy kitchen)")
    for r in cat["restaurants"]:
        lines.append(f"{r['id']} | {r['name']} | {r['cuisine']} | {'$' * r['price_level']} | "
                     f"options: {', '.join(r['diets']) or 'none'} | allergens: {', '.join(r['allergens']) or 'none'}")
    lines.append("\nACTIVITIES (slot, start time, step-free access)")
    for a in cat["activities"]:
        lines.append(f"{a['id']} | {a['name']} | {a['type']} | {a['slot']} {a['start']} | "
                     f"{'step-free' if a['step_free'] else 'not step-free'}")
    return "\n".join(lines)


def load():
    return json.loads((config.DATA / "catalog.json").read_text())


if __name__ == "__main__":
    config.DATA.mkdir(exist_ok=True)
    cat = build()
    (config.DATA / "catalog.json").write_text(json.dumps(cat, indent=1))
    print(render(cat))
    print(f"\n~{len(render(cat)) // 4} tokens")

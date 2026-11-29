"""Hand-designed assets for the story PoC (what the asset designer would make)."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from b2a import assets

def P(shape, color, size, at, rot=(0, 0, 0), **kw):
    return {"shape": shape, "color": color, "size": list(size), "at": list(at), "rot": list(rot), **kw}

def street(snow):
    wall, roof = ("#9aa3ad", "#eef3f8") if snow else ("#9ba1a8", "#5d636b")
    props = []
    for x in (-8.2, -4.6, 3.6, 7.2, 10.8):
        props.append({"type": "house", "pos": [x, 7.8], "color": wall, "roof": roof})
    parts = [
        P("box", "#c9ced4" if not snow else "#f4f7fa", (40, 3.2, 0.12), (0, 4.6, 0.06)),   # pavement
        P("box", "#7f868e" if not snow else "#dfe6ee", (40, 0.25, 0.22), (0, 3.0, 0.11)),  # kerb
        P("tube", "#4a4f57", (0.12, 0.12, 3.2), (-2.2, 3.4, 1.6), sides=6),               # lamp post
        P("ball", "#ffe8a3", (0.42, 0.42, 0.42), (-2.2, 3.4, 3.3), glow=2.5 if snow else 0.6),
        P("tube", "#4a4f57", (0.12, 0.12, 3.2), (6.0, 3.4, 1.6), sides=6),
        P("ball", "#ffe8a3", (0.42, 0.42, 0.42), (6.0, 3.4, 3.3), glow=2.5 if snow else 0.6),
    ]
    if snow:   # snow banks, a buried car, big flakes hanging in the air
        for x, w in ((-6, 3.2), (-1.5, 2.2), (5, 3.6), (9, 2.4)):
            parts.append(P("ball", "#ffffff", (w, 1.4, 0.9), (x, 3.6, 0.2)))
        parts.append(P("ball", "#f7fbff", (2.6, 1.4, 1.2), (8.6, 5.2, 0.5)))
        for i in range(26):
            x = -9 + (i * 7.3) % 18; y = 2 + (i * 3.1) % 9; z = 0.6 + (i * 1.7) % 4.4
            parts.append(P("ball", "#ffffff", (0.09, 0.09, 0.09), (x, y, z), glow=0.4))
    return {"sky": "#c4ced9" if snow else "#a9c4d8",
            "light": {"angle": [58, 0, 30], "color": "#dfe8ff" if snow else "#fff3dc", "power": 1.5 if snow else 2.2},
            "ground": {"color": "#f2f5f8" if snow else "#8d939a", "checker": "#e6ebf0" if snow else "#858b92"},
            "parts": parts, "props": props}

ambulance = {"parts": [
    P("box", "#f6f6f2", (3.6, 1.8, 1.7), (0.2, 0, 1.25)),           # box body
    P("box", "#f6f6f2", (1.3, 1.75, 1.25), (-2.1, 0, 1.0)),          # cab
    P("box", "#8fd3ff", (0.08, 1.5, 0.55), (-2.76, 0, 1.3), glow=0.6),  # windscreen
    P("box", "#e63946", (3.62, 1.82, 0.28), (0.2, 0, 1.05)),          # red stripe
    P("box", "#e63946", (1.32, 1.77, 0.2), (-2.1, 0, 0.95)),
    P("box", "#e63946", (0.12, 0.62, 0.62), (0.4, -0.92, 1.55)),      # cross
    P("box", "#e63946", (0.62, 0.12, 0.62), (0.4, -0.92, 1.55)),
    P("box", "#2e3440", (4.9, 1.6, 0.25), (-0.4, 0, 0.42)),            # chassis
    P("tube", "#2b2b2b", (0.72, 0.72, 0.34), (-2.0, -0.85, 0.36), rot=(90, 0, 0), sides=10),
    P("tube", "#2b2b2b", (0.72, 0.72, 0.34), (-2.0, 0.85, 0.36), rot=(90, 0, 0), sides=10),
    P("tube", "#2b2b2b", (0.72, 0.72, 0.34), (1.3, -0.85, 0.36), rot=(90, 0, 0), sides=10),
    P("tube", "#2b2b2b", (0.72, 0.72, 0.34), (1.3, 0.85, 0.36), rot=(90, 0, 0), sides=10),
    P("ball", "#fff3b0", (0.25, 0.25, 0.25), (-2.78, -0.6, 0.75), glow=3),   # headlights
    P("ball", "#fff3b0", (0.25, 0.25, 0.25), (-2.78, 0.6, 0.75), glow=3),
    P("box", "#3a86ff", (0.5, 0.5, 0.25), (-1.95, -0.4, 1.75), glow=4, moves=True),  # light bar
    P("box", "#e63946", (0.5, 0.5, 0.25), (-1.95, 0.4, 1.75), glow=4, moves=True),
    P("box", "#9aa7b4", (0.9, 0.05, 0.7), (-2.1, -0.89, 1.25)),        # side window
], "motion": {"type": "pulse", "speed": 5, "amount": 0.35}}

bucket = {"parts": [
    P("tube", "#c9ccd1", (0.34, 0.34, 0.38), (0, 0, 0.19), sides=10, top=1.15),
    P("tube", "#ffd23f", (0.36, 0.36, 0.04), (0, 0, 0.37), sides=10),
    P("ring", "#8d939a", (0.4, 0.4, 0.03), (0, 0, 0.39)),
    P("box", "#ffd23f", (0.05, 0.3, 0.12), (0.12, 0, 0.42), rot=(0, 35, 0)),
], "motion": {"type": "none"}}

hollis = {"scale": 1.0, "wide": 1.15, "head": 1.05, "skin": "#efc7a6", "top": "#4f6d5a", "legs": "#4a4f57",
          "shorts": "#4a4f57", "shoes": "#3b2a20", "hair_style": "flat", "hair": "#5b5550",
          "tie": "#8b2e2e", "stripe": "#3f5a49", "mood": "angry"}

def put(kind, name, desc, tags, recipe):
    rec = assets.check_recipe(kind, recipe)
    a = {"name": name, "kind": kind, "source": "generated", "description": desc, "tags": tags, "aliases": [],
         "recipe": rec, "version": 1, "created": assets._now(), "updated": assets._now(), "created_for": "poc",
         "rebuild": False, "rebuild_note": "", "used": 0, "used_in": [], "history": []}
    assets.save(a)

put("set", "grey_street", "a quiet street of identical grey houses", ["street", "grey", "houses"], street(False))
put("set", "snow_street", "the same grey street buried in a blizzard", ["street", "snow", "blizzard", "winter"], street(True))
put("prop", "ambulance", "a white ambulance with a red stripe and flashing lights", ["ambulance", "van", "car"], ambulance)
put("prop", "paint_bucket", "a tin of bright yellow paint", ["paint", "bucket", "tin"], bucket)
put("character", "hollis", "Mr. Hollis, a grumpy older neighbour in a grey cardigan", ["neighbour", "old", "man"], hollis)
print("ok", assets.root())

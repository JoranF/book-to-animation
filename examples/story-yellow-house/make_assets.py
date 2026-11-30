"""Hand-designed assets for the story PoC (what the asset designer would make)."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from b2a import assets

def P(shape, color, size, at, rot=(0, 0, 0), **kw):
    return {"shape": shape, "color": color, "size": list(size), "at": list(at), "rot": list(rot), **kw}

def street(snow):
    """Rebuilt after the concept paintings (2026-11-30, concepts in
    /mnt/project-files/assets/flat2d-stijl/concepts/): a real street in layers
    - kerb and road in front, cobbled pavement where the actors stand, picket
    fences and hedges with front gardens, a row of different houses, a second
    row further back, trees between them, hills and mountains on the horizon."""
    greys = ["#9ba1a8", "#8f9aa6", "#a7aab0", "#8c97a3", "#b0b4b8", "#949ca6", "#a2a5a0"]
    roofs = ["#5d636b", "#4f5862", "#6b6f75", "#56606e"]
    if snow:
        roofs = ["#eef3f8"] * 4
    S = {"snow": True} if snow else {}
    props, parts = [], []
    # row 1 (behind the stage houses the script places at y 4.2) and row 2 further back
    for i, x in enumerate((-12.5, -8.2, -4.6, 3.6, 7.2, 10.8, 14.4)):
        props.append({"type": "house", "pos": [x, 7.8], "color": greys[i % 7], "roof": roofs[i % 4]})
    for i, x in enumerate((-14, -9.5, -5, -0.5, 4, 8.5, 13)):
        props.append({"type": "house", "pos": [x, 15.5], "color": greys[(i + 3) % 7], "roof": roofs[(i + 1) % 4],
                      "floors": 1 + i % 2})
    # fences and hedges along the front gardens, with gaps for gates
    for x, length in ((-9.0, 3.2), (-5.0, 2.6), (6.0, 2.8), (10.0, 3.0)):
        props.append({"type": "fence", "pos": [x, 2.6], "length": length, **S})
    for x, length in ((-11.6, 2.0), (-7.0, 1.2), (-2.8, 1.6), (4.2, 1.8), (8.1, 1.2)):
        props.append({"type": "hedge", "pos": [x, 2.75], "length": length, **S})
    # front gardens: bushes, flower pots, mailboxes at the gates
    for x, y in ((-10.5, 3.3), (-6.2, 3.4), (-1.6, 3.3), (2.9, 3.2), (5.4, 3.3), (9.2, 3.4), (12.2, 3.2)):
        props.append({"type": "bush", "pos": [x, y], **S})
    for x in (-7.8, 3.6, 8.6):
        props.append({"type": "mailbox", "pos": [x, 2.25], **S})
    if not snow:
        for x in (-3.6, 4.0, 9.6):
            props.append({"type": "flower_pot", "pos": [x, 2.3]})
        props.append({"type": "bicycle", "pos": [5.0, 2.3]})
        props.append({"type": "bench", "pos": [-5.6, 2.05]})
    # trees between and behind the houses
    trees = ((-6.4, 5.8), (1.8, 6.2), (5.4, 5.9), (12.6, 6.0), (-10.4, 11.5), (-2.4, 11.8), (6.4, 12.0), (11.0, 11.4))
    for i, (x, y) in enumerate(trees):
        kind = "pine" if snow and i % 2 == 0 else None
        props.append({"type": "tree", "pos": [x, y], **({"kind": kind} if kind else {}), **S})
    # street lamps on the pavement edge, out of the actors' way
    for x in (-4.2, 4.6, 12.0, -11.0):
        props.append({"type": "street_lamp", "pos": [x, -1.25], "glow": 2.6 if snow else 0.5})
    # parked car on the road, one in a driveway
    props.append({"type": "car", "pos": [-7.5, -2.9], **S})
    props.append({"type": "car", "pos": [11.5, 3.6], "turn": 90, **S})
    # horizon
    props.append({"type": "hill", "pos": [-10, 30], "w": 26, "h": 5, "color": "#e8eef4" if snow else "#7fb069"})
    props.append({"type": "hill", "pos": [12, 34], "w": 30, "h": 6.5, "color": "#dbe4ee" if snow else "#6a9f58"})
    props.append({"type": "mountains", "pos": [0, 52], "color": "#9fb0c8" if snow else "#8fb3c9"})
    if not snow:
        for pos in ([-7, 26, 11], [6, 30, 13], [14, 28, 10]):
            props.append({"type": "cloud", "pos": pos})
    # ground layers: road, kerb, cobbled pavement, garden strip
    pave, pave2 = ("#f2f5f8", "#e4eaf0") if snow else ("#c9c2b4", "#b9b1a2")
    parts += [
        P("box", "#e9eef3" if snow else "#55595f", (40, 8, 0.04), (0, -5.8, 0.02)),            # road
        P("box", "#ffffff" if snow else "#e8e2d2", (40, 0.12, 0.03), (0, -4.2, 0.05)),          # road line
        P("box", "#dfe6ee" if snow else "#9a958b", (40, 0.3, 0.2), (0, -1.75, 0.1)),           # kerb
        P("box", pave, (40, 4.2, 0.08), (0, 0.35, 0.04)),                                       # pavement
    ]
    for i in range(6):    # faint paving seams
        parts.append(P("box", pave2, (40, 0.03, 0.082), (0, -1.2 + i * 0.6, 0.042)))
    parts.append(P("box", "#f4f7fa" if snow else "#7fae5a", (40, 30, 0.03), (0, 17.5, 0.015)))  # gardens
    if snow:   # snow banks along the kerb, footprints, flakes
        for x, w in ((-9, 3.2), (-5.5, 2.2), (6, 3.6), (10, 2.4), (14, 3.0)):
            parts.append(P("ball", "#ffffff", (w, 1.2, 0.8), (x, -2.1, 0.2)))
        for i in range(10):
            parts.append(P("ball", "#d6e0ea", (0.18, 0.28, 0.03), (-0.6 + (i % 2) * 0.35, -0.9 + i * 0.32, 0.09)))
        for i in range(30):
            x = -9 + (i * 7.3) % 18; y = 1 + (i * 3.1) % 10; z = 0.6 + (i * 1.7) % 4.6
            parts.append(P("ball", "#ffffff", (0.08, 0.08, 0.08), (x, y, z), glow=0.5))
    return {"sky": "#3d5a8a" if snow else "#7fb2e5",
            "light": {"angle": [62, 0, -35] if snow else [55, 0, 40],
                      "color": "#ffd9a8" if snow else "#fff1d6", "power": 1.4 if snow else 2.6},
            "ground": {"color": "#f2f5f8" if snow else "#7fae5a", "scatter": False},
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

put("set", "grey_street", "a quiet suburban street of grey houses with fences, hedges and front gardens", ["street", "grey", "houses"], street(False))
put("set", "snow_street", "the same street buried in snow at blue hour, lamps and windows glowing", ["street", "snow", "blizzard", "winter"], street(True))
put("prop", "ambulance", "a white ambulance with a red stripe and flashing lights", ["ambulance", "van", "car"], ambulance)
put("prop", "paint_bucket", "a tin of bright yellow paint", ["paint", "bucket", "tin"], bucket)
put("character", "hollis", "Mr. Hollis, a grumpy older neighbour in a grey cardigan", ["neighbour", "old", "man"], hollis)
print("ok", assets.root())

"""Render the PoC: DATA_DIR=... python examples/story-yellow-house/make_assets.py, then this file <short_id>."""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from b2a import cast, pipeline, script as sm
book = sm.load_book("enchiridion"); cast.ensure_assets(book)
s = json.load(open(HERE / "script.json"))
t = time.time()
meta = pipeline.make_short("enchiridion", topic="The yellow house", idea="story PoC", short_id=sys.argv[1],
                           script=s, progress=lambda m: print(m, round(time.time() - t), flush=True))
print(json.dumps({k: meta[k] for k in ("duration_seconds", "scene_count", "shot_count", "art_style")}), round(time.time() - t))

"""Command line: python -m b2a.cli make --episode next   (or --episode n3-03, or --topic "...")."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import assets, config, music, pipeline, plan as plan_mod, script as script_mod, settings, sfx, trends


def main() -> None:
    parser = argparse.ArgumentParser(prog="b2a")
    sub = parser.add_subparsers(dest="cmd", required=True)
    make = sub.add_parser("make", help="make one Short")
    make.add_argument("--book", default="courage-to-be-disliked")
    make.add_argument("--episode", help="episode id from the plan, or 'next'")
    make.add_argument("--topic", default="", help="free topic instead of an episode")
    make.add_argument("--idea", default="")
    make.add_argument("--format", default=None, help="format for a free topic, e.g. story_arc")
    make.add_argument("--script", type=Path, help="use this script.json instead of writing one")
    make.add_argument("--id", help="continue an earlier run")
    sub.add_parser("list", help="list finished Shorts")
    episodes = sub.add_parser("episodes", help="show the episode plan of a book")
    episodes.add_argument("--book", default="courage-to-be-disliked")
    plan = sub.add_parser("plan", help="let Claude draft an episode plan for a book")
    plan.add_argument("--book", required=True)
    trend = sub.add_parser("trends", help="research what works in the niche now (run weekly)")
    trend.add_argument("--book", default="courage-to-be-disliked")
    sub.add_parser("sfx", help="make the retro sound effect library")
    tracks = sub.add_parser("music", help="fill the music library (ElevenLabs or ACE-Step)")
    tracks.add_argument("--mood", action="append", choices=list(music.MOODS))
    lib = sub.add_parser("assets", help="the asset library: list, rebuild, reset, preview")
    lib.add_argument("action", choices=["list", "rebuild", "unmark", "reset", "preview", "new"])
    lib.add_argument("name", nargs="?", help="asset name, e.g. smartphone")
    lib.add_argument("--kind", choices=list(assets.KINDS), default="prop")
    lib.add_argument("--note", default="", help="what should change (rebuild) or what it is (new)")
    lib.add_argument("--now", action="store_true", help="rebuild right away instead of the next time it is used")
    test = sub.add_parser("clarity", help="test the lines of made Shorts on a first-time viewer (no rewrite)")
    test.add_argument("shorts", nargs="*", help="Short ids or script.json files (default: the 10 newest Shorts)")
    test.add_argument("--free", action="store_true", help="only the free checks, no Claude call")
    args = parser.parse_args()
    settings.apply()   # the models chosen in the dashboard, if any

    if args.cmd == "make":
        script = json.loads(args.script.read_text()) if args.script else None
        if not (args.episode or args.topic or args.id):
            parser.error("give --episode or --topic")
        meta = pipeline.make_short(args.book, args.topic, args.idea, args.id, script,
                                   progress=lambda step: print(f"[b2a] {step}"), episode_id=args.episode,
                                   fmt=args.format)
        print(json.dumps(meta, indent=2))
    elif args.cmd == "assets":
        if args.action == "list":
            for a in assets.catalog():
                flag = " [rebuild]" if a.get("rebuild") else " [locked]" if a.get("locked") else ""
                print(f"{a['kind']:<9} {a['name']:<22} {a['source']:<15} v{a.get('version', '-')} "
                      f"used {a.get('used', 0)}{flag}  {a.get('description', '')}")
            return
        if args.action == "preview" and not args.name:
            print(f"drew {assets.refresh_previews(force=True)} previews")
            return
        if not args.name:
            parser.error("give the asset name")
        if args.action == "new":
            asset, made = assets.ensure(args.kind, args.name, args.note)
            print(("made " if made else "reused ") + f"{asset['kind']} '{asset['name']}'")
        elif args.action == "rebuild":
            if args.now:
                assets.mark_rebuild(args.kind, args.name, args.note)
                asset = assets.rebuild(args.kind, args.name, args.note)
                print(f"rebuilt {args.kind} '{args.name}', now v{asset['version']}")
            else:
                assets.mark_rebuild(args.kind, args.name, args.note)
                print(f"{args.kind} '{args.name}' is rebuilt the next time a Short uses it")
        elif args.action == "unmark":
            assets.mark_rebuild(args.kind, args.name, on=False)
        elif args.action == "reset":
            assets.reset(args.kind, args.name)
        elif args.action == "preview":
            asset = assets.get(args.kind, args.name)
            print(assets.make_preview(asset) if asset else f"no {args.kind} '{args.name}'")
    elif args.cmd == "episodes":
        made = pipeline.made_episodes(args.book)
        for ep in plan_mod.episodes(args.book):
            print(f"{'x' if ep['id'] in made else ' '} {ep['id']}  {ep['format']:<12} {ep['hook']}")
    elif args.cmd == "trends":
        result = trends.run(args.book)
        print(result.get("summary", ""))
        print(f"{result['post_count']} posts from {', '.join(result['sources'])}; "
              f"skipped: {'; '.join(result['errors']) or 'none'}")
    elif args.cmd == "sfx":
        for path in sfx.build_library():
            print(path)
    elif args.cmd == "music":
        if not music.enabled():
            parser.error("set ELEVENLABS_API_KEY (or ACESTEP_URL) first")
        for path in music.fill_library(args.mood):
            print(path)
    elif args.cmd == "clarity":
        clarity_report(args.shorts, args.free)
    elif args.cmd == "plan":
        path = plan_mod.plan_path(args.book)
        if path.exists():
            parser.error(f"{path} already exists")
        path.write_text(json.dumps(plan_mod.generate_plan(script_mod.load_book(args.book)), indent=1, ensure_ascii=False))
        print(f"Wrote {path}. Read it through before making Shorts from it.")
    else:
        for meta in pipeline.list_shorts():
            print(f"{meta['id']}  {meta['duration_seconds']}s  ${meta['estimated_cost_usd']}  {meta['title']}")


def clarity_report(targets: list[str], free: bool = False) -> None:
    """Run today's clarity checks on Shorts that were already made, to see which
    ones the new rules would have sent back for a rewrite."""
    from . import clarity
    if not targets:
        targets = [m["id"] for m in sorted(pipeline.list_shorts(), key=lambda m: m.get("created_at", ""))[-10:]]
    for target in targets:
        path = Path(target)
        if not path.exists():
            path = config.DATA_DIR / "shorts" / target / "script.json"
        data = json.loads(path.read_text())
        meta_path = path.parent / "meta.json"
        meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        book = script_mod.load_book(meta.get("book") or data.get("book") or "courage-to-be-disliked")
        lint = clarity.lint(data, book)
        print(f"== {target} ({book['slug']}, old score {(meta.get('clarity') or {}).get('score', '-')})")
        for line in script_mod._lines(data).splitlines():
            print("   " + line)
        result = None if free else script_mod.check_clarity(data)
        if result:
            print(f"   understood: {result['understood']}\n   score: {result['score']}/10")
        for problem in clarity.as_text(lint + (result or {}).get("problems", [])):
            print(f"   - {problem}")
        if result:
            print("   -> would be rewritten" if script_mod.needs_fix(result, lint) else "   -> passes")


if __name__ == "__main__":
    main()

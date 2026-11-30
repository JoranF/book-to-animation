"""Small web app for Dokploy: start a Short, follow it, watch and download it."""
from __future__ import annotations

import contextlib
import html
import json
import os
import queue
import secrets
import threading
import traceback
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import voice as voice_mod
from . import abtest, assets, config, overlay, learn, longform, longlearn, meshgen, music, pipeline, plan as plan_mod, script as script_mod, settings, trends

@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    resume_jobs()
    threading.Thread(target=worker, daemon=True).start()
    if os.environ.get("ASSET_PREVIEWS", "1") != "0":   # previews in the current art style
        threading.Thread(target=assets.refresh_previews, daemon=True).start()
    yield


app = FastAPI(title="book-to-animation", lifespan=lifespan)
security = HTTPBasic()
jobs: dict[str, dict[str, Any]] = {}
todo: "queue.Queue[str]" = queue.Queue()
FILES = {"short.mp4", "thumb.jpg", "script.json", "meta.json"}
_jobs_lock = threading.Lock()


def jobs_file() -> Path:
    return config.DATA_DIR / "jobs.json"


def save_jobs() -> None:
    """Queued and running jobs are kept on disk, so a deploy or restart doesn't lose them."""
    with _jobs_lock:
        active = [j for j in jobs.values() if j["status"] in ("queued", "running")]
        path = jobs_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(active, indent=1, ensure_ascii=False))
        tmp.replace(path)


def resume_jobs() -> int:
    """After a restart: put the saved jobs back in the queue, in their old order. A Short that was
    rendering continues from its state.json (pipeline.make_short picks up an earlier run)."""
    try:
        saved = json.loads(jobs_file().read_text())
    except (OSError, ValueError):
        return 0
    n = 0
    for job in saved if isinstance(saved, list) else []:
        if not isinstance(job, dict) or not job.get("id") or job["id"] in jobs:
            continue
        job.update(status="queued", step="queued (resumed after a restart)")
        jobs[job["id"]] = job
        todo.put(job["id"])
        n += 1
    return n


def auth(credentials: HTTPBasicCredentials = Depends(security)) -> None:
    password = os.environ.get("APP_PASSWORD", "")
    if not password or not secrets.compare_digest(credentials.password, password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong password",
                            headers={"WWW-Authenticate": "Basic"})


class NewShort(BaseModel):
    book: str = Field(default="courage-to-be-disliked", max_length=80)   # a slug, or "auto"
    episode: str = Field(default="", max_length=40)   # id from the plan, or "next"
    topic: str = Field(default="", max_length=200)   # free topic when no episode
    idea: str = Field(default="", max_length=1000)
    format: str = Field(default="", max_length=20)    # own topic only: e.g. "story_arc"; empty = formats take turns


def worker() -> None:
    """One Short (or one step of a long video) at a time, so costs and CPU stay predictable."""
    while True:
        short_id = todo.get()
        job = jobs[short_id]
        if job.get("kind") == "long":
            run_long_step(job)
            continue
        try:
            job["status"] = "running"
            save_jobs()
            settings.apply()          # the models chosen in the dashboard
            pipeline.make_short(job["book"], job["topic"], job["idea"], short_id,
                                progress=lambda step, job=job: job.update(step=step),
                                episode_id=job["episode"] or None,
                                redo_of=job.get("redo_of"), feedback=job.get("feedback") or "",
                                fmt=job.get("format") or None)
            job["status"] = "done"
            if job.get("redo_of"):
                replaced(job["redo_of"], short_id)
        except Exception as exc:  # noqa: BLE001 - report every failure to the UI
            traceback.print_exc()
            job.update(status="failed", error=str(exc)[:500])
        save_jobs()


def run_long_step(job: dict[str, Any]) -> None:
    """One unit of a long video (the outline, one part's script, one part's render or the
    final edit). When there is more to do it goes to the back of the queue, so Shorts
    started in between are not stuck behind hours of rendering."""
    try:
        job.update(status="running", error=None)
        save_jobs()
        settings.apply()
        more = longform.step(job["long"], progress=lambda step, job=job: job.update(step=step))
        if more:
            job.update(status="queued", step="queued (next step)")
            save_jobs()
            todo.put(job["id"])
            return
        job.update(status="done", step="waiting for you or finished")
    except Exception as exc:  # noqa: BLE001 - shown on the long video's page
        traceback.print_exc()
        job.update(status="failed", error=str(exc)[:500])
    save_jobs()


def queue_long(long_id: str) -> None:
    """Put a long video in the queue unless it is already there."""
    key = f"long:{long_id}"
    job = jobs.get(key)
    if job and job["status"] in ("queued", "running"):
        return
    data = longform.load(long_id)
    jobs[key] = {"id": key, "kind": "long", "long": long_id, "book": data["book"], "topic": data["topic"],
                 "status": "queued", "step": "queued"}
    save_jobs()
    todo.put(key)


def short_path(short_id: str, name: str) -> Path:
    return pipeline.shorts_dir() / Path(short_id).name / name


@app.get("/health")
def health() -> dict[str, Any]:
    return {"ok": True, "claude_key_set": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "elevenlabs_key_set": bool(os.environ.get("ELEVENLABS_API_KEY")),
            "acestep_url_set": music.acestep_enabled(),
            "music_backend": music.backend(),
            "scrapecreators_key_set": bool(os.environ.get("SCRAPECREATORS_API_KEY"))}


# --- trend research (weekly; see trends.py) ---

trend_runs: dict[str, dict[str, Any]] = {}


def _run_trends(book: str) -> None:
    try:
        settings.apply()
        result = trends.run(book)
        trend_runs[book] = {"status": "done", "date": result["date"]}
    except Exception as exc:  # noqa: BLE001 - shown in the API
        traceback.print_exc()
        trend_runs[book] = {"status": "failed", "error": str(exc)[:500]}


@app.post("/api/trends", dependencies=[Depends(auth)])
def start_trends(book: str = "courage-to-be-disliked") -> dict[str, Any]:
    """Start a trend research run in the background (Claude + optional ScrapeCreators credits)."""
    book = Path(book).name
    try:
        script_mod.load_book(book)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    if trend_runs.get(book, {}).get("status") == "running":
        return trend_runs[book]
    trend_runs[book] = {"status": "running"}
    threading.Thread(target=_run_trends, args=(book,), daemon=True).start()
    return trend_runs[book]


@app.get("/api/trends", dependencies=[Depends(auth)])
def get_trends(book: str = "courage-to-be-disliked") -> dict[str, Any]:
    book = Path(book).name
    return {"run": trend_runs.get(book), "brief": trends.latest(book, max_age_days=3650)}


@app.post("/api/shorts", dependencies=[Depends(auth)])
def create_short(body: NewShort) -> dict[str, Any]:
    if body.book == "auto":                      # rotate over every book that has episodes left
        busy = [j["book"] for j in jobs.values() if j.get("kind") != "long" and j["status"] in ("queued", "running")]
        try:
            body.book = plan_mod.next_book(all_books(), pipeline.list_shorts(), busy)
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0])) from exc
        body.episode = body.episode or "next"
    try:
        script_mod.load_book(body.book)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    data = body.model_dump()
    if body.episode:
        busy = {j.get("episode") for j in jobs.values() if j.get("kind") != "long" and j["status"] in ("queued", "running")}
        try:
            episode = (plan_mod.next_episode(body.book, pipeline.made_episodes(body.book) | busy,
                                             trends.episode_scores(body.book))
                       if body.episode == "next" else plan_mod.find_episode(body.book, body.episode))
        except KeyError as exc:
            raise HTTPException(404, str(exc.args[0])) from exc
        data.update(episode=episode["id"], topic=episode["title"])
    elif len(body.topic.strip()) < 3:
        raise HTTPException(422, "Give an episode or a topic")
    if body.format and body.format not in plan_mod.FORMATS:
        raise HTTPException(422, f"Unknown format; choose from {sorted(plan_mod.FORMATS)}")
    short_id = pipeline.new_id(f"{data['episode']}-{data['topic']}" if data["episode"] else data["topic"])
    jobs[short_id] = {"id": short_id, "status": "queued", "step": "queued", **data}
    save_jobs()
    todo.put(short_id)
    return jobs[short_id]


def all_books() -> list[str]:
    return [p.parent.name for p in sorted(config.BOOKS_DIR.glob("*/book.json"))]


@app.get("/api/books", dependencies=[Depends(auth)])
def get_books() -> dict[str, Any]:
    """Every book with a plan, and how many of its episodes already have a Short."""
    out = []
    for slug in all_books():
        book = script_mod.load_book(slug)
        made = pipeline.made_episodes(slug)
        eps = plan_mod.episodes(slug)
        out.append({"slug": slug, "title": book["title"], "authors": book.get("authors", ""),
                    "episodes": len(eps), "made": sum(ep["id"] in made for ep in eps)})
    return {"books": out}


@app.get("/api/episodes", dependencies=[Depends(auth)])
def get_episodes(book: str = "courage-to-be-disliked") -> dict[str, Any]:
    """The episode plan of a book, with which episodes already have a Short."""
    plan = plan_mod.load_plan(Path(book).name) or {"chapters": []}
    made = pipeline.made_episodes(book)
    return {"book": book, "chapters": [
        {**ch, "episodes": [{**ep, "made": ep["id"] in made} for ep in ch["episodes"]]}
        for ch in plan["chapters"]]}


@app.get("/api/shorts", dependencies=[Depends(auth)])
def get_shorts() -> dict[str, Any]:
    active = [j for j in jobs.values() if j["status"] != "done" and j.get("kind") != "long"]
    return {"jobs": active, "shorts": pipeline.list_shorts()}


@app.get("/api/shorts/{short_id}", dependencies=[Depends(auth)])
def get_short(short_id: str) -> dict[str, Any]:
    meta = short_path(short_id, "meta.json")
    if meta.exists():
        return json.loads(meta.read_text())
    if short_id in jobs:
        return jobs[short_id]
    raise HTTPException(404, "Unknown Short")


class Feedback(BaseModel):
    youtube: dict[str, Any] = {}
    analytics: dict[str, Any] = {}


@app.patch("/api/shorts/{short_id}/feedback", dependencies=[Depends(auth)])
def update_feedback(short_id: str, body: Feedback) -> dict[str, Any]:
    """Feedback loop: the dashboard reports the platform numbers of a posted Short every hour;
    they are kept next to its creative choices and steer the next scripts (learn.py)."""
    path, meta = _meta(short_id)
    meta.setdefault("youtube", {}).update(body.youtube)
    meta.setdefault("analytics", {}).update(body.analytics)
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    if body.analytics:
        learn.refresh_in_background(pipeline.list_shorts)
    return meta


class Redo(BaseModel):
    feedback: str = Field(min_length=3, max_length=2000)
    remember: bool = True          # also a note for every future Short


def replaced(old_id: str, new_id: str) -> None:
    """The redo is done: the old version points to it, and leaves the queue unless it was posted."""
    try:
        path, meta = _meta(old_id)
    except HTTPException:
        return
    meta["redone_as"] = new_id
    if meta.get("review", "pending") != "posted":
        meta["review"] = "rejected"
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))


@app.post("/api/shorts/{short_id}/redo", dependencies=[Depends(auth)])
def redo_short(short_id: str, body: Redo) -> dict[str, Any]:
    """Make a new version of a Short with the owner's feedback (new id; the old one is kept)."""
    _, meta = _meta(short_id)
    for job in jobs.values():
        if job.get("redo_of") == meta["id"] and job["status"] in ("queued", "running"):
            return job                                  # already being redone
    if body.remember:
        learn.add_note(body.feedback, source=f"redo of {meta.get('episode') or meta['id']}")
    new_id = pipeline.new_id(f"{meta.get('episode') or ''}-{meta.get('topic') or 'redo'}")
    jobs[new_id] = {"id": new_id, "status": "queued", "step": "queued", "book": meta["book"],
                    "episode": meta.get("episode") or "", "topic": meta.get("topic") or meta.get("title") or "",
                    "idea": meta.get("idea") or "", "redo_of": meta["id"], "feedback": body.feedback.strip()}
    save_jobs()
    todo.put(new_id)
    return jobs[new_id]


class Note(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


@app.get("/api/notes", dependencies=[Depends(auth)])
def get_notes() -> dict[str, Any]:
    return {"notes": learn.notes()}


@app.post("/api/notes", dependencies=[Depends(auth)])
def post_note(body: Note) -> dict[str, Any]:
    try:
        return {"notes": learn.add_note(body.text, source="note")}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.delete("/api/notes/{note_id}", dependencies=[Depends(auth)])
def remove_note(note_id: str) -> dict[str, Any]:
    return {"notes": learn.delete_note(note_id)}


@app.get("/api/abtest", dependencies=[Depends(auth)])
def get_abtest() -> dict[str, Any]:
    """A/B test of the art style (remaster, classic, flat2d): the mode, the numbers per style and the verdict."""
    res = abtest.results(pipeline.list_shorts())
    res["next"] = abtest.choose(pipeline.list_shorts())
    return res


@app.put("/api/abtest", dependencies=[Depends(auth)])
def put_abtest(body: dict[str, Any]) -> dict[str, Any]:
    """{"mode": "auto" | "ab" | "remaster" | "classic" | "flat2d"}"""
    try:
        abtest.set_mode(str(body.get("mode")))
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return get_abtest()


@app.get("/api/overlay", dependencies=[Depends(auth)])
def get_overlay() -> dict[str, Any]:
    """A/B test of the text overlay (FFmpeg captions vs Remotion): mode, numbers and the next pick."""
    res = overlay.results(pipeline.list_shorts())
    res["next"] = overlay.choose(pipeline.list_shorts())
    return res


@app.put("/api/overlay", dependencies=[Depends(auth)])
def put_overlay(body: dict[str, Any]) -> dict[str, Any]:
    """{"mode": "ffmpeg" | "remotion" | "ab"}"""
    try:
        overlay.set_mode(str(body.get("mode")))
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    return get_overlay()


@app.get("/api/settings/models", dependencies=[Depends(auth)])
def get_model_settings() -> dict[str, Any]:
    """Which Claude model and effort each step uses, with the choices and their prices."""
    return settings.view()


@app.put("/api/settings/models", dependencies=[Depends(auth)])
def put_model_settings(body: dict[str, Any]) -> dict[str, Any]:
    """{"script": {"model": ..., "effort": ...}, "staging": {...}, "clarity": {...}, "analysis": {...},
    "voice": {"model": "eleven_v4"}, "clarity_min": 0-10} (steps left out keep their value), or {"reset": true}."""
    try:
        return settings.save(body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc


@app.get("/api/voice/usage", dependencies=[Depends(auth)])
def voice_usage() -> dict[str, Any]:
    """ElevenLabs credits used and left this month, and about how many Shorts still fit."""
    return voice_mod.plan_usage([m.get("voice_credits") for m in pipeline.list_shorts()])


# --- the asset library: characters, props and sets kept between Shorts (see assets.py) ---

asset_jobs: dict[str, dict[str, Any]] = {}


class AssetRebuild(BaseModel):
    note: str = Field("", max_length=500)
    now: bool = False                     # false: rebuilt the next time a Short uses it


class NewAsset(BaseModel):
    kind: Literal["prop", "set", "character"]
    name: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=3, max_length=300)
    tags: list[str] = []


class AssetEdit(BaseModel):
    tags: list[str] | None = None
    aliases: list[str] | None = None
    description: str | None = Field(None, max_length=200)


def _asset_key(kind: str, name: str) -> tuple[str, str]:
    if kind not in assets.KINDS or assets.slug(name) != name:
        raise HTTPException(404, "Unknown asset")
    return kind, name


def _asset_job(key: str, work) -> None:
    def run() -> None:
        asset_jobs[key] = {"status": "working", "error": None}
        try:
            settings.apply()
            work()
            asset_jobs[key] = {"status": "done", "error": None}
        except Exception as exc:  # noqa: BLE001
            asset_jobs[key] = {"status": "error", "error": str(exc)[:300]}
    threading.Thread(target=run, daemon=True).start()


@app.get("/api/assets", dependencies=[Depends(auth)])
def get_assets() -> dict[str, Any]:
    """Every character, prop and set: built-in and generated, with use counts and rebuild flags."""
    items = [{k: v for k, v in a.items() if k not in ("recipe", "history")} for a in assets.catalog()]
    return {"assets": items, "jobs": asset_jobs}


@app.post("/api/assets", dependencies=[Depends(auth)])
def new_asset(body: NewAsset) -> dict[str, Any]:
    """Make an asset by hand (normally the stager asks for new ones itself). Reuses a match."""
    name = assets.slug(body.name)
    if not name:
        raise HTTPException(422, "name needs letters or digits")
    if assets.find(body.kind, name, body.description, body.tags):
        return {"status": "exists", "asset": assets.find(body.kind, name, body.description, body.tags)}
    _asset_job(f"{body.kind}/{name}", lambda: assets.ensure(body.kind, name, body.description, body.tags))
    return {"status": "working", "kind": body.kind, "name": name}


@app.get("/api/assets/{kind}/{name}", dependencies=[Depends(auth)])
def get_asset(kind: str, name: str) -> dict[str, Any]:
    asset = assets.get(*_asset_key(kind, name))
    if not asset:
        raise HTTPException(404, "Unknown asset")
    return asset


@app.get("/api/assets/{kind}/{name}/preview", dependencies=[Depends(auth)])
def asset_preview(kind: str, name: str) -> FileResponse:
    path = assets.preview_path(*_asset_key(kind, name))
    if not path.exists():
        raise HTTPException(404, "No preview yet")
    return FileResponse(path)


@app.post("/api/assets/{kind}/{name}/rebuild", dependencies=[Depends(auth)])
def rebuild_asset(kind: str, name: str, body: AssetRebuild) -> dict[str, Any]:
    """Mark for rebuild (made again the next time a Short uses it), or rebuild right away."""
    kind, name = _asset_key(kind, name)
    try:
        asset = assets.mark_rebuild(kind, name, body.note)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    if body.now:
        _asset_job(f"{kind}/{name}", lambda: assets.rebuild(kind, name, body.note))
        return {"status": "working", "asset": asset}
    return {"status": "marked", "asset": asset}


@app.delete("/api/assets/{kind}/{name}/rebuild", dependencies=[Depends(auth)])
def unmark_asset(kind: str, name: str) -> dict[str, Any]:
    kind, name = _asset_key(kind, name)
    try:
        return {"asset": assets.mark_rebuild(kind, name, on=False)}
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@app.post("/api/assets/models", dependencies=[Depends(auth)])
def make_models() -> dict[str, Any]:
    """Give every built-in prop that can have one a detailed 3D model (fal.ai, made once)."""
    if not meshgen.enabled():
        raise HTTPException(status.HTTP_409_CONFLICT, "Set FAL_KEY to make detailed models")
    _asset_job("models", assets.upgrade_all)
    return {"status": "working"}


@app.post("/api/assets/prop/{name}/model", dependencies=[Depends(auth)])
def make_model(name: str, body: AssetRebuild) -> dict[str, Any]:
    """Replace one built-in prop by a detailed 3D model."""
    kind, name = _asset_key("prop", name)
    if name not in assets.MESHABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Only these props can get a model: {sorted(assets.MESHABLE)}")
    if not meshgen.enabled():
        raise HTTPException(status.HTTP_409_CONFLICT, "Set FAL_KEY to make detailed models")
    _asset_job(f"prop/{name}", lambda: assets.upgrade(name, body.note))
    return {"status": "working"}


@app.patch("/api/assets/{kind}/{name}", dependencies=[Depends(auth)])
def edit_asset(kind: str, name: str, body: AssetEdit) -> dict[str, Any]:
    """Change tags, aliases (other names it is found by) or the description of a generated asset."""
    try:
        return assets.edit(*_asset_key(kind, name), body.tags, body.aliases, body.description)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/api/assets/{kind}/{name}", dependencies=[Depends(auth)])
def delete_asset(kind: str, name: str) -> dict[str, Any]:
    """Delete a generated asset; for a built-in name the original comes back."""
    kind, name = _asset_key(kind, name)
    if assets.load(kind, name) is None:
        raise HTTPException(404, "Only generated assets can be deleted")
    return {"asset": assets.reset(kind, name)}


@app.get("/api/learnings", dependencies=[Depends(auth)])
def get_learnings() -> dict[str, Any]:
    """What the next script is told: the owner's notes, the numbers and Claude's playbook."""
    return learn.summary(pipeline.list_shorts())


# --- what a shared dashboard (see studio/) reads: the same small contract every pipeline offers ---

class ItemStatus(BaseModel):
    status: Literal["pending", "approved", "rejected"]


class Sent(BaseModel):
    """What the dashboard sent to Postiz for one Short."""
    type: str = "now"                    # now | schedule | draft
    date: str | None = None
    channels: list[dict[str, Any]] = []
    result: Any = None


def caption(meta: dict[str, Any]) -> str:
    lines = [meta.get("description") or meta.get("title") or "", " ".join(meta.get("hashtags") or [])]
    if str(meta.get("voice", "")).startswith("piper"):
        lines.append("Voice: LibriTTS (CC BY 4.0).")     # required credit for the free voice
    return "\n\n".join(line for line in lines if line).strip()


def item(meta: dict[str, Any]) -> dict[str, Any]:
    return {"id": meta["id"], "title": meta["title"], "caption": caption(meta), "hashtags": [],
            "seconds": meta.get("duration_seconds"), "status": meta.get("review", "pending"),
            "video": f"/files/{meta['id']}/short.mp4",
            "label": " ".join(str(x) for x in (meta.get("episode"), meta.get("format")) if x) or meta.get("topic"),
            "error": None, "posted": meta.get("posts")}


def _meta(short_id: str) -> tuple[Path, dict[str, Any]]:
    path = short_path(short_id, "meta.json")
    if not path.exists():
        raise HTTPException(404, "Unknown Short")
    return path, json.loads(path.read_text())


@app.get("/api/items", dependencies=[Depends(auth)])
def api_items(status: Literal["pending", "approved", "posted", "rejected"] = "approved") -> dict[str, Any]:
    return {"items": [item(m) for m in pipeline.list_shorts() if m.get("review", "pending") == status]}


@app.post("/api/items/{short_id}/status", dependencies=[Depends(auth)])
def api_set_status(short_id: str, body: ItemStatus) -> dict[str, Any]:
    path, meta = _meta(short_id)
    meta["review"] = body.status
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return {"ok": True, "item": item(meta)}


@app.post("/api/items/{short_id}/sent", dependencies=[Depends(auth)])
def api_sent(short_id: str, body: Sent) -> dict[str, Any]:
    """The dashboard reports what it sent to Postiz; kept with the Short for the feedback loop."""
    path, meta = _meta(short_id)
    meta.setdefault("posts", []).append(body.model_dump())
    meta["review"] = "posted"
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    return {"ok": True, "item": item(meta)}


@app.get("/files/{short_id}/{name}", dependencies=[Depends(auth)])
def get_file(short_id: str, name: str) -> FileResponse:
    path = short_path(short_id, name)
    if name not in FILES or not path.exists():
        raise HTTPException(404)
    return FileResponse(path)


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>book-to-animation</title>
<style>body{font:16px system-ui;margin:0 auto;max-width:980px;padding:16px;background:#14121f;color:#eee}
input,select,textarea,button{font:inherit;padding:8px;border-radius:6px;border:1px solid #555;background:#221f33;color:#eee;width:100%;box-sizing:border-box;margin:4px 0}
button{background:#ffe500;color:#111;font-weight:700;cursor:pointer}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:16px}
video{width:100%;border-radius:8px;background:#000}small{color:#aaa}.job{padding:8px;background:#221f33;border-radius:6px;margin:6px 0}</style>
<h1>book-to-animation</h1>__STUDIO__<p><a style="color:#ffe500" href="/longs">Long videos (10 to 20 min, in parts) &rarr;</a></p>
<form onsubmit="go(event)"><select name=book>__BOOKS__</select>
<select name=episode id=episode onchange="pick()"></select><div id=angle class=job hidden></div>
<div id=own hidden><input name=topic placeholder="Your own topic">
<textarea name=idea placeholder="Optional idea or angle"></textarea>
<select name=format><option value="">Format: any (they take turns)</option><option value=story_arc>Story: a whole plot, many shots (~50 s)</option></select></div><button>Make Short</button></form>
<details id=models><summary>Models per step (Claude and voice)</summary><form onsubmit="saveModels(event)"><div id=modelrows></div>
<div class=job><b>Voice (ElevenLabs)</b> <small>Speaks every line. v4 is the newest and acts out the [tags]; if ElevenLabs refuses the chosen model, the Short falls back to <span id=voicefb></span>.</small>
<select name=voice id=voicemodel></select> <small id=voiceuse></small></div>
<label>Clarity minimum (0 = check off) <input name=clarity_min type=number min=0 max=10></label>
<button>Save models</button> <small id=modelmsg></small></form></details>
<details id=abbox><summary>A/B tests: art style (remaster, classic, flat 2D cartoon) and text overlay</summary>
<small>Every new Short gets one style; YouTube/TikTok numbers decide which one wins. auto = 50/50 until both have enough Shorts with numbers, then the leader gets most Shorts and the other keeps being tested. ab = always 50/50.</small>
<p><select id=abmode onchange="saveAb()"><option value=auto>auto (test, then favour the winner)</option><option value=ab>ab (always take turns)</option><option value=remaster>only remaster</option><option value=classic>only classic</option><option value=flat2d>only flat 2D cartoon</option></select> <small id=abnext></small></p>
<div id=abrows></div>
<p>Text overlay: <select id=ovmode onchange="saveOv()"><option value=ffmpeg>ffmpeg captions (current)</option><option value=remotion>only Remotion</option><option value=ab>ab (50/50)</option></select> <small id=ovnext></small></p>
<div id=ovrows></div></details>
<details id=assetbox><summary>Asset library (characters, props, sets)</summary>
<small>Built-in assets are the fixed kit; generated ones were made by Claude when a script needed them and are reused in every Short.
Rebuild = made again the next time a Short uses it (or now). The recurring cast of each book (from its book.json) is locked.
New props get a detailed 3D model (image + fal.ai) when FAL_KEY is set.</small>
<button onclick="allModels()">Detailed models for the built-in furniture</button> <small id=modelsmsg></small>
<select id=assetkind onchange="assetList()"><option value="">All kinds</option><option>character</option><option>prop</option><option>set</option></select>
<div class=grid id=assets></div></details>
<div id=jobs></div><h2>Shorts</h2><div class=grid id=shorts></div>
<script>
const jobsEl=document.getElementById('jobs'),shortsEl=document.getElementById('shorts'),epEl=document.getElementById('episode');
let eps={},madeKey='';
function pick(){const e=eps[epEl.value],a=document.getElementById('angle');document.getElementById('own').hidden=epEl.value!=='';
a.hidden=!e;if(e)a.innerHTML=`<b>${esc(e.hook)}</b><br><small>${esc(e.format)}: ${esc(e.angle)}</small>`}
async function plan(){const book=document.querySelector('[name=book]').value;
const d=await (await fetch('/api/episodes?book='+encodeURIComponent(book))).json();
const key=JSON.stringify(d.chapters.map(c=>c.episodes.map(e=>e.made)));if(key===madeKey)return;madeKey=key;eps={};const keep=epEl.value;
epEl.innerHTML='<option value=next>Next episode that is not made yet</option>'+d.chapters.map(c=>`<optgroup label="${esc(c.title)}">`+
c.episodes.map(e=>{eps[e.id]=e;return `<option value="${esc(e.id)}">${e.made?'\u2713 ':''}${esc(e.id)} ${esc(e.title)}</option>`}).join('')+'</optgroup>').join('')+
'<option value="">Own topic...</option>';if(keep)epEl.value=keep;pick()}
document.querySelector('[name=book]').onchange=()=>{madeKey='';plan()};
async function go(e){e.preventDefault();const f=new FormData(e.target);
await fetch('/api/shorts',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(Object.fromEntries(f))});load()}
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
const esc0=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function load(){const d=await (await fetch('/api/shorts')).json();
jobsEl.innerHTML=d.jobs.map(j=>`<div class=job>${esc(j.topic)}: <b>${esc(j.status)}</b> (${esc(j.step)}) ${esc(j.error)}</div>`).join('');
const html=d.shorts.map(s=>`<div><video controls preload=none poster="/files/${esc(s.id)}/thumb.jpg" src="/files/${esc(s.id)}/short.mp4"></video>
<b>${esc(s.title)}</b><br><small>${esc(s.episode||'')} ${esc(s.topic)}, ${esc(s.duration_seconds)}s, $${esc(s.estimated_cost_usd)}${s.cost_breakdown_usd?' ('+Object.entries(s.cost_breakdown_usd).map(([k,v])=>esc(k)+' $'+esc(Number(v).toFixed(2))).join(', ')+')':''}${s.clarity?', clear '+esc(s.clarity.score)+'/10':''}${s.art_style?', style '+esc(s.art_style):''}, ${esc(s.review||'pending')}</small></div>`).join('');
if(shortsEl.dataset.h!==html){shortsEl.innerHTML=html;shortsEl.dataset.h=html}}
async function models(){const d=await (await fetch('/api/settings/models')).json();
document.getElementById('modelrows').innerHTML=d.steps.map(s=>`<div class=job><b>${esc(s.label)}</b> <small>${esc(s.help)}</small>
<select name="${esc(s.key)}.model">${d.models.map(m=>`<option value="${esc(m.id)}"${m.id===s.model?' selected':''}>${esc(m.name)} ($${m.price_in}/$${m.price_out} per M tokens)${m.id===s.default_model?' (default)':''}</option>`).join('')}</select>
<select name="${esc(s.key)}.effort">${d.efforts.map(e=>`<option${e===s.effort?' selected':''}>${e}</option>`).join('')}</select></div>`).join('');
document.querySelector('[name=clarity_min]').value=d.clarity_min;
document.getElementById('voicefb').textContent=d.voice.fallback_model;
fetch('/api/voice/usage').then(r=>r.json()).then(u=>{document.getElementById('voiceuse').textContent=u.ok?
`${u.tier} plan: ${u.used.toLocaleString()} of ${u.limit.toLocaleString()} credits used this month, ${u.left.toLocaleString()} left`+(u.shorts_left!=null?` (about ${u.shorts_left} Shorts at ~${u.per_short} credits each)`:'')+(u.resets?`, resets ${u.resets.slice(0,10)}`:''):(u.error||'')}).catch(()=>{});
document.getElementById('voicemodel').innerHTML=d.voice.models.map(m=>`<option value="${esc(m.id)}"${m.id===d.voice.model?' selected':''}>${esc(m.name)} (~$${m.usd_per_1k_chars} per 1K characters)${m.id===d.voice.default_model?' (default)':''}</option>`).join('')}
async function saveModels(e){e.preventDefault();const body={};for(const [k,v] of new FormData(e.target)){
if(k==='clarity_min'){body.clarity_min=Number(v);continue}if(k==='voice'){body.voice={model:v};continue}const [step,f]=k.split('.');(body[step]=body[step]||{})[f]=v}
const r=await fetch('/api/settings/models',{method:'PUT',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
document.getElementById('modelmsg').textContent=r.ok?'Saved, used from the next Short':'Not saved: '+(await r.json()).detail;models()}
let assetData=[];
async function ab(d){d=d||await (await fetch('/api/abtest')).json();document.getElementById('abmode').value=d.mode;
document.getElementById('abnext').textContent='Next Short: '+d.next+'. '+d.verdict;
document.getElementById('abrows').innerHTML='<table><tr><th>Style</th><th>Made</th><th>With numbers</th><th>Median views</th><th>Engagement %</th><th>Watched %</th><th>Past 3 s %</th></tr>'+d.styles.map(g=>`<tr><td>${esc(g.style)}${d.leader===g.style?' (leader)':''}</td><td>${g.made}</td><td>${g.posts}</td><td>${esc(g.median_views??'-')}</td><td>${esc(g.engagement??'-')}</td><td>${esc(g.watched??'-')}</td><td>${esc(g.hold_3s??'-')}</td></tr>`).join('')+'</table>'}
async function ov(d){d=d||await (await fetch('/api/overlay')).json();document.getElementById('ovmode').value=d.mode;
document.getElementById('ovnext').textContent='Next Short: '+d.next+(d.available?'':' (Remotion is not installed in this image)');
document.getElementById('ovrows').innerHTML='<table><tr><th>Overlay</th><th>Made</th><th>With numbers</th><th>Median views</th><th>Watched %</th><th>Past 3 s %</th></tr>'+d.overlays.map(g=>`<tr><td>${esc(g.overlay)}</td><td>${g.made}</td><td>${g.posts}</td><td>${esc(g.median_views??'-')}</td><td>${esc(g.watched??'-')}</td><td>${esc(g.hold_3s??'-')}</td></tr>`).join('')+'</table>'}
async function saveOv(){const r=await fetch('/api/overlay',{method:'PUT',headers:{'content-type':'application/json'},body:JSON.stringify({mode:document.getElementById('ovmode').value})});ov(r.ok?await r.json():null)}
async function saveAb(){const r=await fetch('/api/abtest',{method:'PUT',headers:{'content-type':'application/json'},body:JSON.stringify({mode:document.getElementById('abmode').value})});ab(r.ok?await r.json():null)}
async function assetList(fetchNew=true){if(fetchNew){const d=await (await fetch('/api/assets')).json();assetData=d.assets;window.assetJobs=d.jobs}
const kind=document.getElementById('assetkind').value,jobs=window.assetJobs||{};
document.getElementById('assets').innerHTML=assetData.filter(a=>!kind||a.kind===kind).map(a=>{const key=a.kind+'/'+a.name,j=jobs[key];
return `<div class=job>${a.has_preview?`<img style="width:100%;image-rendering:pixelated;border-radius:6px" loading=lazy src="/api/assets/${esc(key)}/preview?v=${esc(a.version||0)}">`:''}
<b>${esc(a.name)}</b> <small>${esc(a.kind)}, ${esc(a.source==='generated'?(a.overrides_builtin?'replaces built-in':'generated')+' v'+a.version+', used '+(a.used||0)+'x':a.source==='builtin_pending'?'built-in, waiting for rebuild':'built-in')}</small><br>
<small>${esc(a.description)}</small><br><small>${esc((a.tags||[]).join(', '))}</small>${a.has_model?'<br><small>detailed 3D model</small>':''}
${j?`<br><small>${esc(j.status)} ${esc(j.error||'')}</small>`:''}
${a.locked?'<br><small>locked (recurring character)</small>':a.rebuild?`<br><small>marked for rebuild: ${esc(a.rebuild_note||'no note')}</small><button onclick="unmark('${esc(key)}')">Cancel rebuild</button>`:
`<input id="note-${esc(key)}" placeholder="What should change? (optional)"><button onclick="rebuild('${esc(key)}',false)">Rebuild next time</button><button onclick="rebuild('${esc(key)}',true)">Rebuild now</button>${a.can_get_model&&!a.has_model?`<button onclick="oneModel('${esc(a.name)}')">Make 3D model</button>`:''}`}
${a.source==='generated'||a.source==='builtin_pending'?`<button style="background:#555;color:#eee" onclick="resetAsset('${esc(key)}')">${a.overrides_builtin||a.source==='builtin_pending'?'Back to built-in':'Delete'}</button>`:''}</div>`}).join('')}
async function rebuild(key,now){const note=document.getElementById('note-'+key).value;
await fetch('/api/assets/'+key+'/rebuild',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({note,now})});assetList()}
async function oneModel(name){const note=document.getElementById('note-prop/'+name).value;
const r=await fetch('/api/assets/prop/'+name+'/model',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({note})});
if(!r.ok)alert((await r.json()).detail);assetList()}
async function allModels(){const r=await fetch('/api/assets/models',{method:'POST'});
document.getElementById('modelsmsg').textContent=r.ok?'Working, about a minute per prop':(await r.json()).detail;assetList()}
async function unmark(key){await fetch('/api/assets/'+key+'/rebuild',{method:'DELETE'});assetList()}
async function resetAsset(key){if(!confirm('Remove the generated version of '+key+'?'))return;await fetch('/api/assets/'+key,{method:'DELETE'});assetList()}
document.getElementById('assetbox').ontoggle=e=>{if(e.target.open)assetList()};
plan();load();models();ab();ov();setInterval(()=>{load();plan();if(document.getElementById('assetbox').open&&Object.values(window.assetJobs||{}).some(j=>j.status==='working'))assetList()},5000)</script>"""


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(auth)])
def index() -> str:
    books = [script_mod.load_book(p.parent.name) for p in sorted(config.BOOKS_DIR.glob("*/book.json"))]
    options = "".join(f'<option value="{html.escape(b["slug"])}">{html.escape(b["title"])}</option>' for b in books)
    studio = os.environ.get("STUDIO_URL", "")
    link = (f'<p><a style="color:#ffe500" href="{html.escape(studio)}">Review and post in Studio</a></p>'
            if studio.startswith("https://") else "")
    return PAGE.replace("__BOOKS__", options).replace("__STUDIO__", link)


# --- long-form videos (see longform.py): outline -> parts, each checked and approved ---

class NewLong(BaseModel):
    book: str = Field(max_length=80)
    topic: str = Field(min_length=3, max_length=300)
    idea: str = Field(default="", max_length=2000)
    minutes: int = Field(default=12, ge=6, le=25)
    auto_approve: bool = False     # skip the owner's checks when the editor passes a step


class Decision(BaseModel):
    action: Literal["approve", "redo", "retry"]
    feedback: str = Field(default="", max_length=3000)


def _long(long_id: str) -> dict[str, Any]:
    try:
        return longform.load(long_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


def _long_view(data: dict[str, Any]) -> dict[str, Any]:
    job = jobs.get(f"long:{data['id']}") or {}
    return {**data, "job": {k: job.get(k) for k in ("status", "step", "error")},
            "cost_usd": longform.cost(data)}


@app.get("/api/longs", dependencies=[Depends(auth)])
def get_longs() -> dict[str, Any]:
    out = []
    for data in longform.list_longs():
        row = longform.summary(data)
        job = jobs.get(f"long:{data['id']}") or {}
        row["job"] = {k: job.get(k) for k in ("status", "step", "error")}
        out.append(row)
    return {"longs": out, "ideas": longform.IDEAS}


@app.post("/api/longs", dependencies=[Depends(auth)])
def create_long(body: NewLong) -> dict[str, Any]:
    try:
        data = longform.create(Path(body.book).name, body.topic, body.idea, body.minutes, body.auto_approve)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    queue_long(data["id"])
    return _long_view(data)


class AutoLong(BaseModel):
    book: str = Field(default="", max_length=80)
    minutes: int = Field(default=0, ge=0, le=25)


@app.post("/api/longs-auto", dependencies=[Depends(auth)])
def auto_long(body: AutoLong) -> dict[str, Any]:
    """Start the next long video when none is being made or waiting to be posted (the Studio calls this)."""
    try:
        out = longlearn.auto_next(Path(body.book).name if body.book else None, body.minutes or None)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    if out.get("started") or out.get("retried"):
        queue_long(out["id"])
    return out


@app.get("/api/longs/{long_id}", dependencies=[Depends(auth)])
def get_long(long_id: str) -> dict[str, Any]:
    return _long_view(_long(long_id))


@app.post("/api/longs/{long_id}/outline", dependencies=[Depends(auth)])
def long_outline(long_id: str, body: Decision) -> dict[str, Any]:
    _long(long_id)
    try:
        data = (longform.retry(long_id) if body.action == "retry"
                else longform.decide_outline(long_id, body.action, body.feedback))
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    queue_long(long_id)
    return _long_view(data)


@app.post("/api/longs/{long_id}/parts/{number}", dependencies=[Depends(auth)])
def long_part(long_id: str, number: int, body: Decision) -> dict[str, Any]:
    _long(long_id)
    try:
        data = longform.decide_part(long_id, number, body.action, body.feedback)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    queue_long(long_id)
    return _long_view(data)


@app.post("/api/longs/{long_id}/retry", dependencies=[Depends(auth)])
def long_retry(long_id: str) -> dict[str, Any]:
    _long(long_id)
    data = longform.retry(long_id)
    queue_long(long_id)
    return _long_view(data)


class LongFeedback(BaseModel):
    analytics: dict[str, Any] = {}
    ab: dict[str, Any] = {}


class LongSent(BaseModel):
    url: str = Field(default="", max_length=300)
    video_id: str = Field(default="", max_length=40)
    channel: str = Field(default="", max_length=80)
    privacy: str = Field(default="", max_length=20)
    at: float | None = None


@app.get("/api/longs/{long_id}/package", dependencies=[Depends(auth)])
def long_package(long_id: str) -> dict[str, Any]:
    """What the dashboard uploads: video, description with chapters, and the title/thumbnail versions
    for its A/B test (thumbnails are made on the first call)."""
    _long(long_id)
    try:
        return longlearn.package(long_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@app.patch("/api/longs/{long_id}/feedback", dependencies=[Depends(auth)])
def long_feedback(long_id: str, body: LongFeedback) -> dict[str, Any]:
    """The dashboard reports the YouTube numbers and the A/B test of a published long video;
    they steer the next outlines and parts (longlearn.py)."""
    _long(long_id)
    data = longlearn.save_feedback(long_id, body.analytics, body.ab)
    if body.analytics:
        longlearn.refresh_in_background()
    return {"ok": True, "findings": longlearn.findings(data)}


@app.post("/api/longs/{long_id}/sent", dependencies=[Depends(auth)])
def long_sent(long_id: str, body: LongSent) -> dict[str, Any]:
    _long(long_id)
    data = longlearn.mark_published(long_id, body.model_dump())
    return {"ok": True, "published": data.get("published")}


@app.get("/api/longs-learnings", dependencies=[Depends(auth)])
def long_learnings() -> dict[str, Any]:
    return longlearn.summary()


@app.get("/longfiles/{long_id}/{name:path}", dependencies=[Depends(auth)])
def long_file(long_id: str, name: str) -> FileResponse:
    base = (longform.longs_dir() / Path(long_id).name).resolve()
    path = (base / name).resolve()
    if base not in path.parents or path.suffix not in (".mp4", ".jpg") or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


LONG_PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Long videos</title>
<style>body{font:16px system-ui;margin:0 auto;max-width:1100px;padding:16px;background:#14121f;color:#eee}
a{color:#ffe500}input,select,textarea,button{font:inherit;padding:8px;border-radius:6px;border:1px solid #555;background:#221f33;color:#eee;width:100%;box-sizing:border-box;margin:4px 0}
button{background:#ffe500;color:#111;font-weight:700;cursor:pointer;width:auto;padding:8px 14px}button.sec{background:#444;color:#eee}
.card{padding:12px;background:#221f33;border-radius:8px;margin:10px 0}small,.muted{color:#aaa}video{width:100%;max-width:760px;border-radius:8px;background:#000;display:block}
.pill{display:inline-block;padding:2px 8px;border-radius:99px;background:#333;font-size:13px;margin-right:4px}.wait{background:#ffe500;color:#111}.err{background:#c0392b}.ok{background:#2e7d4f}
table{border-collapse:collapse;width:100%;font-size:14px}td{border-top:1px solid #333;padding:4px 6px;vertical-align:top}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.prob{margin:2px 0;font-size:14px}.prob b{color:#ff8a80}
@media(max-width:600px){body{padding:10px}}</style>
<p><a href="/">&larr; Shorts</a></p><h1>Long videos</h1>
<p class=muted>A 10 to 20 minute story in parts. Every step is checked by the editor model first; you approve the outline and each part
before it goes on. Redo a part with feedback and only that part is made again (the old version stays for comparison).</p>
<details class=card><summary><b>New long video</b></summary><form onsubmit="create(event)">
<select name=book id=book onchange="ideas()">__BOOKS__</select>
<input name=topic id=topic list=idealist placeholder="Topic, e.g. Why you overthink everything" required minlength=3><datalist id=idealist></datalist>
<textarea name=idea placeholder="Optional angle or story idea"></textarea>
<div class=row><label>Minutes <input name=minutes type=number value=12 min=6 max=25 style="width:90px"></label>
<label><input type=checkbox name=auto_approve style="width:auto"> Skip my checks when the editor passes a step</label></div>
<button>Write the outline</button> <small id=msg></small></form></details>
<div id=list></div><div id=detail></div>
<script>
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let IDEAS={},current=location.hash.slice(1),lastList='',lastDetail='';
function ideas(){const b=document.getElementById('book').value;document.getElementById('idealist').innerHTML=(IDEAS[b]||[]).map(i=>`<option value="${esc(i)}">`).join('')}
async function api(url,body){const r=await fetch(url,body?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}:{});
const d=await r.json().catch(()=>({}));if(!r.ok){alert(d.detail||'Failed');throw new Error(d.detail)}return d}
async function create(e){e.preventDefault();const f=Object.fromEntries(new FormData(e.target));f.minutes=Number(f.minutes);f.auto_approve=!!f.auto_approve;
const d=await api('/api/longs',f);location.hash=d.id;e.target.reset();load()}
function pill(s){const cls={review:'wait',waiting:'wait',failed:'err',approved:'ok',done:'ok'}[s]||'';return `<span class="pill ${cls}">${esc(s==='review'?'waiting for you':s)}</span>`}
function review(r){if(!r)return'';return `<div class=card><b>Editor: ${esc(r.score)}/10</b>${r.before?` <small>(was ${esc(r.before)} before the fix)</small>`:''} <small>${esc(r.summary)}</small>
${r.problems.map(p=>`<div class=prob>${p.severity==='error'?'<b>error</b>':'note'} [${esc(p.type)}] ${p.scene?'scene '+esc(p.scene)+': ':''}${esc(p.issue)}${p.fix?' <span class=muted>Fix: '+esc(p.fix)+'</span>':''}</div>`).join('')}</div>`}
function lines(sc){return `<details><summary>Script (${sc.scenes.length} scenes)</summary><table>${sc.scenes.map((s,i)=>`<tr><td>${i+1}</td><td><b>${esc(s.speaker)}</b></td><td>${esc(s.voice_text||s.narration)}<br><small>${esc(s.image)}</small></td></tr>`).join('')}</table></details>`}
function decide(kind,n){const id=kind==='outline'?'fb-outline':'fb-'+n;return `<textarea id="${id}" placeholder="What should change? (needed for Redo)"></textarea>
<div class=row><button onclick="act('${kind}',${n||0},'approve')">Approve</button><button class=sec onclick="act('${kind}',${n||0},'redo')">Redo with feedback</button></div>`}
async function act(kind,n,action){const fb=(document.getElementById(kind==='outline'?'fb-outline':'fb-'+n)||{}).value||'';
const url=kind==='outline'?`/api/longs/${current}/outline`:`/api/longs/${current}/parts/${n}`;await api(url,{action,feedback:fb});lastDetail='';load()}
async function retry(){await api(`/api/longs/${current}/retry`,{});lastDetail='';load()}
function renderDetail(d){const o=d.outline,f=`/longfiles/${esc(d.id)}/`;let h=`<div class=card><h2>${esc(o?o.title:d.topic)}</h2>${pill(d.status)}
<small>${esc(d.book)}, ${esc(d.minutes)} min, cost so far $${esc(Object.values(d.cost_usd).reduce((a,b)=>a+b,0).toFixed(2))}
${d.job&&d.job.status?' | now: '+esc(d.job.status)+' '+esc(d.job.step||''):''}</small>
${d.error?`<p class=prob><b>Failed:</b> ${esc(d.error)}</p><button onclick="retry()">Try again</button>`:''}</div>`;
if(d.final){h+=`<div class=card><h3>Final video</h3><video controls preload=none poster="${f}${esc(d.final.thumbnail)}" src="${f}long.mp4"></video>
<p><a href="${f}long.mp4" download>Download video</a> | <a href="${f}${esc(d.final.thumbnail)}" download>Thumbnail</a> | ${esc(Math.round(d.final.duration/60))} min</p>
<b>Title</b><input readonly value="${esc(d.final.title)}"><b>Description with chapters</b><textarea readonly rows=10>${esc(d.final.description)}</textarea></div>`}
if(o){h+=`<div class=card><h3>Outline ${pill(d.outline_status)}</h3><p><b>Promise:</b> ${esc(o.promise)}<br><b>Idea:</b> ${esc(o.idea)}<br><b>Story:</b> ${esc(o.story)}<br>
<b>Other titles:</b> ${esc((o.title_options||[]).join(' | '))}<br><b>Thumbnail text:</b> ${esc(o.thumbnail_text)}</p>
<table>${o.parts.map((p,i)=>`<tr><td>${i+1}</td><td><b>${esc(p.title)}</b> <small>${esc(p.seconds)}s</small><br><small>${esc(p.purpose)}</small><ul>${p.beats.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>${p.teaser?`<small>Teaser: ${esc(p.teaser)}</small>`:''}</td></tr>`).join('')}</table>
<p><b>Lessons:</b> ${esc((o.lessons||[]).join(' | '))}<br><b>Question:</b> ${esc(o.question)}<br><b>Sources:</b> ${esc((o.sources||[]).join('; '))}</p>
${review(o.review)}${d.outline_status==='review'?decide('outline'):''}</div>`}
else h+=`<div class=card>Writing the outline...</div>`;
for(const p of d.parts){const n=p.index+1;h+=`<div class=card><h3>Part ${n}: ${esc(p.title)} ${pill(p.status)}</h3>
${p.error?`<p class=prob><b>Failed:</b> ${esc(p.error)}</p>`:''}
${p.video?`<video controls preload=none poster="${f}part_${String(n).padStart(2,'0')}/thumb.jpg" src="${f}${esc(p.video)}"></video><small>${esc(p.duration)}s</small>`:''}
${p.script?review(p.script.review)+lines(p.script):''}
${p.status==='review'?decide('part',n):''}
${p.history.length?`<details><summary>Earlier versions (${p.history.length})</summary>${p.history.map(v=>`<div class=card><b>Version ${esc(v.version)}</b> <small>your feedback: ${esc(v.feedback)}</small>
${v.video?`<video controls preload=none src="${f}${esc(v.video)}"></video>`:''}</div>`).join('')}</details>`:''}</div>`}
return h}
async function load(){const d=await api('/api/longs');IDEAS=d.ideas;if(!document.getElementById('idealist').innerHTML)ideas();
const lh=d.longs.map(l=>`<div class=card style="cursor:pointer" onclick="location.hash='${esc(l.id)}'"><b>${esc(l.title)}</b> ${pill(l.status)}
${l.waiting_for_you?`<span class="pill wait">${l.waiting_for_you} to check</span>`:''}<br><small>${esc(l.book)} | ${l.parts.map(p=>esc(p.n)+':'+esc(p.status)).join(' ')} | $${esc(l.cost_usd)}${l.job&&l.job.status&&l.job.status!=='done'?' | '+esc(l.job.step||''):''}</small></div>`).join('')||'<p class=muted>No long videos yet.</p>';
if(lh!==lastList){document.getElementById('list').innerHTML=lh;lastList=lh}
current=location.hash.slice(1);if(!current){document.getElementById('detail').innerHTML='';lastDetail='';return}
const det=await api('/api/longs/'+encodeURIComponent(current));const html=renderDetail(det);
if(html!==lastDetail){const keep={};document.querySelectorAll('#detail textarea[id]').forEach(t=>keep[t.id]=t.value);
document.getElementById('detail').innerHTML=html;lastDetail=html;for(const [k,v] of Object.entries(keep)){const t=document.getElementById(k);if(t)t.value=v}}}
window.onhashchange=()=>{lastDetail='';load()};load();setInterval(load,6000)</script>"""


@app.get("/longs", response_class=HTMLResponse, dependencies=[Depends(auth)])
def longs_page() -> str:
    books = [script_mod.load_book(p.parent.name) for p in sorted(config.BOOKS_DIR.glob("*/book.json"))]
    first = [b for b in books if b.get("public_domain")] + [b for b in books if not b.get("public_domain")]
    options = "".join(f'<option value="{html.escape(b["slug"])}">{html.escape(b["title"])}</option>' for b in first)
    return LONG_PAGE.replace("__BOOKS__", options)

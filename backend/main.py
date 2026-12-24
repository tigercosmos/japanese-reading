import json
import os
import sys

if "uvicorn" in sys.argv[0]:
    from scripts.budget import guard

    guard()
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Literal

from anyio import from_thread
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from scripts.mobile import mobile_host

from . import gemini, narration, speech

DATA = Path(__file__).resolve().parents[1] / "data"
DIST = DATA.parent / "frontend" / "dist"
HTTPS_HOST = os.getenv("HIYORI_HTTPS_HOST") or mobile_host()
app = FastAPI(title="日和文庫")
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=[
        "localhost",
        "acliu-main-pc",
        "127.0.0.1",
        "0.0.0.0",
        "testserver",
        *([HTTPS_HOST] if HTTPS_HOST else []),
        *os.getenv("HIYORI_IPV4", "").split(),
    ],
)
app.add_middleware(GZipMiddleware, minimum_size=2000)
INDEX = DATA / "index.json"


@lru_cache(maxsize=1)
def catalog(revision):
    return {item["id"] for item in json.loads(INDEX.read_text())}


@app.get("/api/articles")
def articles():
    return listed(INDEX.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def listed(revision):
    entries = json.loads(INDEX.read_text())
    ready = DATA / "translated_ids.json"
    translated = set(json.loads(ready.read_text())) if ready.exists() else set()
    return [dict(item, translated=item["id"] in translated) for item in entries]


@lru_cache(maxsize=32)
def cached_article(uid, revision):
    if uid not in catalog(revision):
        raise HTTPException(404, "找不到文章")
    book = json.loads((DATA / "articles" / (uid + ".json")).read_text())
    return dict(book, translated=len(book.get("zh", [])) == book["count"])


def read(uid):
    return cached_article(uid, INDEX.stat().st_mtime_ns)


@lru_cache(maxsize=4096)
def narration_key(uid, revision):
    return narration.folder(cached_article(uid, revision)).name


@app.get("/api/narrations")
def cached_narrations():
    revision = INDEX.stat().st_mtime_ns
    keys = {
        path.parent.name
        for root in (speech.STATE, speech.CACHE)
        for path in (root / "stories").glob("*/story.mp3")
        if speech.cached(path)
    }
    result = {}
    for entry in listed(revision):
        if not keys:
            break
        uid = entry["id"]
        key = narration_key(uid, revision)
        if key in keys:
            directory = speech.CACHE / "stories" / key
            result[uid] = (
                "ready" if narration.ready(directory, entry["count"]) else "saved"
            )
            keys.remove(key)
    return result


@app.get("/api/articles/{uid}")
def article(uid: str):
    return read(uid)


@app.get("/api/voice")
def voice():
    return {
        "cloud": speech.VOICE,
        "local": speech.LOCAL,
        "limit": speech.LIMIT,
        "used": speech.usage()[1],
        "gemini": gemini.status(speech.STATE),
    }


def check_origin(request):
    origin = request.headers.get("origin")
    if (
        HTTPS_HOST
        and request.headers["host"] == f"{HTTPS_HOST}:8443"
        and origin == f"https://{HTTPS_HOST}:8443"
    ):
        return
    if (
        origin is not None
        and origin != f"{request.url.scheme}://{request.headers['host']}"
    ):
        raise HTTPException(403, "僅接受本站的朗讀請求")


@app.get("/api/narration/{uid}")
def narration_status(uid: str):
    return narration.status(read(uid))


@app.post("/api/narration/{uid}")
def prepare_narration(
    request: Request, uid: str, reuse_only: bool = False, regenerate: bool = False
):
    check_origin(request)
    return narration.status(
        read(uid), start=True, reuse_only=reuse_only, regenerate=regenerate
    )


@app.post("/api/audio/{uid}/{kind}/{number}")
def audio(
    request: Request,
    uid: str,
    kind: Literal["sentence", "word", "story"],
    number: int,
    engine: Literal["auto", "gemini", "mac"] = "auto",
):
    check_origin(request)

    def check_active():
        if from_thread.run(request.is_disconnected):
            raise HTTPException(499, "播放已取消")

    book = read(uid)
    if kind == "story" and (engine != "gemini" or number != 0):
        raise HTTPException(404, "找不到這段文字")
    if engine == "gemini":
        if narration.status(book)["state"] != "ready":
            raise HTTPException(409, "請先完成本篇 Gemini 語音處理。")
        if kind != "word":
            if not 0 <= number < len(book["lines"]):
                raise HTTPException(404, "找不到這段文字")
            directory = narration.folder(book)
            return FileResponse(
                narration.master_path(directory)
                if kind == "story"
                else directory / f"{number}.wav",
                media_type="audio/mpeg" if kind == "story" else "audio/wav",
                headers={"X-Engine": "gemini", "X-Cached": "1"},
            )
        engine = "mac"
    items = book["lines" if kind == "sentence" else "words"]
    if not 0 <= number < len(items):
        raise HTTPException(404, "找不到這段文字")
    text = items[number] if kind == "sentence" else items[number][1]
    try:
        path, name, cached, reason = speech.synthesize(
            text, engine == "mac", check_active
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        raise HTTPException(503, "無法產生語音，請檢查 Mac 日文語音設定。")
    return FileResponse(
        path,
        media_type="audio/wav" if name == "mac" else "audio/mpeg",
        headers={"X-Engine": name, "X-Cached": str(int(cached)), "X-Fallback": reason},
    )


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="reader")

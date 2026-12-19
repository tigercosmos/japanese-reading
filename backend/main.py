import json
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
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import speech

DATA = Path(__file__).resolve().parents[1] / "data"
app = FastAPI(title="日和文庫")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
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
    }


@app.post("/api/audio/{uid}/{kind}/{number}")
def audio(
    request: Request,
    uid: str,
    kind: Literal["sentence", "word"],
    number: int,
    engine: Literal["auto", "mac"] = "auto",
):
    origin = request.headers.get("origin")
    if (
        origin is not None
        and origin != f"{request.url.scheme}://{request.headers['host']}"
    ):
        raise HTTPException(403, "僅接受本站的朗讀請求")

    def check_active():
        if from_thread.run(request.is_disconnected):
            raise HTTPException(499, "播放已取消")

    book = read(uid)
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
        media_type="audio/mpeg" if name == "chirp" else "audio/wav",
        headers={"X-Engine": name, "X-Cached": str(int(cached)), "X-Fallback": reason},
    )

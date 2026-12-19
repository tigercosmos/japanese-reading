import base64
import hashlib
import json
import os
import subprocess
import threading
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import google.auth
import requests
from google.auth.transport.requests import AuthorizedSession

VOICE = "ja-JP-Chirp3-HD-Aoede"
LOCAL = os.getenv("MAC_VOICE", "Kyoko")
CACHE = Path(__file__).resolve().parents[1] / ".cache" / "speech"
CACHE.mkdir(parents=True, exist_ok=True)
LIMIT = max(0, min(int(os.getenv("CHIRP_MONTHLY_LIMIT", "1000000")), 1000000))
LOCK = threading.Lock()
retry_at = 0
failure = ""


def usage():
    month = datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m")
    path = CACHE / (month + ".json")
    return path, json.loads(path.read_text()) if path.exists() else 0


def atomic_write(path, data):
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)


@lru_cache
def session():
    if os.getenv("GOOGLE_TTS_API_KEY"):
        client = requests.Session()
        client.headers["X-Goog-Api-Key"] = os.environ["GOOGLE_TTS_API_KEY"]
        return client
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    return AuthorizedSession(credentials, refresh_timeout=4)


def chirp(text):
    response = session().post(
        "https://texttospeech.googleapis.com/v1/text:synthesize",
        json={
            "input": {"text": text},
            "voice": {"languageCode": "ja-JP", "name": VOICE},
            "audioConfig": {"audioEncoding": "MP3"},
        },
        timeout=(3, 10),
    )
    response.raise_for_status()
    audio = base64.b64decode(response.json()["audioContent"], validate=True)
    if not audio:
        raise ValueError("Empty audio")
    return audio


def mac(text, path):
    tmp = path.with_suffix(".tmp.wav")
    try:
        subprocess.run(
            [
                "/usr/bin/say",
                "-v",
                LOCAL,
                "-o",
                str(tmp),
                "--file-format=WAVE",
                "--data-format=LEI16@22050",
                "--",
                text,
            ],
            check=True,
            timeout=45,
        )
        if tmp.stat().st_size < 48:
            raise ValueError("Empty speech")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def synthesize(text, local_only=False):
    global retry_at, failure

    def key(name):
        return hashlib.sha256((name + "\0" + text).encode()).hexdigest()

    cloud = CACHE / (key(VOICE) + ".mp3")
    local = CACHE / (key(LOCAL) + ".wav")
    with LOCK:
        if not local_only and cloud.exists():
            return cloud, "chirp", True, ""
        reason = "manual"
        if not local_only:
            path, used = usage()
            if used + len(text) > LIMIT:
                reason = "limit"
            elif len(text.encode()) > 5000:
                reason = "length"
            elif time.monotonic() < retry_at:
                reason = failure
            else:
                # Reserve before sending so a timeout cannot reopen the same budget.
                atomic_write(path, str(used + len(text)).encode())
                try:
                    data = chirp(text)
                except (
                    google.auth.exceptions.GoogleAuthError,
                    requests.RequestException,
                    KeyError,
                    ValueError,
                ) as error:
                    code = getattr(
                        getattr(error, "response", None), "status_code", None
                    )
                    failure = reason = (
                        "quota"
                        if code == 429
                        else "permission"
                        if code in (401, 403)
                        else "offline"
                    )
                    retry_at = time.monotonic() + (
                        600 if code in (401, 403, 429) else 60
                    )
                    if code in (400, 401, 403, 429):
                        atomic_write(path, str(used).encode())
                else:
                    atomic_write(cloud, data)
                    return cloud, "chirp", False, ""
        cached = local.exists()
        if not cached:
            mac(text, local)
        return local, "mac", cached, reason

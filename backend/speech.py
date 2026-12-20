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
from dotenv import load_dotenv
from google.auth.transport.requests import AuthorizedSession

from . import gemini

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", override=False)

VOICE = "ja-JP-Chirp3-HD-Aoede"
LOCAL = os.getenv("MAC_VOICE", "Kyoko")
CACHE = ROOT / ".cache" / "speech"
STATE = ROOT / ".state" / "speech"
CLOUD_LOCK = threading.Lock()
MAC_LOCK = threading.Lock()
USAGE_LOCK = threading.Lock()
cooldown = {}


def monthly_limit():
    try:
        return max(0, min(int(os.getenv("CHIRP_MONTHLY_LIMIT", "1000000")), 1000000))
    except ValueError:
        return None


LIMIT = monthly_limit()


def usage():
    month = datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m")
    path = STATE / (month + ".json")
    legacy = CACHE / path.name
    with USAGE_LOCK:
        try:
            STATE.mkdir(parents=True, exist_ok=True)
            if not path.exists() and legacy.exists():
                legacy.replace(path)
            used = json.loads(path.read_text()) if path.exists() else 0
            if type(used) is int and used >= 0:
                return path, used
        except (OSError, ValueError):
            pass
    # Unknown usage must never reopen the monthly budget.
    return path, None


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
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise requests.HTTPError(response=response)
    audio = base64.b64decode(response.json()["audioContent"], validate=True)
    if not valid_mp3(audio, len(audio)):
        raise ValueError("Invalid MP3")
    return audio


def valid_mp3(header, size):
    return size >= 32 and (
        header.startswith(b"ID3") or (header[0] == 0xFF and header[1] & 0xE0 == 0xE0)
    )


def cached(path):
    try:
        with path.open("rb") as f:
            size = os.fstat(f.fileno()).st_size
            header = f.read(12)
    except FileNotFoundError:
        return False
    if path.suffix == ".mp3":
        return valid_mp3(header, size)
    return (
        size >= 48
        and header[:4] == b"RIFF"
        and header[8:] == b"WAVE"
        and int.from_bytes(header[4:8], "little") + 8 <= size
    )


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
        if not cached(tmp):
            raise ValueError("Invalid WAV")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def cloud_error(error):
    """Return fallback reason, seconds to back off, and whether to refund."""
    if isinstance(error, google.auth.exceptions.GoogleAuthError):
        if isinstance(error, google.auth.exceptions.TransportError):
            return "offline", 60, True
        return "permission", 600, True
    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)
    if status == 400:
        if b"API_KEY_INVALID" in (response.content or b""):
            return "permission", 600, True
        return "rejected", 0, True
    if status in (401, 403):
        return "permission", 600, True
    if status == 404:
        return "unavailable", 600, True
    if status == 429:
        return "quota", 600, True
    return "offline", 60, False


def generate_cloud(text, cloud, check_active, engine):
    if len(text.encode()) > (32768 if engine == "gemini" else 5000):
        return "length"
    if engine == "gemini":
        path = STATE / "gemini.json"
        ledger = gemini.read_ledger(path)
        reason = gemini.blocked(ledger)
        if reason:
            return reason
        previous = ledger
        reserved = dict(ledger, pending=ledger["pending"] + 1)
    else:
        if LIMIT is None:
            return "config"
        path, used = usage()
        if used is None:
            return "usage"
        if used + len(text) > LIMIT:
            return "limit"
        previous = used
        reserved = used + len(text)
    retry_at, failure = cooldown.get(engine, (0, ""))
    if time.monotonic() < retry_at:
        return failure

    check_active()
    # Keep the reservation on ambiguous transport failures, including timeouts.
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(reserved).encode())
    except OSError:
        return "usage"
    try:
        if engine == "gemini":
            payload = gemini.request(text)
            gemini.settle(reserved, payload)
            data = gemini.decode(payload)
            if not valid_mp3(data, len(data)):
                raise ValueError("Invalid Gemini MP3")
        else:
            data = chirp(text)
    except (
        google.auth.exceptions.GoogleAuthError,
        requests.RequestException,
        AttributeError,
        IndexError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        reason, delay, refund = cloud_error(error)
        if engine == "gemini" and isinstance(
            error, (ValueError, KeyError, TypeError, IndexError)
        ):
            reason, delay = "incomplete", 0
        if delay:
            cooldown[engine] = (time.monotonic() + delay, reason)
        if refund or engine == "gemini":
            try:
                atomic_write(
                    path, json.dumps(previous if refund else reserved).encode()
                )
            except OSError:
                return "usage"
        return reason
    if engine == "gemini":
        try:
            atomic_write(path, json.dumps(reserved).encode())
        except OSError:
            # The original reservation still covers this request.
            pass
    atomic_write(cloud, data)
    return ""


def synthesize(text, local_only=False, check_active=lambda: None):
    def key(name):
        return hashlib.sha256((name + "\0" + text).encode()).hexdigest()

    CACHE.mkdir(parents=True, exist_ok=True)
    reason = "manual"
    if not local_only:
        cloud = CACHE / (key(VOICE) + ".mp3")
        if cached(cloud):
            return cloud, "chirp", True, ""
        with CLOUD_LOCK:
            if cached(cloud):
                return cloud, "chirp", True, ""
            reason = generate_cloud(text, cloud, check_active, "chirp")
            if not reason:
                return cloud, "chirp", False, ""

    local = CACHE / (key(LOCAL) + ".wav")
    if cached(local):
        return local, "mac", True, reason
    with MAC_LOCK:
        if cached(local):
            return local, "mac", True, reason
        check_active()
        mac(text, local)
        return local, "mac", False, reason

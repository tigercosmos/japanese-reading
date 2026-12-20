"""Gemini platform speech and a local, cumulative USD budget."""

import base64
import json
import os
import re
from functools import lru_cache

import google.auth
import requests
from google.auth.transport.requests import AuthorizedSession

MODEL = "gemini-3.8-flash-tts"
VOICE = "Aoede"
STYLE = "Narrate this complete story naturally in standard Japanese, with expressive, connected phrasing and a distinct brief pause between sentences."
CACHE_NAME = f"{MODEL}:{VOICE}:{STYLE}:mp3"

# Microdollars per token at list price, before promotional credits.
INPUT_RATE = 1
AUDIO_RATE = 18
RESERVE = 8192 * INPUT_RATE + 16384 * AUDIO_RATE
FIELDS = ("input_tokens", "audio_tokens", "cost", "pending")


def project():
    value = os.getenv("GEMINI_TTS_PROJECT", "").strip()
    return value if re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", value) else None


def has_key():
    return bool(os.getenv("GOOGLE_AGENT_API_KEY", "").strip())


def budget():
    value = os.getenv("GEMINI_TTS_BUDGET_USD", "0").strip()
    if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?", value):
        return None
    whole, _, fraction = value.partition(".")
    return int(whole) * 1_000_000 + int(fraction.ljust(6, "0"))


def read_ledger(path):
    try:
        state = json.loads(path.read_text())
    except FileNotFoundError:
        return dict.fromkeys(FIELDS, 0)
    except (OSError, ValueError):
        return None
    if isinstance(state, dict) and all(
        type(state.get(k)) is int and state[k] >= 0 for k in FIELDS
    ):
        return state
    return None


def total(state):
    return state["cost"] + state["pending"] * RESERVE


def blocked(state):
    limit = budget()
    if state is None:
        return "usage"
    if limit is None:
        return "config"
    if not (has_key() or project()) or limit == 0:
        return "setup"
    return "budget" if total(state) + RESERVE > limit else ""


def status(state_dir):
    state = read_ledger(state_dir / "gemini.json")
    limit = budget()
    return {
        "model": MODEL,
        "auth": "key" if has_key() else "adc" if project() else "none",
        "reason": blocked(state),
        "budget_usd": None if limit is None else limit / 1_000_000,
        "estimated_usd": None if state is None else state["cost"] / 1_000_000,
        "reserved_usd": None
        if state is None
        else state["pending"] * RESERVE / 1_000_000,
        "per_request_usd": RESERVE / 1_000_000,
    }


@lru_cache
def session(project_id):
    if project_id is None:
        client = requests.Session()
        client.headers["X-Goog-Api-Key"] = os.environ["GOOGLE_AGENT_API_KEY"].strip()
        return client
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
        quota_project_id=project_id,
    )
    return AuthorizedSession(credentials, refresh_timeout=4)


def request(text):
    project_id = None if has_key() else project()
    prefix = f"projects/{project_id}/locations/global/" if project_id else ""
    response = session(project_id).post(
        f"https://aiplatform.googleapis.com/v1/{prefix}publishers/google/models/{MODEL}:generateContent",
        json={
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": text, "speechMetadata": {"style": STYLE}}],
                }
            ],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "responseFormat": [{"audio": {"mimeType": "AUDIO_MP3"}}],
                "speechConfig": {"voiceConfig": {"voice": VOICE}},
            },
        },
        timeout=(5, 360),
        allow_redirects=False,
    )
    if response.status_code != 200:
        raise requests.HTTPError(response=response)
    return response.json()


def settle(state, payload):
    metadata = payload.get("usageMetadata") if isinstance(payload, dict) else None
    if not isinstance(metadata, dict):
        return
    inputs = metadata.get("promptTokenCount")
    outputs = metadata.get("candidatesTokenCount")
    if any(type(n) is not int or n <= 0 for n in (inputs, outputs)):
        return
    state["input_tokens"] += inputs
    state["audio_tokens"] += outputs
    state["cost"] += inputs * INPUT_RATE + outputs * AUDIO_RATE
    state["pending"] -= 1


def decode(payload):
    candidate = payload["candidates"][0]
    if candidate.get("finishReason") != "STOP":
        raise ValueError("Incomplete Gemini speech")
    chunks = []
    for part in candidate["content"]["parts"]:
        if "inlineData" in part:
            chunks.append(base64.b64decode(part["inlineData"]["data"], validate=True))
    return b"".join(chunks)

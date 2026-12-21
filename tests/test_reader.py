import asyncio
import base64
import fcntl
import shutil
import wave
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import google.auth.exceptions
import pytest
import requests
from fastapi.testclient import TestClient
from backend import main, narration, speech
from scripts.build import LEVELS, INLINE, sentences, study_notes

client = TestClient(main.app)


def test_all_articles():
    library = client.get("/api/articles").json()
    assert len({b["id"] for b in library}) == len(library)
    assert len({b["source"] for b in library}) == 9
    assert all(b["level"] in LEVELS for b in library)
    for summary in library:
        article = main.read(summary["id"])
        assert summary.items() <= article.items()
        assert len(article["lines"]) == len(article["parts"]) == summary["count"] >= 3
        assert article["words"] and article["grammar"], summary
        for field in ("words", "grammar"):
            assert all(
                name and 1 <= level <= 5 and meaning
                for name, _, level, meaning in article[field]
            )
        for line, parts in zip(article["lines"], article["parts"]):
            assert not INLINE.search(line) and "�" not in line
            assert re.sub(r"\s", "", line) == "".join(
                part[0] for part in parts
            ).replace(" ", "")
            for surface, reading, word, grammar in parts:
                if re.search("[一-龯]", surface):
                    assert reading and not re.search("[一-龯]", reading), (
                        article["title"],
                        surface,
                        reading,
                    )
                assert -1 <= word < len(article["words"])
                assert -1 <= grammar < len(article["grammar"])


def test_story():
    first = client.get(
        "/api/articles/" + client.get("/api/articles").json()[0]["id"]
    ).json()
    assert first["title"] == "まねきねこ"
    assert ["町", "まち", 5, "城鎮、街區"] in first["words"]
    assert ["町", "まち", 2, -1] in first["parts"][0]
    assert any(g[0] == "～ている" for g in first["grammar"])
    assert sentences("《声だ！　声だ！》") == ["《声だ！", "声だ！》"]
    assert sentences("「はい！」\n猫は、\n走った。「えっ？」") == [
        "「はい！」",
        "猫は、走った。",
        "「えっ？」",
    ]
    assert client.get("/api/articles/bad").status_code == 404
    assert client.post("/api/audio/bad/sentence/0").status_code == 404
    assert client.post("/api/audio/" + first["id"] + "/sentence/-1").status_code == 404


def test_kana_verb_notes_and_inflections():
    lines = [
        "ねこは のどを ごろごろ ならして、おしょうさんの ひざに すりよりました。",
        "かみなりが なりました。",
        "まっくらに なりました。",
    ]
    parts, words, grammar = study_notes(lines, {})
    terms = list(words)
    assert [(s, terms[w][0]) for s, _, w, _ in parts[0] if w >= 0] == [
        ("ねこ", "猫"),
        ("のど", "喉"),
        ("ごろごろ", "ごろごろ"),
        ("ならし", "鳴らす"),
        ("おしょうさん", "和尚さん"),
        ("ひざ", "膝"),
        ("すりより", "擦り寄る"),
    ]
    assert [s for s, _, _, g in parts[0] if g >= 0] == ["て", "ました"]
    assert any(t[0] == "動詞て形（連接）" for t in grammar)
    assert any(w >= 0 and terms[w][0] == "鳴る" for _, _, w, _ in parts[1])
    assert not any(w >= 0 and terms[w][0] == "鳴る" for _, _, w, _ in parts[2])


MP3 = b"\xff\xf3\x84\xc0" + bytes(188)
WAV = b"RIFF" + (40).to_bytes(4, "little") + b"WAVE" + bytes(36)


@pytest.fixture
def voices(tmp_path, monkeypatch):
    monkeypatch.setattr(speech, "CACHE", tmp_path / "audio")
    monkeypatch.setattr(speech, "STATE", tmp_path / "state")
    monkeypatch.setattr(speech, "LIMIT", 8)
    monkeypatch.setattr(speech, "cooldown", {})
    calls = Counter()

    def chirp(text):
        calls["cloud"] += 1
        return MP3

    def local(text, path):
        calls["mac"] += 1
        path.write_bytes(WAV)

    monkeypatch.setattr(speech, "chirp", chirp)
    monkeypatch.setattr(speech, "mac", local)
    return calls


def test_budget_and_cache(voices):
    assert speech.synthesize("あいうえお")[1:] == ("chirp", False, "")
    assert speech.synthesize("あいうえお")[1:] == ("chirp", True, "")
    assert speech.synthesize("ただいま")[1:] == ("mac", False, "limit")
    assert speech.synthesize("ただいま")[1:] == ("mac", True, "limit")
    assert speech.synthesize("あいうえお", True)[1:] == ("mac", False, "manual")
    assert voices == {"cloud": 1, "mac": 2}
    assert speech.usage()[1] == 5


@pytest.mark.parametrize(
    ("status", "reason"), [(429, "quota"), (403, "permission"), (None, "offline")]
)
def test_fallback(voices, monkeypatch, status, reason):
    def unavailable(text):
        if not status:
            raise requests.ConnectionError()
        response = requests.Response()
        response.status_code = status
        raise requests.HTTPError(response=response)

    monkeypatch.setattr(speech, "chirp", unavailable)
    assert speech.synthesize("犬")[1:] == ("mac", False, reason)
    assert speech.synthesize("犬")[1:] == ("mac", True, reason)
    assert voices == {"mac": 1}
    assert speech.usage()[1] == (1 if status is None else 0)


def test_rest_payload(monkeypatch):
    class Session:
        def post(self, url, json, timeout, allow_redirects):
            assert url.endswith("/v1/text:synthesize")
            assert not allow_redirects
            assert json["voice"] == {
                "languageCode": "ja-JP",
                "name": "ja-JP-Chirp3-HD-Aoede",
            }
            assert json["audioConfig"]["audioEncoding"] == "MP3"
            response = requests.Response()
            response.status_code = 200
            response._content = b'{"audioContent":"' + base64.b64encode(MP3) + b'"}'
            return response

    monkeypatch.setattr(speech, "session", Session)
    assert speech.chirp("猫") == MP3


@pytest.mark.parametrize(
    ("error", "reason", "used"),
    [
        (google.auth.exceptions.DefaultCredentialsError(), "permission", 0),
        (google.auth.exceptions.RefreshError(), "permission", 0),
        (google.auth.exceptions.TransportError(), "offline", 0),
        (requests.Timeout(), "offline", 1),
    ],
)
def test_auth_and_timeout_accounting(voices, monkeypatch, error, reason, used):
    def failed(text):
        raise error

    monkeypatch.setattr(speech, "chirp", failed)
    assert speech.synthesize("a")[1:] == ("mac", False, reason)
    assert speech.usage()[1] == used


def test_input_rejection_not_global(voices, monkeypatch):
    original = speech.chirp

    def reject_one(text):
        if text == "bad":
            response = requests.Response()
            response.status_code = 400
            response._content = b'{"error":{"status":"INVALID_ARGUMENT"}}'
            raise requests.HTTPError(response=response)
        return original(text)

    monkeypatch.setattr(speech, "chirp", reject_one)
    assert speech.synthesize("bad")[1:] == ("mac", False, "rejected")
    assert speech.synthesize("ok")[1:] == ("chirp", False, "")
    assert speech.usage()[1] == 2


def test_ledger_migration_and_cache_clear(voices):
    path, _ = speech.usage()
    speech.CACHE.mkdir()
    (speech.CACHE / path.name).write_text("6")
    assert main.voice()["used"] == 6
    assert speech.synthesize("ab")[1] == "chirp"
    assert speech.synthesize("ab")[2]
    for file in speech.CACHE.iterdir():
        file.unlink()
    speech.CACHE.rmdir()
    assert speech.synthesize("c")[3] == "limit"
    assert speech.usage()[1] == 8


@pytest.mark.parametrize("bad", ["{", "-2", "null", "true", '"12"'])
def test_unknown_usage_allows_only_hits_and_mac(voices, bad):
    speech.synthesize("a")
    path, _ = speech.usage()
    path.write_text(bad)
    assert main.voice()["used"] is None
    assert speech.synthesize("a")[1:3] == ("chirp", True)
    assert speech.synthesize("b")[1:] == ("mac", False, "usage")
    assert path.read_text() == bad


def test_invalid_limit(voices, monkeypatch):
    monkeypatch.setenv("CHIRP_MONTHLY_LIMIT", "")
    monkeypatch.setattr(speech, "LIMIT", speech.monthly_limit())
    assert main.voice()["limit"] is None
    assert speech.synthesize("a")[3] == "config"
    assert voices == {"mac": 1}


def test_invalid_cache_entry(voices):
    for local in (False, True):
        path = speech.synthesize("a", local)[0]
        path.write_bytes(b"truncated")
        assert not speech.synthesize("a", local)[2]
        assert speech.synthesize("a", local)[2]
    assert voices == {"mac": 2, "cloud": 2}


def test_no_duplicate_charge_or_head_of_line_blocking(voices, monkeypatch):
    speech.synthesize("a")
    speech.synthesize("a", True)
    started, release = Event(), Event()
    original = speech.chirp

    def blocked(text):
        started.set()
        assert release.wait(4)
        return original(text)

    monkeypatch.setattr(speech, "chirp", blocked)
    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(speech.synthesize, "b")
        try:
            assert started.wait(2)
            duplicate = pool.submit(speech.synthesize, "b")
            for local in (False, True):
                assert pool.submit(speech.synthesize, "a", local).result(1)[2]
            assert pool.submit(speech.synthesize, "c", True).result(1)[1] == "mac"
        finally:
            release.set()
        assert not first.result()[2]
        assert duplicate.result()[2]
    assert voices == {"cloud": 2, "mac": 2}
    assert speech.usage()[1] == 2


def test_cancelled_and_cross_origin_audio(voices, monkeypatch):
    monkeypatch.setattr(main, "read", lambda uid: {"lines": ["a"]})
    url = "/api/audio/demo/sentence/0"
    assert (
        client.post(url, headers={"Origin": "https://example.org"}).status_code == 403
    )

    async def disconnected(self):
        return True

    with monkeypatch.context() as patch:
        patch.setattr(main.Request, "is_disconnected", disconnected)
        for engine in ("auto", "mac"):
            assert client.post(url + "?engine=" + engine).status_code == 499
    assert not voices
    assert speech.usage()[1] == 0
    assert client.post(url, headers={"Origin": "http://testserver"}).status_code == 200
    assert voices == {"cloud": 1}


def test_credentials_precedence(monkeypatch):
    monkeypatch.setenv("GOOGLE_TTS_API_KEY", "test-key")
    assert speech.session.__wrapped__().headers["X-Goog-Api-Key"] == "test-key"
    monkeypatch.delenv("GOOGLE_TTS_API_KEY")
    monkeypatch.setattr(speech.google.auth, "default", lambda **kw: ("mock", None))
    monkeypatch.setattr(speech, "AuthorizedSession", lambda cred, **kw: cred)
    assert speech.session.__wrapped__() == "mock"


@pytest.fixture
def gemini_api(voices, monkeypatch):
    monkeypatch.delenv("GOOGLE_AGENT_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_TTS_PROJECT", "tts-test-project")
    monkeypatch.setenv("GEMINI_TTS_BUDGET_USD", "1")
    calls = []
    response = {
        "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 100},
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": "audio/mpeg",
                                "data": base64.b64encode(MP3).decode(),
                            }
                        }
                    ]
                },
            }
        ],
    }

    class Session:
        def post(self, url, json, timeout, allow_redirects):
            assert not allow_redirects
            assert url == (
                "https://aiplatform.googleapis.com/v1/projects/tts-test-project/"
                "locations/global/publishers/google/models/gemini-3.8-flash-tts:generateContent"
            )
            assert json["generationConfig"]["responseFormat"] == [
                {"audio": {"mimeType": "AUDIO_MP3"}}
            ]
            assert (
                json["generationConfig"]["speechConfig"]["voiceConfig"]["voice"]
                == "Aoede"
            )
            calls.append(json["contents"][0]["parts"][0]["text"])
            assert main.voice()["gemini"]["reserved_usd"] == 0.303104

            class Reply:
                status_code = 200

                def json(self):
                    return response

            return Reply()

    monkeypatch.setattr(main.gemini, "session", lambda project: Session())
    return calls, response


def generate(text):
    speech.CACHE.mkdir(parents=True, exist_ok=True)
    return speech.generate_cloud(
        text, speech.CACHE / "test.mp3", lambda: None, "gemini"
    )


@pytest.fixture
def story(gemini_api, monkeypatch):
    book = {
        "lines": ["test", "abcd"],
        "words": [["x", "test"]],
        "parts": [[["test", "", -1, -1]], [["abcd", "", -1, -1]]],
    }
    monkeypatch.setattr(main, "read", lambda uid: book)
    monkeypatch.setattr(narration, "failures", {})

    def decode(master, target):
        assert master.read_bytes() == MP3
        tone = b"\x00\x20" * narration.FRAME
        gap = bytes(2 * narration.FRAME)
        with wave.open(str(target), "wb") as out:
            out.setparams((1, 2, narration.RATE, 0, "NONE", ""))
            out.writeframes(tone * 20 + gap * 10 + tone * 20 + gap * 40 + tone * 40)

    monkeypatch.setattr(narration, "decode", decode)
    return book


def wait_narration():
    narration.WORKER.submit(lambda: None).result(timeout=5)


def test_cached_narrations_distinguish_master_and_complete_story(
    story, gemini_api, monkeypatch
):
    monkeypatch.setattr(main, "listed", lambda revision: [{"id": "demo", "count": 2}])
    monkeypatch.setattr(main, "cached_article", lambda uid, revision: story)
    url = "/api/narrations"
    assert client.get(url).json() == {}
    narration.status(story, start=True)
    wait_narration()
    assert client.get(url).json() == {"demo": "ready"}
    (narration.folder(story) / "1.wav").unlink()
    assert client.get(url).json() == {"demo": "saved"}
    narration.master_path(narration.folder(story)).unlink()
    assert client.get(url).json() == {}
    assert len(gemini_api[0]) == 1


def test_gemini_audio_api_and_cache(story, gemini_api, monkeypatch):
    calls, _ = gemini_api
    url = "/api/audio/demo/sentence/0"
    start = "/api/narration/demo"
    assert client.post(url).headers["x-engine"] == "chirp"
    assert (
        client.post(start, headers={"Origin": "https://evil.example"}).status_code
        == 403
    )
    assert client.get(start).json()["state"] == "idle"
    assert client.post(start + "?reuse_only=true").json()["reason"] == "missing"
    for kind in ["story", "sentence", "word"]:
        assert client.post(f"/api/audio/demo/{kind}/0?engine=gemini").status_code == 409
    assert not calls
    assert client.post(start).json()["state"] == "generating"
    wait_narration()
    assert client.get(start).json() == {"state": "ready", "starts": [0, 0.7]}
    assert client.post(start).json()["state"] == "ready"
    stats = main.voice()["gemini"]
    assert stats["estimated_usd"] == 0.00182 and stats["reserved_usd"] == 0
    assert main.voice()["used"] == 4
    monkeypatch.setenv("GEMINI_TTS_BUDGET_USD", "0")
    full = client.post("/api/audio/demo/story/0?engine=gemini")
    assert full.content == MP3 and full.headers["content-type"] == "audio/mpeg"
    assert client.post("/api/audio/demo/story/0").status_code == 404
    for i, duration in enumerate([0.7, 0.6]):
        reply = client.post(f"/api/audio/demo/sentence/{i}?engine=gemini")
        assert reply.headers["x-engine"] == "gemini"
        assert reply.headers["x-cached"] == "1"
        assert reply.headers["content-type"] == "audio/wav"
        assert len(reply.content) == 44 + round(2 * narration.RATE * duration)
    hit = client.post("/api/audio/demo/word/0?engine=gemini")
    assert hit.headers["x-engine"] == "mac"
    (narration.folder(story) / "1.wav").unlink()
    assert client.post(url + "?engine=gemini").status_code == 409
    assert client.post(start + "?reuse_only=true").json()["state"] == "splitting"
    wait_narration()
    assert client.get(start).json()["state"] == "ready"
    monkeypatch.setattr(narration, "SPLITTER", narration.SPLITTER + 1)
    assert client.post(start).json()["state"] == "splitting"
    wait_narration()
    assert client.get(start).json()["state"] == "ready"
    shutil.rmtree(speech.CACHE)
    assert client.post(start).json()["state"] == "splitting"
    wait_narration()
    assert client.get(start).json()["state"] == "ready"
    story["lines"][0] = "changed"
    assert client.get(start).json()["state"] == "blocked"
    assert calls == ["test" + narration.PAUSE + "abcd"]


def test_narration_busy_and_split_retry(story, gemini_api, monkeypatch):
    generated = Event()
    resume = Event()
    decode = narration.decode

    def pause(*args):
        generated.set()
        assert resume.wait(timeout=5)
        raise narration.AlignmentError("no reliable cuts")

    monkeypatch.setattr(narration, "decode", pause)
    url = "/api/narration/demo"
    try:
        assert client.post(url).json()["state"] == "generating"
        assert generated.wait(timeout=5)
        assert client.post(url).json()["state"] == "splitting"
        assert narration.status({"lines": ["new"]})["state"] == "busy"
        assert client.post("/api/audio/demo/story/0?engine=gemini").status_code == 409
    finally:
        resume.set()
        wait_narration()
    assert client.get(url).json() == {"state": "idle", "saved": True, "reason": "split"}
    monkeypatch.setattr(narration, "decode", decode)
    assert client.post(url).json()["state"] == "splitting"
    wait_narration()
    assert client.get(url).json()["state"] == "ready"
    assert len(gemini_api[0]) == 1


def test_narration_rejects_missing_pauses():
    with pytest.raises(ValueError):
        narration.boundaries(b"\x00\x20" * narration.RATE, [3, 4])


def test_narration_keeps_repeated_calls_together():
    # Voiced and quiet durations in 10 ms frames from sentences 8–14.
    # The calls have 620–720 ms gaps, shorter than this speaker's sentence breaks.
    spans = [
        (131, 36),
        (52, 16),
        (47, 106),
        (101, 70),
        (97, 90),
        (18, 30),
        (87, 104),
        (111, 106),
        (58, 11),
        (44, 95),
        (92, 62),
        (91, 72),
        (95, 92),
        (79, 14),
        (12, 9),
        (25, 41),
        (59, 22),
        (73, 0),
    ]
    tone = b"\x00\x20" * narration.FRAME
    quiet = bytes(2 * narration.FRAME)
    pcm = b"".join(tone * v + quiet * q for v, q in spans)
    lines = [
        "あ" * 22,
        "「よいしょ よいしょ」",
        "あ" * 9,
        "あ" * 9,
        "あ" * 10,
        "「よいしょ よいしょ よいしょ」",
        "あ" * 23,
    ]
    book = {"lines": lines, "parts": [[[s, "", -1, -1]] for s in lines]}
    cuts = narration.boundaries(pcm, narration.weights(book))
    assert [c // narration.FRAME for c in cuts] == [
        0,
        335,
        701,
        933,
        1149,
        1362,
        1868,
        2248,
    ]


def test_narration_rejects_poor_or_ambiguous_cuts(story, monkeypatch):
    tone = b"\x00\x20" * narration.FRAME
    gap = bytes(2 * narration.FRAME)
    with pytest.raises(narration.AlignmentError, match="Ambiguous"):
        narration.boundaries((tone * 50 + gap * 40) * 2 + tone * 50, [10, 10])

    def uneven(master, target):
        with wave.open(str(target), "wb") as out:
            out.setparams((1, 2, narration.RATE, 0, "NONE", ""))
            out.writeframes(tone * 30 + gap * 7 + tone * 170)

    monkeypatch.setattr(narration, "decode", uneven)
    client.post("/api/narration/demo")
    wait_narration()
    assert narration.status(story) == {
        "state": "idle",
        "saved": True,
        "reason": "split",
    }
    for kind in ("story", "sentence"):
        assert client.post(f"/api/audio/demo/{kind}/0?engine=gemini").status_code == 409


def test_narration_explicit_regeneration(story, gemini_api, monkeypatch):
    decode = narration.decode

    def damaged(*args):
        raise wave.Error("truncated")

    monkeypatch.setattr(narration, "decode", damaged)
    url = "/api/narration/demo"
    client.post(url)
    wait_narration()
    assert client.get(url).json()["reason"] == "decode"
    assert client.post(url).json()["state"] == "splitting"
    wait_narration()
    assert len(gemini_api[0]) == 1
    monkeypatch.setattr(narration, "decode", decode)
    assert client.post(url + "?regenerate=true").json()["state"] == "generating"
    wait_narration()
    assert client.post(url + "?regenerate=true").json()["state"] == "ready"
    assert len(gemini_api[0]) == 2


def test_narration_lock_and_dispatch_failure(story, gemini_api, monkeypatch):
    speech.STATE.mkdir()
    with (speech.STATE / "narration.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert narration.status(story, start=True)["state"] == "busy"

    def broken(*args):
        raise RuntimeError("worker offline")

    with monkeypatch.context() as patch:
        patch.setattr(narration.WORKER, "submit", broken)
        assert narration.status(story, start=True)["reason"] == "unexpected"
    assert not gemini_api[0]
    assert narration.status(story, start=True)["state"] == "generating"
    wait_narration()
    assert narration.status(story)["state"] == "ready"


def test_narration_survives_response_disconnect(story, gemini_api):
    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        raise OSError("disconnect")

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/narration/demo",
        "headers": [(b"host", b"testserver")],
        "query_string": b"",
        "scheme": "http",
    }
    try:
        with pytest.raises(OSError, match="disconnect"):
            asyncio.run(main.app(scope, receive, send))
    finally:
        wait_narration()
    assert narration.status(story)["state"] == "ready"
    assert len(gemini_api[0]) == 1


def test_narration_storage_failure_settles_usage(story, gemini_api, monkeypatch):
    original = speech.atomic_write

    def write(path, data):
        if path.name == "story.mp3":
            raise OSError("disk full")
        original(path, data)

    monkeypatch.setattr(speech, "atomic_write", write)
    narration.status(story, start=True)
    wait_narration()
    assert narration.status(story)["reason"] == "storage"
    assert len(gemini_api[0]) == 1
    stats = main.voice()["gemini"]
    assert stats["estimated_usd"] == 0.00182 and stats["reserved_usd"] == 0


def test_gemini_missing_finish_and_long_input(gemini_api):
    calls, response = gemini_api
    assert generate("x" * 32769) == "length"
    assert not calls
    del response["candidates"][0]["finishReason"]
    assert generate("test") == "incomplete"
    assert not (speech.CACHE / "test.mp3").exists()


@pytest.mark.parametrize(
    ("value", "reason"), [("0", "setup"), ("bad", "config"), ("0.3", "budget")]
)
def test_gemini_blocked(gemini_api, monkeypatch, value, reason):
    calls, _ = gemini_api
    monkeypatch.setenv("GEMINI_TTS_BUDGET_USD", value)
    assert main.voice()["gemini"]["reason"] == reason
    assert generate("a") == reason
    assert not calls


def test_gemini_project_and_ledger(gemini_api, monkeypatch):
    monkeypatch.delenv("GEMINI_TTS_PROJECT")
    assert generate("a") == "setup"
    monkeypatch.setenv("GEMINI_TTS_PROJECT", "tts-test-project")
    speech.STATE.mkdir()
    (speech.STATE / "gemini.json").write_text('{"cost":0}')
    assert generate("b") == "usage"
    assert main.voice()["gemini"]["estimated_usd"] is None
    assert not gemini_api[0]


@pytest.mark.parametrize(
    ("error", "reserved"),
    [
        (requests.Timeout(), 0.303104),
        (google.auth.exceptions.DefaultCredentialsError(), 0),
    ],
)
def test_gemini_accounting_isolated(gemini_api, monkeypatch, error, reserved):
    def unavailable(*args):
        raise error

    monkeypatch.setattr(main.gemini, "request", unavailable)
    assert generate("a")
    assert main.voice()["gemini"]["reserved_usd"] == reserved
    assert speech.synthesize("a")[1] == "chirp"
    assert main.voice()["used"] == 1


def test_gemini_missing_usage_and_conservative_limit(gemini_api, monkeypatch):
    calls, response = gemini_api
    del response["usageMetadata"]
    monkeypatch.setenv("GEMINI_TTS_BUDGET_USD", "0.303104")
    assert generate("a") == ""
    assert main.voice()["gemini"]["reserved_usd"] == 0.303104
    assert generate("b") == "budget"
    assert calls == ["a"]


def test_gemini_corrupt_clip_still_records_reported_usage(gemini_api):
    calls, response = gemini_api
    response["candidates"][0]["finishReason"] = "MAX_TOKENS"
    assert generate("a") == "incomplete"
    stats = main.voice()["gemini"]
    assert stats["estimated_usd"] == 0.00182 and stats["reserved_usd"] == 0
    assert calls == ["a"]


def test_agent_api_key_route_and_denied_request(voices, monkeypatch):
    monkeypatch.setenv("GOOGLE_AGENT_API_KEY", "test-agent-key")
    monkeypatch.setenv("GOOGLE_TTS_API_KEY", "test-chirp-key")
    monkeypatch.setenv("GEMINI_TTS_PROJECT", "unused-project")
    monkeypatch.setenv("GEMINI_TTS_BUDGET_USD", "1")
    client = main.gemini.session.__wrapped__(None)
    assert client.headers["X-Goog-Api-Key"] == "test-agent-key"
    assert speech.session.__wrapped__().headers["X-Goog-Api-Key"] == "test-chirp-key"

    def deny(url, **kwargs):
        assert url == (
            "https://aiplatform.googleapis.com/v1/publishers/google/models/"
            "gemini-3.8-flash-tts:generateContent"
        )
        assert kwargs["allow_redirects"] is False
        response = requests.Response()
        response.status_code = 403
        return response

    monkeypatch.setattr(client, "post", deny)
    monkeypatch.setattr(
        main.gemini,
        "session",
        lambda project: client if project is None else pytest.fail(),
    )
    assert generate("a") == "permission"
    stats = main.voice()["gemini"]
    assert stats["auth"] == "key" and "test-agent-key" not in str(stats)
    assert stats["reserved_usd"] == stats["estimated_usd"] == 0
    assert speech.synthesize("a")[1] == "chirp"

import base64
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import google.auth.exceptions
import pytest
import requests
from fastapi.testclient import TestClient
from backend import main, speech
from scripts.build import LEVELS, INLINE, sentences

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


MP3 = b"\xff\xf3\x84\xc0" + bytes(188)
WAV = b"RIFF" + (40).to_bytes(4, "little") + b"WAVE" + bytes(36)


@pytest.fixture
def voices(tmp_path, monkeypatch):
    monkeypatch.setattr(speech, "CACHE", tmp_path / "audio")
    monkeypatch.setattr(speech, "STATE", tmp_path / "state")
    monkeypatch.setattr(speech, "LIMIT", 8)
    monkeypatch.setattr(speech, "retry_at", 0)
    monkeypatch.setattr(speech, "failure", "")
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

import re
from collections import Counter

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


@pytest.fixture
def voices(tmp_path, monkeypatch):
    monkeypatch.setattr(speech, "CACHE", tmp_path)
    monkeypatch.setattr(speech, "LIMIT", 8)
    monkeypatch.setattr(speech, "retry_at", 0)
    calls = Counter()

    def chirp(text):
        calls["cloud"] += 1
        return b"mp3"

    def local(text, path):
        calls["mac"] += 1
        path.write_bytes(b"wave")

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


def test_rest_payload(monkeypatch):
    class Session:
        def post(self, url, json, timeout):
            assert url.endswith("/v1/text:synthesize")
            assert json["voice"] == {
                "languageCode": "ja-JP",
                "name": "ja-JP-Chirp3-HD-Aoede",
            }
            assert json["audioConfig"]["audioEncoding"] == "MP3"
            response = requests.Response()
            response.status_code = 200
            response._content = b'{"audioContent":"YWJj"}'
            return response

    monkeypatch.setattr(speech, "session", Session)
    assert speech.chirp("猫") == b"abc"

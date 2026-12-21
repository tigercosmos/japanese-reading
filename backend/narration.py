"""Prepare a single continuous recording and publish its sentence clips together."""

import fcntl
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path
from statistics import median

from . import gemini, speech

RATE = 44100
FRAME = RATE // 100
PAUSE = " <short pause>\n"
LOCK = threading.Lock()
WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="narration")
SPLITTER = 3
REPETITION = re.compile(
    r"(?<![ぁ-ヺー])([ぁ-ヺー]{2,6})(?:[、，,！!\s]+\1)+(?![ぁ-ヺー])"
)
active = None
failures = {}


def folder(book):
    data = json.dumps([gemini.CACHE_NAME, PAUSE, book["lines"]], ensure_ascii=False)
    return speech.CACHE / "stories" / hashlib.sha256(data.encode()).hexdigest()


def master_path(directory):
    return speech.STATE / "stories" / directory.name / "story.mp3"


def weights(book):
    # Estimate spoken length in morae, ignoring punctuation and small glides.
    def morae(text):
        return len(re.sub(r"[\W_ゃゅょぁぃぅぇぉャュョァィゥェォ]", "", text))

    lengths = []
    for line, parts in zip(book["lines"], book["parts"], strict=True):
        kana = "".join(reading or surface for surface, reading, *_ in parts)
        # Short repeated calls are often stretched out in narration.
        length = morae(kana) + sum(morae(m[0]) for m in REPETITION.finditer(line))
        lengths.append(1 + max(1, length) + 0.8 * line.count("、"))
    return lengths


class AlignmentError(ValueError):
    pass


def boundaries(pcm, lengths):
    """Choose an ordered set of pauses fitting all sentence lengths together."""
    samples = memoryview(pcm).cast("h")
    levels = []
    for pos in range(0, len(samples), FRAME):
        frame = samples[pos : pos + FRAME : 8]
        levels.append(math.sqrt(sum(v * v for v in frame) / len(frame)))
    if not levels or max(levels) < 100:
        raise AlignmentError("Empty recording")
    ordered = sorted(levels)
    floor = ordered[len(levels) // 10]
    threshold = max(
        45, min(450, max(floor * 3, ordered[len(levels) * 9 // 10] * 0.045))
    )
    # Each point stores sample offset, elapsed voiced frames, and pause length.
    points = [(0, 0, 0)]
    elapsed = voiced = 0
    for quiet, group in groupby(levels, lambda level: level < threshold):
        size = sum(1 for _ in group)
        if not quiet:
            voiced += size
        elif voiced and size >= 7 and elapsed + size < len(levels):
            points.append(((elapsed + size // 2) * FRAME, voiced, size))
        elapsed += size
    points.append((len(samples), voiced, 0))
    if len(points) <= len(lengths) or voiced < 2 * sum(lengths):
        raise AlignmentError("Not enough speech or pauses")

    # Estimate the inter-sentence pause from this recording's longest gaps.
    # A fixed cutoff treats long hesitations and sentence breaks alike.
    gaps = sorted((p[2] for p in points[1:-1]), reverse=True)
    typical = median(gaps[: len(lengths) - 1]) if len(lengths) > 1 else 1
    scale = voiced / sum(lengths)
    paths = {0: (0.0, math.inf)}
    parents = []
    for i, length in enumerate(lengths):
        expected = length * scale
        scores, previous = {}, {}
        last = len(points) - len(lengths) + i
        for end in range(last if i == len(lengths) - 1 else i + 1, last + 1):
            _, at, pause = points[end]
            pause_cost = 6 * max(0, 1 - pause / typical) if pause else 0
            for start, (score, alternate) in reversed(paths.items()):
                span = at - points[start][1]
                if span > expected * 2.6 + 30:
                    break
                if span < max(6, expected * 0.35 - 8):
                    continue
                error = (span - expected) / (expected * 0.22 + 12)
                if abs(error) > 2:
                    continue
                penalty = error * error + pause_cost
                best, second = scores.get(end, (math.inf, math.inf))
                if score + penalty < best:
                    scores[end] = (score + penalty, min(best, alternate + penalty))
                    previous[end] = start
                else:
                    scores[end] = (best, min(second, score + penalty))
        if not scores:
            raise AlignmentError("No safe sentence alignment")
        paths = scores
        parents.append(previous)
    end = len(points) - 1
    best, second = paths[end]
    if second - best < 0.05:
        raise AlignmentError("Ambiguous sentence alignment")
    cuts = [len(samples)]
    for previous in reversed(parents):
        end = previous[end]
        cuts.append(points[end][0])
    return cuts[::-1]


def decode(master, target):
    subprocess.run(
        [
            "/usr/bin/afconvert",
            "-f",
            "WAVE",
            "-d",
            f"LEI16@{RATE}",
            "-c",
            "1",
            str(master),
            str(target),
        ],
        check=True,
        timeout=60,
        stderr=subprocess.DEVNULL,
    )


def split(book, directory):
    master = master_path(directory)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        wav = Path(tmp) / "story.wav"
        decode(master, wav)
        with wave.open(str(wav), "rb") as source:
            count = source.getnframes()
            if (
                source.getnchannels(),
                source.getsampwidth(),
                source.getframerate(),
            ) != (1, 2, RATE) or count > RATE * 900:
                raise ValueError("Unexpected recording format or duration")
            pcm = source.readframes(count)
            if len(pcm) != 2 * count:
                raise ValueError("Truncated recording")
        cuts = boundaries(pcm, weights(book))
        for i, (start, stop) in enumerate(zip(cuts, cuts[1:])):
            clip = Path(tmp) / f"{i}.wav"
            with wave.open(str(clip), "wb") as out:
                out.setparams((1, 2, RATE, 0, "NONE", ""))
                out.writeframes(pcm[start * 2 : stop * 2])
            clip.replace(directory / clip.name)
        manifest = {"version": SPLITTER, "size": master.stat().st_size, "cuts": cuts}
        speech.atomic_write(directory / "ready.json", json.dumps(manifest).encode())


def ready(directory, count):
    try:
        meta = json.loads((directory / "ready.json").read_text())
        cuts = meta["cuts"]
        master = master_path(directory)
        if (
            meta.get("version") != SPLITTER
            or not isinstance(cuts, list)
            or len(cuts) != count + 1
            or cuts[0] != 0
            or not speech.cached(master)
            or master.stat().st_size != meta["size"]
        ):
            return None
        for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
            clip = directory / f"{i}.wav"
            if (
                type(a) is not int
                or type(b) is not int
                or b <= a
                or clip.stat().st_size != 44 + 2 * (b - a)
                or not speech.cached(clip)
            ):
                return None
        return [n / RATE for n in cuts[:-1]]
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        return None


def prepare(book, directory, lock, generate):
    global active
    reason = ""
    master = master_path(directory)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        master.parent.mkdir(parents=True, exist_ok=True)
        legacy = directory / "story.mp3"
        if not master.exists() and speech.cached(legacy):
            legacy.replace(master)
        if generate:
            if shutil.disk_usage(master.parent).free < 256 * 1024**2:
                raise OSError("Not enough space for recording and clips")
            for target in (directory, master.parent):
                with tempfile.TemporaryFile(dir=target):
                    pass
            reason = speech.generate_cloud(
                PAUSE.join(book["lines"]), master, lambda: None, "gemini"
            )
            if reason:
                return
        elif not speech.cached(master):
            reason = "missing"
            return
        with LOCK:
            active = (directory, "splitting")
        (directory / "ready.json").unlink(missing_ok=True)
        split(book, directory)
    except AlignmentError:
        reason = "split"
    except (ValueError, EOFError, wave.Error, subprocess.CalledProcessError):
        reason = "decode"
    except subprocess.TimeoutExpired:
        reason = "timeout"
    except OSError:
        reason = "storage"
    except Exception:
        reason = "unexpected"
        raise
    finally:
        with LOCK:
            if reason:
                failures[directory] = reason
            lock.close()
            active = None


def dispatch(book, directory, generate, replace):
    global active
    speech.STATE.mkdir(parents=True, exist_ok=True)
    lock = (speech.STATE / "narration.lock").open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        return {"state": "busy"}
    except OSError:
        lock.close()
        raise
    try:
        # A different server may have finished the same story before we locked.
        if generate and speech.cached(master_path(directory)):
            starts = ready(directory, len(book["lines"]))
            if starts is not None:
                lock.close()
                return {"state": "ready", "starts": starts}
            generate = replace
        phase = "generating" if generate else "splitting"
        active = (directory, phase)
        WORKER.submit(prepare, book, directory, lock, generate)
    except Exception:
        lock.close()
        active = None
        raise
    failures.pop(directory, None)
    return {"state": phase}


def status(book, *, start=False, reuse_only=False, regenerate=False):
    directory = folder(book)
    with LOCK:
        if active and active[0] == directory:
            return {"state": active[1]}
        starts = ready(directory, len(book["lines"]))
        if starts is not None:
            return {"state": "ready", "starts": starts}
        if active:
            return {"state": "busy"}
        saved = speech.cached(master_path(directory)) or speech.cached(
            directory / "story.mp3"
        )
        failure = failures.get(directory)
        replace = regenerate and not reuse_only and failure in ("split", "decode")
        if not saved and (reuse_only or regenerate):
            return {"state": "idle", "saved": False, "reason": "missing"}
        generate = not saved or replace
        if generate:
            reason = gemini.status(speech.STATE)["reason"]
            if reason:
                return {"state": "blocked", "reason": reason}
        if not start:
            return {"state": "idle", "saved": saved, "reason": failure}
        try:
            return dispatch(book, directory, generate, replace)
        except RuntimeError:
            return {"state": "idle", "saved": saved, "reason": "unexpected"}
        except OSError:
            return {"state": "idle", "saved": saved, "reason": "storage"}

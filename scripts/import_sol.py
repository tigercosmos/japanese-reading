"""Store completed cloud agent batches. No translation, scoring or language processing."""

if __name__ == "__main__":
    if __package__:
        from .budget import guard
    else:
        from budget import guard
    guard()

import json
import sys
from pathlib import Path

if __package__:
    from .zh import ARCHIVE, DATA, coverage, load_archive, revision
else:
    from zh import ARCHIVE, DATA, coverage, load_archive, revision


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
    temp.replace(path)


def publish(files):
    archive = load_archive()
    catalog = json.loads((DATA / "index.json").read_text())
    items = {b["id"]: b for b in catalog}
    manifest = DATA / "translated_ids.json"
    published = set(json.loads(manifest.read_text())) if manifest.exists() else set()
    published.intersection_update(items, archive)
    pending = {}
    files = list(files)
    if "--sonnet" in files:
        files.remove("--sonnet")
        files.extend(sorted(DATA.glob("sonnet_*.json")))
    for file in files:
        records = json.loads(Path(file).read_text())
        if records.get("assigned_to") == "sol":
            continue
        for uid, payload in records.items():
            sonnet = Path(file).name.startswith("sonnet_")
            if (
                sonnet
                and uid in published
                and archive[uid].get("reviewer") == payload["reviewer"]
            ):
                continue
            summary = items[uid]
            path = DATA / "articles" / (uid + ".json")
            article = json.loads(path.read_text())
            digest = revision(article["lines"])
            if sonnet:
                if digest != payload["hash"] or payload["reviewer"] in payload[
                    "author"
                ].split(","):
                    raise ValueError(f"{uid} 來源版本或複核記錄不符")
                rows = payload["zh"]
            elif isinstance(payload, dict):
                record = archive[uid]
                if record["hash"] != digest:
                    raise ValueError(f"{uid} 原文版本不符")
                rows = list(record["zh"])
                for pos, row in payload.items():
                    rows[int(pos)] = row
            else:
                rows = payload
            if len(rows) != summary["count"]:
                raise ValueError(f"{uid} 資料列數與文章長度不符，未匯入")
            archive[uid] = (
                dict(payload, review="sonnet-medium")
                if sonnet
                else {"hash": digest, "zh": rows, "review": "sol"}
            )
            article["zh"] = rows
            pending[path] = article
            published.add(uid)
    for path, article in pending.items():
        save(path, article)
    if pending:
        save(ARCHIVE, archive)
    save(manifest, [uid for uid in items if uid in published])
    report_path = DATA / "report.json"
    report = json.loads(report_path.read_text())
    stats = coverage(catalog, published, archive)
    report["translations"] = stats
    save(report_path, report)
    (DATA / "index.json").touch()
    print(
        "已儲存",
        len(pending),
        "篇，累計",
        stats["articles"],
        "篇",
        stats["sentences"],
        "句",
    )


if __name__ == "__main__":
    publish(sys.argv[1:])

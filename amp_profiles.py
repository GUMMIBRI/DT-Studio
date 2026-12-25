"""Local record of the bank explicitly associated with each chassis. No MIDI access."""

from pathlib import Path
import os, json
import bank
from codec import check

ROOT = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "DT Studio" / "Banks"


def path(pid):
    return ROOT / f"product-{pid}.json"


def read(pid):
    if pid is None or not path(pid).is_file():
        return None
    try:
        doc = json.loads(path(pid).read_text(encoding="utf8"))
        key = doc["sha256"]
        check(
            len(key) == 64 and all(ch in "0123456789abcdef" for ch in key),
            "Bad bank fingerprint",
        )
        data = bank.checked_read(ROOT / (key + ".vaf"))
        check(
            bank.c.sha(data) == key and bank.c.word(data, 28) == 0x150000 + pid,
            "Bank copy mismatch",
        )
        check(
            doc["product"] == pid
            and type(doc["name"]) is str
            and len(doc["name"]) <= 255,
            "Wrong bank detail",
        )
        check(
            len(doc["ids"]) == 8
            and all(n is None or type(n) == int and 0 <= n <= 30 for n in doc["ids"]),
            "Bad voice list",
        )
        return doc
    except (OSError, TypeError, ValueError, KeyError, IndexError, AttributeError):
        return {"error": True, "name": "Saved copy invalid. Reopen the installed VAF."}


def remember(b, name, ids=None):
    check(b.controller_ok, "Cannot assign a bank with a modified controller")
    pid = b.pid
    ROOT.mkdir(parents=True, exist_ok=True)
    key = b.hash
    f = ROOT / (key + ".vaf")
    if not f.exists():
        with f.open("xb") as fp:
            fp.write(b.raw)
    check(f.read_bytes() == b.raw, "Cached VAF differs from selected file")
    if ids is None:
        ids = [None] * 8
    check(
        len(ids) == 8
        and all(n is None or type(n) == int and 0 <= n <= 30 for n in ids),
        "Invalid voice number",
    )
    doc = dict(product=pid, name=Path(name).name, sha256=key, ids=ids)
    tmp = ROOT / f"{pid}-{os.getpid()}.tmp"
    tmp.write_text(json.dumps(doc, indent=2), encoding="utf8")
    tmp.replace(path(pid))
    return doc


def update_ids(b, rows):
    prior = read(b.pid)
    if not prior or prior.get("sha256") != b.hash:
        return
    ids = [row.get("model", old) for row, old in zip(rows, prior["ids"])]
    if ids != prior["ids"]:
        return remember(b, prior["name"], ids)


def cached(doc):
    return ROOT / (doc["sha256"] + ".vaf")

"""Local, optional model sources. Read the Farm display catalog without importing audio data."""

import os, json
import firehawk
from pathlib import Path
import bank as b, amp_profiles as profiles, codec as c
from codec import check

P26 = "241cc72f2cf2f025b95d0eeca27683a44e407bf2c038c0e3bfcf1ff114ee2b52"
from workbench import atomic

DATA = Path(os.getenv("PROGRAMDATA", "C:/ProgramData")) / "Line 6"
FARM = DATA / "L6TWXY/data/res"


def chunks(raw, pos, end):
    while pos < end:
        check(pos + 8 <= end, "Incomplete chunk")
        n = c.word(raw, pos + 4)
        check(pos + 8 + n <= end, "Invalid resource length")
        yield raw[pos : pos + 4], pos + 8, pos + 8 + n
        pos += 8 + n + n % 2
    check(pos == end, "Invalid alignment")


def folder(path):
    root = Path(path)
    for d in [
        root,
        root / "L6TWXY/data/res",
        root / "data/res",
        root / "res",
        root.parent / "L6TWXY/data/res",
    ]:
        if d.is_dir() and any(d.glob("*.astwx")):
            return d
    if (
        root.is_dir()
        and root.name.lower() in ("pod farm", "pod farm 2", "line6")
        and FARM.exists()
    ):
        return FARM
    raise ValueError(
        "Choose the POD Farm installation or the directory with .astwx packages."
    )


def farm_models(path):
    out = {}
    for f in sorted(folder(path).glob("*.astwx")):
        check(f.stat().st_size <= 32000000, "Unexpected package size")
        raw = f.read_bytes()
        if not (
            raw[:4] == b"FORM"
            and raw[8:12] == b"L6RB"
            and c.word(raw, 4) == len(raw) - 8
        ):
            continue
        for tag, a, z in chunks(raw, 12, len(raw)):
            if tag != b"LIST" or raw[a : a + 4] != b"LAYO":
                continue
            for t, u, v in chunks(raw, a + 4, z):
                if t != b"LIST" or raw[u : u + 4] != b"LOUT":
                    continue
                for typ, p, q in chunks(raw, u + 4, v):
                    if typ != b"LOUT" or q - p != 156:
                        continue
                    code = c.word(raw, p)
                    if code >> 16 != 2:
                        continue
                    label = (
                        raw[p + 4 : p + 68]
                        .split(b"\0")[0]
                        .strip()
                        .decode("ascii", "replace")
                    )
                    if label and label.isprintable():
                        out.setdefault(code, label)
    check(out, "No POD Farm guitar amp names found.")
    return out


def find_tmf(folders=None):
    for root in b.search_dirs() if folders is None else folders:
        # Permit renamed copies beside the executable, never open arbitrary files.
        candidates = [root / name for name in firehawk.FILES]
        try:
            if root in b.search_dirs()[:2]:
                candidates.extend(sorted(root.glob("*.tmf"))[:24])
            for p in dict.fromkeys(candidates):
                try:
                    if (
                        p.is_file()
                        and 128 <= p.stat().st_size <= 1_200_000
                        and c.sha(p.read_bytes())
                        in {row[1] for row in firehawk.FILES.values()}
                    ):
                        return p
                except OSError:
                    continue
        except OSError:
            continue
    return None


def discover(pid, folders=None):
    dirs = b.search_dirs() if folders is None else folders

    def find(name, digest):
        for folder in dirs:
            p = folder / name
            try:
                if p.is_file() and c.sha(b.checked_read(p)) == digest:
                    return p
            except (OSError, ValueError):
                continue

    _, fn, digest = b.PRODUCTS[pid]
    return [
        find(fn, digest),
        find("P25-2.62.00.phf", b.HD) or find("P26-2.62.00.phf", P26),
        FARM if FARM.is_dir() and folders is None else None,
        find_tmf(dirs),
    ]


def prefs(pid):
    path = profiles.ROOT / "model-paths.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf8"))
    except (ValueError, OSError):
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    paths = discover(pid)
    for i, key in enumerate((str(pid), "hd", "farm", "tmf")):
        saved = cfg.get(key)
        if not isinstance(saved, str) or not saved:
            continue
        path = Path(saved)
        try:
            if i == 2 and path.is_dir() and any(path.glob("*.astwx")):
                paths[i] = path
            elif i != 2 and path.is_file():
                valid = (
                    {b.PRODUCTS[pid][2]},
                    {b.HD, P26},
                    set(),
                    {v[1] for v in firehawk.FILES.values()},
                )[i]
                if c.sha(b.checked_read(path)) in valid:
                    paths[i] = path
        except (ValueError, OSError):
            continue
    return paths


def remember(pid, paths):
    f = profiles.ROOT / "model-paths.json"
    try:
        cfg = json.loads(f.read_text(encoding="utf8"))
    except (ValueError, OSError):
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    for k, v in zip([str(pid), "hd", "farm", "tmf"], paths):
        if v:
            cfg[k] = str(v)
    atomic(f, cfg)


def inspect_hd(path):
    hd = b.checked_read(path)
    key = c.sha(hd)
    check(key in (P26, b.HD), "Choose the original P25 or P26 version 2.62 file.")
    return key, {m.code: m.name for m in c.catalog(hd)}

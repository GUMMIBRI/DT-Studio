"""Read-only cross-check of local TMF records and matching POD Farm resources."""

import struct
from dataclasses import dataclass

import firehawk
from codec import check, word
from sources_dt import chunks, folder

# Match exact catalog names, including channel/variant. These are not import IDs.
NAMES = {
    "MississippiCriminal": "2002 Mississippi Criminal",
    "AngelPBall": "2002 Angel P-Ball",
    "BomberXTC": "2002 Bomber X-TC",
    "DeityLead": "2003 Deity Lead",
    "DeityCrunch": "2003 Deity Crunch",
    "DeitySon": "2003 Deity's Son",
    "CaliDiamondPlate": "2001 Cali Diamond Plate",
    "Line6ModernHiGain": "Line 6 Modern Hi Gain",
    "BritGainJ2000": "2003 Brit Gain J-2000",
    "BritGainJ900Dist": "1992 Brit Gain J-900 Dist",
    "BritJMPre": "1996 Brit JM Pre",
    "Line6Lunatic": "Line 6 Lunatic",
    "Line6ChnkChnk": "Line 6 Chunk Chunk",
}


@dataclass(frozen=True)
class Match:
    package: str
    size: int
    complete: bool
    hits: int
    tested: int


def text(raw):
    return raw.split(b"\0")[0].strip().decode("ascii", "replace")


def resources(raw):
    check(
        raw[:4] == b"FORM" and raw[8:12] == b"L6RB" and word(raw, 4) == len(raw) - 8,
        "Invalid POD Farm package",
    )
    names, spans = {}, {}
    for tag, a, b in chunks(raw, 12, len(raw)):
        if tag != b"LIST" or b - a < 4:
            continue
        kind = raw[a : a + 4]
        if kind not in (b"LAYO", b"RESD"):
            continue
        for k, u, v in chunks(raw, a + 4, b):
            if (
                kind == b"LAYO"
                and k == b"LIST"
                and v - u >= 4
                and raw[u : u + 4] == b"LOUT"
            ):
                for t, p, q in chunks(raw, u + 4, v):
                    if t == b"LOUT" and q - p == 156 and word(raw, p) >> 16 == 2:
                        name = text(raw[p + 4 : p + 68])
                        if name in NAMES.values():
                            names[name] = text(raw[p + 68 : p + 132])
            elif kind == b"RESD" and k == b"RESI":
                check(
                    v - u >= 84 and word(raw, u + 68) == v - u - 84,
                    "Invalid resource length",
                )
                spans[text(raw[u + 4 : u + 68])] = (u + 84, v)
    for name, ref in names.items():
        if ref and ref in spans:
            start, end = spans[ref]
            if end > start:
                yield name, raw[start:end]


def patterns(w):
    controls = w[w[6] : w[10]]
    for i in range(controls[9]):
        j = controls[8] + 4 * i
        p, n = controls[j + 2 : j + 4]
        check(p + n <= len(controls), "Invalid curve length")
        values = controls[p : p + n]
        if n >= 9 and len(set(values)) >= 3:
            yield tuple(struct.pack(f"{order}{n}I", *values) for order in (">", "<"))


def compare(tmf, farm):
    # Retain data only for this check. Return counts, never source bytes.
    samples = {}

    def collect(key, w):
        if key in NAMES:
            samples[NAMES[key]] = (struct.pack(f">{len(w)}I", *w), list(patterns(w)))

    entries = firehawk.read(tmf, _inspect=collect)
    hits = {name: [] for name in samples}
    if farm:
        for f in sorted(folder(farm).glob("*.astwx")):
            check(f.stat().st_size <= 32000000, "Unexpected package size")
            raw = f.read_bytes()
            if raw[:4] != b"FORM" or raw[8:12] != b"L6RB":
                continue
            for name, resource in resources(raw):
                if name in samples:
                    record, tables = samples[name]
                    count = sum(a in resource or b in resource for a, b in tables)
                    hits[name].append(
                        Match(
                            f.name,
                            len(resource),
                            record in resource,
                            count,
                            len(tables),
                        )
                    )
    return {
        key: (entries[key], hits[name]) for key, name in NAMES.items() if key in entries
    }


def estimate(entry):
    # One 8-byte pair per default, control descriptor and table word.
    return 8 * (entry.settings + entry.curves + entry.points)

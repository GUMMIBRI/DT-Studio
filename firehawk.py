"""Read local Firehawk and AMPLIFi amp metadata. No audio data is exported."""

import re
import struct
from dataclasses import dataclass
from pathlib import Path

import codec
from codec import check, word

# File identity determines the verified zero-based descriptor range.
FILES = {
    "Firehawk_FX_v1_30_00.tmf": (
        "Firehawk FX",
        "83853713851cf4cc96449d07dee11b6722b706ede4831020c765a26660c7cab0",
        2,
        115,
    ),
    "Firehawk_1500_v1_30_00.tmf": (
        "Firehawk 1500",
        "571c94e8c41c856720bbb9ca54ea6ccb64badba1337002d2bd61215a23ef3f45",
        5,
        118,
    ),
    "ToneMatchDesktop_v2_61_00.tmf": (
        "AMPLIFi TT",
        "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4",
        2,
        86,
    ),
}

# Explicit name correspondence only. Users can locate the original DT source.
DT_NAMES = {
    "BlackfaceDoubleNrm": 1,
    "BlackfaceDoubleVib": 2,
    "Hiway100": 3,
    "SuperO": 4,
    "Gibtone185": 5,
    "TweedBManBrt": 6,
    "TweedBManNrm": 7,
    "BlackfaceLuxNrm": 8,
    "BlackfaceLuxVib": 9,
    "Divide915": 10,
    "PhDMotorway": 11,
    "ClassA15": 12,
    "ClassA30TB": 13,
    "BritJ45Nrm": 14,
    "BritJ45Brt": 15,
    "PlexiLead100Nrm": 16,
    "PlexiLead100Brt": 17,
    "BritP75Nrm": 18,
    "BritP75Brt": 19,
    "BritJ800": 20,
    "BomberUber": 21,
    "Treadplate": 22,
    "AngelFBall": 23,
    "Line6Elektrik": 24,
    "Solo100Clean": 26,
    "Solo100Crunch": 27,
    "Solo100OD": 28,
    "Line6Doom": 29,
    "Line6Epic": 30,
}
LABELS = {
    "MississippiCriminal": "Mississippi Criminal · 5150 II",
    "AngelPBall": "Angel P-Ball · Powerball",
    "BomberXTC": "Bomber X-TC · Ecstasy",
    "DeityLead": "Deity Lead · VH4 Ch 4",
    "DeityCrunch": "Deity Crunch · VH4 Ch 3",
    "DeitySon": "Deity’s Son · Herbert",
    "CaliDiamondPlate": "Cali Diamond Plate",
    "Line6ModernHiGain": "Modern Hi Gain · X88R",
    "BritGainJ2000": "Brit Gain J-2000 · OD2",
    "BritGainJ2000_2": "Brit J-2000 #2 · Germ",
    "BritGainJ900Dist": "Brit Gain J-900 Dist",
    "BritJMPre": "Brit JM Pre · JMP-1",
    "Line6ChnkChnk": "Line 6 Chunk Chunk",
    "Line6Argo": "Line 6 Aggro",
    "Line6JTS_45": "Line 6 JTS-45",
    "BritPlexiVariac": "Variac’d Plexi",
}


@dataclass(frozen=True)
class Entry:
    source: str
    key: str
    size: int
    settings: int
    curves: int
    points: int

    @property
    def stock(self):
        return DT_NAMES.get(self.key[6:]) if self.key.startswith("HD_Amp") else None

    @property
    def label(self):
        key = self.key.removeprefix("HD_Amp")
        name = (
            LABELS.get(key)
            or re.sub(
                r"(?<=[a-z])(?=[A-Z])",
                " ",
                key.replace("Line6", "Line 6 ").replace("_", " "),
            ).strip()
        )
        return name + (" · HD" if self.stock else "")


def read(path, *, _inspect=None):
    path = Path(path)
    check(
        128 <= path.stat().st_size <= 1_200_000,
        "Choose an original Firehawk 1.30 or AMPLIFi TT 2.61 .tmf file.",
    )
    raw = path.read_bytes()
    digest = codec.sha(raw)
    info = next((v for v in FILES.values() if v[1] == digest), None)
    check(
        info,
        "Unrecognized file. Choose Firehawk FX or 1500 version 1.30, or AMPLIFi TT 2.61.",
    )
    title, _, first, end = info
    d, _ = codec.container(raw)
    check(d[:4] == b"L6IA" and word(d, 20) == 10, "Unexpected directory")
    p = 24
    parts = {}
    for j in range(10):
        n = word(d, p + 16) * 4
        check(word(d, p) == j and word(d, p + 12) == 4 and n >= 512, "Invalid section")
        p += 36
        check(
            word(d, p) == 0x56112603 and word(d, p + 12) == n - 512,
            "Invalid section size",
        )
        if j in (5, 6):
            parts[j] = d[p + 512 : p + n]
        p += n
    s, data = parts[5], parts[6]
    check(
        p == len(d) and s[:4] == b"@#$^" and data[:4] == b"(&~^",
        "Unexpected model sections",
    )
    start = word(s, 12)
    count = word(s, start)
    names = start + 8 + count * 12
    pool = b"".join(s[i : i + 4][::-1] for i in range(0, word(s, 24), 4))
    result = {}
    for j in range(first, end):
        offset = word(s, 24) + 56 * j
        index = word(s, offset + 8)
        check(index < count and word(s, offset + 12) == j, "Invalid amp index")
        pos = names + word(s, start + 8 + 12 * index)
        length = word(s, start + 16 + 12 * index)
        key = pool[pos : pos + length].decode("ascii")
        if key == "Bypass":
            continue
        check(key not in result and key.isprintable(), "Duplicate or invalid amp name")
        size, loc = struct.unpack_from(">II", data, 24 + 8 * (j + 1))
        check((loc + size) * 4 <= len(data), "Invalid amp bounds")
        w = struct.unpack_from(f">{size}I", data, 4 * loc)
        check(w[10] + 4 * w[11] == w[4] <= size, "Unexpected parameter layout")
        settings = sum(w[w[k] + 1] > 1 for k in range(w[10], w[4], 4))
        controls = w[w[6] : w[10]]
        check(controls[8] + 4 * controls[9] <= len(controls), "Invalid control table")
        points = sum(controls[controls[8] + 4 * i + 3] for i in range(controls[9]))
        if _inspect is not None:
            _inspect(key, w)
        result[key] = Entry(title, key, size * 4, settings, controls[9], points)
    check(
        "MississippiCriminal" in result and "AngelPBall" in result,
        "Unexpected amp range",
    )
    return result

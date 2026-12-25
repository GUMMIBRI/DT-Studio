"""DT Studio • offline container and P25 catalog reader, adapted from the local Panama project."""

import hashlib
import json
import operator
import struct
import zlib
from collections import defaultdict
from dataclasses import dataclass
from functools import reduce
from pathlib import Path

REV = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))


def check(test, msg):
    if not test:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def md(data):
    return hashlib.md5(data, usedforsecurity=False).digest()


def word(b, i):
    return struct.unpack_from(">I", b, i)[0]


def pack(n):
    return struct.pack(">I", n)


def read(path, digest):
    b = path.read_bytes()
    check(
        sha(b) == digest,
        f"Unrecognized input {path}. Only the pinned stock files are supported.",
    )
    return b


def container(b):
    check(b[:4] == b"FORM" and b[8:12] == b"L6FF" and word(b, 4) == len(b) - 8, "FORM")
    i = 12
    parts = []
    while i < len(b):
        tag, n = struct.unpack_from(">4sI", b, i)
        p = b[i + 8 : i + 8 + n]
        check(len(p) == n, "short chunk")
        if tag == b"dinf":
            parts.append(struct.unpack(">4I", p))
        elif tag == b"data":
            z = zlib.decompressobj()
            data = z.decompress(p, 5000000)
            check(
                z.eof and not z.unused_data and i + 8 + n + (n & 1) == len(b),
                "compressed data",
            )
            check(
                md(data) == b[40:56] and len(data) == word(b, 36), "L6FF digest or size"
            )
            check(sum(x[3] for x in parts) == len(data), "dinf size")
            return data, parts
        else:
            check(i == 12 and tag == b"HEAD" and n == 52, "HEAD")
        i += 8 + n + (n & 1)
    raise ValueError("missing data")


def wrap(stock, stream):
    c = zlib.compress(stream, 9)
    out = bytearray(stock[:128] + c + bytes(len(c) % 2))
    out[4:8] = pack(len(out) - 8)
    out[40:56] = md(stream)
    out[124:128] = pack(len(c))
    return bytes(out)


def encode(page):
    body = bytearray()
    for i in range(0, len(page), 7):
        chunk = page[i : i + 7]
        body.append(sum((v >> 7) << (6 - j) for j, v in enumerate(chunk)))
        body.extend(v & 127 for v in chunk)
    return bytes(body)


def decode(body):
    return bytes(
        v | (((body[i] >> (6 - j)) & 1) << 7)
        for i in range(0, len(body), 8)
        for j, v in enumerate(body[i + 1 : i + 8])
    )


FRAME = bytes.fromhex("f0 00 01 0c 15 00 5b")
START = 156788 + 26


def pages(stream):
    count = {967279: 5130, 947055: 5002}[len(stream)]
    frame = FRAME if count == 5130 else bytes.fromhex("f0 00 01 0c 15 04 5b")
    pos = START
    for k in range(count):
        n = 128 if k < count - 1 else 36
        end = pos + 11 + n + (n + 6) // 7
        f = stream[pos:end]
        check(
            f[:7] == frame and f[7] == (k + 1) % 128 and f[8] == n - 1 and f[-1] == 247,
            "frame header",
        )
        check(
            max(f[7:-1]) < 128 and reduce(operator.xor, f[8:-1]) == 0, "DSP packet XOR"
        )
        page = decode(f[9:-2])
        check(len(page) == n and encode(page) == f[9:-2], "page roundtrip")
        yield pos, end, page
        pos = end
    check(pos + 30 == len(stream), "DSP trailer")


def rewrite(stream, dsp):
    out = bytearray(stream)
    changed = []
    for i, (start, end, old) in enumerate(pages(stream)):
        new = dsp[128 * i : 128 * i + len(old)]
        if new == old:
            continue
        body = encode(new)
        check(len(body) == end - start - 11, "page length")
        out[start + 9 : end - 2] = body
        out[end - 2] = reduce(operator.xor, body, len(new) - 1)
        changed.append(i)
    return bytes(out), changed


@dataclass(frozen=True)
class Model:
    name: str
    code: int
    offset: int
    data: bytes

    @property
    def pairs(self):
        return list(struct.iter_unpack(">II", self.data))


def catalog(image):
    s, _ = container(image)
    check(s[:4] == b"L6IA" and word(s, 20) == 15, "POD image")
    pos = 24
    blocks = {}
    for _ in range(15):
        id, _ver, _kind, width, count = struct.unpack_from(">5I", s, pos)
        check(width == 4 and id not in blocks, "L6IA section")
        blocks[id] = pos + 36
        pos += 36 + width * count
    check(pos == len(s), "L6IA end")
    base = blocks[13]
    check(s[base : base + 4] == b"L6TD" and word(s, base + 24) == 91, "L6TD")
    table = base + word(s, base + 28)
    for i in range(91):
        code, _, head, z = struct.unpack_from(">4I", s, table + 16 * i)
        head += base
        z += base
        check(word(s, head) == code and s[z : z + 4] == b"6SMD", "model header")
        raw = s[head + 48 : head + 80]
        name = (
            b"".join(raw[i : i + 4][::-1] for i in range(0, 32, 4))
            .split(b"\0")[0]
            .decode("ascii")
        )
        length = word(s, z + 4)
        check(length % 8 == 0 and z + 8 + length <= len(s), "model definition")
        yield Model(name, code, z, s[z + 8 : z + 8 + length])


def stages(model):
    blocks = defaultdict(list)
    for key, v in model.pairs:
        if key >> 28 in (2, 4, 5):
            blocks[(key >> 10) & 4095].append((key & 0xFFC003FF, v))
    return blocks


def donor_chains(hd):
    """Walk two independently stored DSP copies. Offsets are in the inflated PHF."""
    raw, _ = container(hd)
    table = {}
    for base, start, end, count in (
        (0x1000, 0x4A2CC, 0x4E58C, 52),
        (0x1034, 0x4E58C, 0x53F44, 48),
        (0x2000, 0x5401C, 0x546D0, 8),
    ):
        delta = 0x618D8
        check(
            raw[start:end] == raw[start + delta : end + delta],
            "POD DSP chains disagree",
        )
        pos = start
        for number in range(base, base + count):
            begin = pos
            for _ in range(64):
                check(pos + 12 <= end, "chain bounds")
                pos += 12
                if pos not in (0x51B2C, 0x51D24) and raw[
                    pos - 12 : pos
                ] == bytes.fromhex("0000010e0000000000000010"):
                    break
            else:
                raise ValueError("missing chain terminator")
            table[number] = (begin, raw[begin:pos])
        check(pos == end, "chain count")
    catalogued = [m for m in catalog(hd) if m.pairs[0][1] in table]
    check(len(catalogued) == 91, "POD model count")
    for m in catalogued:
        chain = table[m.pairs[0][1]][1]
        indices = list(range(1, len(chain) // 12)) + [64]
        # A mid-chain terminal in each full Plexi has no parameter writes.
        if m.pairs[0][1] in (0x1050, 0x1051):
            indices.remove({0x1050: 24, 0x1051: 20}[m.pairs[0][1]])
        check(sorted(stages(m)) == indices, m.name + " stage indices")
    return table

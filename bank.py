"""Typed DT 2.00 reader, bank differ and reversible, capacity-limited builder."""

from pathlib import Path
import json, struct, sys
from dataclasses import dataclass
import codec as c

ROOT = Path(__file__).resolve().parent
PRODUCTS = [
    (
        "DT50 1×12",
        "A25_112_2.00.vaf",
        "51b9cc5e6dffb50bdaf5a31d055009b591ab6c84e39d155484abbfcfa2edbe5e",
    ),
    (
        "DT50 2×12",
        "A25_212_2.00.vaf",
        "8ba2094cee61bef83b19a52333cf8452100351de4d1b35a02f87ee9c13990da6",
    ),
    (
        "DT50 Head",
        "A25_HD_2.00.vaf",
        "7402f75945c8b0c740a0e0654d920fd918bb442ac9e7e78b8722f180fecf76b4",
    ),
    (
        "DT25 1×12",
        "A31_112_2.00.vaf",
        "ec4cbe82f78e0666a3872f6320e8ed94307ce66c267b3f53318bca1bf3aa215a",
    ),
    (
        "DT25 Head",
        "A31_HD_2.00.vaf",
        "05590f72d42da8dbd438cd6157a4a337e0f97f1ccb35f977d4089e0ad4e06f73",
    ),
]
HD = "53b5c201cb990e47ebdfbc08fe33399429f58e2544ceabea660e5ffa14691c05"
CHECK = c.check


def app_dir():
    # A one-file Windows build extracts its resources into a temporary directory.
    return (
        Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT
    )


def search_dirs():
    base = app_dir()
    return (base, base / "Firmware", Path.home() / "Downloads", Path.home() / "Desktop")


def find_file(name):
    expected = {fn: sha for _, fn, sha in PRODUCTS}
    expected["P25-2.62.00.phf"] = HD
    for folder in search_dirs():
        path = folder / name
        try:
            if path.is_file() and (
                name not in expected or c.sha(checked_read(path)) == expected[name]
            ):
                return path
        except (ValueError, OSError):
            continue
    return None


def checked_read(path):
    path = Path(path)
    CHECK(
        128 <= path.stat().st_size <= 2000000,
        "Unexpected file size. Choose a DT 2.00 VAF or P25 2.62 PHF.",
    )
    return path.read_bytes()


def digest(data, chain):
    return c.sha(data[8:] + chain)


@dataclass
class Slot:
    ptr: int
    pos: int
    selector: int
    data: bytes
    graph: int
    start: int
    countpos: int
    chain: bytes
    name: str = ""
    changed: bool = False

    @property
    def key(self):
        return digest(self.data, self.chain)

    @property
    def size(self):
        return len(self.data)

    @property
    def nodes(self):
        return len(self.chain) // 12


class Bank:
    def __init__(self, raw, pid, seed=False):
        CHECK(type(pid) == int and 0 <= pid < 5, "Choose the exact amplifier first.")
        self.pid = pid
        self.title, _, stock = PRODUCTS[pid]
        CHECK(len(raw) >= 128 and raw[:4] == b"FORM", "Expected a Line 6 VAF image.")
        actual = c.word(raw, 28) - 0x150000
        CHECK(
            actual == pid,
            "Wrong product. This file is for "
            + (PRODUCTS[actual][0] if 0 <= actual < 5 else "an unsupported device")
            + ".",
        )
        CHECK(
            c.word(raw, 24) == 0x02000000 and raw[120:124] == b"data",
            "Only DT firmware 2.00 is supported.",
        )
        self.raw = raw
        self.hash = c.sha(raw)
        self.stock = self.hash == stock
        self.small = pid >= 3
        self.delta = 80 if self.small else 0
        self.addr_delta = 4 if self.small else 0
        self.base = 0x26638 - self.delta
        self.split = 0x66628 - self.delta
        self.stream, parts = c.container(raw)
        CHECK(
            parts
            == [
                (0, 0x2000000, 0, 156788),
                (1, 0x2000000, 156788, 790267 if self.small else 810491),
            ],
            "Unexpected firmware layout.",
        )
        self.dsp = b"".join(v for a, b, v in c.pages(self.stream)).translate(c.REV)
        d = self.dsp
        CHECK(
            d[72:75].translate(c.REV) == (b"A31" if self.small else b"A25")
            and d[4096:4100].translate(c.REV) == b"DSPC",
            "DSP family mismatch.",
        )
        CHECK(
            struct.unpack_from(">III", d, self.split)
            == (4, 0x66D5, 0x5E0FA6 + self.addr_delta),
            "Unexpected DSP load map.",
        )
        self.links = self._links()
        self.graphs = [self._graph(j) for j in range(72)]
        self.slots = [self._slot(i) for i in range(60)]
        if seed:
            CHECK(self.stock, "Reference must be exact stock.")
            return
        ref = json.loads((ROOT / "references.json").read_text(encoding="utf8"))[
            str(int(self.small))
        ]
        self.controller_ok = ref["controller"] == c.sha(self.stream[:156788])
        for j, s in enumerate(self.slots):
            s.origin = (
                "DT"
                if s.key in ref["keys"]
                else "HD Pack"
                if s.key in ref["names"]
                else "Unknown"
            )
            s.name = ref["names"].get(s.key, "Unknown · " + s.key[:8])
            if s.origin == "HD Pack" and s.name.removesuffix(" Pre") in (
                "Gibtone 185",
                "Treadplate",
                "Brit P-75 Brt",
                "ANGEL F-Ball",
            ):
                s.origin = "HD"
            s.changed = s.key != ref["keys"][j] or s.selector != ref["selectors"][j]

    def relocate(self, addr):
        pos = self.base + 4 * (addr - 0x5D0FAA - self.addr_delta)
        return pos if pos < self.split else pos + 12

    def _links(self):
        pos = 0x25E44 - self.delta
        table = {}
        ref = 0x93C67 if self.small else 0x93E64
        while pos < 0x26620 - self.delta:
            ty, n, dest = struct.unpack_from(">III", self.dsp, pos)
            pos += 12
            if ty == 1:
                continue
            CHECK(ty == 4 and 0 < n < 256, "Invalid DSP dispatch load.")
            for k in range(n):
                x = c.word(self.dsp, pos + 4 * k) - ref
                if 0 <= x < 216:
                    offset = dest + k - 1 - 0x5D0DC2 - self.addr_delta
                    CHECK(offset % 6 == x % 3 == 0, "Dispatch alignment.")
                    table[0x1000 + offset // 6] = x // 3
            pos += 4 * n
        CHECK(
            len(table) == 72 and set(table.values()) == set(range(72)),
            "Unrecognized dispatch table.",
        )
        return table

    def _graph(self, idx):
        i = (0x17AA8 if self.small else 0x17AFC) + idx * 18
        d = self.dsp
        if idx % 2:
            addr = ((c.word(d, i + 2) & 65535) << 16) | (c.word(d, i - 4) & 65535)
            count = i + 8
        else:
            addr = c.word(d, i)
            count = i + 4
        n = struct.unpack_from(">H", d, count)[0]
        start = self.relocate(addr)
        CHECK(
            0 < n <= 64
            and 0x7942C - self.delta <= start
            and start + n * 12 <= 0x80188 - self.delta,
            "Chain outside bank.",
        )
        return start, count, d[start : start + n * 12]

    def _slot(self, j):
        ptr = (0x78FEC if j < 30 else 0x790CC) - self.delta + 4 * (j % 30)
        d = self.dsp
        pos = self.relocate(c.word(d, ptr))
        CHECK(
            self.base <= pos < 0x6CC34 - self.delta, "Model pointer outside DT records."
        )
        n = 4 * c.word(d, pos)
        CHECK(0 < n < 8192 and n % 8 == 0, "Bad parameter length.")
        a = pos + 4
        data = (
            d[a : a + n]
            if not a < self.split < a + n
            else d[a : self.split] + d[self.split + 12 : a + n + 12]
        )
        CHECK(
            data[:4] == c.pack(0x10000000)
            and data[8:16] == c.pack(0x10000001) + c.pack(0x211),
            "Unknown parameter format.",
        )
        code = c.word(data, 4)
        idx = self.links.get(code)
        graph = self.graphs[idx] if idx is not None else (None, None, b"")
        return Slot(ptr, pos, code, data, idx, *graph)

    def fit(self, j, m):
        s = self.slots[j]
        if not self.stock:
            return "Start with original stock"
        if s.graph is None:
            return "Indirect DSP route"
        if (j < 30) != m.pre:
            return "Different mode"
        if m.reason:
            return m.reason
        if s.size < m.size:
            return "Needs %d more bytes" % (m.size - s.size)
        if s.nodes < m.nodes:
            return (
                "Needs 1 more stage"
                if m.nodes == s.nodes + 1
                else "Needs %d more stages" % (m.nodes - s.nodes)
            )
        if s.data[8:16] != m.data[8:16]:
            return "Revision mismatch"
        if sum(x.graph == s.graph for x in self.slots) != 1:
            return "Shared route"
        if s.key == m.key:
            return "Already installed"
        return ""

    # Explicit DT25 Head 2.00 group only. Slot selectors, modes and route identities stay fixed.
    group = {28: 0x7007C, 29: 0x70078, 53: 0x7006F, 56: 0x7006D}

    def pool(self, plan):
        return (
            self.pid == 4
            and self.stock
            and all(plan.get(i) == f"hd:{code}" for i, code in self.group.items())
        )

    def pool_layout(self, plan, donors):
        if not self.pool(plan):
            return {}
        s = self.slots
        CHECK(
            [(s[i].graph, s[i].nodes, s[i].size) for i in self.group]
            == [(18, 29, 3776), (19, 29, 4760), (54, 42, 5200), (66, 46, 5672)],
            "Unexpected group layout",
        )
        CHECK(s[28].start + 29 * 12 == s[29].start, "Expected adjacent graph storage")
        # map to (record owner, chain offset, chain capacity)
        layout = {
            28: (56, s[56].start, 46),
            29: (29, s[53].start, 42),
            53: (53, s[28].start + 33 * 12, 25),
            56: (28, s[28].start, 33),
        }
        for j, (other, start, cap) in layout.items():
            CHECK(self.group[j] in donors, "Load P25 to use the linked HD group")
            m = donors[self.group[j]]
            CHECK(
                not m.reason
                and m.pre == (j < 30)
                and m.data[8:16] == s[j].data[8:16]
                and m.size <= s[other].size
                and m.nodes <= cap,
                "Group donor mismatch",
            )
            CHECK(
                sum(x.graph == s[j].graph for x in s) == 1
                and sum(x.pos == s[j].pos for x in s) == 1,
                "Shared group entry",
            )
        return layout

    def fit_plan(self, j, m, plan, donors):
        if self.pool(plan) and j in self.group and donors.get(self.group[j]) is m:
            self.pool_layout(plan, donors)
            return ""
        return self.fit(j, m)

    def build(self, plan, donors):
        CHECK(
            self.stock and self.controller_ok,
            "Build from an original, verified 2.00 file.",
        )
        CHECK(plan, "Choose a replacement first.")
        d = bytearray(self.dsp)
        records = []

        def put(pos, data):
            CHECK(pos >= 0 and pos + len(data) <= len(d), "Write out of range")
            CHECK(
                all(pos + len(data) <= a or pos >= b for a, b in records),
                "Overlapping edits",
            )
            records.append((pos, pos + len(data)))
            d[pos : pos + len(data)] = data

        wanted = [(s.selector, s.key) for s in self.slots]
        expected = list(self.graphs)
        layout = self.pool_layout(plan, donors)
        for j, option in sorted(plan.items()):
            CHECK(type(j) == int and 0 <= j < 60 and type(option) == str, "Bad plan")
            s = self.slots[j]
            kind, v = option.split(":")
            k = int(v)
            if kind == "slot":
                CHECK(
                    0 <= k < 60 and k // 30 == j // 30 and j != k,
                    "Invalid slot reference",
                )
                CHECK(
                    not plan.get(k, "").startswith("hd:"),
                    "Slot %d also has a donor write. Choose a different source."
                    % (k % 30 + 1),
                )
                src = self.slots[k]
                put(s.ptr, self.dsp[src.ptr : src.ptr + 4])
                wanted[j] = (src.selector, src.key)
            else:
                CHECK(kind == "hd" and k in donors, "Load the matching P25 donor.")
                m = donors[k]
                why = self.fit_plan(j, m, plan, donors)
                CHECK(not why, why)
                other, start, cap = layout.get(j, (j, s.start, s.nodes))
                allocated = self.slots[other]
                if other != j:
                    put(s.ptr, self.dsp[allocated.ptr : allocated.ptr + 4])
                blob = (c.pack(m.size // 4) + s.data[:8] + m.data[8:]).ljust(
                    allocated.size + 4, b"\0"
                )
                offset = self.split - allocated.pos
                if 0 < offset < len(blob):
                    put(allocated.pos, blob[:offset])
                    put(self.split + 12, blob[offset:])
                else:
                    put(allocated.pos, blob)
                if start != s.start:
                    addr = 0x5D0FAA + self.addr_delta + (start - self.base - 12) // 4
                    CHECK(
                        start > self.split and self.relocate(addr) == start,
                        "Graph address",
                    )
                    if s.graph % 2:
                        CHECK(
                            c.word(self.dsp, s.countpos - 4) >> 16 == addr >> 16,
                            "Unexpected graph page",
                        )
                        put(s.countpos - 10, c.pack(addr)[2:])
                    else:
                        put(s.countpos - 4, c.pack(addr))
                put(s.countpos, struct.pack(">H", m.nodes))
                put(start, m.chain.ljust(12 * cap, b"\0"))
                wanted[j] = (s.selector, m.key)
                expected[s.graph] = (start, s.countpos, m.chain)
        stream, changed = c.rewrite(self.stream, d.translate(c.REV))
        CHECK(changed, "No changes to export")
        out = c.wrap(self.raw, stream)
        read = Bank(out, self.pid)
        CHECK(
            read.dsp == d
            and read.controller_ok
            and read.links == self.links
            and read.graphs == expected,
            "Independent DSP verification failed",
        )
        CHECK(
            read.stream[: c.START] == self.stream[: c.START]
            and read.stream[-30:] == self.stream[-30:],
            "Envelope changed",
        )
        CHECK(
            [(s.selector, s.key) for s in read.slots] == wanted,
            "An unintended slot changed",
        )
        CHECK(
            all(not s.name.startswith("Unknown") for s in read.slots),
            "Unrecognized model in result",
        )
        reverse, _ = c.rewrite(read.stream, self.dsp.translate(c.REV))
        CHECK(c.wrap(self.raw, reverse) == self.raw, "Stock recovery comparison failed")
        report = dict(
            product=self.title,
            input_sha256=self.hash,
            output_sha256=read.hash,
            donor_sha256=HD
            if any(v.startswith("hd:") for v in plan.values())
            else None,
            status="Experimental offline file. No physical acceptance, audio or recovery test.",
            pages=len(changed),
            all_slots_verified=True,
            stock_round_trip=True,
            controller_unchanged=True,
            plan=plan,
            slots=[
                dict(
                    slot=i % 30 + 1,
                    mode="Normal" if i < 30 else "LVM",
                    original=self.slots[i].name,
                    result=s.name,
                    changed=s.changed,
                )
                for i, s in enumerate(read.slots)
            ],
        )
        if layout:
            report["experimental_layout"] = (
                self.title
                + " linked HD group. Reallocated storage for "
                + ", ".join(
                    ("Normal " if j < 30 else "Low Volume ") + str(j % 30 + 1)
                    for j in layout
                )
                + ". Verify this build separately."
            )
        return out, report


@dataclass
class Donor:
    name: str
    data: bytes
    chain: bytes
    pre: bool
    reason: str = ""

    @property
    def nodes(self):
        return len(self.chain) // 12

    @property
    def size(self):
        return len(self.data)

    @property
    def key(self):
        return digest(self.data, self.chain)


def load_donors(bank, phf):
    CHECK(
        c.sha(phf) == HD,
        "Expected the original HD500X P25 2.62.00 PHF. P26 has different routing.",
    )
    all_chains = c.donor_chains(phf)
    ops = {
        t
        for _, _, chain in bank.graphs
        for t, a, b in struct.iter_unpack(">III", chain)
    }
    routes = {
        0: 0,
        16: 16,
        0xB82B0: 0xB82A0 if bank.small else 0xB83E0,
        0xB8440: 0xB8230 if bank.small else 0xB8370,
    }
    result = {}
    for m in c.catalog(phf):
        tag = m.pairs[0][1]
        raw = all_chains[tag][1]
        triples = list(struct.iter_unpack(">III", raw))
        reason = ""
        if tag >= 0x2000:
            reason = "Legacy format"
        elif any(t not in ops for t, a, b in triples):
            reason = "Unsupported stage type"
        elif any(a not in routes or b not in routes for t, a, b in triples):
            reason = "Unknown bus"
        elif not triples or triples[-1] != (0x10E, 0, 16):
            reason = "Unsupported terminator"
        chain = b"".join(
            struct.pack(">III", t, routes.get(a, a), routes.get(b, b))
            for t, a, b in triples
        )
        result[m.code] = Donor(m.name, m.data, chain, m.name.endswith(" Pre"), reason)
    return result

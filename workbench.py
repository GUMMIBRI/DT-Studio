"""Offline amp selection and per-slot defaults, independent of active MIDI state."""

import json, os
from pathlib import Path
import bank as b, live as m, amp_profiles as profiles, catalog_dt as catalog
from codec import check


class Head50(b.Bank):
    group = {7: 0x70078, 8: 0x7007C, 12: 0x70072, 53: 0x7006F, 56: 0x7006D}

    def pool(self, plan):
        return (
            self.pid == 2
            and self.stock
            and all(plan.get(i) == f"hd:{n}" for i, n in self.group.items())
        )

    def pool_layout(self, plan, donors):
        if not self.pool(plan):
            return {}
        s = self.slots
        check(
            [(s[i].graph, s[i].nodes, s[i].size) for i in self.group]
            == [
                (9, 29, 3488),
                (10, 27, 3856),
                (37, 33, 4904),
                (54, 42, 5200),
                (66, 46, 5672),
            ],
            "Unexpected head layout",
        )
        check(s[7].start + 29 * 12 == s[8].start, "Unexpected storage")
        layout = {
            7: (53, s[53].start, 42),
            8: (56, s[56].start, 46),
            12: (8, s[12].start, 33),
            53: (12, s[7].start + 33 * 12, 23),
            56: (7, s[7].start, 33),
        }
        for j, (owner, start, cap) in layout.items():
            d = donors.get(self.group[j])
            check(
                d
                and not d.reason
                and d.pre == (j < 30)
                and d.size <= s[owner].size
                and d.nodes <= cap
                and d.data[8:16] == s[j].data[8:16],
                "Linked donor mismatch",
            )
            check(
                sum(x.graph == s[j].graph for x in s) == 1
                and sum(x.pos == s[j].pos for x in s) == 1
                and self.dsp.count(self.dsp[s[j].ptr : s[j].ptr + 4]) == 1,
                "Shared group record",
            )
        return layout


def read_doc(path):
    check(path.stat().st_size < 250000, "Project file is too large.")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    check(isinstance(value, dict), "Invalid project")
    return value


def original(pid, raw):
    obj = (Head50 if pid == 2 else b.Bank)(raw, pid)
    check(obj.stock, "Use the original 2.00 firmware for this chassis.")
    return obj


def save_new(path, data):
    with path.open("xb") as f:
        f.write(data)
    check(path.read_bytes() == data, "File verification failed.")


def encode(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2).encode("utf8")


def local(image):
    return profiles.ROOT / ("defaults-" + image.hash + ".json")


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + str(os.getpid()) + ".tmp")
    tmp.write_bytes(encode(data))
    tmp.replace(path)


def labels(image):
    f = profiles.ROOT / "custom-names.json"
    aliases = read_doc(f) if f.exists() else {}
    for slot in image.slots:
        if slot.origin == "Unknown" and slot.key in aliases:
            src, name = aliases[slot.key]
            if (
                src in ("POD Farm", "HD Pack", "Other")
                and isinstance(name, str)
                and 0 < len(name) <= 40
            ):
                slot.name = name
                slot.origin = src + " · user"


def copy_voices(rows):
    return [None if row is None else row.copy() for row in rows]


class Project:
    def __init__(self, image, ids, source, stock=None, hd=None):
        self.image = image
        self.pid = image.pid
        self.base = None
        self.donors = {}
        self.problem = ""
        self.plan = {}
        self.start = {}
        self.dirty = False
        self.history = []
        self.ids = list(ids)
        self.defaults = [{} for i in range(30)]
        self.live_defaults = [{} for i in range(30)]
        self.personal = [None] * 8
        self.live_personal = [None] * 8
        self.live_ids = list(ids)
        self.low_ids = self.ids[:]
        self.low_rows = [None] * 8
        self.live_low_ids = self.low_ids[:]
        self.live_low_rows = [None] * 8
        self.named = False
        recipes = read_doc(b.ROOT / "recipes.json")
        doc = recipes.get(image.hash)
        try:
            f = local(image)
            if not f.exists():
                f = Path(str(source) + ".dtbank.json")
            if f.exists():
                custom = read_doc(f)
                self.validate_data(custom)
                check(
                    custom["output"] == image.hash,
                    "These defaults are for another image.",
                )
                self.ids = custom["voices"][:]
                self.defaults = [r.copy() for r in custom["defaults"]]
                self.live_defaults = [r.copy() for r in self.defaults]
                self.personal = copy_voices(custom.get("personal", [None] * 8))
                self.live_personal = copy_voices(self.personal)
                self.live_ids = self.ids[:]
                self.low_ids = custom.get("low_ids", self.ids)[:]
                self.low_rows = copy_voices(custom.get("low_rows", [None] * 8))
                self.live_low_ids = self.low_ids[:]
                self.live_low_rows = copy_voices(self.low_rows)
                self.named = True
                if custom.get("stock"):
                    doc = custom
        except Exception as e:
            self.problem = "Defaults ignored. " + str(e)
        try:
            file = stock or b.find_file(b.PRODUCTS[self.pid][1])
            self.base = (
                original(self.pid, image.raw if image.stock else b.checked_read(file))
                if image.stock or file
                else None
            )
            check(self.base, "Locate the original DT firmware to rebuild.")
            phf = hd or b.find_file("P25-2.62.00.phf")
            if phf:
                self.donors = b.load_donors(self.base, b.checked_read(phf))
            if not image.stock:
                check(
                    doc and doc.get("stock") == self.base.hash,
                    "No matching build recipe. Defaults are available. Start a new bank from stock to change models.",
                )
                plan = {int(k): v for k, v in doc["plan"].items()}
                self.validate(plan)
                check(
                    self.base.build(plan, self.donors)[0] == image.raw,
                    "Recipe differs from the loaded image.",
                )
                self.start = plan.copy()
                self.plan = plan
        except Exception as e:
            self.problem = str(e)
            if not image.stock:
                self.base = None

    def validate_data(self, doc):
        check(
            doc.get("format") in ("DTBANK1", "DTBANK2")
            and doc.get("product") == self.pid,
            "Wrong project or chassis.",
        )
        ids = doc["voices"]
        ds = doc["defaults"]
        check(
            type(ids) == list
            and len(ids) == 8
            and all(n is None or type(n) == int and 0 <= n <= 30 for n in ids),
            "Bad assignments.",
        )
        check(type(ds) == list and len(ds) == 30, "Expected 30 slot settings.")
        own = doc.get("personal", [None] * 8)
        check(
            type(own) == list
            and len(own) == 8
            and (doc.get("format") != "DTBANK2" or "personal" in doc),
            "Expected eight voice setups.",
        )
        low = doc.get("low_ids", ids)
        settings = doc.get("low_rows", [None] * 8)
        check(
            type(low) == list
            and len(low) == 8
            and all(n is None or type(n) == int and 0 <= n <= 30 for n in low),
            "Invalid Low Volume assignments.",
        )
        check(
            type(settings) == list
            and len(settings) == 8
            and all(
                row is None or isinstance(row, dict) and "boost" not in row
                for row in settings
            ),
            "Invalid Low Volume defaults.",
        )
        for row in ds + [r for r in own + settings if r is not None]:
            check(
                isinstance(row, dict)
                and all(
                    k in m.F
                    and k not in m.GLOBAL
                    and k != "model"
                    and not (self.pid >= 3 and m.F[k].only50)
                    and m.F[k].validate(v)
                    for k, v in row.items()
                ),
                "Invalid default for this model.",
            )

    def validate(self, plan):
        check(self.base, "Open an original DT image or a reproducible custom build.")
        for j, opt in plan.items():
            check(type(j) == int and 0 <= j < 60 and type(opt) == str, "Invalid slot")
            kind, num = opt.split(":")
            num = int(num)
            check(opt == f"{kind}:{num}", "Invalid reference")
            if kind == "slot":
                check(
                    0 <= num < 60 and j // 30 == num // 30 and j != num,
                    "Invalid reference",
                )
                check(
                    not plan.get(num, "").startswith("hd:"),
                    f"Original {num % 30 + 1:02} also has an HD write. Restore its references first.",
                )
            else:
                check(kind == "hd" and num in self.donors, "Load original P25 2.62.")
                reason = self.base.fit_plan(j, self.donors[num], plan, self.donors)
                check(not reason, reason)

    def model(self, j):
        if not self.base:
            return self.image.slots[j]
        code = self.plan.get(j, f"slot:{j}")
        kind, num = code.split(":")
        return (self.donors if kind == "hd" else self.base.slots)[int(num)]

    def propose(self, j, opt):
        check(self.base, "No verified build source.")
        p = self.plan.copy()
        a = self.base
        if opt == f"slot:{j}":
            opt = None
        if opt == p.get(j):
            return p
        if (
            self.pid in (2, 4)
            and j in a.group
            and opt == f"hd:{a.group[j]}"
            and a.group[j] in self.donors
            and a.fit(j, self.donors[a.group[j]])
        ):
            p.update({k: f"hd:{v}" for k, v in a.group.items()})
        else:
            if a.pool(p) and j in a.group:
                for k in a.group:
                    p.pop(k, None)
            if opt:
                p[j] = opt
            else:
                p.pop(j, None)
        self.validate(p)
        return p

    def savepoint(self):
        self.history.append(
            (
                self.plan.copy(),
                self.ids[:],
                [r.copy() for r in self.defaults],
                copy_voices(self.personal),
                self.low_ids[:],
                copy_voices(self.low_rows),
            )
        )
        self.history = self.history[-80:]
        self.dirty = True

    def undo(self):
        if self.history:
            (
                self.plan,
                self.ids,
                self.defaults,
                self.personal,
                self.low_ids,
                self.low_rows,
            ) = self.history.pop()
            self.dirty = True

    def assignments(self, low):
        return (
            (
                [
                    n if self.low_rows[i] is None else self.low_ids[i]
                    for i, n in enumerate(self.ids)
                ],
                self.low_rows,
            )
            if low
            else (self.ids, self.personal)
        )

    def setup_for(self, i, n=None, live=False, low=False):
        ids, personal, defaults = (
            (self.live_ids, self.live_personal, self.live_defaults)
            if live
            else (self.ids, self.personal, self.defaults)
        )
        if low and (self.live_low_rows if live else self.low_rows)[i] is not None:
            ids, personal = (
                (self.live_low_ids, self.live_low_rows)
                if live
                else (self.low_ids, self.low_rows)
            )
        if n is None:
            n = ids[i]
        if not n:
            return {}
        row = personal[i] if n == ids[i] else None
        fields = (row if row is not None else defaults[n - 1]).copy()
        if low:
            fields.pop("boost", None)
        return fields

    def session(self, digest, low=False):
        return dict(
            format="DTS1",
            volume_view="low" if low else "normal",
            product=self.pid,
            sha256=digest,
            plan={},
            globals={},
            edits=[
                {} if n is None else {"model": n, **self.setup_for(i, n, low=low)}
                for i, n in enumerate(self.assignments(low)[0])
            ],
        )

    def data(self, digest):
        doc = dict(
            format="DTBANK2",
            personal=self.personal,
            low_ids=self.assignments(True)[0],
            low_rows=self.low_rows,
            product=self.pid,
            stock=self.base.hash if self.base else None,
            output=digest,
            plan=self.plan,
            voices=self.ids,
            defaults=self.defaults,
        )
        self.validate_data(doc)
        return doc

    def result(self, plan):
        if not self.base:
            check(not plan, "No editable bank.")
            return self.image.raw, {}
        if not plan:
            return self.base.raw, {}
        self.validate(plan)
        return self.base.build(plan, self.donors)

    def restore(self, doc):
        self.validate_data(doc)
        plan = {int(k): v for k, v in doc["plan"].items()}
        check(
            doc.get("stock") == (self.base.hash if self.base else None),
            "Wrong stock base.",
        )
        raw, _ = self.result(plan)
        check(
            b.c.sha(raw) == doc.get("output"),
            "This project did not reproduce its bank.",
        )
        self.savepoint()
        self.personal = copy_voices(doc.get("personal", [None] * 8))
        self.low_ids = doc.get("low_ids", doc["voices"])[:]
        self.low_rows = copy_voices(doc.get("low_rows", [None] * 8))
        self.plan = plan
        self.ids = doc["voices"][:]
        self.defaults = [r.copy() for r in doc["defaults"]]

    def adopt(self):
        check(
            self.plan == self.start,
            "Open the newly built file before using its defaults.",
        )
        atomic(local(self.image), self.data(self.image.hash))
        self.live_defaults = [r.copy() for r in self.defaults]
        self.live_ids = self.ids[:]
        self.live_personal = copy_voices(self.personal)
        self.live_low_ids = self.low_ids[:]
        self.live_low_rows = copy_voices(self.low_rows)
        self.named = True
        self.dirty = False

    def export(self, path, firmware=True):
        check(
            not firmware or self.base and self.plan,
            "Choose at least one replacement first.",
        )
        raw, report = self.result(self.plan)
        digest = b.c.sha(raw)
        doc = self.data(digest)
        items = [
            (Path(str(path) + ".dtbank.json") if firmware else path, encode(doc)),
            (Path(str(path) + ".voices.json"), encode(self.session(digest))),
            (Path(str(path) + ".low.voices.json"), encode(self.session(digest, True))),
        ]
        if firmware:
            items += [(Path(str(path) + ".report.json"), encode(report)), (path, raw)]
        check(
            not any(p.exists() for p, data in items),
            "Choose a new filename. No files were overwritten.",
        )
        for p, data in items:
            save_new(p, data)
        self.dirty = False
        return digest

"""Shared, mouse-first model and voice screens."""

from studio_widgets import *
from workbench import Project, read_doc, atomic, original
import sources_dt as sources
import os

EQ = ("bass", "mid", "treble", "presence")
BLUE = "#90c4ff"


def centered(row):
    return {k: row.get(k, 64) for k in EQ}


def no_boost(row):
    return {k: v for k, v in row.items() if k != "boost"}


def short(model):
    name = catalog.short(model)
    return {
        "PV Panama · 5150": "Panama",
        "Mississippi Criminal (Firehawk trial)": "MS Criminal",
        "Fuego (Brit Gain J-2000)": "Fuego",
        "Bogner Shiva": "Shiva",
        "Mandarin · OR80": "Mandarin",
        "Bogner Überschall": "Uber",
        "Dual Rectifier": "Treadplate",
        "AC30 Top Boost": "AC30 TB",
        "AC30 Fawn Bright": "Fawn Bright",
        "AC30 Fawn Normal": "Fawn Normal",
        "Marshall JCM800": "JCM800",
        "Brit 2204 · HD": "Brit 2204",
    }.get(name, name)


def bank_home():
    return Path.home() / "Documents" / "DT Studio"


def fresh_path(folder, stem, end):
    folder.mkdir(exist_ok=True, parents=True)
    tag = time.strftime("%Y-%m-%d %H-%M-%S")
    for i in range(1, 1000):
        dest = folder / (stem + " " + tag + ("" if i == 1 else f" ({i})") + end)
        if not dest.exists():
            return dest
    raise ValueError("Choose a different output folder.")


class Simple:
    step = 0
    edit_voice = 0

    def load_sources(self, paths):
        dt, hd, farm, tmf = paths

        if dt:
            original(self.bank.pid, b.checked_read(dt))
        hd_names = {}
        warning = ""
        donor = hd
        if hd:
            key, hd_names = sources.inspect_hd(hd)
            if key != b.HD:
                donor = b.find_file("P25-2.62.00.phf")
                warning = (
                    "P26 catalog. Matching P25 supplies routing."
                    if donor
                    else "P26 catalog only. Add the original P25 file to import."
                )
        tmf_entries = sources.firehawk.read(tmf) if tmf else {}
        farm_names = sources.farm_models(farm) if farm else {}
        ids = [self.saved_id(i) for i in range(8)]
        new = Project(self.bank, ids, self.source, dt, donor)
        return new, (hd_names, farm_names, tmf_entries, warning)

    def show_sources(self, catalogs):
        self.hd_names, self.farm_names, self.tmf_entries, self.path_warning = catalogs

    def get_project(self):
        if not self.project:
            paths = sources.prefs(self.bank.pid)
            if self.bank.stock and self.source.is_file():
                paths[0] = self.source
            self.source_paths = paths
            try:
                self.project, catalogs = self.load_sources(paths)
                self.show_sources(catalogs)
            except (ValueError, OSError) as exc:
                self.show_sources(({}, {}, {}, str(exc)))
                self.project = Project(
                    self.bank, [self.saved_id(i) for i in range(8)], self.source
                )
            if self.plan and self.bank.stock:
                if self.donors:
                    self.project.donors = self.donors
                self.project.validate(self.plan)
                self.project.plan = self.plan.copy()
        return self.project

    def sources(self):
        paths = self.source_paths[:]
        original_tmf = paths[3]
        win = tk.Toplevel(self.win, bg=BG)
        win.title("Choose model sources")
        win.transient(self.win)
        win.grab_set()
        header = pack(frame(win, BG), fill="x", padx=20, pady=(12, 4))
        pack(label(header, "Model sources", 22, FG, True), side="left")
        pack(btn(header, "Check app folder", lambda: scan()), side="right")
        info = pack(
            label(
                win,
                "Put files beside the app or in its Firmware folder. Browse for files anywhere else.",
                13,
                DIM,
            ),
            anchor="w",
            padx=20,
            pady=(0, 8),
        )
        boxes = []

        def scan():
            found = sources.discover(self.bank.pid, b.search_dirs()[:2])
            count = 0
            for i, path in enumerate(found):
                if path:
                    paths[i] = path
                    boxes[i].configure(text=str(path))
                    count += 1
            info.configure(
                text=(
                    f"Found {count} firmware file(s). Review the paths below."
                    if count
                    else "No matching firmware in the app folder. Browse to choose your files."
                ),
                fg=TEAL if count else GOLD,
            )

        def choose(i):
            if i == 2:
                f = fd.askdirectory(
                    parent=win, title="Choose POD Farm installation or resource folder"
                )
            else:
                f = fd.askopenfilename(
                    parent=win,
                    title=(
                        "Choose Firehawk or AMPLIFi firmware"
                        if i == 3
                        else "Choose original firmware"
                    ),
                    initialdir=str(paths[i].parent if paths[i] else b.app_dir()),
                    filetypes=[("Firmware", {0: "*.vaf", 1: "*.phf", 3: "*.tmf"}[i])],
                )
            if not f:
                return
            try:
                path = Path(f)
                if i == 0:
                    original(self.bank.pid, b.checked_read(path))
                elif i == 1:
                    sources.inspect_hd(path)
                elif i == 3:
                    sources.firehawk.read(path)
                else:
                    path = sources.folder(path)
                    sources.farm_models(path)
                paths[i] = path
                boxes[i].configure(text=str(path))
            except Exception as exc:
                msg.showerror("Check source", str(exc), parent=win)

        for i, title in enumerate(
            [
                "DT firmware   ·   original " + self.bank.title + " 2.00",
                "POD HD firmware   ·   P25 2.62 for imports, P26 for names",
                "POD Farm installation   ·   catalog only",
                "Firehawk FX / 1500 1.30 or AMPLIFi TT 2.61   ·   inspect",
            ]
        ):
            panel = pack(frame(win), padx=20, pady=4, fill="x")
            pack(btn(panel, "Browse…", lambda n=i: choose(n)), side="right", padx=10)
            pack(label(panel, title, 14, GOLD, True), anchor="w", padx=12, pady=(8, 1))
            boxes.append(
                pack(
                    label(
                        panel,
                        str(paths[i] or "Choose a location"),
                        13,
                        FG,
                        wraplength=510,
                        justify="left",
                    ),
                    anchor="w",
                    padx=12,
                    pady=(1, 10),
                )
            )

        def apply():
            old = self.project
            try:
                new, catalogs = self.load_sources(paths)
                if old.base or old.plan:
                    check(new.base, new.problem or "No match")
                    new.validate(old.plan)
                sources.remember(old.pid, paths)
                self.show_sources(catalogs)
                old.base = new.base
                old.donors = new.donors
                if not old.start and new.start:
                    old.start = new.start
                    old.plan = new.plan.copy()
                old.problem = new.problem
                self.source_paths = paths
            except Exception as exc:
                msg.showerror("Check files", str(exc), parent=win)
                return
            previous = getattr(self, "kind", 0)
            win.destroy()
            self.stage_page(0)
            if self.tmf_entries and paths[3] != original_tmf:
                self.tab(4)
            elif previous:
                self.tab(previous)

        pack(btn(win, "Use these sources", apply, TEAL), padx=20, pady=16, fill="x")

    def stepbar(self):
        row = pack(frame(self.body, BG), fill="x", pady=(0, 8))
        for i, t in enumerate(["1   Models", "2   Normal", "3   Low Volume"]):
            pack(
                btn(
                    row,
                    t,
                    lambda n=i: self.stage_page(n),
                    TEAL if i == self.step else EDGE,
                ),
                side="left",
                padx=(0, 4),
            )
        for name, fn, color in [
            ("Build…", self.compile_project, GOLD),
            ("Save", self.quick_save, EDGE),
            ("Open", self.quick_open, EDGE),
            ("Undo", self.undo_step, EDGE),
            ("Sources…", self.sources, EDGE),
        ]:
            pack(btn(row, name, fn, color), side="right", padx=(4, 0))

    def stage_page(self, step):
        self.step = step
        self.transient_eq = {}
        for w in self.body.winfo_children():
            w.destroy()
        self.stepbar()
        if step:
            self.voice_page()
        else:
            self.models_page()

    def craft(self):
        self.note("Reading the amp library…", TEAL)
        self.win.update_idletasks()
        self.get_project()
        self.stage_page(self.step)

    def quick_save(self):
        dest = fresh_path(bank_home() / "Projects", self.bank.title, ".dtbank.json")
        self.project.export(dest, False)
        self.note("Saved both voice setups to " + str(dest), TEAL)

    def quick_open(self):
        d = bank_home() / "Projects"
        d.mkdir(parents=True, exist_ok=True)
        name = fd.askopenfilename(
            title="Open a saved project",
            initialdir=d,
            filetypes=[("DT Studio", "*.dtbank.json")],
        )
        if name:
            p = self.project
            if p.dirty and not msg.askokcancel(
                "Open project", "Replace the current edits? Undo can restore them."
            ):
                return
            p.restore(read_doc(Path(name)))
            self.stage_page(self.step)

    def undo_step(self):
        self.project.undo()
        self.stage_page(self.step)

    def compile_project(self):
        p = self.project
        if not p.plan:
            self.quick_save()
            msg.showinfo(
                "Settings saved",
                "All models are stock. Both voice setups were saved without creating another firmware file.",
            )
            return
        if not msg.askokcancel(
            "Build " + self.bank.title,
            f"{len(p.plan)} model changes from stock. Save the offline firmware, both voice setups and a report? This does not flash the amp. Hardware behavior is unverified.",
        ):
            return
        dest = fresh_path(bank_home() / "Builds", self.bank.title, ".vaf.offline")
        p.export(dest)
        self.note("Verified and saved " + str(dest), TEAL)
        msg.showinfo(
            "Build saved",
            "Firmware, report, project and both voice sessions saved in\n"
            + str(dest.parent)
            + "\n\n"
            + dest.name
            + "\n\nVoice settings are applied separately through DT Live. No hardware was changed.",
        )

    def select_builder_voice(self, i):
        self.edit_voice = i
        self.transient_eq = {}
        self.stage_page(self.step)

    def assign_voice(self, i, n):
        p = self.project
        low = self.step == 2
        if n != p.assignments(low)[0][i]:
            p.savepoint()
            if low:
                p.low_rows[i] = p.setup_for(i, low=True)
                p.low_ids[i] = n
            else:
                p.ids[i] = n
        self.select_builder_voice(i)

    def follow_normal(self):
        p = self.project
        p.savepoint()
        p.low_rows[self.edit_voice] = None
        self.stage_page(2)

    def voice_field(self, key, value):
        p = self.project
        i = self.edit_voice
        low = self.step == 2
        if key in EQ:
            self.transient_eq[key] = value
            self.lock_button.configure(text="Lock EQ", bg=GOLD, fg=DARK)
            return
        p.savepoint()
        row = p.setup_for(i, low=low)
        if value is None:
            row.pop(key, None)
        else:
            row[key] = value
        if low:
            p.low_ids[i] = p.assignments(True)[0][i]
            p.low_rows[i] = row
            self.follow_label["text"] = "Custom Low Volume"
        else:
            p.personal[i] = row

    def builder_lock(self):
        p = self.project
        i = self.edit_voice
        low = self.step == 2
        row = p.setup_for(i, low=low)
        p.savepoint()
        if not self.transient_eq and all(k in row for k in EQ):
            for k in EQ:
                row.pop(k, None)
        else:
            row.update(centered({**row, **self.transient_eq}))
        if low:
            p.low_ids[i] = p.assignments(True)[0][i]
            p.low_rows[i] = row
        else:
            p.personal[i] = row
        self.stage_page(self.step)

    def voice_page(self):
        p = self.project
        low = self.step == 2
        ids, _ = p.assignments(low)
        n = ids[self.edit_voice]
        accent = BLUE if low else TEAL
        bg = "#18263b" if low else "#142b29"
        cards = pack(frame(self.body, BG), fill="x", pady=(0, 7))
        self.cards = []
        for i, num in enumerate(ids):
            card = btn(
                cards,
                m.voice(i)
                + "   "
                + (f"{num:02}" if num else "Off" if num == 0 else "Keep")
                + "\n"
                + (short(p.model(num - 1 + 30 * low)) if num else "Choose amp"),
                lambda v=i: self.select_builder_voice(v),
                TEAL if i == self.edit_voice else EDGE,
            )
            card.configure(
                font=font(13, True), padx=0, bg=accent if i == self.edit_voice else bg
            )
            cards.columnconfigure(i, weight=1, uniform="card")
            card.grid(row=0, column=i, padx=2, sticky="ew")
            self.cards.append(card)
        body = pack(frame(self.body, BG), expand=True, fill="both")
        left = pack(frame(body, width=240), side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)
        pack(label(left, "Choose an amp", 16, FG, True), anchor="w", padx=10, pady=8)
        area = pack(frame(left), expand=True, fill="both")
        scroll = pack(ttk.Scrollbar(area), side="right", fill="y")
        names = pack(
            tk.Listbox(
                area,
                bg=DEEP,
                fg=FG,
                font=font(15),
                selectbackground="#28534e",
                selectforeground=FG,
                activestyle="none",
                relief="flat",
                borderwidth=0,
                highlightthickness=0,
                yscrollcommand=scroll.set,
                exportselection=False,
            ),
            fill="both",
            expand=True,
        )
        scroll.configure(command=names.yview)
        for text in ["Keep current", "Off  ·  Blank"] + [
            f"{k + 1:02}   " + catalog.short(p.model(k + 30 * low)) for k in range(30)
        ]:
            names.insert("end", text)
        current = 0 if n is None else n + 1
        names.selection_set(current)
        names.see(current)
        drag = []

        def press(e):
            idx = names.nearest(e.y)
            if names.bbox(idx) and e.y <= sum(names.bbox(idx)[1::2]):
                drag[:] = [idx]

        def end(e):
            if not drag:
                return
            k = drag.pop()
            dest = None
            for i, w in enumerate(self.cards):
                if (
                    w.winfo_rootx() <= e.x_root < w.winfo_rootx() + w.winfo_width()
                    and w.winfo_rooty() <= e.y_root < w.winfo_rooty() + w.winfo_height()
                ):
                    dest = i
            if (
                dest is None
                and 0 <= e.x < names.winfo_width()
                and 0 <= e.y < names.winfo_height()
            ):
                dest = self.edit_voice
            if dest is not None:
                self.assign_voice(dest, None if k == 0 else k - 1)
            return "break"

        names.bind("<Button-1>", press)
        names.bind("<ButtonRelease-1>", end)
        names.bind("<B1-Motion>", lambda e: "break")
        self.voice_list = names
        panel = pack(frame(body), expand=True, fill="both")
        strip = pack(frame(panel, bg), fill="x")
        pack(
            label(
                strip,
                ("Low Volume" if low else "Normal")
                + "   /   "
                + m.voice(self.edit_voice),
                17,
                accent,
                True,
            ),
            side="left",
            padx=10,
            pady=9,
        )
        self.follow_label = pack(
            label(
                strip,
                (
                    "Follows Normal"
                    if p.low_rows[self.edit_voice] is None
                    else "Custom Low Volume"
                )
                if low
                else "",
                13,
                FG,
            ),
            side="left",
        )
        if low:
            pack(btn(strip, "Follow Normal", self.follow_normal), side="right", padx=6)
        fields = p.setup_for(self.edit_voice, low=low)
        self.lock_button = pack(
            btn(
                strip,
                "Unlock EQ" if all(k in fields for k in EQ) else "Lock EQ",
                self.builder_lock,
                GOLD,
            ),
            side="right",
            padx=4,
        )
        self.cfields = {}
        if not n:
            self.lock_button.configure(state="disabled")
            pack(
                label(panel, "Choose a model from the list on the left.", 17, DIM),
                expand=True,
            )
        else:
            grid = pack(frame(panel), fill="both", expand=True, padx=10, pady=4)
            self.voice_grid(grid, fields, low)
        self.note(
            "Click or drag an amp to a voice. Lock EQ to retain it. Click a slider value to reset. "
            + (
                "Boost is unavailable here."
                if low or self.bank.small
                else "Boost is per voice."
            )
        )

    def voice_grid(self, grid, fields, low):
        for i, keys in enumerate(
            [
                (
                    "gain",
                    "bass",
                    "mid",
                    "treble",
                    "presence",
                    "vol",
                    "cab",
                    "top",
                    "cls",
                    "tube",
                ),
                (
                    "verb",
                    "enabled",
                    "mix",
                    "decay",
                    "delay",
                    "tone",
                    "boost",
                    "cap",
                    "phase",
                ),
            ]
        ):
            grid.columnconfigure(i, weight=1, uniform="grid")
            grid.rowconfigure(0, weight=1)
            pane = frame(grid)
            pane.grid(row=0, column=i, sticky="nsew", padx=6)
            pane.columnconfigure(1, weight=1)
            for r, k in enumerate(keys):
                if not self.session.can(k) or (low and k == "boost"):
                    continue
                f = m.F[k]
                v = fields.get(k, 64 if k in EQ else None)
                pane.rowconfigure(r, weight=1)
                label(pane, f.label, 13, GOLD if k in EQ else DIM).grid(
                    row=r, column=0, sticky="w", padx=(0, 6)
                )
                if f.choices:
                    w = combo(pane, ["Keep", *f.choices], 9)
                    w.current(0 if v is None else 1 + (int(v >= 64) if f.toggle else v))
                    w.bind("<MouseWheel>", lambda e: "break")
                    w.bind(
                        "<<ComboboxSelected>>",
                        lambda e, k=k, f=f: self.voice_field(
                            k,
                            None
                            if e.widget.current() == 0
                            else (127 if e.widget.current() > 1 else 0)
                            if f.toggle
                            else e.widget.current() - 1,
                        ),
                    )
                else:
                    w = frame(pane)
                    num = pack(
                        label(
                            w, "Keep" if v is None else str(v), 13, FG, True, width=4
                        ),
                        side="right",
                    )
                    scale = pack(
                        tk.Scale(
                            w,
                            from_=0,
                            to=127,
                            orient="horizontal",
                            showvalue=0,
                            highlightthickness=0,
                            bg=TEAL,
                            troughcolor=DEEP,
                            activebackground=GOLD,
                            bd=0,
                            sliderlength=13,
                            length=60,
                            width=13,
                        ),
                        fill="x",
                        side="left",
                        expand=True,
                    )
                    scale.set(v if v is not None else 64)
                    scale.bind(
                        "<ButtonRelease-1>",
                        lambda e, k=k, n=num: (
                            n.configure(text=str(e.widget.get())),
                            self.voice_field(k, e.widget.get()),
                        ),
                    )
                    scale.bind(
                        "<B1-Motion>",
                        lambda e, n=num: n.configure(text=str(e.widget.get())),
                    )

                    def reset(e, k=k, t=scale, n=num):
                        t.set(64)
                        n["text"] = "64" if k in EQ else "Keep"
                        self.voice_field(k, 64 if k in EQ else None)

                    num.configure(cursor="hand2")
                    num.bind("<Button-1>", reset)
                self.cfields[k] = w
                w.grid(row=r, column=1, sticky="ew")

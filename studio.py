from studio_widgets import *
from drag_ui import Drag, labels
from simple_ui import EQ, centered, bank_home, fresh_path
from live_panel import Panel
from auto_connect import AutoConnect
import sources_dt as sources


class Studio(AutoConnect, Drag, Panel):
    def __init__(self, root, role="live"):
        self.role = role
        self.title = {"builder": "DT CFW Builder", "live": "DT Live"}[role] + " 0.3.0"
        self.win = root
        root.title(self.title)
        root.geometry(
            "%dx%d"
            % (
                min(root.winfo_screenwidth() - 32, 1210),
                min(root.winfo_screenheight() - 72, 870),
            )
        )
        root.minsize(1020, 700)
        root.configure(bg=BG)
        root.option_add("*TCombobox*Listbox.font", font())
        st = ttk.Style()
        st.theme_use("clam")
        st.configure(
            "TCombobox",
            padding=5,
            arrowcolor=DIM,
            background=EDGE,
            bordercolor=EDGE,
            lightcolor=EDGE,
            darkcolor=EDGE,
        )
        st.map(
            "TCombobox",
            fieldbackground=[("readonly", DEEP)],
            foreground=[("readonly", FG)],
            selectbackground=[("readonly", DEEP)],
            selectforeground=[("readonly", TEAL)],
        )
        st.configure(
            "Treeview",
            background=DEEP,
            fieldbackground=DEEP,
            foreground=FG,
            font=font(14),
            rowheight=30,
            borderwidth=0,
        )
        st.configure(
            "Treeview.Heading",
            background=EDGE,
            foreground=DIM,
            font=font(13, True),
            relief="flat",
            padding=6,
        )
        st.map(
            "Treeview",
            background=[("selected", "#28534e")],
            foreground=[("selected", "#ffffff")],
        )
        st.map("Treeview.Heading", background=[("active", EDGE)])
        st.configure(
            "Vertical.TScrollbar", troughcolor=DEEP, background=EDGE, arrowcolor=FG
        )
        self.profile = None
        self.labelmode = 0
        self.scanning = False
        self.bank = None
        self.session = None
        self.plan = {}
        self.donors = {}
        self.idx = 0
        self.voice = 0
        self.edits = [{} for _ in range(8)]
        self.gedits = {}
        self.widgets = {}
        self.ready = False
        self.page = ""
        self.last = ""
        self.lastcheck = 0
        self.auto = False
        self.finder = None
        self.verify_pid = None
        self.follow_read = False
        self.header = pack(frame(root, DEEP), fill="x")
        pack(
            label(self.header, "  " + self.title, 21, GOLD, True),
            side="left",
            padx=16,
            pady=14,
        )
        self.nav = {}
        for view, name in [
            ("setup", "Amplifier"),
            ("allslots", "All 30 slots"),
            ("craft", "Build CFW"),
            ("live", "Live editor"),
        ]:
            if (
                role == "builder"
                and view in ("builder", "live")
                or role == "live"
                and view in ("builder", "craft")
            ):
                continue
            self.nav[view] = pack(
                btn(self.header, name, lambda v=view: self.show(v), DEEP),
                side="left",
                padx=4,
            )
        self.badge = pack(label(self.header, "", 14, TEAL, True), side="right", padx=18)
        self.status = pack(
            label(root, "", 13, DIM, padx=15, pady=7), side="bottom", fill="x"
        )
        self.body = pack(
            frame(root, BG), expand=True, fill="both", padx=19, pady=(14, 2)
        )
        root.report_callback_exception = lambda t, e, tb: self.error(e)
        root.protocol("WM_DELETE_WINDOW", self.exit)
        self.show("setup")
        root.after(40, self.poll)
        if role == "live" and self.start_enabled():
            root.after(100, self.start_detection)
        elif (
            role != "studio"
            and self.pid is not None
            and profiles.read(self.pid)
            and self.reopen["state"] == "normal"
        ):
            initial = self.pid
            root.after(
                80,
                lambda: (
                    self.open_profile(self.start_page())
                    if self.page == "setup" and self.pid == initial
                    else None
                ),
            )

    def start_page(self):
        return {"builder": "craft", "live": "live"}[self.role]

    def error(self, e):
        if self.session:
            self.session.armed = False
            self.eq_drag = None
            if self.ready and self.page == "live":
                self.redraw()
        msg.showerror("DT Studio", str(e) or type(e).__name__, parent=self.win)

    def exit(self):
        if self.scanning:
            return
        if self.changed() and not msg.askokcancel(
            "Close " + self.title,
            "Close this session? Unsaved local edits will be lost.",
        ):
            return
        self.stop_finder()
        if self.session:
            self.session.close()
        self.win.destroy()

    def note(self, text, color=DIM):
        self.status.configure(text=text, fg=color)

    def show(self, page):
        self.stop_finder()
        if not self.bank:
            page = "setup"
        if self.role == "live" and page in ("craft", "builder"):
            page = "live"
        if self.role == "builder" and page in ("builder", "live"):
            page = "craft"
        if self.project and self.bank.stock and self.page == "craft":
            self.plan = self.project.plan.copy()
            self.donors = self.project.donors
        if self.session:
            self.session.armed = False
        self.ready = False
        self.eq_drag = None
        for w in self.body.winfo_children():
            w.destroy()
        self.widgets = {}
        self.page = page
        for k, x in self.nav.items():
            x.configure(
                bg=EDGE if k == page else DEEP,
                fg=TEAL if k == page else DIM,
                state="normal" if self.bank or k == "setup" else "disabled",
            )
        self.badge["text"] = (
            self.bank.title + "   /   " + ("SAVED AMP" if self.known() else "FILE VIEW")
            if self.bank
            else "LOCAL   •   NO DEVICE REQUIRED"
        )
        getattr(self, page)()
        self.ready = True

    def setup(self):
        card = pack(frame(self.body), expand=True, ipadx=18, ipady=8)
        content = pack(frame(card), padx=25, pady=20, fill="x")
        pack(label(content, "DT SERIES     /     FIRMWARE 2.00", 13, TEAL, True))
        pack(label(content, "Choose your amplifier", 30, FG, True), pady=(4, 10))
        pack(
            label(
                content,
                "The product ID inside the file must match this selection.",
                15,
                DIM,
            )
        )
        row = pack(frame(content), fill="x", pady=16)
        self.products = []
        for idx in [4, 3, 2, 0, 1]:
            w = pack(
                btn(row, b.PRODUCTS[idx][0], lambda i=idx: self.pick(i)),
                side="left",
                padx=(0, 6),
            )
            self.products.append((idx, w))
        if self.role == "live":
            self.detection_controls(content)
        self.selection = pack(
            label(content, "", 14, GOLD, True, wraplength=665, justify="left"), fill="x"
        )
        pack(
            label(
                content,
                "DT25 has no 2×12 firmware profile. Select the chassis, regardless of the speaker cabinet.",
                13,
                DIM,
            ),
            pady=(4, 12),
        )
        row = pack(frame(content), fill="x")
        self.reopen = pack(
            btn(
                row,
                "Open saved amp",
                lambda: self.open_profile(self.start_page()),
                TEAL,
            ),
            side="left",
            padx=(0, 8),
        )
        self.local = pack(
            btn(row, "Open stock", self.local_stock), side="left", padx=(0, 8)
        )
        self.browse = pack(
            btn(row, "Browse for firmware…", self.browse_file), side="left"
        )

        self.rescan = pack(
            btn(row, "Check app folder", self.rescan_stock), side="left", padx=8
        )
        self.savedline = pack(
            label(content, "", 14, TEAL, True), fill="x", pady=(10, 0)
        )
        available = [i for i in range(5) if profiles.path(i).exists()]
        self.pick(
            self.bank.pid
            if self.bank
            else available[0]
            if len(available) == 1
            else None
        )
        pack(frame(content, EDGE, height=1), fill="x", pady=17)
        pack(label(content, "How names work", 16, FG, True))
        pack(
            label(
                content,
                "Put original firmware next to the app or in its Firmware folder. You can also browse for a file.\nUse the same file that is on your amp. Device identity cannot verify its contents.",
                14,
                DIM,
                justify="left",
            ),
            pady=5,
        )
        extra = pack(frame(content), fill="x", pady=(5, 0))
        if self.role == "builder":
            pack(btn(extra, "Choose source files…", self.first_sources), side="left")
        if self.role == "live" and self.bank and not self.known():
            pack(btn(extra, "Mark file installed…", self.mark, GOLD), side="left")
        if self.bank:
            pack(
                btn(extra, "Return to current bank", lambda: self.show("allslots")),
                side="right",
            )
        self.note(
            "Find my amp checks the connected DT and opens its saved file. Use Read A + B after changing amps."
            if self.role == "live"
            else "Local files only   /   Originals are never overwritten"
        )

    def pick(self, i):
        self.stop_finder()
        self.pid = i
        for k, w in self.products:
            w.configure(bg=GOLD if k == i else EDGE, fg=DARK if k == i else FG)
        path = sources.prefs(i)[0] if i is not None else None
        doc = profiles.read(i)
        self.reopen.configure(
            state="normal" if doc and "error" not in doc else "disabled"
        )
        self.savedline.configure(
            text=(
                "Saved amp   /   " + doc["name"][:60]
                if "error" not in doc
                else doc["name"]
            )
            if doc
            else "Choose the flashed file and mark it as installed to save the names."
        )
        self.local.configure(state="normal" if path else "disabled")
        self.browse.configure(state="normal" if i is not None else "disabled")
        self.rescan.configure(state="normal" if i is not None else "disabled")
        self.selection["text"] = (
            "Choose a product to continue"
            if i is None
            else (
                "Stock found   •   " + str(path)
                if path
                else "Expected   •   " + b.PRODUCTS[i][1]
            )
        )

    def known(self):
        return bool(
            self.bank and self.profile and self.profile.get("sha256") == self.bank.hash
        )

    def open_profile(self, page="live"):
        doc = profiles.read(self.pid)
        check(doc and "error" not in doc, "Reopen the installed VAF first.")
        if self.load(profiles.cached(doc), False):
            self.source = Path(doc["name"])
            if page == "allslots":
                self.idx = (self.saved_id(0) or 1) - 1
            self.show(page)

    def allslots(self):
        bar = pack(frame(self.body, BG), fill="x", pady=(0, 8))

        pack(label(bar, self.source.name[:49], 20, FG, True), side="left")
        pack(label(bar, "    Gold = changed from stock", 13, GOLD), side="left")
        self.alias_btn = pack(
            btn(bar, "Line 6 names", self.toggle_aliases), side="right", padx=7
        )
        self.explain = pack(label(self.body, "", 14, TEAL, True), fill="x", pady=(0, 8))
        self.detail = pack(
            label(self.body, "", 14, FG, True, padx=10, pady=7),
            side="bottom",
            fill="x",
            pady=(8, 0),
        )
        grid = pack(frame(self.body, BG), expand=True, fill="both")
        self.cells = {}
        for half in range(2):
            grid.columnconfigure(half, weight=1, uniform="side")
            grid.rowconfigure(0, weight=1)
            table = frame(grid)
            table.grid(
                row=0, column=half, sticky="nsew", padx=(half * 6, (1 - half) * 6)
            )
            for j, h in enumerate(
                ("Slot", "Normal  /  Pre", "Low Volume  /  Full", "Voice")
            ):
                table.columnconfigure(
                    j,
                    weight=(0, 1, 1, 0)[j],
                    minsize=(44, 0, 0, 86)[j],
                    uniform="names" if j in (1, 2) else "",
                )
                w = label(table, h, 13, DIM, True, padx=6, pady=6)
                w.configure(bg=EDGE)
                w.grid(row=0, column=j, sticky="nsew")
            for row in range(1, 16):
                n = half * 15 + row
                table.rowconfigure(row, weight=1, uniform="row")
                pre, full = self.bank.slots[n - 1], self.bank.slots[n + 29]
                vals = (f"{n:02}", catalog.short(pre), catalog.short(full), "")
                colors = (
                    DIM,
                    GOLD if pre.changed else FG,
                    GOLD if full.changed else FG,
                    TEAL,
                )
                self.cells[n] = []
                for j, val in enumerate(vals):
                    w = label(
                        table,
                        val,
                        13 if j in (0, 3) else 14,
                        colors[j],
                        j in (0, 3),
                        width=1,
                        padx=6,
                    )
                    w.configure(cursor="hand2")
                    w.grid(row=row, column=j, sticky="nsew")
                    w.bind("<Button-1>", lambda e, x=n: self.inspect_row(x))
                    self.cells[n].append(w)
        self.selected = self.idx % 30 + 1
        self.note(
            "Select a row for original names and assignments. Names come from this file. MIDI reports slot numbers only. Drafts are excluded."
        )
        self.refresh_grid()

    def toggle_aliases(self):
        official = self.alias_btn["text"] == "Line 6 names"
        self.alias_btn["text"] = "Amp names" if official else "Line 6 names"
        for n, row in self.cells.items():
            for j, i in [(1, n - 1), (2, n + 29)]:
                slot = self.bank.slots[i]
                row[j]["text"] = (
                    slot.name.removesuffix(" Pre") if official else catalog.short(slot)
                )

    def refresh_grid(self):
        if self.page != "allslots":
            return
        self.by_slot = {}
        unknown = []
        for i, row in enumerate(self.session.actual):
            value = row.get("model", self.saved_id(i))
            src = "MIDI" if "model" in row else "Saved"
            if value is None:
                continue
            name = m.voice(i)
            if not 1 <= value <= 30:
                unknown.append(name)
                continue
            self.by_slot.setdefault(value, []).append((name, src))
        for n, widgets in self.cells.items():
            names = [x for x, s in self.by_slot.get(n, [])]
            widgets[3]["text"] = (
                " · ".join(names) if len(names) < 3 else f"{len(names)} voices"
            )
        sources = sorted(
            set(src for pairs in self.by_slot.values() for _, src in pairs)
        )
        txt = (
            " + ".join(sources) + " assignments"
            if sources
            else "No assignments available"
        )
        if unknown:
            txt += "    /    Off or unlisted: " + ", ".join(unknown)
        self.explain["text"] = (
            ("Saved amp" if self.known() else "File preview")
            + "    /    "
            + txt
            + "    •    "
            + self.bank.hash[:12]
        )
        self.inspect_row(self.selected)

    def inspect_row(self, n):
        self.selected = n
        for k, widgets in self.cells.items():
            for w in widgets:
                w.configure(bg="#264641" if k == n else DEEP if k % 2 else P)
        self.idx = self.idx // 30 * 30 + n - 1
        voices = ", ".join(f"{x} ({s})" for x, s in self.by_slot.get(n, []))
        self.detail["text"] = (
            f"{n:02}    /    "
            + self.bank.slots[n - 1].name
            + "  ["
            + self.bank.slots[n - 1].origin
            + "]    /    "
            + self.bank.slots[n + 29].name
            + "  ["
            + self.bank.slots[n + 29].origin
            + "]      "
            + voices
        )

    def mark(self):
        check(
            self.bank.controller_ok
            and not self.plan
            and (not self.project or self.project.plan == self.project.start),
            "Only an existing file can be marked as installed. Clear any build plan first.",
        )
        if not msg.askokcancel(
            "Remember installed firmware",
            f"Have you installed {self.source.name} on this {self.bank.title}?\n\nThis saves a local copy for model names and resets the saved voice list. It does not flash the amp. MIDI cannot verify the installed bank.",
        ):
            return
        if Path(str(self.source) + ".dtbank.json").is_file():
            p = self.get_project()
            if p.named and p.base and p.plan == p.start and not p.dirty:
                p.adopt()
        self.profile = profiles.remember(self.bank, self.source.name)
        self.show("builder")

    def first_sources(self):
        check(self.pid is not None, "Choose your amplifier first.")
        if not self.bank or self.bank.pid != self.pid:
            path = sources.prefs(self.pid)[0] or fd.askopenfilename(
                title="Choose original DT firmware",
                filetypes=[("DT firmware", "*.vaf")],
            )
            if not path or not self.load(path):
                return
        else:
            self.show("craft")
        self.sources()

    def rescan_stock(self):
        path = sources.discover(self.pid, b.search_dirs()[:2])[0]
        if path:
            self.load(path)
        else:
            self.note(
                "Place "
                + b.PRODUCTS[self.pid][1]
                + " next to the app or in its Firmware folder, or choose Browse for firmware.",
                GOLD,
            )

    def local_stock(self):
        return self.load(sources.prefs(self.pid)[0])

    def browse_file(self):
        f = fd.askopenfilename(
            title="Select DT 2.00 bank",
            initialdir=str(b.app_dir()),
            filetypes=[("DT firmware", "*.vaf *.offline"), ("All files", "*")],
        )
        if f:
            self.load(Path(f))

    def load(self, path, display=True):
        self.stop_finder()
        self.follow_read = False
        self.verify_pid = None
        from workbench import Head50

        bank = (Head50 if self.pid == 2 else b.Bank)(b.checked_read(path), self.pid)
        if (
            self.bank
            and self.changed()
            and not msg.askokcancel(
                "Switch bank",
                "Discard local plan and voice edits? Save your session first if needed.",
            )
        ):
            return
        if self.session:
            self.session.close()
        self.profile = profiles.read(self.pid)
        self.labelmode = 0
        self.project = None
        try:
            labels(bank)
        except (ValueError, OSError, TypeError, AttributeError):
            msg.showwarning(
                "Model labels",
                "The user name file could not be read. Unknown models will retain their fingerprints.",
            )
        self.bank = bank
        self.source = Path(path)
        self.session = m.Session(self.pid)
        self.edits = [{} for _ in range(8)]
        self.gedits = {}
        self.plan = {}
        self.idx = 0
        self.voice = 0
        self.step = 0
        self.edit_voice = 0
        self.reset_live()
        self.donors = {}
        self.auto = False
        phf = b.find_file("P25-2.62.00.phf")
        if phf and bank.stock:
            try:
                self.donors = b.load_donors(bank, b.checked_read(phf))
            except ValueError:
                pass
        if display:
            self.show("builder")
        return True

    def toolbar(self):
        bar = pack(frame(self.body, BG), fill="x", pady=(0, 9))
        pack(btn(bar, "Save session", self.save), side="right")
        pack(btn(bar, "Open session", self.restore), side="right", padx=7)
        return bar

    def save(self):
        path = saveas(
            "DT Studio session",
            ".json",
            fresh_path(bank_home() / "Sessions", self.bank.title, ".json").name,
        )
        if not path:
            return
        doc = dict(
            format="DTS1",
            volume_view="low" if self.live_low else "normal",
            product=self.bank.pid,
            sha256=self.bank.hash,
            plan=self.plan,
            edits=[
                {
                    **{k: v for k, v in r.items() if k not in EQ},
                    **self.lock_row(self.live_low, i),
                }
                for i, r in enumerate(self.edits)
            ],
            globals=self.gedits,
            readback=self.session.actual,
            observed_global=self.session.globals,
        )
        write_new(path, json.dumps(doc, indent=2).encode())
        self.note(
            "Saved voice drafts, bank plan and observed values. No MIDI sent.", TEAL
        )

    def restore(self):
        path = fd.askopenfilename(filetypes=[("DT Studio sessions", "*.json")])
        if not path:
            return
        check(Path(path).stat().st_size < 100000, "Oversized session.")
        doc = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        check(
            doc.get("format") == "DTS1"
            and doc["product"] == self.bank.pid
            and doc["sha256"] == self.bank.hash,
            "Open the same firmware file used when saving.",
        )
        plan = {int(k): v for k, v in doc["plan"].items()}
        check(not plan, "Choose a Live session without a pending build plan.")
        edits = doc["edits"]
        globals_ = doc["globals"]
        check(
            isinstance(edits, list) and len(edits) == 8, "Expected eight voice drafts."
        )
        for j, row in enumerate(edits + [globals_]):
            check(
                isinstance(row, dict)
                and all(
                    self.session.can(k)
                    and (k in m.GLOBAL) == (j == 8)
                    and m.F[k].validate(v)
                    for k, v in row.items()
                ),
                "Invalid field in session",
            )
        if self.changed() and not msg.askokcancel(
            "Open session", "Replace local edits? No values will be sent."
        ):
            return
        self.plan = plan
        self.live_low = doc.get("volume_view") == "low"
        if self.live_low:
            check(
                all("boost" not in row for row in edits),
                "Low Volume does not support boost.",
            )
            self.low_drafts = edits
        else:
            self.normal_drafts = edits
        self.labelmode = 2 if self.live_low else 1
        for i, row in enumerate(edits):
            if any(k in row for k in EQ):
                self.eq_locks[i + 8 * int(self.live_low)] = centered(row)
        self.pending_eq = {}
        self.refresh_drafts()
        self.gedits = globals_
        self.show(self.page)
        self.note(
            "Local drafts restored. Observed values must be read from the amp again.",
            TEAL,
        )

    def live(self):
        s = self.session
        bar = self.toolbar()
        pack(label(bar, "MIDI", 14, TEAL, True), side="left", padx=(0, 10))
        self.inp = pack(combo(bar, [], 20), side="left")
        self.out = pack(combo(bar, [], 20), side="left", padx=5)
        self.refresh = pack(btn(bar, "Rescan", self.scan), side="left")
        self.connect = pack(btn(bar, "Connect", self.toggle, TEAL), side="left", padx=5)
        self.scan()
        top = pack(frame(self.body), fill="x")
        if not self.known():
            pack(btn(top, "Mark installed", self.mark, GOLD), side="right", padx=4)
        pack(btn(top, "Voice map", self.mapview), side="right", padx=(3, 0))
        self.read = pack(
            btn(top, "Read A + B", self.read_now), side="left", padx=8, pady=6
        )
        self.info = pack(label(top, "", 13, TEAL, True), side="left", padx=4)
        pack(btn(top, "Activity", self.monitor), side="right", padx=8)
        self.state = pack(label(top, "", 13, GOLD), side="right")
        row = pack(frame(self.body, BG), fill="x", pady=(8, 6))
        self.eq_controls(row)
        labels = pack(frame(self.body, BG), fill="x", pady=(1, 4))

        self.viewmode = combo(
            labels, ["Follow MIDI", "Normal names", "Low Volume names"], 18
        )
        self.viewmode.current(self.labelmode)
        self.viewmode.bind("<<ComboboxSelected>>", self.change_view)
        self.pair = pack(label(labels, "", 14, TEAL, True), side="left", padx=4)
        self.draft = pack(label(self.body, "", 13, DIM), fill="x", pady=(0, 6))
        bottom = pack(frame(self.body, BG), side="bottom", fill="x", pady=(6, 0))
        pack(btn(bottom, "Discard draft", self.discard), side="left")
        pack(btn(bottom, "Capture reading", self.capture), side="left", padx=5)
        pack(btn(bottom, "Load project", self.import_project), side="left")
        self.send_btn = pack(btn(bottom, "Send edits", self.send, TEAL), side="right")
        self.eq_read = pack(label(bottom, "", 13, TEAL, True), side="left", padx=12)

        grid = pack(frame(self.body, BG), expand=True, fill="both")
        for colnum, (section, keys) in enumerate(
            [
                (
                    "01   /   PREAMP",
                    [
                        "model",
                        "cab",
                        "gain",
                        "bass",
                        "mid",
                        "treble",
                        "presence",
                        "vol",
                    ],
                ),
                (
                    "02   /   POWER",
                    ["top", "cls", "tube", "boost", "cap", "phase", "lvm", "mic"],
                ),
                (
                    "03   /   REVERB",
                    ["verb", "enabled", "mix", "decay", "delay", "tone"],
                ),
            ]
        ):
            grid.columnconfigure(colnum, weight=1, uniform="pane")
            grid.rowconfigure(0, weight=1)
            pane = frame(grid)
            pane.grid(
                column=colnum,
                row=0,
                sticky="nsew",
                padx=(0 if colnum == 0 else 5, 0 if colnum == 2 else 5),
            )
            pane.columnconfigure(1, weight=1)
            label(pane, section, 13, GOLD, True).grid(
                row=0, column=0, columnspan=2, padx=12, pady=8, sticky="w"
            )
            r = 0
            for k in keys:
                f = m.F[k]
                if not s.can(k):
                    continue
                r += 1
                if k == "lvm":
                    label(pane, "GLOBAL   /   BOTH CHANNELS", 12, TEAL, True).grid(
                        row=r, column=0, columnspan=2, padx=11, pady=4, sticky="w"
                    )
                    r += 1
                pane.rowconfigure(r, weight=1)
                title = label(pane, f.label, 13, DIM)
                title.grid(row=r, column=0, padx=(10, 3), sticky="w")
                if f.choices:
                    w = combo(pane, f.choices, 10)
                    w.bind("<<ComboboxSelected>>", lambda e, key=k: self.choose(key))
                    w.bind("<MouseWheel>", lambda e: "break")
                    self.widgets[k] = (w, None, title)
                else:
                    w = frame(pane)
                    val = pack(label(w, "—", 14, FG, True, width=4), side="right")
                    scale = pack(
                        tk.Scale(
                            w,
                            from_=0,
                            to=127,
                            resolution=1,
                            orient="horizontal",
                            showvalue=False,
                            length=75,
                            sliderlength=15,
                            width=13,
                            bg=TEAL,
                            highlightthickness=0,
                            troughcolor=DEEP,
                            bd=0,
                            activebackground=GOLD,
                            relief="flat",
                            sliderrelief="flat",
                        ),
                        side="left",
                        expand=True,
                        fill="x",
                    )
                    scale.bind(
                        "<ButtonRelease-1>",
                        lambda e, key=k: self.change(key, e.widget.get()),
                    )
                    scale.bind(
                        "<KeyRelease>",
                        lambda e, key=k: (
                            self.change(key, e.widget.get())
                            if e.keysym
                            in ("Left", "Right", "Up", "Down", "Home", "End")
                            else None
                        ),
                    )
                    scale.bind(
                        "<B1-Motion>",
                        lambda e, v=val: v.configure(text=str(e.widget.get())),
                        add="+",
                    )
                    if k in EQ:
                        self.bind_eq(k, scale)
                    self.widgets[k] = (scale, val, title)
                w.grid(row=r, column=1, padx=(3, 10), sticky="ew")
        self.redraw()
        if self.profile and not self.known():
            self.connect.configure(state="disabled")
            self.note(
                "This file differs from the saved amp. Open the saved amp, or mark the new image installed after a successful external update.",
                GOLD,
            )
            return
        self.note(
            "Unlocked EQ resets to noon.  * = saved EQ.  Amp names use the opened file.  MIDI reports slot numbers only.  Globals affect both channels."
        )

    def scan(self):
        s = self.session
        ins, outs = m.ports()
        for num, (box, items) in enumerate([(self.inp, ins), (self.out, outs)]):
            box["values"] = items
            if s.tx:
                box.set(s.portnames[num])
            else:
                choices = [
                    j for j, t in enumerate(items) if "Microsoft GS Wavetable" not in t
                ]
                if len(choices) == 1:
                    box.current(choices[0])
                else:
                    box.set(
                        ("MIDI IN" if num == 0 else "MIDI OUT") + " • select"
                        if choices
                        else ("No MIDI input" if num == 0 else "No MIDI output")
                    )
            box["state"] = "disabled" if s.tx else "readonly"
        self.refresh["state"] = "disabled" if s.tx else "normal"
        self.connect["text"] = "Disconnect" if s.tx else "Connect"

    def toggle(self):
        s = self.session
        if s.tx:
            s.close()
            self.auto = self.follow_read = False
            self.verify_pid = None
        else:
            doc = profiles.read(self.bank.pid)
            check(
                not doc or doc.get("sha256") == self.bank.hash,
                "This file differs from the saved amp. Open the saved bank first.",
            )
            check(
                self.bank.controller_ok,
                "Unrecognized controller. Live writes are unavailable.",
            )
            i = self.inp.current()
            o = self.out.current()
            ins, outs = m.ports()
            check(
                i >= 0
                and o >= 0
                and i < len(ins)
                and o < len(outs)
                and ins[i] == self.inp.get()
                and outs[o] == self.out.get(),
                "Rescan and select the correct input and output.",
            )
            try:
                s.open(i, o)
            except Exception as e:
                raise RuntimeError(
                    "Adapter unavailable. Close Monkey, Central and other MIDI editors, then rescan.\n"
                    + str(e)
                ) from e
            self.auto = True
            self.verify_pid = None
        self.scan()
        self.redraw()

    def read_now(self):
        s = self.session
        check(s.tx, "Connect first.")
        check(not self.scanning, "Wait for the current operation to finish.")
        self.auto = True
        self.verify_pid = None
        self.follow_read = False
        s.identify()
        self.redraw()

    def switch(self, i):
        self.switch_mode(self.live_low, i)

    def recall(self):
        s = self.session
        check(
            s.match and not s.query, "Connect to the correct amp and wait for readback."
        )
        if msg.askokcancel(
            "Recall " + m.voice(self.voice),
            "This switches the amp to "
            + m.voice(self.voice)
            + ". Output level may change. Turn down the master before continuing.",
        ):
            s.select(self.voice)
            self.win.after(
                400,
                lambda: (
                    s.sync()
                    if self.session is s
                    and s.match
                    and self.page == "live"
                    and not s.query
                    else None
                ),
            )
            self.redraw()

    def arm(self):
        s = self.session
        if not s.armed:
            check(
                self.known(),
                "Mark the matching firmware installed before writing to the amp.",
            )
            check(
                "lvm" not in s.globals or (s.globals["lvm"] >= 64) == self.live_low,
                "Select the row matching the physical volume mode.",
            )
        if s.armed:
            s.armed = False
        else:
            check(
                s.match
                and not s.query
                and s.active == self.voice // 4
                and s.voices[self.voice // 4] == self.voice % 4,
                "Recall this voice and confirm MIDI readback first.",
            )
            if not msg.askokcancel(
                "Enable live control",
                "Changes to "
                + m.voice(self.voice)
                + " persist on the amp. Globals affect both channels. Check that the physical volume mode matches this row. Turn down the master. Existing drafts are not sent automatically.",
            ):
                return
            s.poll()
            s.arm(self.voice)
        self.note(
            "Live edits enabled. Adjust a control to send it. Read A + B verifies the amp and turns live edits off."
            if s.armed
            else "Live edits off. Sliders now edit the local draft.",
            TEAL if s.armed else GOLD,
        )
        self.redraw()

    def choose(self, k):
        idx = self.widgets[k][0].current()
        if idx >= 0:
            self.change(k, (127 if idx else 0) if m.F[k].toggle else idx)

    def change(self, k, v):
        if not self.ready:
            return
        s = self.session
        if k in EQ:
            self.pending_eq[k] = v
        elif k in m.GLOBAL:
            self.gedits[k] = v
        else:
            check(
                not (self.live_low and k == "boost"),
                "Boost is unavailable in Low Volume.",
            )
            self.replace_draft(self.voice, {**self.edits[self.voice], k: v})
        if s.armed:
            s.poll()
            check(
                s.armed
                and (
                    "lvm" not in s.globals or (s.globals["lvm"] >= 64) == self.live_low
                ),
                "The amp selection changed. Read A + B before editing.",
            )
            s.write(self.voice, k, v)
            self.note(
                "Sent "
                + m.F[k].label
                + " "
                + str(v)
                + "   /   "
                + ("Global" if k in m.GLOBAL else m.voice(self.voice))
                + "   /   Read A + B to verify.",
                TEAL,
            )
        self.redraw()

    def capture(self):
        s = self.session
        s.armed = False
        row = s.actual[self.voice]
        check(row, "No values observed for this voice yet.")
        if self.edits[self.voice] and not msg.askokcancel(
            "Capture reading",
            "Replace the current local draft with the last observed values?",
        ):
            return
        self.replace_draft(self.voice, row.copy())
        self.pending_eq = centered(row)
        self.redraw()

    def discard(self):
        self.session.armed = False
        if msg.askokcancel(
            "Clear local draft",
            "Clear this voice draft and any global edits? This does not undo values already sent.",
        ):
            self.replace_draft(self.voice, {})
            self.pending_eq = {}
            self.gedits = {}
        self.redraw()

    def send(self):
        s = self.session
        check(s.armed, "Enable live edits on the matching voice first.")
        values = {
            k: v
            for k, v in {**self.edits[self.voice], **self.gedits}.items()
            if k not in EQ
        }
        values.update(self.lock_row(self.live_low, self.voice))
        values.update(self.pending_eq)
        if self.live_low:
            values.pop("boost", None)
        check(values, "No staged changes.")

        def describe(k, v):
            f = m.F[k]
            if k == "model":
                return self.display_model(v, 0) + " / " + self.display_model(v, 1)
            return f.choices[int(v >= 64) if f.toggle else v] if f.choices else str(v)

        names = [m.F[k].label + " = " + describe(k, v) for k, v in values.items()]
        if not msg.askokcancel(
            "Send to " + m.voice(self.voice),
            "Confirm this file matches the installed firmware. No parameter names can be verified via MIDI.\n\n"
            + "\n".join(names)
            + "\n\nOnly listed fields will be sent. Global fields affect both channels.",
        ):
            return
        todo = [(k, values[k]) for k in m.F if k in values]
        idx = self.voice
        try:
            for k, v in todo:
                s.poll()
                s.write(idx, k, v)
                time.sleep(0.055 if k != "model" else 0.22)
            self.note(
                f"Sent {len(todo)} fields to {m.voice(idx)}. Check observed values before clearing the draft.",
                TEAL,
            )
        finally:
            s.armed = False
            if s.match:
                s.sync()
            self.redraw()

    def change_view(self, e=None):
        self.switch_mode(self.viewmode.current() == 2, self.voice)

    def saved_id(self, i):
        return self.profile["ids"][i] if self.known() else None

    def display_model(self, n, low):
        if n is None:
            return "—"
        if n == 0:
            return "00  None"
        slot = self.bank.slots[n - 1 + 30 * low]
        name = slot.name
        name = name.replace("Mahadeva", "Mahadeva (Shiva)").replace(
            "Bomber Uber", "Bomber Uber (Bogner)"
        )
        return (
            f"{n:02}  "
            + name
            + ("   [" + slot.origin + "]" if slot.origin != "DT" else "")
        )

    def redraw(self):
        if self.page != "live":
            return
        s = self.session
        live_low = (
            s.globals.get("lvm", 0) >= 64
            if self.labelmode == 0
            else self.labelmode == 2
        )
        showlow = (
            live_low
            if self.labelmode
            else self.gedits.get("lvm", s.globals.get("lvm", 0)) >= 64
        )
        if s.armed and "lvm" in s.globals and (s.globals["lvm"] >= 64) != self.live_low:
            s.armed = False
        self.arm_btn.configure(
            text="Lock output" if s.armed else "Enable live edits",
            bg=RED if s.armed else GOLD,
            fg=DARK,
            state="normal" if s.match and not s.query else "disabled",
        )
        self.read["state"] = (
            "normal" if s.tx and not s.query and not s.wait_until else "disabled"
        )
        self.send_btn["state"] = "normal" if s.armed else "disabled"
        active = "—" if s.active is None else "AB"[s.active]
        self.info["text"] = (
            "Connected  •  A + B read"
            if s.match
            and not s.query
            and None not in s.voices
            and all("model" in row for row in s.current)
            else s.diag[:44]
        )
        self.read["text"] = "Read A + B" if s.match else "Find amp"
        lines = []
        for a in (0, 1):
            v = s.voices[a]
            lines.append(
                (
                    "AB"[a]
                    + " "
                    + (m.ROMAN[v] if v != None else "?")
                    + "  ·  "
                    + self.display_model(
                        s.current[a].get("model"), s.globals.get("lvm", 0) >= 64
                    )
                )[:31]
            )
        self.state["text"] = (
            "    /    ".join(lines)
            if "lvm" in s.globals
            else "MIDI slots   "
            + "    ".join(
                "AB"[a] + " " + str(s.current[a].get("model", "—")) for a in (0, 1)
            )
        )
        self.paint_voices()
        values = {
            **s.actual[self.voice],
            **s.globals,
            **self.edits[self.voice],
            **self.gedits,
        }
        values.update(self.displayed_eq())
        if "boost" in self.widgets:
            self.widgets["boost"][0]["state"] = (
                "disabled" if self.live_low else "readonly"
            )
        n = values.get("model")
        origin = "Draft" if "model" in self.edits[self.voice] else "MIDI"
        if n is None:
            n = self.saved_id(self.voice)
            origin = "Last read"
        if n is not None:
            self.pair.configure(
                text=f"{m.voice(self.voice)}  ·  {origin}    /    Normal  {self.display_model(n, 0)}    •    Low  {self.display_model(n, 1)}"
            )
        else:
            self.pair.configure(
                text="Read A + B or select a draft model. Names only, no MIDI mode change."
            )
        mode = (
            ("Low Volume" if showlow else "Normal")
            + ("   /   Amp mode " if s.armed else " draft   /   Amp mode ")
            + (
                "unknown"
                if "lvm" not in s.globals
                else "Low Volume"
                if s.globals["lvm"] >= 64
                else "Normal"
            )
        )
        if self.live_low and self.low_drafts[self.voice] is None:
            mode += "   /   Follows Normal"
        target = m.voice(self.voice)
        if s.active is not None and s.voices[s.active] is not None:
            active = m.voice(4 * s.active + s.voices[s.active])
        if s.armed:
            hint = f"LIVE   •   {target}   •   Moving a slider sends MIDI"
        elif not s.tx:
            hint = "OFFLINE   •   Click Connect to control the amp"
        elif s.wait_until or s.query:
            hint = "READING   •   Output locked"
        elif not s.match or s.block:
            hint = "LOCKED   •   Check amp and MIDI ports"
        elif not self.known():
            hint = "DRAFT   •   Verify the installed file first"
        elif active != target:
            hint = (
                f"DRAFT   •   Amp on {active}   •   Recall {target} or select {active}"
            )
        elif "lvm" in s.globals and (s.globals["lvm"] >= 64) != self.live_low:
            hint = "DRAFT   •   Choose the row matching the amp mode"
        else:
            hint = f"DRAFT   •   Click Enable live edits to control {target}"
        self.draft.configure(
            text=f"{hint}    /    {self.source.name[:35]}    /    {mode}",
            fg=TEAL if s.armed else GOLD,
        )
        self.eq_read["text"] = (
            "Last read "
            + target
            + "   B / M / T / P    "
            + " / ".join(str(s.actual[self.voice].get(k, "—")) for k in EQ)
        )
        for k, (w, val, title) in self.widgets.items():
            f = m.F[k]
            x = values.get(k)
            title["fg"] = (
                GOLD
                if k in self.pending_eq
                or k in self.edits[self.voice]
                or k in self.gedits
                else DIM
            )
            if self.eq_drag and self.eq_drag["widget"] is w:
                continue
            if val is not None:
                if w.get() != (x or 0):
                    w.set(x or 0)
                val["text"] = str(x) if x is not None else "—"
            else:
                if k == "model":
                    w["values"] = [
                        self.display_model(num, showlow) for num in range(31)
                    ]
                    if x is None and n is not None:
                        w.set(self.display_model(n, showlow))
                        continue
                if x is None:
                    w.set("—")
                else:
                    w.current(int(x >= 64) if f.toggle else x)

    def mapview(self):
        self.session.armed = False
        self.redraw()
        win = tk.Toplevel(self.win, bg=BG)
        win.title("DT Studio   /   Observed voice assignments")
        pack(label(win, "Voice map", 22, FG, True), anchor="w", padx=20, pady=(14, 4))
        pack(
            label(
                win,
                "Saved = last known slot. MIDI = read in this connection. The file supplies both model names.",
                14,
                DIM,
            ),
            padx=20,
            pady=6,
            anchor="w",
        )
        table = pack(
            ttk.Treeview(
                win,
                show="headings",
                height=8,
                columns=("voice", "id", "pre", "full", "draft"),
            ),
            padx=20,
            pady=8,
        )
        for key, text, width in [
            ("voice", "Voice", 72),
            ("id", "Source · slot", 110),
            ("pre", "Normal · file", 203),
            ("full", "Low volume · file", 203),
            ("draft", "Draft slot", 93),
        ]:
            table.heading(key, text=text, anchor="w")
            table.column(key, width=width, anchor="w")
        pack(
            label(
                win,
                "File labels assume the amp runs "
                + self.source.name[:46]
                + ". Unknown assignments stay blank.",
                13,
                GOLD,
            ),
            padx=20,
            pady=(0, 15),
            anchor="w",
        )
        session = self.session
        row = pack(frame(win, BG), fill="x", padx=20, pady=(0, 18))
        status = pack(
            label(row, "Manual readings work without a scan.", 13, DIM), side="left"
        )

        def start_scan():
            check(
                session is self.session
                and session.match
                and not session.query
                and not self.scanning,
                "Connect and finish Read A + B first.",
            )
            if not msg.askokcancel(
                "Read all eight assignments",
                "This recalls every voice on the amplifier. Volume can jump and relays may click. Put the amp in standby with Master down. Leave the controls alone during the scan. It will return to your starting selection if all reads succeed. Continue?",
                parent=win,
            ):
                return
            session.armed = False
            self.scanning = True
            button.configure(state="disabled")
            win.grab_set()
            iterator = scan_voices(session)

            def finish(text, color):
                self.scanning = False
                session.armed = False
                win.grab_release()
                button.configure(state="normal")
                status.configure(text=text, fg=color)
                self.redraw()

            def step():
                try:
                    check(session is self.session, "Device changed.")
                    delay, text = next(iterator)
                    if text:
                        status.configure(text=text, fg=GOLD)
                    win.after(delay, step)
                except StopIteration:
                    finish("Eight assignments read. Starting selection verified.", TEAL)
                except Exception as e:
                    finish("Scan stopped. Check the front panel before playing.", RED)
                    msg.showerror("Voice scan stopped", str(e), parent=win)

            step()

        win.protocol(
            "WM_DELETE_WINDOW", lambda: None if self.scanning else win.destroy()
        )
        button = pack(btn(row, "Scan all 8 on amp…", start_scan, GOLD), side="right")

        def draw():
            if not win.winfo_exists():
                return
            if session is not self.session:
                win.destroy()
                return
            for j in range(8):
                n = session.actual[j].get("model")
                origin = "MIDI" if n is not None else "Saved"
                if n is None:
                    n = self.saved_id(j)
                row = (
                    m.voice(j),
                    f"{origin} · {n}" if n is not None else "—",
                    self.display_model(n, 0),
                    self.display_model(n, 1),
                    self.edits[j].get("model", "—"),
                )
                if table.exists(str(j)):
                    table.item(str(j), values=row)
                else:
                    table.insert("", "end", iid=str(j), values=row)
            win.after(275, draw)

        draw()

    def monitor(self):
        win = tk.Toplevel(self.win)
        win.title("MIDI activity • most recent events")
        t = tk.Text(win, width=65, height=28, bg=DEEP, fg=TEAL, font=("Consolas", 11))
        t.pack()

        def update():
            if win.winfo_exists():
                t.configure(state="normal")
                t.delete("1.0", "end")
                t.insert("end", "\n".join(self.session.messages))
                t.see("end")
                t.configure(state="disabled")
                win.after(500, update)

        update()

    def poll(self):
        s = self.session
        try:
            if self.finder:
                self.poll_finder()
                return
            if s and s.tx:
                s.poll()
                if self.auto and not s.wait_until:
                    if not s.match:
                        self.finish_detection(s)
                        return
                    self.auto = False
                    self.verify_pid = None
                    self.follow_read = True
                    self.read_retries = 1
                    s.sync()
                if self.follow_read and not s.query:
                    self.follow_current(s)
                if time.monotonic() - self.lastcheck > 2:
                    self.lastcheck = time.monotonic()
                    lists = m.ports()
                    if not all(p in lists[k] for k, p in enumerate(s.portnames)):
                        raise RuntimeError("MIDI adapter disconnected.")
                key = (s.counter, s.diag, s.armed, s.match, len(s.query), s.wait_until)
                if key != self.last:
                    self.last = key
                    if (
                        s.match
                        and not s.query
                        and self.known()
                        and any(
                            "model" in r and self.saved_id(i) != r["model"]
                            for i, r in enumerate(s.actual)
                        )
                    ):
                        new = profiles.update_ids(self.bank, s.actual)
                        if new:
                            self.profile = new
                    self.redraw()
                    self.refresh_grid()
        except Exception as e:
            self.stop_finder()
            if self.session:
                self.session.close()
            self.auto = self.follow_read = False
            if self.page == "live":
                self.scan()
                self.redraw()
            self.note("Disconnected • " + str(e)[:110], RED)
        finally:
            self.win.after(35, self.poll)


def run(role):
    if sys.platform == "win32":
        ctypes.windll.user32.SetProcessDPIAware()
    root = Tk()
    app = Studio(root, role)
    root.mainloop()


if __name__ == "__main__":
    run("live")

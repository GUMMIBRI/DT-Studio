"""Drag a source model onto a target. All changes remain local."""

from studio_widgets import *
from workbench import labels
from simple_ui import Simple, bank_home, EQ, no_boost
from tkinter import simpledialog


def table(panel, columns):
    area = pack(frame(panel), fill="both", expand=True)
    t = ttk.Treeview(
        area,
        columns=[k for k, w in columns],
        show="headings",
        selectmode="browse",
        height=3,
    )
    for k, w in columns:
        t.heading(k, text=k, anchor="w")
        t.column(k, width=abs(w), stretch=w > 0, minwidth=32, anchor="w")
    t.tag_configure("ok", foreground=TEAL)
    t.tag_configure("no", foreground="#94a0b0")
    t.tag_configure("new", foreground=GOLD)
    sc = pack(ttk.Scrollbar(area, command=t.yview), side="right", fill="y")
    t.configure(yscrollcommand=sc.set)
    pack(t, expand=True, fill="both")
    return t


def hook(source, target, drop, note, fit=None):
    drag = []

    def press(e):
        drag.clear()
        key = source.identify_row(e.y)
        if key:
            drag.extend([key, e.x_root, e.y_root])

    def over(e):
        x = e.x_root - target.winfo_rootx()
        y = e.y_root - target.winfo_rooty()
        if 0 <= x < target.winfo_width() and 0 <= y < target.winfo_height():
            if y < 35:
                target.yview_scroll(-1, "units")
            if y > target.winfo_height() - 15:
                target.yview_scroll(1, "units")
            return target.identify_row(y)

    def move(e):
        if not drag:
            return
        source.configure(cursor="hand2")
        dest = over(e)
        if dest and fit:
            why = fit(int(dest), drag[0])
            note(why or "Release to replace this model", RED if why else TEAL)
            target.selection_set(dest)
        return "break"

    def end(e):
        source.configure(cursor="")
        if not drag:
            return
        key, x, y = drag
        drag.clear()
        dest = over(e)
        if dest:
            drop(int(dest), key)
        return "break"

    source.bind("<ButtonPress-1>", press)
    source.bind("<B1-Motion>", move)
    source.bind("<ButtonRelease-1>", end)
    source.bind(
        "<Double-1>",
        lambda e: (
            drop(int(target.selection()[0]), source.identify_row(e.y))
            if target.selection() and source.identify_row(e.y)
            else None
        ),
    )


class Drag(Simple):
    project = None

    def changed(self):
        return (
            (self.plan and not self.project)
            or any(self.edits)
            or any(getattr(self, "normal_drafts", []))
            or any(getattr(self, "low_drafts", []))
            or self.gedits
            or getattr(self, "pending_eq", None)
            or (self.project and self.project.dirty)
        )

    def models_page(self):
        p = self.project
        self.csource = None
        self.which = 0
        top = pack(frame(self.body, BG), fill="x", pady=(0, 8))
        self.cmode = []
        for i, title in enumerate(["Normal", "Low Volume"]):
            self.cmode.append(
                pack(
                    btn(top, title, lambda j=i: self.cmode_set(j)),
                    side="left",
                    padx=(0, 5),
                )
            )
        self.ccount = pack(label(top, "", 13, TEAL, True), side="left", padx=5)
        pack(
            btn(top, "Next   →   Normal voices", lambda: self.stage_page(1), TEAL),
            side="right",
        )
        pack(btn(top, "Compare files", self.compare_sources), side="right", padx=8)
        area = pack(frame(self.body, BG), fill="both", expand=True)
        area.rowconfigure(0, weight=1)
        pages = []
        for i, w in enumerate((41, 59)):
            area.columnconfigure(i, weight=w, uniform="p")
            pane = frame(area)
            pane.grid(
                row=0,
                column=i,
                sticky="nsew",
                padx=(0 if i == 0 else 5, 0 if i == 2 else 5),
            )
            pages.append(pane)
        left, mid = pages
        tabs = pack(frame(left), fill="x", padx=6, pady=4)
        self.sources_tab = []
        for i, title in enumerate(["All", "DT", "HD", "POD Farm", "Firehawk"]):
            self.sources_tab.append(
                pack(
                    btn(tabs, title, lambda n=i: self.tab(n), TEAL if i == 0 else EDGE),
                    side="left",
                    expand=True,
                    fill="x",
                    padx=2,
                )
            )
            self.sources_tab[-1].configure(padx=5)
        self.kind = 0
        bar = pack(frame(left), fill="x", padx=8, pady=(1, 8))
        pack(label(bar, "Search", 13, DIM), side="left", padx=(0, 6))
        self.search = pack(
            tk.Entry(
                bar,
                bg=DEEP,
                insertbackground=FG,
                fg=FG,
                relief="flat",
                font=font(),
                width=8,
            ),
            side="left",
            expand=True,
            fill="both",
            ipadx=5,
        )
        self.search.bind("<KeyRelease>", lambda e: self.library())
        self.filter = pack(
            combo(bar, ["Show all", "Fits slot"], 9), side="right", padx=(4, 0)
        )
        self.filter.current(0)
        self.filter.bind("<<ComboboxSelected>>", lambda e: self.library())
        self.library_tree = table(left, [("Model", 150), ("From", -78), ("Fit", -78)])
        self.library_tree.bind("<<TreeviewSelect>>", self.pick_source)
        self.hint = pack(
            label(left, "", 13, DIM, justify="left", wraplength=350),
            fill="x",
            padx=9,
            pady=(5, 0),
        )
        self.place_button = pack(
            btn(left, "Place in selected slot", self.place_selected),
            fill="x",
            padx=8,
            pady=7,
        )
        pack(
            label(mid, "02    Firmware slots", 18, FG, True),
            anchor="w",
            padx=10,
            pady=(8, 3),
        )
        self.pairline = pack(label(mid, "", 13, DIM), fill="x", padx=10, pady=(4, 14))
        self.dest = table(
            mid, [("Slot", -48), ("Normal", 150), ("Low Volume", 150), ("Voice", -80)]
        )
        self.dest.bind("<<TreeviewSelect>>", self.pick_dest)
        bar = pack(frame(mid), fill="x", padx=8, pady=7)
        pack(btn(bar, "Restore stock", lambda: self.drop(self.idx, None)), side="left")
        pack(btn(bar, "Low Volume voices →", lambda: self.stage_page(2)), side="right")
        hook(self.library_tree, self.dest, self.drop, self.note, self.reason_for)
        self.refresh_craft()
        self.note(
            p.problem
            or self.path_warning
            or "Select a slot and double-click an amp, or drag it onto a slot. Gold marks edits. Name only means no usable model data.",
            GOLD if p.problem else DIM,
        )

    def compare_sources(self):
        import model_check as mc

        _, _, farm, tmf = self.source_paths
        if not tmf:
            self.note("Choose Firehawk or AMPLIFi in the last row of Sources.", GOLD)
            self.sources()
            return
        try:
            rows = mc.compare(tmf, farm)
        except (OSError, ValueError) as exc:
            msg.showerror("Check your model sources", str(exc), parent=self.win)
            return
        win = tk.Toplevel(self.win, bg=BG)
        win.title("DT Studio  /  Compare model files")
        win.transient(self.win)
        win.geometry(f"850x{min(690, win.winfo_screenheight() - 95)}")
        win.minsize(795, 530)
        win.bind("<Escape>", lambda e: win.destroy())
        shell = pack(frame(win, BG), fill="both", expand=True, padx=18, pady=14)
        top = pack(frame(shell, BG), fill="x")
        pack(label(top, "Firehawk  /  POD Farm", 21, FG, True), side="left")

        def choose():
            win.destroy()
            self.sources()

        pack(btn(top, "Close", win.destroy), side="right")
        pack(btn(top, "Choose sources…", choose), side="right", padx=8)
        found = sum(bool(matches) for _, matches in rows.values())
        info = (
            f"Found {found} of {len(rows)} matching names in POD Farm resources."
            if farm
            else "Add your POD Farm folder in Sources to compare files."
        )
        pack(
            label(
                shell,
                info + "   No MIDI or firmware writes.",
                14,
                TEAL if farm else GOLD,
            ),
            fill="x",
            pady=(6, 10),
        )
        pack(
            label(
                shell,
                "File sizes are in bytes. A size estimate cannot confirm that a model will run on the amp.",
                13,
                DIM,
            ),
            side="bottom",
            fill="x",
            pady=(9, 0),
        )
        detail = pack(frame(shell), side="bottom", fill="x", pady=(10, 0))
        header = pack(label(detail, "", 16, GOLD, True), fill="x", padx=12, pady=(9, 2))
        desc = pack(
            label(detail, "", 14, FG, justify="left", wraplength=730),
            fill="x",
            padx=12,
            pady=(0, 10),
        )
        source = next(iter(rows.values()))[0].source
        grid = table(
            shell,
            [
                ("Model", 245),
                (source, -110),
                ("POD Farm", -96),
                ("HD estimate", -110),
                ("Curves found", -118),
            ],
        )
        for key, (e, matches) in rows.items():
            sizes = sorted({m.size for m in matches})
            sizes_text = (
                " / ".join(f"{s:,}" for s in sizes) if len(sizes) <= 1 else "Varies"
            )
            best = max((m.hits for m in matches), default=0)
            score = f"{best} of {matches[0].tested}" if matches else "—"
            grid.insert(
                "",
                "end",
                iid=key,
                values=(
                    e.label,
                    f"{e.size:,}",
                    sizes_text or "—",
                    f"{mc.estimate(e):,}",
                    score,
                ),
            )

        def select(event=None):
            if not grid.selection():
                return
            key = grid.selection()[0]
            e, matches = rows[key]
            header.configure(text=mc.NAMES[key] + "    /    Inspection only")
            line = f"{e.settings} stage settings  ·  {e.curves} curves  ·  {e.points} points"
            if self.project.base:
                maximum = max(x.size for x in self.project.base.slots[:30])
                line += f"  ·  Largest stock preamp on this DT is {maximum:,} bytes."
            status = (
                "No matching POD Farm resource found."
                if farm
                else "POD Farm is not selected."
            )
            if matches:
                status = (
                    "Complete record found."
                    if any(m.complete for m in matches)
                    else "No complete record found."
                )
                status += f"  Checked {len(matches)} package{'s' if len(matches) != 1 else ''}. Curve count shows the best single match."
            desc.configure(
                text=line
                + "\n"
                + status
                + "\nHD estimate covers settings and curves only. Processing and routing still need verification."
            )

        grid.bind("<<TreeviewSelect>>", select)
        picked = (self.csource or "").removeprefix("tmf:")
        if picked.startswith("farm:"):
            title = self.farm_names.get(int(picked[5:]))
            picked = next((k for k, v in mc.NAMES.items() if v == title), None)
        key = picked if picked in rows else next(iter(rows))
        grid.selection_set(key)
        select()
        win.update_idletasks()
        grid.see(key)
        grid.focus_set()
        return win

    def cmode_set(self, mode):
        self.idx = self.idx % 30 + mode * 30
        self.csource = None
        self.refresh_craft()

    def tab(self, i):
        self.kind = i
        self.search.delete(0, "end")
        self.csource = None
        for j, w in enumerate(self.sources_tab):
            w.configure(bg=TEAL if i == j else EDGE, fg=DARK if i == j else FG)
        self.filter.current(0)
        self.filter.configure(state="disabled" if i in (3, 4) else "readonly")
        self.library()
        self.library_tree.yview_moveto(0)
        self.note(
            [
                "All detected sources",
                "DT original models",
                "P25 is required for HD imports.",
                "POD Farm names only. These resources have no verified DT audio conversion.",
                "Firehawk and AMPLIFi records are for inspection. DT audio conversion is still in development.",
            ][i]
        )

    def pick_dest(self, e=None):
        if self.page != "craft" or not self.dest.selection():
            return
        idx = int(self.dest.selection()[0])
        if idx != self.idx:
            self.idx = idx
            self.refresh_craft(False)

    def reason_for(self, j, code):
        if code.startswith("tmf:"):
            return "Inspection only. This model cannot be written to a DT bank."
        if code.startswith("farm:"):
            return "POD Farm catalog only. No verified DT audio conversion."
        if code.startswith("catalog:"):
            return "HD catalog only. Select the original P25 2.62 file under Sources."
        try:
            self.project.propose(j, code)
            return ""
        except ValueError as e:
            return str(e)

    def pick_source(self, e=None):
        if self.page != "craft" or not self.library_tree.selection():
            return
        key = self.csource = self.library_tree.selection()[0]
        self.update_action(key)
        why = self.reason_for(self.idx, key)
        if key.startswith("tmf:"):
            self.note(why, GOLD)
            return
        self.note(
            why
            or "Drag onto a compatible row, double-click, or choose Place in selected slot.",
            RED if why else TEAL,
        )

    def update_action(self, key=None):
        self.place_button.configure(
            text="Place in selected slot", state="normal", command=self.place_selected
        )
        hint = "Click a model to check it. Drag a compatible model onto a slot."
        if key and key.startswith("tmf:"):
            item = self.tmf_entries[key[4:]]
            hint = f"{item.label}\n{item.source}  ·  {item.size:,} bytes\n{item.settings} settings  ·  {item.curves} curves  ·  {item.points} points"
            if item.stock and self.project.base:
                self.place_button.configure(
                    text=f"Show DT original in slot {item.stock:02}",
                    command=lambda: self.locate_original(item.stock),
                )
            else:
                self.place_button.configure(
                    text="Inspect only  ·  DT conversion pending", state="disabled"
                )
        elif self.kind == 4:
            if not self.tmf_entries:
                hint = "Choose a Firehawk or AMPLIFi .tmf file to see the models it contains."
                self.place_button.configure(
                    text="Browse for firmware…", command=self.sources
                )
            else:
                hint = "Select a model for details. Firehawk audio cannot be installed on a DT yet."
                self.place_button.configure(
                    text="Change firmware source…", command=self.sources
                )
        elif key and self.reason_for(self.idx, key):
            self.place_button.configure(
                text="Unavailable for this slot", state="disabled"
            )
            hint = self.reason_for(self.idx, key)
        self.hint.configure(text=hint)

    def locate_original(self, slot):
        self.tab(1)
        key = f"slot:{slot - 1 + 30 * (self.idx // 30)}"
        if self.library_tree.exists(key):
            self.library_tree.selection_set(key)
            self.library_tree.see(key)
            self.pick_source()

    def place_selected(self):
        if self.library_tree.selection():
            self.drop(self.idx, self.library_tree.selection()[0])
        else:
            self.note("Select a library model first.", GOLD)

    def library(self):
        p = self.project
        t = self.library_tree
        old = t.yview()[0]
        t.delete(*t.get_children())
        mode = self.idx // 30
        query = self.search.get().casefold().strip()
        kind = self.filter.get()
        entries = []
        if self.kind in (0, 1) and p.base:
            entries.extend(
                (f"slot:{i}", s, "DT")
                for i, s in enumerate(p.base.slots)
                if i // 30 == mode
            )
        if self.kind in (0, 2) and p.base:
            existing = {s.key for s in p.base.slots}
            entries.extend(
                (f"hd:{i}", d, "HD")
                for i, d in p.donors.items()
                if d.pre == (mode == 0) and (self.kind == 2 or d.key not in existing)
            )
        for code, item, origin in sorted(
            entries, key=lambda r: (r[2] == "DT", r[1].name)
        ):
            name = (
                item.name.removesuffix(" Pre")
                .replace("Mahadeva", "Mahadeva · Shiva")
                .replace("Treadplate", "Treadplate · Recto")
            )
            if query not in (name + " " + catalog.short(item)).casefold():
                continue
            why = self.reason_for(self.idx, code)
            if why and kind == "Fits slot":
                continue
            group = (
                self.idx in p.base.group
                and code == f"hd:{p.base.group[self.idx]}"
                and p.pid in (2, 4)
                and bool(p.base.fit(self.idx, item))
            )
            t.insert(
                "",
                "end",
                iid=code,
                values=(name, origin, "—" if why else "Link" if group else "Yes"),
                tags=("no" if why else "ok" if origin == "HD" else "",),
            )
        if self.kind in (0, 4) and kind != "Fits slot":
            for key, item in sorted(
                self.tmf_entries.items(), key=lambda pair: pair[1].label
            ):
                if query in (item.label + " " + key + " " + item.source).casefold():
                    t.insert(
                        "",
                        "end",
                        iid="tmf:" + key,
                        values=(
                            item.label,
                            "TT" if item.source.startswith("AMPLIFi") else "Firehawk",
                            "Inspect",
                        ),
                        tags=("new",),
                    )
        if kind != "Fits slot":
            cats = []
            if self.kind in (0, 3):
                cats.extend(("farm", k, v, "Farm") for k, v in self.farm_names.items())
            if self.kind in (0, 2) and not p.donors:
                cats.extend(
                    ("catalog", k, v, "HD")
                    for k, v in self.hd_names.items()
                    if v.endswith(" Pre") == (mode == 0)
                )
            for ty, key, val, origin in sorted(cats, key=lambda a: a[2]):
                if query in val.casefold():
                    t.insert(
                        "",
                        "end",
                        iid=f"{ty}:{key}",
                        values=(val, origin, "Name only"),
                        tags=("no",),
                    )
        if self.csource and t.exists(self.csource):
            t.selection_set(self.csource)
        self.update_action(
            self.csource if self.csource and t.exists(self.csource) else None
        )
        if not t.get_children() and (self.kind != 4 or self.tmf_entries):
            self.hint.configure(text="No results. Clear the search or choose Show all.")
        t.yview_moveto(old if not query else 0)

    def refresh_craft(self, redraw=True):
        p = self.project
        for i, w in enumerate(self.cmode):
            w.configure(
                bg=TEAL if i == self.idx // 30 else EDGE,
                fg=DARK if i == self.idx // 30 else FG,
            )
        self.ccount["text"] = f"30 pairs    •    {len(p.plan)} changes" + (
            f"    •    {len(self.tmf_entries)} {next(iter(self.tmf_entries.values())).source} entries"
            if self.tmf_entries
            else ""
        )

        if redraw:
            self.dest.delete(*self.dest.get_children())
            for j in range(30 * (self.idx // 30), 30 * (self.idx // 30 + 1)):
                n = j % 30 + 1
                name = p.model(j).name.removesuffix(" Pre")
                voices = [
                    m.voice(i)
                    for i, x in enumerate(p.assignments(self.idx >= 30)[0])
                    if x == n
                ]
                self.dest.insert(
                    "",
                    "end",
                    iid=str(j),
                    values=(
                        f"{n:02}",
                        catalog.short(p.model(n - 1)),
                        catalog.short(p.model(n + 29)),
                        " ".join(voices) if len(voices) <= 2 else f"{len(voices)} set",
                    ),
                    tags=(
                        "new"
                        if p.plan.get(j) != p.start.get(j)
                        else "ok"
                        if j in p.plan
                        else "",
                    ),
                )
            self.dest.selection_set(str(self.idx))
            self.dest.see(str(self.idx))
        j = self.idx % 30
        self.pairline["text"] = (
            f"{j + 1:02}    {catalog.short(p.model(j))}   /   {catalog.short(p.model(j + 30))}"
        )
        self.library()

    def drop(self, j, key):
        p = self.project
        if key and self.reason_for(j, key):
            self.note(self.reason_for(j, key), RED)
            return
        try:
            proposed = p.propose(j, key)
        except ValueError as e:
            self.note(str(e), RED)
            return
        diffs = [n for n in range(60) if p.plan.get(n) != proposed.get(n)]
        if len(diffs) > 1:
            txt = "\n".join(
                ("Normal" if n < 30 else "Low Volume")
                + f"  {n % 30 + 1:02}    "
                + (
                    p.donors[int(proposed[n][3:])].name
                    if proposed.get(n, "").startswith("hd:")
                    else p.base.slots[int(proposed.get(n, f"slot:{n}")[5:])].name
                )
                for n in diffs
            )
            if not msg.askokcancel(
                "Linked slots",
                "This change reallocates several records together. Review every affected entry.\n\n"
                + txt
                + "\n\nApply to the offline plan?",
            ):
                self.refresh_craft()
                return
        if diffs:
            p.savepoint()
            p.plan = proposed
        self.idx = j
        self.refresh_craft()
        self.note(
            "Offline plan updated. Existing slot defaults stay with the number. No MIDI sent.",
            TEAL,
        )

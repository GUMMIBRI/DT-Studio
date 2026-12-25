from studio_widgets import *
from simple_ui import EQ, centered, no_boost, short, BLUE
from voice_ops import write_voices
from workbench import atomic, read_doc, labels


class Panel:
    live_low = False
    eq_drag = None

    def displayed_eq(self):
        # Browsing uses per-voice presets. Live sliders start from the channel
        # the amp reported, never a silent reset to noon on the first movement.
        s = self.session
        base = self.lock_row(self.live_low, self.voice)
        if (
            s.armed
            and s.active == self.voice // 4
            and s.voices[s.active] == self.voice % 4
        ):
            base = {**base, **s.current[s.active]}
        return centered({**base, **self.pending_eq})

    def bind_eq(self, key, scale):
        # The Scale class computes the new position. Observe that result only
        # for real input, so a redraw or MIDI echo cannot transmit anything.
        tags = scale.bindtags()
        scale.bindtags((tags[1], tags[0], *tags[2:]))
        scale.bind("<ButtonPress-1>", lambda e: self.begin_eq(key, scale))
        scale.bind("<B1-Motion>", lambda e: self.move_eq(scale))
        scale.bind("<ButtonRelease-1>", lambda e: self.move_eq(scale, final=True))

    def begin_eq(self, key, scale):
        self.eq_drag = dict(
            widget=scale,
            key=key,
            session=self.session,
            voice=self.voice,
            low=self.live_low,
            live=self.session.armed,
            sent=self.displayed_eq()[key],
            when=None,
        )

    def move_eq(self, scale, final=False):
        drag = self.eq_drag
        if not drag or drag["widget"] is not scale:
            return
        if final:
            self.eq_drag = None
        s = self.session
        if (
            s is not drag["session"]
            or self.voice != drag["voice"]
            or self.live_low != drag["low"]
            or s.armed != drag["live"]
            or self.page != "live"
            or self.scanning
        ):
            self.eq_drag = None
            self.redraw()
            return
        key, value = drag["key"], scale.get()
        self.widgets[key][1]["text"] = str(value)
        now = time.monotonic()
        if value == drag["sent"]:
            return
        if not final and (
            not s.armed or (drag["when"] is not None and now - drag["when"] < 0.035)
        ):
            return
        drag.update(sent=value, when=now)
        self.change(key, value)

    def reset_live(self):
        self.live_low = False
        self.eq_drag = None
        self.labelmode = 1
        self.pending_eq = {}
        self.normal_drafts = self.edits
        self.low_drafts = [None] * 8
        self.eq_locks = [None] * 16
        self.eq_path = profiles.ROOT / ("eq-" + self.bank.hash + ".json")
        if self.eq_path.exists():
            saved = read_doc(self.eq_path)
            rows = saved.get("voices")
            if (
                saved.get("hash") == self.bank.hash
                and isinstance(rows, list)
                and len(rows) == 16
                and all(
                    row is None
                    or (
                        isinstance(row, dict)
                        and (not row or set(row) == set(EQ))
                        and all(m.F[k].validate(v) for k, v in row.items())
                    )
                    for row in rows
                )
            ):
                self.eq_locks = rows

    def setup_mode(self, low, i):
        d = self.low_drafts[i] if low else self.normal_drafts[i]
        return no_boost(self.normal_drafts[i]) if d is None else d

    def refresh_drafts(self):
        self.edits = [self.setup_mode(self.live_low, i) for i in range(8)]

    def replace_draft(self, i, row):
        if self.live_low:
            if self.low_drafts[i] is None and self.eq_locks[8 + i] is None:
                self.eq_locks[8 + i] = self.lock_row(True, i).copy()
            self.low_drafts[i] = no_boost(row)
        else:
            self.normal_drafts[i] = row
        self.refresh_drafts()

    def switch_mode(self, low, i):
        if (low, i) == (self.live_low, self.voice):
            self.redraw()
            return
        self.eq_drag = None
        self.session.armed = False
        self.live_low = low
        self.labelmode = 2 if low else 1
        self.pending_eq = {}
        self.voice = i
        self.refresh_drafts()
        self.viewmode.current(self.labelmode)
        self.redraw()

    def voice_number(self, low, i):
        return self.setup_mode(low, i).get(
            "model", self.session.actual[i].get("model", self.saved_id(i))
        )

    def lock_row(self, low, i):
        row = self.eq_locks[8 * int(low) + i]
        if row is None and low and self.low_drafts[i] is None:
            row = self.eq_locks[i]
        if row is not None:
            return row
        draft = self.setup_mode(low, i)
        return centered(draft) if any(k in draft for k in EQ) else {}

    def eq_click(self):
        old = self.lock_row(self.live_low, self.voice)
        row = {} if old and not self.pending_eq else self.displayed_eq()
        self.session.armed = False
        self.eq_locks[self.voice + 8 * int(self.live_low)] = row
        self.pending_eq = {}
        atomic(self.eq_path, dict(hash=self.bank.hash, voices=self.eq_locks))
        self.redraw()
        self.note(
            "EQ saved for this voice. Live edits are off. Recall with EQ reapplies this preset."
            if row
            else "EQ unlocked. This voice returns to noon.",
            TEAL,
        )

    def follow_live(self):
        self.session.armed = False
        i = self.voice
        if not msg.askokcancel(
            "Follow Normal",
            "Replace this Low Volume draft and EQ lock with the Normal settings? No MIDI will be sent.",
        ):
            return
        self.low_drafts[i] = None
        self.eq_locks[8 + i] = None
        atomic(self.eq_path, dict(hash=self.bank.hash, voices=self.eq_locks))
        self.switch_mode(True, i)

    def eq_controls(self, row):
        self.voice_buttons = []
        for low in (False, True):
            row.columnconfigure(0, minsize=94)
            title = label(
                row, "LOW VOL" if low else "NORMAL", 13, BLUE if low else TEAL, True
            )
            title.grid(row=int(low), column=0, sticky="w")
            for i in range(8):
                row.columnconfigure(i + 1, weight=1, uniform="voice")
                bt = btn(row, "", lambda x=low, y=i: self.switch_mode(x, y))
                bt.configure(font=font(13, True), padx=0, pady=3)
                bt.grid(row=int(low), column=i + 1, sticky="ew", padx=2, pady=2)
                self.voice_buttons.append(bt)
        actions = pack(frame(self.body, BG), fill="x", pady=(0, 4))
        self.eqbtn = pack(btn(actions, "Lock EQ", self.eq_click, GOLD), side="left")
        self.follow_btn = pack(
            btn(actions, "Follow Normal", self.follow_live), side="left", padx=4
        )
        pack(
            btn(actions, "Recall with EQ", lambda: self.save_voices("eq")), side="left"
        )
        pack(btn(actions, "Recall only", self.recall), side="left", padx=4)
        self.arm_btn = pack(
            btn(actions, "Enable live edits", self.arm, GOLD), side="right"
        )
        pack(
            btn(actions, "Save all 8", lambda: self.save_voices("all")),
            side="right",
            padx=4,
        )
        pack(
            btn(actions, "Save voice to amp", lambda: self.save_voices("one"), TEAL),
            side="right",
        )

    def paint_voices(self):
        for j, w in enumerate(self.voice_buttons):
            low = j >= 8
            i = j % 8
            n = self.voice_number(low, i)
            name = (
                "Unread"
                if n is None
                else "Off"
                if not n
                else short(self.bank.slots[n - 1 + 30 * low])
            )
            selected = low == self.live_low and i == self.voice
            top = (
                m.voice(i)
                + ("  ·  %02d" % n if n is not None else "")
                + ("  *" if self.lock_row(low, i) else "")
            )
            w.configure(
                text=top + "\n" + name,
                bg=(BLUE if low else TEAL)
                if selected
                else ("#18263b" if low else "#142b29"),
                fg=DARK if selected else FG,
            )
        locked = self.lock_row(self.live_low, self.voice)
        self.eqbtn["text"] = (
            "Unlock EQ" if locked and not self.pending_eq else "Lock EQ"
        )
        self.follow_btn["state"] = "normal" if self.live_low else "disabled"

    def import_project(self):
        f = fd.askopenfilename(
            title="Open Builder project",
            initialdir=Path.home() / "Documents" / "DT Studio" / "Projects",
            filetypes=[("Builder projects", "*.dtbank.json")],
        )
        if not f:
            return
        doc = read_doc(Path(f))
        p = self.get_project()
        p.validate_data(doc)
        check(
            doc["output"] == self.bank.hash,
            "Choose the bank file matching this project first.",
        )
        if not msg.askokcancel(
            "Load voice setups",
            "Replace both rows of drafts and their EQ locks with the project? No MIDI will be sent.",
        ):
            return
        self.session.armed = False
        self.normal_drafts = []
        self.low_drafts = []
        for i, n in enumerate(doc["voices"]):
            personal = doc.get("personal", [None] * 8)[i]
            fields = (
                personal
                if personal is not None
                else doc["defaults"][n - 1]
                if n
                else {}
            )
            self.normal_drafts.append(
                {} if n is None else {"model": n, **(fields if n else {})}
            )
            own = doc.get("low_rows", [None] * 8)[i]
            slot = doc.get("low_ids", doc["voices"])[i]
            self.low_drafts.append(
                None
                if own is None
                else {}
                if slot is None
                else {"model": slot, **(no_boost(own) if slot else {})}
            )
        self.eq_locks = [
            None if row is None or not any(k in row for k in EQ) else centered(row)
            for row in self.normal_drafts + self.low_drafts
        ]
        atomic(self.eq_path, dict(hash=self.bank.hash, voices=self.eq_locks))
        self.switch_mode(False, 0)
        self.note(
            "Project loaded locally. Confirm the amp mode before saving to hardware.",
            TEAL,
        )

    def save_voices(self, kind):
        s = self.session
        s.armed = False
        self.redraw()
        check(
            self.known(),
            "Choose the installed firmware file first and mark it installed.",
        )
        check(
            s.match and s.tx and not s.query and not self.scanning,
            "Connect to the correct DT and finish Read A + B first.",
        )
        low = self.live_low
        targets = {}
        details = []
        for i in range(8) if kind == "all" else [self.voice]:
            n = self.voice_number(low, i)
            row = self.setup_mode(low, i).copy() if kind != "eq" else {}
            for k in EQ:
                row.pop(k, None)
            eq = self.lock_row(low, i)
            if kind == "eq":
                check(eq, "Lock EQ on this voice before using Recall with EQ.")
            row.update(eq)
            if low:
                row.pop("boost", None)

            if not row:
                continue
            check(n is not None, "Read or choose an amp for " + m.voice(i))
            targets[i] = row
            details.append(
                m.voice(i)
                + "   "
                + self.display_model(n, low)
                + "   /   "
                + ", ".join(m.F[k].label for k in row)
            )
        check(
            targets,
            "No saved settings or draft changes. Lock EQ, load a project or edit a voice first.",
        )
        check(
            not self.pending_eq,
            "Lock EQ or switch voices before saving temporary EQ edits.",
        )
        mode = "Low Volume" if low else "Normal"
        if not msg.askokcancel(
            "Confirm " + mode + " on the physical amp",
            "Confirm standby, Master down, matching firmware and "
            + mode
            + " mode. This switches voices and writes the listed controls. Empty drafts are skipped. Channel knobs can affect other voices. A stopped write may leave partial changes.\n\n"
            + "\n".join(details)
            + "\n\nContinue?",
            parent=self.win,
        ):
            return
        task = write_voices(s, targets, low, kind == "all")
        self.scanning = True
        win = tk.Toplevel(self.win, bg=BG)
        win.transient(self.win)
        win.title("DT Live   /   Saving voices")
        win.grab_set()
        status = pack(
            label(win, "Reading…", 16, TEAL, True, width=49), padx=20, pady=16
        )

        def stop():
            task.close()
            s.armed = False
            self.scanning = False
            win.destroy()
            self.redraw()

        def cancel():
            stop()
            self.note(
                "Stopped. Check the active channel and any partial changes.", GOLD
            )

        win.protocol("WM_DELETE_WINDOW", cancel)
        pack(btn(win, "Stop", cancel), pady=(0, 14))

        def advance():
            if not self.scanning or not win.winfo_exists():
                return
            try:
                ms, message = next(task)
                if message:
                    status["text"] = message
                win.after(ms, advance)
            except StopIteration as done:
                complete, pending = done.value
                stop()
                summary = (
                    "Sent to "
                    + ", ".join(complete)
                    + ". "
                    + (
                        "Unconfirmed: " + ", ".join(pending)
                        if pending
                        else "Requested values matched the immediate replies."
                    )
                )
                self.note(summary[:120], GOLD if pending else TEAL)
                msg.showinfo(
                    "Voice check",
                    summary
                    + "\n\nImmediate replies do not prove independent EQ storage. Keep the local locks for recall.",
                )
            except Exception as e:
                stop()
                self.error(e)

        advance()

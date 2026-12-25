"""Discover the chassis first. Only a matching saved bank can auto-connect."""

import json
from tkinter import BooleanVar, Checkbutton

import amp_profiles as profiles
import bank
import live as midi
from studio_widgets import DEEP, FG, GOLD, TEAL, btn, font, frame, label, pack
from workbench import atomic


def pair(names=None, inventory=None):
    ins, outs = inventory if inventory is not None else midi.ports()
    if names is None:
        targets = [p for p in outs if "Microsoft GS Wavetable" not in p]
        if len(ins) != 1 or len(targets) != 1:
            return None
        names = (ins[0], targets[0])
    if (
        len(names) != 2
        or ins.count(names[0]) != 1
        or outs.count(names[1]) != 1
        or "Microsoft GS Wavetable" in names[1]
    ):
        return None
    return ins.index(names[0]), outs.index(names[1])


def startup_ports():
    try:
        names = json.loads(
            (profiles.ROOT / "startup-midi.json").read_text(encoding="utf8")
        )
        if (
            isinstance(names, list)
            and len(names) == 2
            and all(isinstance(x, str) and x for x in names)
        ):
            return names
    except (OSError, ValueError):
        pass
    return None


class AutoConnect:
    def start_enabled(self):
        return startup_ports() is not None

    def detection_controls(self, parent):
        row = pack(frame(parent), fill="x", pady=(0, 8))
        self.detect_button = pack(
            btn(row, "Find my amp", self.find_amp, TEAL), side="left"
        )
        self.start_var = BooleanVar(self.win, value=self.start_enabled())
        pack(
            Checkbutton(
                row,
                text="Connect on startup",
                variable=self.start_var,
                command=self.toggle_start,
                bg=row["bg"],
                fg=FG,
                selectcolor=DEEP,
                activebackground=row["bg"],
                activeforeground=FG,
                font=font(14, True),
            ),
            side="left",
            padx=12,
        )
        pack(label(row, "Reads A + B. Live edits stay off.", 13, TEAL), side="left")

    def toggle_start(self):
        names = None
        if self.start_var.get():
            if self.session and self.session.tx and self.session.match:
                names = self.session.portnames
            else:
                inventory = midi.ports()
                ports = pair(inventory=inventory)
                if ports is None:
                    self.start_var.set(False)
                    self.note(
                        "Connect your preferred MIDI ports first, then enable startup.",
                        GOLD,
                    )
                    return
                names = [items[i] for i, items in zip(ports, inventory)]
        atomic(profiles.ROOT / "startup-midi.json", names)
        self.note(
            "Startup adapter saved." if names else "Automatic startup connection off."
        )

    def start_detection(self):
        if (
            self.page == "setup"
            and not self.bank
            and not self.finder
            and self.start_enabled()
        ):
            self.find_amp(startup=True)

    def stop_finder(self):
        if self.finder:
            self.finder.close()
            self.finder = None
            self.detect_button.configure(text="Find my amp", state="normal")

    def find_amp(self, startup=False):
        if self.finder or self.scanning:
            return
        names = startup_ports() if startup else None
        if self.session and self.session.tx:
            names = self.session.portnames
        ports = pair(names)
        preferred = startup_ports()
        if ports is None and not startup and preferred:
            ports = pair(preferred)
        if ports is None:
            self.note(
                "Adapter missing or ambiguous. Connect your adapter or choose ports in Live editor.",
                GOLD,
            )
            return
        if self.session and self.session.tx:
            self.session.close()
        self.auto = self.follow_read = False
        self.verify_pid = None
        self.finder = midi.Session(None)
        try:
            self.finder.open(*ports)
        except (midi.rtmidi.RtMidiError, RuntimeError, OSError, ValueError):
            self.stop_finder()
            self.note(
                "Adapter busy. Close other MIDI apps, then click Find my amp.", GOLD
            )
            return
        self.detect_button.configure(text="Finding…", state="disabled")
        self.note("Identifying the amp over MIDI…", TEAL)

    def poll_finder(self):
        probe = self.finder
        probe.poll()
        if not probe.wait_until:
            self.finish_detection(probe)

    def finish_detection(self, probe):
        pid, names, diag = probe.detected, probe.portnames, probe.diag
        verifying = self.verify_pid is not None
        self.auto = self.follow_read = False
        self.verify_pid = None
        if probe is self.finder:
            self.stop_finder()
        else:
            probe.close()
            if self.page == "live":
                self.scan()
                self.redraw()
        if verifying or pid is None:
            self.note(
                "Amp changed during connection. Try again."
                if verifying and pid is not None
                else diag,
                GOLD,
            )
            return
        title = bank.PRODUCTS[pid][0]
        if (
            self.changed()
            or self.scanning
            or any(r is not None for r in getattr(self, "low_drafts", []))
        ):
            self.note(
                f"Found {title}. Save your drafts before switching amps. Output is off.",
                GOLD,
            )
            return
        ports = pair(names)
        if ports is None:
            self.note("MIDI adapter changed. Try Find my amp again.", GOLD)
            return
        doc = profiles.read(pid)
        if not doc or doc.get("error"):
            self.show("setup")
            self.pick(pid)
            self.note(
                f"Found {title}. Open the installed firmware file to supply model names.",
                GOLD,
            )
            return
        previous = self.pid
        self.pid = pid
        try:
            self.open_profile("live")
        except Exception:
            self.pid = previous
            raise
        if not self.known() or not self.bank.controller_ok or self.bank.pid != pid:
            self.note("Cannot verify the saved bank. Reopen the installed file.", GOLD)
            return
        # Bank validation can take time. Do not reuse an index if USB ports changed.
        ports = pair(names)
        if ports is None:
            self.note("MIDI adapter changed. Rescan before connecting.", GOLD)
            return
        self.session.open(*ports)
        self.verify_pid = pid
        self.auto = True
        self.scan()
        self.redraw()
        self.note(f"Found {title}. Checking the connection before reading A + B…", TEAL)

    def follow_current(self, s):
        complete = (
            s.match
            and not s.block
            and s.active in (0, 1)
            and None not in s.voices
            and all("model" in row for row in s.current)
        )
        if not complete and self.read_retries and s.match and not s.block:
            self.read_retries -= 1
            s.sync()
            return
        self.follow_read = False
        if not complete:
            self.note("Partial MIDI reply. Check both cables and try Read A + B.", GOLD)
            return
        if self.page == "live" and not self.changed() and not self.scanning:
            index = 4 * s.active + s.voices[s.active]
            low = s.globals["lvm"] >= 64 if "lvm" in s.globals else self.live_low
            self.switch_mode(low, index)
        if self.page == "live":
            self.note(
                f"{self.bank.title} connected  •  A + B read  •  Names from {self.source.name}  •  Swapped amps? Click Read A + B.",
                TEAL,
            )

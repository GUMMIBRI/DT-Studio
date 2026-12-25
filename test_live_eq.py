"""Exercise real Tk slider bindings with simulated MIDI. Never open a hardware port."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import live as m
import studio as ui
from test_offline import Fake

# DT MIDI Implementation Guide v2.0, page 2-5, independent of the app table.
CONTROLS = {
    "bass": (14, 93),
    "mid": (15, 94),
    "treble": (16, 95),
    "presence": (21, 102),
}


class LiveEQ(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        for p in (
            patch.object(ui.profiles, "ROOT", Path(root.name)),
            patch.object(m, "ports", return_value=([], [])),
            patch.object(ui.msg, "askokcancel", return_value=True),
            patch.object(ui.msg, "showerror", side_effect=AssertionError),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.win = ui.Tk()
        self.win.attributes("-alpha", 0)
        self.addCleanup(self.finish)
        self.app = ui.Studio(self.win, "live")
        self.errors = []
        self.win.report_callback_exception = lambda *e: self.errors.append(e)
        # Drive poll and selection explicitly in this test.
        for cb in self.win.tk.call("after", "info"):
            self.win.after_cancel(cb)

    def finish(self):
        self.win.destroy()
        self.assertFalse(self.errors, self.errors)

    def connect(self, pid, idx):
        path = ui.b.find_file(ui.b.PRODUCTS[pid][1])
        if not path:
            self.skipTest("Optional DT head firmware unavailable")
        a = self.app
        a.pick(pid)
        ui.profiles.remember(ui.b.Bank(path.read_bytes(), pid), path.name)
        a.open_profile("live")
        s = a.session
        s.tx = s.rx = Fake()
        s.match = True
        s.active = idx // 4
        s.voices = [idx % 4, idx % 4]
        for channel in (0, 1):
            for pair, value in zip(CONTROLS.values(), [34, 55, 90, 99]):
                s.receive([176, pair[channel], value])
        a.switch_mode(False, idx)
        a.redraw()
        self.win.update()
        return s

    def drag(self, key, dest, release=True):
        w = self.app.widgets[key][0]
        x, y = w.coords()
        w.event_generate("<ButtonPress-1>", x=x, y=y)
        x, y = w.coords(dest)
        w.event_generate("<B1-Motion>", x=x, y=y)
        if release:
            w.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.win.update()
        return w

    def test_both_heads_and_channels(self):
        a = self.app
        for pid in (2, 4):
            for idx in (0, 5):
                s = self.connect(pid, idx)
                self.assertEqual(a.widgets["mid"][0].get(), 64)
                a.arm()
                self.assertEqual(a.widgets["mid"][0].get(), 55)
                self.assertEqual(s.tx.sent, [])
                self.assertIn("LIVE", a.draft["text"])
                for key, cc in CONTROLS.items():
                    s.tx.sent.clear()
                    w = self.drag(key, 104, False)
                    self.assertEqual(s.tx.sent, [[176, cc[idx // 4], 104]])
                    a.redraw()
                    x, y = w.coords(8)
                    w.event_generate("<B1-Motion>", x=x, y=y)
                    w.event_generate("<ButtonRelease-1>", x=x, y=y)
                    self.assertEqual(s.tx.sent[-1], [176, cc[idx // 4], 8])
                    self.assertTrue(
                        all(d[:2] == [176, cc[idx // 4]] for d in s.tx.sent)
                    )
                    self.assertEqual(a.pending_eq[key], 8)
                a.eq_click()
                self.assertFalse(s.armed)
                self.assertEqual(a.lock_row(False, idx), dict.fromkeys(CONTROLS, 8))
                a.switch((idx + 1) % 8)
                self.assertEqual(a.widgets["mid"][0].get(), 64)
                a.switch(idx)
                self.assertEqual(a.widgets["mid"][0].get(), 8)
                a.show("setup")

    def test_draft_and_explicit_send(self):
        a = self.app
        s = self.connect(2, 6)
        self.drag("bass", 111)
        self.assertEqual(a.pending_eq, {"bass": 111})
        self.assertEqual(s.tx.sent, [])
        a.arm()
        self.assertFalse(s.tx.sent)
        a.send()
        self.assertEqual(s.tx.sent, [[176, 93, 111]])

    def test_incoming_and_channel_change(self):
        a = self.app
        s = self.connect(4, 0)
        a.arm()
        s.receive([176, 14, 47])
        a.redraw()
        self.assertEqual(a.widgets["bass"][0].get(), 47)
        self.assertEqual(s.tx.sent, [])
        w = self.drag("mid", 106, False)
        s.receive([176, 19, 127])
        x, y = w.coords(0)
        w.event_generate("<B1-Motion>", x=x, y=y)
        w.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.assertFalse(s.armed)
        self.assertEqual(s.tx.sent, [[176, 15, 106]])

    def test_mode_change_stops_live_edits(self):
        a = self.app
        s = self.connect(2, 0)
        a.arm()
        s.receive([176, 85, 127])
        a.redraw()
        self.assertFalse(s.armed)
        self.drag("presence", 75)
        self.assertFalse(s.tx.sent)

    def test_pending_overrides_saved_value(self):
        a = self.app
        s = self.connect(2, 1)
        a.change("mid", 39)
        a.eq_click()
        a.change("mid", 91)
        a.arm()
        a.send()
        self.assertIn([176, 15, 91], s.tx.sent)
        self.assertNotIn([176, 15, 39], s.tx.sent)
        self.assertEqual(a.lock_row(False, 1)["mid"], 39)

    def test_partial_lock_and_low_volume(self):
        a = self.app
        s = self.connect(2, 4)
        a.arm()
        self.drag("mid", 0)
        a.eq_click()
        self.assertEqual(
            a.lock_row(False, 4), {"bass": 34, "mid": 0, "treble": 90, "presence": 99}
        )
        a.switch_mode(True, 4)
        s.receive([176, 85, 127])
        a.arm()
        self.drag("mid", 127)
        a.eq_click()
        self.assertEqual(a.lock_row(True, 4)["mid"], 127)
        self.assertEqual(a.lock_row(False, 4)["mid"], 0)
        self.assertEqual(s.tx.sent, [[176, 94, 0], [176, 94, 127]])

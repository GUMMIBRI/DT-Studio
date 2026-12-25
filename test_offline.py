"""No actual MIDI ports opened. The GUI test uses temporary profiles and optional original files."""

import unittest, tempfile, os
from pathlib import Path
from unittest.mock import patch
import studio as u, live as m, bank as b
from workbench import Project, read_doc
from voice_ops import write_voices
from simple_ui import EQ


class Fake:
    def __init__(self):
        self.sent = []

    def send_message(self, data):
        self.sent.append(data)

    def get_message(self):
        return None

    def close_port(self):
        pass


class Tests(unittest.TestCase):
    def test_voice_writes(self):
        for wrong in [False, True]:
            s = m.Session(2)
            s.rx = s.tx = Fake()
            s.match = True
            channel = 0
            slots = [0, 0]
            values = [dict(model=i + 1) for i in range(8)]
            events = []

            def sync():
                s.active = channel
                s.voices = slots[:]
                s.current = [values[slots[0]].copy(), values[slots[1] + 4].copy()]
                if wrong and events:
                    s.active = 1 - channel

            def select(i):
                nonlocal channel
                channel = i // 4
                slots[channel] = i % 4
                events.append(i)

            def cc(num, val):
                key = next(k for k, f in m.F.items() if f.cc[channel] == num)
                values[channel * 4 + slots[channel]][key] = val
                s.tx.sent.append((channel, num, val))

            s.sync = sync
            s.select = select
            s.cc = cc
            rows = {
                i: dict(
                    model=13 + i, bass=i + 41, mid=i + 51, top=i % 4, boost=127, verb=7
                )
                for i in range(8)
            }
            if wrong:
                with self.assertRaises(ValueError):
                    list(write_voices(s, rows, False))
                self.assertEqual(s.tx.sent, [])
            else:
                list(write_voices(s, rows, False))
                self.assertEqual(values, [rows[i] for i in range(8)])
                self.assertIn((1, 117, 127), s.tx.sent)
                self.assertIn((0, 74, 127), s.tx.sent)
                self.assertEqual((channel, slots), (0, [0, 0]))
                with self.assertRaises(ValueError):
                    list(write_voices(s, rows, True))
            self.assertFalse(s.armed)

    def test_routes(self):
        for pid in range(5):
            for i in range(8):
                s = m.Session(pid)
                s.tx = s.rx = Fake()
                s.match = True
                s.active = i // 4
                s.voices = [i % 4] * 2
                s.arm(i)
                s.write(i, "bass", 64)
                self.assertEqual(s.tx.sent, [[176, 14 if i < 4 else 93, 64]])
                with self.assertRaises(ValueError):
                    s.write((i + 4) % 8, "boost", 127)
                if pid >= 3:
                    with self.assertRaises(ValueError):
                        s.write(i, "boost", 127)
                s.receive([176, 19, 127 if i < 4 else 0])
                self.assertFalse(s.armed)

    def test_apps(self):
        if not b.find_file(b.PRODUCTS[4][1]):
            self.skipTest("Optional original DT firmware unavailable")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(u.profiles, "ROOT", Path(tmp)),
            patch.object(m, "ports", return_value=([], [])),
            patch.object(u.msg, "askokcancel", return_value=True),
        ):
            win = u.Tk()
            win.withdraw()
            try:
                a = u.Studio(win, "builder")
                a.pick(4)
                a.local_stock()
                errors = []
                win.report_callback_exception = lambda *v: errors.append(v)
                win.update()
                self.assertEqual(len(a.dest.get_children()), 30)
                a.tab(3)
                if a.farm_names:
                    self.assertIn("2002 Mississippi Criminal", a.farm_names.values())
                a.tab(0)
                if a.project.donors:
                    a.drop(12, "hd:458866")
                    self.assertEqual(a.project.plan, {12: "hd:458866"})
                    a.project.export(Path(tmp) / "test.vaf.offline")
                    self.assertEqual(
                        b.Bank((Path(tmp) / "test.vaf.offline").read_bytes(), 4)
                        .slots[12]
                        .name,
                        "PV Panama Pre",
                    )
                    a.undo_step()
                a.stage_page(1)
                a.assign_voice(4, 13)
                a.voice_field("bass", 80)
                a.select_builder_voice(5)
                a.select_builder_voice(4)
                self.assertFalse(a.transient_eq)
                a.voice_field("bass", 81)
                a.builder_lock()
                a.voice_field("verb", 7)
                a.assign_voice(5, 13)
                a.voice_field("bass", 25)
                a.builder_lock()
                p = a.project
                self.assertEqual(p.setup_for(4, low=True)["bass"], 81)
                self.assertEqual(p.setup_for(5)["bass"], 25)
                self.assertEqual(p.setup_for(4)["verb"], 7)
                self.assertNotIn("boost", a.cfields)
                a.stage_page(2)
                a.select_builder_voice(4)
                a.voice_field("top", 3)
                a.voice_field("bass", 47)
                a.builder_lock()
                self.assertEqual(p.setup_for(4, low=True)["bass"], 47)
                self.assertEqual(p.setup_for(4)["bass"], 81)
                f = Path(tmp) / "p.dtbank.json"
                p.export(f, False)
                a.follow_normal()
                self.assertEqual(p.setup_for(4, low=True)["bass"], 81)
                p.restore(read_doc(f))
                self.assertEqual(p.session(a.bank.hash, True)["edits"][4]["bass"], 47)
                p.adopt()
                u.profiles.remember(a.bank, "test.vaf", [13, 3, 4, 28, 22, 30, 29, 24])
                self.assertFalse(errors, errors)
            finally:
                win.update_idletasks()
                for callback in win.tk.call("after", "info"):
                    win.after_cancel(callback)
                win.destroy()
            win = u.Tk()
            win.withdraw()
            try:
                a = u.Studio(win, "live")
                a.open_profile("live")
                s = a.session
                s.rx = s.tx = Fake()
                s.match = True
                s.active = 1
                s.voices = [0, 0]
                a.switch_mode(False, 4)
                a.change("bass", 72)
                a.switch(5)
                self.assertEqual(a.widgets["bass"][0].get(), 64)
                a.switch(4)
                self.assertEqual(a.widgets["bass"][0].get(), 64)
                a.change("bass", 22)
                a.eq_click()
                a.switch(5)
                a.change("bass", 45)
                a.eq_click()
                a.switch(4)
                self.assertEqual(a.widgets["bass"][0].get(), 22)
                a.switch_mode(True, 4)
                self.assertEqual(a.widgets["bass"][0].get(), 22)
                a.change("bass", 66)
                a.eq_click()
                a.switch_mode(False, 4)
                self.assertEqual(a.widgets["bass"][0].get(), 22)
                self.assertFalse(s.tx.sent)
                a.show("setup")
                a.open_profile("live")
                self.assertEqual(a.lock_row(False, 5)["bass"], 45)
                self.assertEqual(a.lock_row(True, 4)["bass"], 66)
                self.assertEqual(len(a.voice_buttons), 16)
                self.assertEqual(len(a.bank.slots), 60)
            finally:
                win.update_idletasks()
                for callback in win.tk.call("after", "info"):
                    win.after_cancel(callback)
                win.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)

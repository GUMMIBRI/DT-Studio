"""Local-only checks. Original firmware files are optional and never changed."""

import shutil
import struct
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import bank
import firehawk
import model_check
import sources_dt
import studio


def file_named(name):
    return next(
        (base / name for base in bank.search_dirs() if (base / name).is_file()), None
    )


def descendants(w):
    for item in w.winfo_children():
        yield item
        yield from descendants(item)


class Sources(unittest.TestCase):
    def test_package_boundaries(self):
        def chunk(tag, data):
            return tag + struct.pack(">I", len(data)) + data + bytes(len(data) % 2)

        name = b"2002 Mississippi Criminal"
        row = struct.pack(">I64s64s24x", 0x20049, name, b"sample")
        layouts = chunk(
            b"LIST", b"LAYO" + chunk(b"LIST", b"LOUT" + chunk(b"LOUT", row))
        )

        def package(n):
            entry = struct.pack(">4x64sI12x", b"sample", n) + b"abc"
            return chunk(
                b"FORM",
                b"L6RB" + layouts + chunk(b"LIST", b"RESD" + chunk(b"RESI", entry)),
            )

        self.assertEqual(
            list(model_check.resources(package(3))), [(name.decode(), b"abc")]
        )
        with self.assertRaisesRegex(ValueError, "resource length"):
            list(model_check.resources(package(4)))

    def test_comparison(self):
        fx = file_named(next(iter(firehawk.FILES)))
        if not fx:
            self.skipTest("No local FX file")
        rows = model_check.compare(fx, None)
        self.assertEqual(len(rows), 13)
        entry, matches = rows["MississippiCriminal"]
        self.assertEqual(matches, [])
        self.assertEqual(model_check.estimate(entry), 5344)
        if sources_dt.FARM.is_dir():
            rows = model_check.compare(fx, sources_dt.FARM)
            for match in rows["MississippiCriminal"][1]:
                self.assertEqual(match.tested, 33)
                self.assertGreater(match.size, 0)

    def test_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / next(iter(firehawk.FILES))
            bad.write_bytes(b"FORM" + bytes(200))
            with self.assertRaisesRegex(ValueError, "Unrecognized"):
                firehawk.read(bad)
            self.assertIsNone(sources_dt.find_tmf([bad.parent]))

    def test_sources(self):
        checked = 0
        for name in firehawk.FILES:
            path = file_named(name)
            if not path:
                continue
            with self.subTest(name=name):
                checked += 1
                rows = firehawk.read(path)
                fx = name.startswith("Firehawk")
                self.assertEqual(len(rows), 112 if fx else 83)
                self.assertEqual(
                    sum(bool(r.stock) for r in rows.values()), 29 if fx else 0
                )
                self.assertNotIn("Bypass", rows)
                self.assertIn("BritGainJ2000_2", rows)
                r = rows["MississippiCriminal"]
                self.assertEqual(
                    (r.size, r.settings, r.curves, r.points), (10876, 68, 33, 567)
                )
                self.assertIsNone(r.stock)
                if fx:
                    self.assertEqual(rows["HD_AmpTreadplate"].stock, 22)
        if not checked:
            self.skipTest("No optional TMF files available")

    def test_app_folder_and_remember(self):
        tmf = file_named(next(iter(firehawk.FILES)))
        if not tmf:
            self.skipTest("Firehawk FX 1.30 unavailable")
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(studio.profiles, "ROOT", Path(directory) / "user"),
        ):
            exe = Path(directory).resolve() / "Test.exe"
            folder = exe.parent / "Firmware"
            folder.mkdir()
            renamed = folder / "custom.tmf"
            shutil.copyfile(tmf, renamed)
            with (
                patch.object(bank.sys, "executable", str(exe)),
                patch.object(bank.sys, "frozen", True, create=True),
            ):
                self.assertEqual(bank.app_dir(), exe.parent)
                self.assertEqual(sources_dt.prefs(4)[3], renamed)
                sources_dt.remember(4, [None, None, None, tmf])
                self.assertEqual(sources_dt.prefs(4)[3], tmf)
                self.assertEqual(
                    sources_dt.discover(4, bank.search_dirs()[:2])[3], renamed
                )

    def test_inspection_is_read_only(self):
        fx = file_named(next(iter(firehawk.FILES)))
        dt = bank.find_file(bank.PRODUCTS[4][1])
        if not fx or not dt:
            self.skipTest("Optional DT25 Head and Firehawk FX files unavailable")
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(studio.profiles, "ROOT", Path(directory)),
            patch.object(studio.m, "ports", return_value=([], [])),
            patch.object(studio.msg, "showerror") as error,
        ):
            win = tk.Tk()
            win.withdraw()
            errors = []
            try:
                app = studio.Studio(win, "builder")
                win.report_callback_exception = lambda *args: errors.append(args)
                app.pick(4)
                app.local_stock()
                app.tab(4)
                win.update()
                self.assertEqual(len(app.library_tree.get_children()), 112)
                key = "tmf:MississippiCriminal"
                app.library_tree.selection_set(key)
                win.update()
                self.assertIn("567 points", app.hint["text"])
                self.assertEqual(str(app.place_button["state"]), "disabled")
                compare = next(
                    w
                    for w in descendants(win)
                    if isinstance(w, tk.Button) and w["text"] == "Compare files"
                )
                compare.invoke()
                win.update()
                popup = next(
                    w
                    for w in win.winfo_children()
                    if isinstance(w, tk.Toplevel) and "Compare model" in w.title()
                )
                grid = next(
                    w for w in descendants(popup) if isinstance(w, studio.ttk.Treeview)
                )
                self.assertEqual(len(grid.get_children()), 13)
                self.assertEqual(grid.selection(), ("MississippiCriminal",))
                self.assertEqual(grid.item("MississippiCriminal", "values")[3], "5,344")
                popup.destroy()
                app.drop(0, key)
                self.assertEqual(app.project.plan, {})
                app.library_tree.selection_set("tmf:HD_AmpTreadplate")
                win.update()
                app.place_button.invoke()
                win.update()
                self.assertEqual(app.library_tree.selection(), ("slot:21",))
                self.assertFalse(app.project.plan)
                app.sources()
                win.update()
                buttons = [w for w in descendants(win) if isinstance(w, tk.Button)]
                browse = [w for w in buttons if w["text"] == "Browse…"]
                self.assertEqual(len(browse), 4)
                tt = file_named("ToneMatchDesktop_v2_61_00.tmf") or fx
                with patch.object(studio.fd, "askopenfilename", return_value=str(tt)):
                    browse[3].invoke()
                next(w for w in buttons if w["text"] == "Use these sources").invoke()
                win.update()
                self.assertEqual(app.source_paths[3], tt)
                self.assertEqual(sources_dt.prefs(4)[3], tt)
                self.assertFalse(app.project.plan)
                self.assertFalse(errors, errors)
                error.assert_not_called()
            finally:
                win.update_idletasks()
                for callback in win.tk.call("after", "info"):
                    win.after_cancel(callback)
                win.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)

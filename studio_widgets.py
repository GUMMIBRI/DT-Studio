"""DT Studio • native Windows front end. Runs entirely locally."""

from tkinter import Tk, ttk, filedialog as fd, messagebox as msg
import tkinter as tk
import json, sys, ctypes, time
from pathlib import Path
import bank as b
import catalog_dt as catalog
import live as m
import amp_profiles as profiles
from voice_scan import scan as scan_voices
from codec import check

BG = "#101419"
P = "#1a2027"
DEEP = "#12171d"
EDGE = "#303841"
FG = "#f3f4ef"
DIM = "#a4b1be"
GOLD = "#efba72"
TEAL = "#69dec1"
DARK = "#11171b"
RED = "#ff9c93"


def font(px=14, bold=False):
    return ("Segoe UI", -px, "bold" if bold else "normal")


def frame(parent, color=P, **kw):
    return tk.Frame(parent, bg=color, **kw)


def label(parent, text="", size=14, color=FG, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        font=font(size, bold),
        bg=parent["bg"],
        fg=color,
        anchor="w",
        **kw,
    )


def btn(parent, text, cmd, bg=EDGE, **kw):
    return tk.Button(
        parent,
        text=text,
        command=cmd,
        bg=bg,
        fg=DARK if bg in (TEAL, GOLD) else FG,
        font=font(14, True),
        relief="flat",
        bd=0,
        padx=13,
        pady=7,
        activebackground=FG,
        activeforeground=DARK,
        disabledforeground="#77828c",
        cursor="hand2",
        **kw,
    )


def combo(parent, items, width=25):
    return ttk.Combobox(
        parent, values=items, state="readonly", width=width, font=font(14), height=16
    )


def pack(widget, **kw):
    widget.pack(**kw)
    return widget


def col(parent, weight=1):
    parent.grid_columnconfigure(0, weight=weight)


def options(values):
    return [str(x) for x in values]


def write_new(file, data):
    with Path(file).open("xb") as f:
        f.write(data)


def saveas(title, suffix, filename):
    return fd.asksaveasfilename(
        title=title,
        initialfile=filename,
        defaultextension=suffix,
        filetypes=[(title, "*" + suffix)],
    )

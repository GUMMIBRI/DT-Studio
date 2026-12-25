"""Explicit MIDI operations, independent of GUI. No writes on navigation."""

from codec import check
from live import F, GLOBAL, voice
import time


def write_voices(s, requests, low, restore=True):
    def ready():
        check(
            s.tx and s.rx and s.match and not s.block,
            "Connection changed. Check the amp.",
        )

    def read(expected=None):
        ready()
        s.sync()
        limit = time.monotonic() + 6
        while s.query:
            yield 60, None
            ready()
            check(time.monotonic() < limit, "Read timed out.")
        yield 140, None
        ready()
        check(
            s.active in (0, 1)
            and None not in s.voices
            and all("model" in r for r in s.current),
            "Incomplete reply. Check the amp.",
        )
        if "lvm" in s.globals:
            check(
                (s.globals["lvm"] >= 64) == low,
                "Amp mode differs from the selected row.",
            )
        if expected is not None:
            check(
                s.active == expected // 4 and s.voices[s.active] == expected % 4,
                "Voice changed. Stopped before continuing.",
            )

    ready()
    check(requests and not s.query, "No pending settings, or MIDI is busy.")
    for i, fields in requests.items():
        check(
            type(i) == int
            and 0 <= i < 8
            and fields
            and all(
                k not in GLOBAL and s.can(k) and F[k].validate(v)
                for k, v in fields.items()
            ),
            "Invalid voice data",
        )
        check(not (low and "boost" in fields), "Boost is unavailable in Low Volume.")
    s.armed = False
    yield 10, "Checking the current selection…"
    yield from read()
    active = s.active
    start = s.voices[:]
    pending = []
    completed = []
    order = sorted(requests, key=lambda i: (i // 4 == active, i % 4 == start[i // 4]))
    try:
        for i in order:
            yield 10, "Selecting " + voice(i)
            ready()
            s.select(i)
            yield 700, None
            yield from read(i)
            s.arm(i)
            for k in F:
                if k not in requests[i]:
                    continue
                s.poll()
                s.write(i, k, requests[i][k])
                yield 470 if k == "model" else 125, None
            s.armed = False
            yield 250, "Checking " + voice(i)
            yield from read(i)
            for k, want in requests[i].items():
                have = s.current[i // 4].get(k)
                if have is None:
                    check(k != "model", "Missing model confirmation.")
                    pending.append(voice(i) + " " + F[k].label)
                elif (have >= 64) != (want >= 64) if F[k].toggle else have != want:
                    raise ValueError(
                        voice(i) + " did not confirm " + F[k].label + ". Check the amp."
                    )
            completed.append(voice(i))
        if restore:
            for ch in (1 - active, active):
                i = 4 * ch + start[ch]
                ready()
                if s.active != ch or s.voices[ch] != start[ch]:
                    s.select(i)
                    yield 700, "Restoring " + voice(i)
                    yield from read(i)
                # The channel knobs may be shared. Finish on the starting voice's requested EQ.
                eq = {
                    k: v
                    for k, v in requests.get(i, {}).items()
                    if k in ("bass", "mid", "treble", "presence")
                }
                if eq:
                    s.arm(i)
                    for k, v in eq.items():
                        s.poll()
                        s.write(i, k, v)
                        yield 110, None
                    s.armed = False
                    yield from read(i)
                    for k, v in eq.items():
                        if s.current[ch].get(k) != v:
                            pending.append(voice(i) + " final " + F[k].label)
            check(
                s.active == active and s.voices == start, "Check final voice selection."
            )
        return completed, pending
    finally:
        s.armed = False

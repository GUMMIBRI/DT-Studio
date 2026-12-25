"""Guided, opt-in front-panel assignment scan. Only sends recalls and read requests."""

from codec import check
from live import voice
import time


def scan(session):
    """Yield (delay_ms, status) between operations. The UI keeps polling MIDI."""
    s = session

    def ready():
        check(
            s.match and not s.block and s.tx and s.rx,
            "Device changed or disconnected. Check the amp selection.",
        )

    def read():
        ready()
        s.sync()
        deadline = time.monotonic() + 5
        while s.query:
            yield 80, None
            ready()
            check(time.monotonic() < deadline, "Read timeout. Check the amp selection.")
        yield 200, None
        ready()
        check(
            s.active in (0, 1)
            and None not in s.voices
            and all("model" in row for row in s.current),
            "Partial MIDI response. Verify the active channel and voices before retrying.",
        )

    ready()
    check(not s.query, "Wait for the first reading to finish.")
    s.armed = False
    yield 40, "Checking the starting voices…"
    yield from read()
    initial = s.voices[:]
    active = s.active
    original = [row["model"] for row in s.current]
    expected = initial[:]
    # Read the other channel first and finish on the starting voice of the active channel.
    for ch in (1 - active, active):
        for v in [j for j in range(4) if j != initial[ch]] + [initial[ch]]:
            ready()
            check(
                s.voices == expected,
                "The front panel changed. Check the current selection.",
            )
            k = 4 * ch + v
            s.select(k)
            expected[ch] = v
            yield 620, "Reading " + voice(k) + "…"
            yield from read()
            check(
                s.voices == expected and s.active == ch,
                "Unexpected voice reply. Scan stopped. Check the amp selection.",
            )
            check(
                s.actual[k].get("model") == s.current[ch]["model"],
                "No confirmed reading for " + voice(k),
            )
    check(
        s.voices == initial
        and s.active == active
        and original == [row["model"] for row in s.current],
        "Starting selection could not be confirmed. Check the amp.",
    )
    yield 50, "Eight assignments read. Starting selection verified."

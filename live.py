"""Channel 1 DT CC protocol. No flash commands. Incoming events never transmit."""

import time
from collections import deque
from dataclasses import dataclass
from codec import check
import rtmidi

ROMAN = ("I", "II", "III", "IV")


def voice(idx):
    return ("A" if idx < 4 else "B") + " " + ROMAN[idx % 4]


# CC column per DT audio channel, separate from MIDI channel 1.
@dataclass(frozen=True)
class Field:
    label: str
    cc: tuple
    choices: tuple = ()
    toggle: bool = False
    only50: bool = False

    def maximum(self):
        return 127 if self.toggle or not self.choices else len(self.choices) - 1

    def validate(self, v):
        return type(v) == int and 0 <= v <= self.maximum()


def names(s):
    return tuple(s.split("|"))


F = {
    "model": Field("Amp model", (11, 91), tuple(str(i) for i in range(31))),
    "cab": Field(
        "Cabinet",
        (71, 110),
        names(
            "None|2×12 Blackface|4×12 Hiway|Super O|Gibtone F-Coil|4×10 Tweed|1×12 Deluxe|1×12 Brit 12-H|2×12 PhD|Blue Bell|Silver Bell|Greenback 25|Blackback 30|Brit T-75|Uber|Tread V-30|XXL V-30|Flip Top"
        ),
    ),
    "gain": Field("Drive", (13, 92)),
    "bass": Field("Bass", (14, 93)),
    "mid": Field("Mid", (15, 94)),
    "treble": Field("Treble", (16, 95)),
    "presence": Field("Presence", (21, 102)),
    "vol": Field("Channel volume", (17, 103)),
    "top": Field(
        "Topology",
        (77, 114),
        names("I   Tight|II   Loose|III   Zero feedback|IV   Resonant"),
    ),
    "cls": Field("Class", (73, 115), ("Class A", "Class AB"), True),
    "tube": Field("Power tubes", (75, 116), ("Triode", "Pentode"), True),
    "boost": Field("12AX7 boost", (74, 117), ("Normal", "Boost"), True, True),
    "cap": Field("Capacitor", (79, 87), ("X", "Y"), True, True),
    "phase": Field("Inverter B+", (78, 86), ("Low", "High"), True, True),
    "verb": Field(
        "Reverb",
        (37, 107),
        names(
            "None|Spring|'63 Spring|Plate|Room|Chamber|Hall|Cave|Ducking|Octo|Tile|Echo|Particle Verb"
        ),
    ),
    "enabled": Field("Reverb state", (36, 105), ("Bypass", "Enabled"), True),
    "decay": Field("Decay", (52, 56)),
    "delay": Field("Pre-delay", (53, 57)),
    "tone": Field("Tone", (54, 58)),
    "mix": Field("Mix", (55, 59)),
    "lvm": Field("Volume mode", (85, 85), ("Normal", "Low volume"), True),
    "mic": Field(
        "XLR microphone",
        (82, 82),
        names(
            "None|57 Dynamic|57 Off-axis|409 Dynamic|421 Dynamic|4038 Ribbon|121 Ribbon|67 Condenser|87 Condenser"
        ),
    ),
}
GLOBAL = ("lvm", "mic")
# See Rolf Meyerhoff, DT Edit, getValuesFromDT and dtedit.h. Only data queries.
REQUESTS = (0, 17, 18, 19, 29, 30, 31, 32, 33, 34, 35)
IDENTITY = [240, 126, 127, 6, 1, 247]


def ports():
    return rtmidi.MidiIn().get_ports(), rtmidi.MidiOut().get_ports()


class Session:
    def __init__(self, pid):
        self.pid = pid
        self.rx = self.tx = None
        self.reset()

    def reset(self):
        self.seen_revision = None
        self.detected = None
        self.conflict = False
        self.match = False
        self.block = False
        self.armed = False
        self.active = None
        self.voices = [None, None]
        self.actual = [{} for _ in range(8)]
        self.current = [{}, {}]
        self.globals = {}
        self.messages = deque(maxlen=80)
        self.query = deque()
        self.wait_until = 0
        self.next_query = 0
        self.buf = []
        self.counter = 0
        self.diag = "Disconnected"

    def open(self, inp, out):
        self.close()
        try:
            ins, outs = ports()
            check(
                0 <= inp < len(ins) and 0 <= out < len(outs), "Select input and output."
            )
            check(
                "Microsoft GS Wavetable" not in outs[out],
                "Select the USB MIDI adapter, not the Windows synthesizer.",
            )
            self.rx = rtmidi.MidiIn(queue_size_limit=4096)
            self.tx = rtmidi.MidiOut()
            self.rx.ignore_types(sysex=False, timing=True, active_sense=True)
            self.rx.open_port(inp)
            self.tx.open_port(out)
            self.portnames = (ins[inp], outs[out])
            self.identify()
        except Exception:
            self.close()
            raise

    def close(self):
        for port in (self.rx, self.tx):
            if port:
                port.close_port()
        self.rx = self.tx = None
        self.reset()

    def log(self, s):
        self.messages.append(time.strftime("%H:%M:%S") + "   " + s)

    def identify(self):
        check(self.tx is not None, "Connect an adapter first.")
        self.reset()
        self.tx.send_message(IDENTITY)
        self.log("OUT   Universal device inquiry")
        self.diag = "Waiting for DT identity…"
        self.wait_until = time.monotonic() + 3

    def can(self, key):
        return key in F and not (self.pid >= 3 and F[key].only50)

    def sync(self):
        check(self.match and not self.block, "Identify the correct DT first.")
        self.armed = False
        self.active = None
        self.voices = [None, None]
        self.current = [{}, {}]
        self.query = deque(REQUESTS)
        self.next_query = time.monotonic()
        self.buf = []
        self.diag = "Reading current voices…"

    def cc(self, num, val):
        check(self.match and not self.block and self.tx, "No verified DT connection.")
        self.tx.send_message([176, num, val])
        self.log(f"OUT   CC {num}   {val}")

    def poll(self):
        if not self.rx:
            return
        for i in range(256):
            item = self.rx.get_message()
            if item is None:
                break
            self.receive(item[0])
        now = time.monotonic()
        if self.wait_until and now > self.wait_until:
            self.wait_until = 0
            self.diag = "No identity reply. Check both DIN cables and SysEx support."
        if self.query and now >= self.next_query:
            num = self.query.popleft()
            if num is None:
                # Associate data only after voice indexes arrive, in either order.
                for k, v in self.buf:
                    self.observe(k, v)
                self.diag = f"{len(self.buf)} replies • " + (
                    "Voice IDs received"
                    if None not in self.voices
                    else "Some voice IDs missing"
                )
                self.buf = []
            else:
                self.cc(83, num)
                if not self.query:
                    self.query.append(None)
                self.next_query = now + (0.24 if num == 35 else 0.075)

    def receive(self, data):
        if (
            len(data) == 17
            and data[0:2] == [240, 126]
            and data[3:8] == [6, 2, 0, 1, 12]
            and data[-1] == 247
        ):
            product = data[10] + 128 * data[11]
            self.wait_until = 0
            revision = bytes(data[12:16]).decode("ascii", "replace").strip()
            valid = (
                data[8:10] == [21, 0]
                and product in range(5)
                and (revision == "200" or data[12:16] == [2, 0, 0, 0])
            )
            if not valid or self.detected not in (None, product):
                self.conflict = True
            self.detected = product if not self.conflict else None
            if self.conflict or product != self.pid:
                self.block = True
                self.match = False
                self.armed = False
                self.query.clear()
                self.diag = (
                    "Expected DT firmware 2.00. Output locked."
                    if data[8:10] == [21, 0] and product in range(5) and not valid
                    else "Wrong or conflicting device. Output locked."
                )
            elif not self.block and not self.match:
                self.log(
                    f"IN   DT product {product} • revision "
                    + ".".join(map(str, data[12:16]))
                )
                self.seen_revision = revision
                self.match = True
                self.diag = "DT identity matched • read only"
            return
        if not self.match or len(data) != 3 or data[0] != 176:
            return
        n, v = data[1:]
        if n in (83, 126, 127) or not 0 <= v <= 127:
            return
        self.log(f"IN     CC {n}   {v}")
        self.counter += 1
        if n == 19:
            a = int(v >= 64)
            if a != self.active:
                self.armed = False
            self.active = a
        elif n in (120, 121, 122):
            if n == 122:
                if v > 7:
                    return
                a = v // 4
                if self.active != a:
                    self.armed = False
                self.active = a
                v %= 4
            else:
                a = n - 120
            if v > 3:
                return
            if self.voices[a] != v:
                self.armed = False
                self.current[a] = {}
            self.voices[a] = v
        elif self.query:
            self.buf.append((n, v))
        else:
            self.observe(n, v)

    def observe(self, n, v):
        n = {12: 11, 89: 91, 18: 55, 106: 59}.get(n, n)
        for k, f in F.items():
            if n not in f.cc or not self.can(k) or not f.validate(v):
                continue
            if k in GLOBAL:
                self.globals[k] = v
            else:
                a = f.cc.index(n)
                self.current[a][k] = v
                if self.voices[a] is not None:
                    self.actual[a * 4 + self.voices[a]][k] = v
            return

    def arm(self, idx):
        check(
            self.match and not self.block and not self.query,
            "Wait for a matching device and completed read.",
        )
        check(
            0 <= idx < 8
            and self.active == idx // 4
            and self.voices[idx // 4] == idx % 4,
            "Select that voice on the amp and refresh first.",
        )
        self.armed = True

    def select(self, idx):
        check(
            type(idx) == int and 0 <= idx <= 7 and not self.query,
            "Invalid voice or read busy.",
        )
        self.armed = False
        self.active = None
        self.voices[idx // 4] = None
        self.cc(122, idx)
        self.diag = "Voice request sent. Read back before editing."

    def write(self, idx, k, v):
        check(
            self.armed
            and not self.block
            and not self.query
            and self.match
            and self.active == idx // 4
            and self.voices[idx // 4] == idx % 4,
            "Output locked. Check the active channel and voice.",
        )
        check(self.can(k) and F[k].validate(v), "Invalid parameter for this amplifier.")
        self.cc(F[k].cc[idx // 4], v)

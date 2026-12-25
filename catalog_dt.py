"""Short display labels for matched fingerprints. Unidentified models retain their digest."""

SHORT = {
    "BF Double Nrm": "Twin Normal",
    "BF Double Vib": "Twin Vibrato",
    "Hiway 100": "Hiway 100",
    "Super O": "Super O",
    "Gibtone 185": "Gibtone 185",
    "Tweed B-Man Brt": "Bassman Bright",
    "Tweed B-Man Nrm": "Bassman Normal",
    "BF 'Lux Nrm": "Deluxe Normal",
    "BF 'Lux Vib": "Deluxe Vibrato",
    "Class A-15": "Vox AC15",
    "Class A-30TB": "AC30 Top Boost",
    "Brit J-45 Nrm": "JTM45 Normal",
    "Brit J-45 Brt": "JTM45 Bright",
    "Plexi Lead 100 Nrm": "Plexi 100 Normal",
    "Plexi Lead 100 Brt": "Plexi 100 Bright",
    "Brit P-75 Nrm": "P-75 Normal",
    "Brit P-75 Brt": "P-75 Bright",
    "Brit J-800": "Marshall JCM800",
    "Bomber Uber": "Bogner Überschall",
    "Treadplate": "Dual Rectifier",
    "ANGEL F-Ball": "ENGL Fireball",
    "Angel F-Ball": "ENGL Fireball",
    "Solo 100 Clean": "SLO Clean",
    "Solo 100 Crunch": "SLO Crunch",
    "Solo 100 Ovrdrive": "SLO Overdrive",
    "Solo 100 Overdrive": "SLO Overdrive",
    "PV Panama": "PV Panama · 5150",
    "Mandarin 80": "Mandarin · OR80",
    "Mahadeva": "Bogner Shiva",
    "Brit 2204": "Brit 2204 · HD",
    "A30 Fawn Brt": "AC30 Fawn Bright",
    "A30 Fawn Nrm": "AC30 Fawn Normal",
}


def short(s):
    name = s.name.removesuffix(" Pre")
    return SHORT.get(name, name)

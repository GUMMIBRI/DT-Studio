"""Build the two portable Windows apps from this checkout."""

from pathlib import Path
import hashlib, sys, subprocess

root = Path(__file__).resolve().parent
if __name__ == "__main__":
    for name in ("DT-Live", "DT-CFW-Builder"):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--clean",
                "--noconfirm",
                "--onefile",
                "--windowed",
                "--noupx",
                "--specpath",
                str(root),
                "--add-data",
                "references.json:.",
                "--add-data",
                "recipes.json:.",
                "--add-data",
                "notices:notices",
                name + ".py",
            ],
            cwd=root,
            check=True,
        )
        f = root / "dist" / (name + ".exe")
        print(hashlib.sha256(f.read_bytes()).hexdigest(), f.name, flush=True)

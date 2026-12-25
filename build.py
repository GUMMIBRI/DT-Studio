"""Build the two portable Windows apps from this checkout."""

from pathlib import Path
import hashlib, sys, subprocess

root = Path(__file__).resolve().parent
if __name__ == "__main__":
    dist = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "dist"
    sums = []
    for name in ("DT-Live", "DT-CFW-Builder"):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--clean",
                "--noconfirm",
                "--onefile",
                "--distpath",
                str(dist),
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
        f = dist / (name + ".exe")
        sums.append(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name)
        print(sums[-1], flush=True)
    (dist / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="ascii")

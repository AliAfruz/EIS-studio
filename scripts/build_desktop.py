"""Build the desktop bundle from the project and a Pytro-NOVA checkout."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pytro_nova", type=Path, help="Pytro-NOVA v3.9.5 checkout")
    args = parser.parse_args()
    reader = args.pytro_nova / "backend"
    license_path = (args.pytro_nova / "LICENSE").resolve()
    assets = Path("assets").resolve()
    if not (reader / "nox_reader.py").is_file() or not license_path.is_file():
        parser.error("The checkout must contain backend/nox_reader.py and LICENSE.")
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--noupx",
        "--onedir", "--name", "eis-gold-studio", "--specpath", "build",
        "--paths", str(reader.resolve()), "--hidden-import", "nox_reader",
        "--hidden-import", "openpyxl", "--hidden-import", "PySide6.QtSvg",
        "--recursive-copy-metadata", "eis-gold-studio",
        "--add-data", f"{assets}:assets",
        "--add-data", f"{license_path}:licenses/Pytro-NOVA",
    ]
    if os.name == "nt":
        command.extend(["--windowed", "--icon", str(assets / "eis_gold_studio.ico")])
    subprocess.run([*command, "main.py"], check=True)


if __name__ == "__main__":
    main()

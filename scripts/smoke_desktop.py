"""Smoke-test the installed application's decoder and GUI startup."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main() -> None:
    executable = str(Path(sys.argv[1]).absolute())
    with TemporaryDirectory() as work_dir:
        source = Path(work_dir) / "missing NOVA sample.nox"
        output = Path(work_dir) / "result.json"
        subprocess.run([executable, "--decode-nova", str(source), str(output)], check=True, timeout=60)
        result = json.loads(output.read_text(encoding="utf-8"))
        if source.name not in result.get("error", ""):
            raise RuntimeError(f"Bundled NOVA decoder did not report the missing file: {result}")

    sample = Path("sample_cholesterol_2.5mM.csv").resolve(strict=True)
    with subprocess.Popen([executable, str(sample)]) as app:
        try:
            exit_code = app.wait(timeout=12)
        except subprocess.TimeoutExpired:
            app.terminate()
        else:
            raise RuntimeError(f"Installed application exited during startup: {exit_code}")
    print("The installed decoder responds and the desktop application stays running.")


if __name__ == "__main__":
    main()

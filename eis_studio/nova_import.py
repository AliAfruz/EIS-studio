"""Metrohm Autolab NOVA import through the Pytro-NOVA decoder.

Pytro-NOVA owns the binary ``.nox`` parsing logic. EIS Gold Studio invokes
the bundled or installed decoder as a subprocess, then converts only explicitly decoded
EIS datasets into its canonical complex-impedance table.  The source file is
never modified and non-EIS datasets are left untouched.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd


class PytroNovaUnavailableError(RuntimeError):
    """Raised when the installed Pytro-NOVA decoder cannot be located."""


class NovaDecodeError(ValueError):
    """Raised when Pytro-NOVA cannot decode a NOVA file or EIS dataset."""


class NovaDatasetSelectionRequired(ValueError):
    """Raised when a NOVA file contains more than one EIS dataset."""

    def __init__(self, path: Path, datasets: list[pd.DataFrame]):
        self.path = Path(path)
        self.datasets = datasets
        names = ", ".join(str(frame.attrs.get("nova_dataset", "EIS")) for frame in datasets)
        super().__init__(
            f"{self.path.name} contains multiple EIS datasets ({names}). "
            "Choose one in the EIS Gold Studio open dialog."
        )


def pytro_nova_reader_path() -> Path:
    """Return the Pytro-NOVA ``nox_reader.py`` installed on this system."""
    configured = os.environ.get("PYTRO_NOVA_READER", "").strip()
    candidates = [
        Path(configured) if configured else None,
        Path("/usr/share/pytro-nova/backend/nox_reader.py"),
        Path("/usr/local/share/pytro-nova/backend/nox_reader.py"),
    ]
    for candidate in candidates:
        if candidate is not None and candidate.is_file():
            return candidate
    raise PytroNovaUnavailableError(
        "Pytro-NOVA's NOVA decoder is not installed. Install Pytro-NOVA 3.9.5 "
        "or set PYTRO_NOVA_READER to its backend/nox_reader.py path."
    )


def write_bundled_nova_result(source_path: str, result_path: str) -> None:
    """Write the child decoder's result without relying on a Windows console."""
    try:
        from nox_reader import read_nox

        payload = json.dumps({"document": read_nox(source_path)}, allow_nan=False)
    except Exception as exc:
        payload = json.dumps({"error": str(exc) or type(exc).__name__})
    Path(result_path).write_text(payload, encoding="utf-8")


def _run_decoder(path: Path, timeout_seconds: int) -> tuple[str | dict, str]:
    if getattr(sys, "frozen", False):
        with TemporaryDirectory(prefix="eis-nova-") as temp_dir:
            output = Path(temp_dir) / "result.json"
            env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
            result = subprocess.run(
                [sys.executable, "--decode-nova", str(path), str(output)],
                check=False, capture_output=True, timeout=timeout_seconds, env=env,
            )
            if result.returncode or not output.is_file():
                return "", f"bundled decoder exited with code {result.returncode}"
            decoded = json.loads(output.read_text(encoding="utf-8"))
            return decoded.get("document", ""), decoded.get("error", "")

    reader = pytro_nova_reader_path()
    result = subprocess.run(
        [sys.executable, str(reader), "--json", str(path)],
        check=False, capture_output=True, encoding="utf-8", timeout=timeout_seconds,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
    )
    if result.returncode:
        return "", (result.stderr or result.stdout or "unknown decoder error").strip()
    return result.stdout, ""


def decode_nova_document(path: str | Path, *, timeout_seconds: int = 180) -> dict:
    """Decode one ``.nox`` file to Pytro-NOVA's JSON-compatible document."""
    path = Path(path)
    if not path.is_file():
        raise NovaDecodeError(f"NOVA file does not exist: {path}")
    try:
        payload, detail = _run_decoder(path, timeout_seconds)
        document = json.loads(payload) if not detail and isinstance(payload, str) else payload
    except subprocess.TimeoutExpired as exc:
        raise NovaDecodeError(
            f"Pytro-NOVA timed out after {timeout_seconds} seconds while reading {path.name}."
        ) from exc
    except OSError as exc:
        raise NovaDecodeError(f"Could not start Pytro-NOVA: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise NovaDecodeError(
            f"Pytro-NOVA returned invalid JSON for {path.name}: {exc}"
        ) from exc
    if detail:
        if "Unknown stream version 0.0" in detail:
            try:
                with path.open("rb") as handle:
                    contains_data = any(
                        any(chunk)
                        for chunk in iter(lambda: handle.read(1024 * 1024), b"")
                    )
            except OSError:
                contains_data = True
            if not contains_data:
                raise NovaDecodeError(
                    f"{path.name} contains only zero bytes; it has no recoverable NOVA data."
                )
        raise NovaDecodeError(f"Pytro-NOVA could not read {path.name}: {detail}")
    if not isinstance(document, dict):
        raise NovaDecodeError(f"Pytro-NOVA returned an invalid document for {path.name}.")
    return document


def _column_index(dataset: dict) -> tuple[dict[str, int], dict[str, str]]:
    columns = dataset.get("columns", [])
    if not isinstance(columns, list):
        raise NovaDecodeError("Pytro-NOVA dataset has no valid column description.")
    indices: dict[str, int] = {}
    labels: dict[str, str] = {}
    for index, column in enumerate(columns):
        if not isinstance(column, dict) or not isinstance(column.get("key"), str):
            continue
        key = column["key"]
        indices[key] = index
        labels[key] = str(column.get("label", key))
    return indices, labels


def _eis_frame(dataset: dict, document: dict, source_path: Path) -> pd.DataFrame:
    name = str(dataset.get("name", "EIS"))
    indices, labels = _column_index(dataset)
    required = ("frequency_hz", "z_real_ohm", "neg_z_imag_ohm")
    missing = [key for key in required if key not in indices]
    if missing:
        raise NovaDecodeError(f"{name} is missing Pytro-NOVA column(s): {', '.join(missing)}")

    try:
        values = np.asarray(dataset.get("values", []), dtype=float)
    except (TypeError, ValueError) as exc:
        raise NovaDecodeError(f"{name} contains non-numeric values.") from exc
    if values.ndim != 2 or values.shape[1] < len(indices):
        raise NovaDecodeError(f"{name} has an invalid row/column layout.")

    frequency = values[:, indices["frequency_hz"]]
    zreal = values[:, indices["z_real_ohm"]]
    # Pytro-NOVA explicitly exposes the plotted positive -Z'' ordinate.
    # Gold Studio fits conventional complex impedance, so Z'' is its negative.
    zimag = -values[:, indices["neg_z_imag_ohm"]]
    valid = np.isfinite(frequency) & np.isfinite(zreal) & np.isfinite(zimag) & (frequency > 0)
    frame = pd.DataFrame({
        "frequency_Hz": frequency[valid],
        "Zreal_ohm": zreal[valid],
        "Zimag_ohm": zimag[valid],
    })
    if "z_mod_ohm" in indices:
        frame["impedance_magnitude_ohm"] = values[valid, indices["z_mod_ohm"]]
    if "neg_phase_deg" in indices:
        frame["phase_deg"] = -values[valid, indices["neg_phase_deg"]]
    frame = frame.sort_values("frequency_Hz", ascending=False).reset_index(drop=True)
    if len(frame) < 4:
        raise NovaDecodeError(f"{name} contains too few valid positive-frequency EIS points.")

    metadata = document.get("metadata", {})
    warnings = [str(item) for item in document.get("warnings", [])]
    frame.attrs.update({
        "source_path": str(source_path),
        "source_columns": {
            "frequency_Hz": labels.get("frequency_hz", "Frequency (Hz)"),
            "Zreal_ohm": labels.get("z_real_ohm", "Z' (ohm)"),
            "Zimag_ohm": labels.get("neg_z_imag_ohm", "-Z'' (ohm)"),
            "source_index": None,
            "impedance_magnitude_ohm": labels.get("z_mod_ohm") if "z_mod_ohm" in indices else None,
            "phase_deg": labels.get("neg_phase_deg") if "neg_phase_deg" in indices else None,
            "time_s": None,
            "potential_V": None,
        },
        "imaginary_sign_converted": True,
        "imaginary_sign_assumption": None,
        "phase_sign_converted": "neg_phase_deg" in indices,
        "import_warnings": warnings,
        "import_format": {
            "file_format": "Metrohm Autolab NOVA (.nox) via Pytro-NOVA",
            "decoder": "Pytro-NOVA",
            "dataset": name,
        },
        "nova_dataset": name,
        "nova_metadata": metadata if isinstance(metadata, dict) else {},
        "nova_all_dataset_count": len(document.get("datasets", [])),
    })
    return frame


def nova_eis_frames_from_document(
    document: dict, source_path: str | Path
) -> list[pd.DataFrame]:
    """Convert every explicitly decoded Pytro-NOVA EIS dataset to a DataFrame."""
    source_path = Path(source_path)
    datasets = document.get("datasets", [])
    if not isinstance(datasets, list):
        raise NovaDecodeError("Pytro-NOVA document has no valid dataset list.")
    frames = [
        _eis_frame(dataset, document, source_path)
        for dataset in datasets
        if isinstance(dataset, dict) and str(dataset.get("kind", "")).upper() == "EIS"
    ]
    if not frames:
        kinds = sorted({
            str(dataset.get("kind", "unknown"))
            for dataset in datasets if isinstance(dataset, dict)
        })
        detail = f" Decoded dataset types: {', '.join(kinds)}." if kinds else ""
        raise NovaDecodeError(
            f"Pytro-NOVA found no populated EIS spectrum in {source_path.name}.{detail}"
        )
    return frames


def read_nova_eis_datasets(path: str | Path) -> list[pd.DataFrame]:
    """Decode a NOVA file and return all of its EIS datasets."""
    path = Path(path)
    frames = nova_eis_frames_from_document(decode_nova_document(path), path)
    if getattr(sys, "frozen", False):
        location = "Bundled Pytro-NOVA 3.9.5"
    else:
        location = str(pytro_nova_reader_path())
    for frame in frames:
        frame.attrs["import_format"]["decoder_path"] = location
    return frames


def nova_dataset_label(frame: pd.DataFrame) -> str:
    """Return a concise, unique GUI label for a decoded NOVA EIS dataset."""
    name = str(frame.attrs.get("nova_dataset", "EIS"))
    frequencies = frame["frequency_Hz"].to_numpy(float)
    return (
        f"{name} — {len(frame)} points — "
        f"{float(np.min(frequencies)):.6g} to {float(np.max(frequencies)):.6g} Hz"
    )

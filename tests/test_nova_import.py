from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from eis_studio.io_utils import read_eis
from eis_studio.nova_import import (
    NovaDecodeError,
    NovaDatasetSelectionRequired,
    decode_nova_document,
    nova_dataset_label,
    nova_eis_frames_from_document,
    read_nova_eis_datasets,
)


def _document():
    return {
        "metadata": {
            "file": "study.nox",
            "procedure": "Optimization_Cholestrol",
            "instrument": "test instrument",
        },
        "warnings": ["decoder audit note"],
        "datasets": [
            {
                "name": "CV 1",
                "kind": "CV",
                "columns": [],
                "values": [],
            },
            {
                "name": "EIS 1",
                "kind": "EIS",
                "columns": [
                    {"key": "frequency_hz", "label": "Frequency (Hz)"},
                    {"key": "z_real_ohm", "label": "Z' (ohm)"},
                    {"key": "neg_z_imag_ohm", "label": "-Z'' (ohm)"},
                    {"key": "z_mod_ohm", "label": "|Z| (ohm)"},
                    {"key": "neg_phase_deg", "label": "-Phase (deg)"},
                ],
                "values": [
                    [1.0, 40.0, 12.0, 41.761, 16.699],
                    [1000.0, 10.0, 2.0, 10.198, 11.310],
                    [100.0, 15.0, 4.0, 15.524, 14.931],
                    [10.0, 25.0, 8.0, 26.249, 17.745],
                ],
            },
            {
                "name": "EIS 2",
                "kind": "EIS",
                "columns": [
                    {"key": "frequency_hz", "label": "Frequency (Hz)"},
                    {"key": "z_real_ohm", "label": "Z' (ohm)"},
                    {"key": "neg_z_imag_ohm", "label": "-Z'' (ohm)"},
                ],
                "values": [
                    [1000.0, 20.0, 3.0],
                    [100.0, 30.0, 5.0],
                    [10.0, 45.0, 9.0],
                    [1.0, 70.0, 15.0],
                ],
            },
        ],
    }


def test_pytro_document_maps_all_eis_datasets_and_signs(monkeypatch):
    def unexpected_reader_lookup():
        pytest.fail("Converting decoded data should not require an installed reader.")

    monkeypatch.setattr("eis_studio.nova_import.pytro_nova_reader_path", unexpected_reader_lookup)
    frames = nova_eis_frames_from_document(_document(), Path("study.nox"))

    assert [frame.attrs["nova_dataset"] for frame in frames] == ["EIS 1", "EIS 2"]
    first = frames[0]
    assert first["frequency_Hz"].tolist() == [1000.0, 100.0, 10.0, 1.0]
    assert first["Zimag_ohm"].tolist() == [-2.0, -4.0, -8.0, -12.0]
    assert first["phase_deg"].tolist() == pytest.approx(
        [-11.310, -14.931, -17.745, -16.699]
    )
    assert first.attrs["imaginary_sign_converted"] is True
    assert first.attrs["phase_sign_converted"] is True
    assert first.attrs["import_format"]["decoder"] == "Pytro-NOVA"
    assert "EIS 1" in nova_dataset_label(first)
    assert "4 points" in nova_dataset_label(first)


def test_read_eis_requires_explicit_choice_for_multi_spectrum_nova(monkeypatch):
    frames = nova_eis_frames_from_document(_document(), Path("study.nox"))
    monkeypatch.setattr(
        "eis_studio.io_utils.read_nova_eis_datasets", lambda _path: frames
    )

    with pytest.raises(NovaDatasetSelectionRequired):
        read_eis("study.nox")
    selected = read_eis("study.nox", nova_dataset="EIS 2")
    assert selected.attrs["nova_dataset"] == "EIS 2"
    assert np.all(selected["Zimag_ohm"].to_numpy() < 0)


def test_all_zero_nova_file_reports_unrecoverable_data(tmp_path, monkeypatch):
    path = tmp_path / "empty_measurement.nox"
    path.write_bytes(bytes(4096))
    monkeypatch.setattr(
        "eis_studio.nova_import.pytro_nova_reader_path",
        lambda: Path("/installed/pytro/nox_reader.py"),
    )
    monkeypatch.setattr(
        "eis_studio.nova_import.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1,
            stderr="ERROR: Unknown stream version 0.0",
            stdout="",
        ),
    )

    with pytest.raises(NovaDecodeError, match="only zero bytes"):
        decode_nova_document(path)


def test_frozen_decoder_reads_utf8_result_file(tmp_path, monkeypatch):
    import json
    import sys

    source = tmp_path / "échantillon NOVA.nox"
    source.touch()
    document = _document()
    document["metadata"]["file"] = source.name

    def run_decoder(command, **kwargs):
        assert command[:3] == [sys.executable, "--decode-nova", str(source)]
        assert kwargs["timeout"] == 180
        Path(command[3]).write_text(json.dumps({"document": document}, ensure_ascii=False), encoding="utf-8")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr("eis_studio.nova_import.subprocess.run", run_decoder)
    assert decode_nova_document(source) == document
    frames = read_nova_eis_datasets(source)
    assert len(frames) == 2
    assert frames[0].attrs["import_format"]["decoder_path"] == "Bundled Pytro-NOVA 3.9.5"

from __future__ import annotations

import zipfile

import pytest
from fastapi import HTTPException

from backend.app.api.v1 import _safe_extract_zip


def test_safe_zip_extracts_only_supported_materials(tmp_path) -> None:
    archive = tmp_path / "materials.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("资料/目录.xlsx", b"fixture-xlsx-bytes")
        bundle.writestr("资料/readme.txt", b"ignored")
    destination = tmp_path / "out"
    extracted = _safe_extract_zip(archive, destination, 1024 * 1024)
    assert extracted == ["资料/目录.xlsx"]
    assert (destination / "资料" / "目录.xlsx").read_bytes() == b"fixture-xlsx-bytes"
    assert not (destination / "资料" / "readme.txt").exists()


def test_safe_zip_rejects_path_traversal(tmp_path) -> None:
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../escape.pdf", b"not-a-real-pdf")
    with pytest.raises(HTTPException) as exc_info:
        _safe_extract_zip(archive, tmp_path / "out", 1024 * 1024)
    assert exc_info.value.status_code == 400

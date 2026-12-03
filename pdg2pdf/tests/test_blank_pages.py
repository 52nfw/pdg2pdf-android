"""整包都是 0xFF 的占位包，要报"纯空白数据"而不是"未识别"。"""
from __future__ import annotations

import zipfile

import pytest

from pdg2pdf.converter import _is_blank_data, convert_book


def test_blank_detector():
    assert _is_blank_data(b"\xff" * 2048) is True
    assert _is_blank_data(b"\xff" * 100) is False          # 太短，不判
    assert _is_blank_data(b"\xff" * 1000 + b"\x00") is False  # 有一个非 0xFF
    assert _is_blank_data(b"\x48\x48" + b"\xff" * 2046) is False  # 有 PDG 头


def test_all_blank_package(tmp_path):
    src = tmp_path / "blank.zip"
    with zipfile.ZipFile(src, "w") as archive:
        archive.writestr("blank/bok001.pdg", b"\xff" * 4096)
        archive.writestr("blank/000001.pdg", b"\xff" * 8192)
        archive.writestr("blank/cov001.pdg", b"\xff" * 4096)
    with pytest.raises(RuntimeError) as caught:
        convert_book(src, tmp_path / "out.pdf")
    message = str(caught.value)
    assert "纯空白数据" in message
    assert "unrecognized" not in message

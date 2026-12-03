"""WinZip AES（compress_type=99）读取测试。

真实样本：很多新超星包用 AES-256，标准库 zipfile 直接抛 NotImplementedError。
这里用 pycryptodome 作为独立参考实现生成 AE-2 包，再验证解析/解密/解压逐字节一致。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

Crypto = pytest.importorskip("Crypto", reason="仅本机测试需要 pycryptodome 生成 AES 包")

sys.path.insert(0, str(Path(__file__).parent))
from make_aes_zip import write_aes_zip  # noqa: E402

from pdg2pdf.converter import convert_book  # noqa: E402
from pdg2pdf.winzip_aes import WinZipAesReader  # noqa: E402

SAMPLES = Path(__file__).parent / "test_data"


def _members():
    return {
        f"{i:06d}.pdg": (SAMPLES / f"{i:06d}.pdg").read_bytes()
        for i in (7, 21)
    }


@pytest.fixture()
def aes_zip(tmp_path):
    path = tmp_path / "aes.zip"
    write_aes_zip(path, _members(), "s3cret")
    return path


def test_aes_entry_decrypts_byte_exact(aes_zip):
    import zipfile

    archive = zipfile.ZipFile(aes_zip)
    infos = archive.infolist()
    assert all(item.compress_type == 99 for item in infos)

    reader = WinZipAesReader(aes_zip)
    try:
        assert reader.try_password(b"wrong", infos) is False
        assert reader.try_password(b"s3cret", infos) is True
        for info in infos:
            assert reader.read(info) == _members()[info.filename]
    finally:
        reader.close()


def test_aes_zip_converts_with_password_table(aes_zip, tmp_path):
    out = tmp_path / "out.pdf"
    result = convert_book(aes_zip, out, passwords=["nope", "s3cret"])
    assert result.page_count == 2
    assert not result.warnings








def test_aes_zip_without_password_reports_clearly(aes_zip):
    with pytest.raises(RuntimeError) as error:
        convert_book(aes_zip, aes_zip.with_suffix(".pdf"))
    assert "AES" in str(error.value)



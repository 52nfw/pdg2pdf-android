import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from pdg2pdf.converter import convert_book, open_book

SAMPLES = Path(__file__).parent / "test_data"


def _page(path: Path, color="white"):
    Image.new("RGB", (200, 260), color).save(path, quality=80)


def test_reading_order_matches_superstar_layout(tmp_path):
    book = tmp_path / "ordered"
    book.mkdir()
    for name in ["000002.jpg", "000001.jpg", "bok001.jpg", "leg001.jpg", "att001.jpg",
                 "fow001.jpg", "dir001.jpg", "cov001.jpg", "!00001.jpg", "!00002.jpg"]:
        _page(book / name, "gray")
    source = open_book(book)
    try:
        names = [Path(page.name).name for page in source.pages]
    finally:
        source.close()
    assert names == [
        "cov001.jpg",
        "bok001.jpg",
        "leg001.jpg",
        "fow001.jpg",
        "!00001.jpg",
        "!00002.jpg",
        "dir001.jpg",
        "000001.jpg",
        "000002.jpg",
        "att001.jpg",
    ]


def test_body_pages_keep_numeric_order_after_cover(tmp_path):
    book = tmp_path / "numeric"
    book.mkdir()
    for index in (1, 2, 10, 11, 3):
        _page(book / f"{index:06d}.jpg", "gray")
    _page(book / "cov001.jpg", "black")
    source = open_book(book)
    try:
        names = [Path(page.name).name for page in source.pages]
    finally:
        source.close()
    assert names[0] == "cov001.jpg"
    assert names[1:] == ["000001.jpg", "000002.jpg", "000003.jpg", "000010.jpg", "000011.jpg"]


def test_single_pdg_file_converts(tmp_path):
    single = tmp_path / "000001.pdg"
    shutil.copy(SAMPLES / "000001.pdg", single)
    result = convert_book(single, tmp_path / "single.pdf")
    assert result.page_count == 1


def test_encrypted_zip_tries_password_list(tmp_path):
    if not shutil.which("zip"):
        pytest.skip("需要 zip 命令来生成加密压缩包")
    book = tmp_path / "book"
    book.mkdir()
    shutil.copy(SAMPLES / "000001.pdg", book / "000001.pdg")
    shutil.copy(SAMPLES / "000002.pdg", book / "000002.pdg")
    archive = tmp_path / "locked.zip"
    subprocess.run(["zip", "-q", "-P", "correct-horse", str(archive), "000001.pdg", "000002.pdg"],
                   cwd=book, check=True)
    assert zipfile.ZipFile(archive).infolist()[0].flag_bits & 0x1

    result = convert_book(archive, tmp_path / "locked.pdf", passwords=["nope", "wrong-pass", "correct-horse"])
    assert result.page_count == 2


def test_encrypted_zip_without_matching_password_reports_clearly(tmp_path):
    if not shutil.which("zip"):
        pytest.skip("需要 zip 命令来生成加密压缩包")
    book = tmp_path / "book2"
    book.mkdir()
    shutil.copy(SAMPLES / "000001.pdg", book / "000001.pdg")
    archive = tmp_path / "locked2.zip"
    subprocess.run(["zip", "-q", "-P", "only-this", str(archive), "000001.pdg"], cwd=book, check=True)
    with pytest.raises(RuntimeError, match="密码表"):
        convert_book(archive, tmp_path / "locked2.pdf", passwords=["a", "b"])


def test_page_order_handles_bang_prefix_with_different_digit_widths():
    """`!0001`（四位）也要当封面，不能因为位数不同被排到正文后面。"""
    from pdg2pdf.converter import _build_pages

    names = ["!0001.pdg", "!0002.pdg", "bok001.pdg", "000001.pdg", "000002.pdg"]
    pages = _build_pages([(name, lambda: b"") for name in names])
    ordered = [page.name for page in pages]
    assert ordered[0] == "!0001.pdg"
    assert ordered.index("bok001.pdg") == 1
    assert ordered[-1] == "!0002.pdg"


def test_cov002_is_back_cover_not_body():
    from pdg2pdf.converter import _build_pages

    names = ["cov001.pdg", "cov002.pdg", "000001.pdg", "000002.pdg"]
    ordered = [page.name for page in _build_pages([(n, lambda: b"") for n in names])]
    assert ordered == ["cov001.pdg", "000001.pdg", "000002.pdg", "cov002.pdg"]


def test_bang_pages_are_toc_when_cov_exists():
    """真实包（黎族文化适应）里 `!00001..!00003` 是目录页，cov001 才是封面。"""
    from pdg2pdf.converter import _build_pages

    names = ["!00001.pdg", "!00002.pdg", "!00003.pdg", "cov001.pdg", "cov002.pdg",
             "fow001.pdg", "leg001.pdg", "000001.pdg", "000002.pdg"]
    ordered = [page.name for page in _build_pages([(n, lambda: b"") for n in names])]
    assert ordered == [
        "cov001.pdg", "leg001.pdg", "fow001.pdg",
        "!00001.pdg", "!00002.pdg", "!00003.pdg",
        "000001.pdg", "000002.pdg", "cov002.pdg",
    ]

    # 没有 cov 族的老书，`!00001` 仍然是封面、`!00002` 是封底
    old = ["!00001.pdg", "!00002.pdg", "000001.pdg"]
    assert [p.name for p in _build_pages([(n, lambda: b"") for n in old])] == [
        "!00001.pdg", "000001.pdg", "!00002.pdg"
    ]


def test_meta_xml_metadata_is_parsed(tmp_path):
    """真实包（黎族文化适应）只有 meta.xml，没有 bookinfo.dat，元数据也要能读出来。"""
    from pdg2pdf.converter import open_book, _read_info_bytes

    raw = (
        '<?xml version="1.0" encoding="utf-8"?><meta><title>黎族文化适应的心理学研究</title>'
        "<creator>王挺著</creator><publisher>江西人民出版社</publisher>"
        "<date>2021.06</date><pages>277</pages><ssid>15385371</ssid></meta>"
    ).encode()
    info = _read_info_bytes(raw)
    assert info["书名"] == "黎族文化适应的心理学研究"
    assert info["作者"] == "王挺著"
    assert info["出版社"] == "江西人民出版社"
    assert info["出版日期"] == "2021.06"

    book = tmp_path / "book"
    book.mkdir()
    (book / "meta.xml").write_bytes(raw)
    for name in ["cov001.pdg", "000001.pdg"]:
        (book / name).write_bytes(b"HH")
    source = open_book(book)
    try:
        assert source.info()["书名"] == "黎族文化适应的心理学研究"
    finally:
        source.close()

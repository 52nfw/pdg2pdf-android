"""P4（PBM）直通路径的单元测试。

超星的书里 DjVu 页分两种：289/295 是纯黑白 JB2 文字层，6 页带 IW44 背景。
黑白页走 P4 → 1bpc 直通，省掉「PBM → 8 位灰度 → PNG」这一圈；这条路径最容易
错的地方是位语义（PBM 里 1 = 黑，PDF DeviceGray 1bpc 里 1 = 白）和行宽补位，
所以测试盯着这两点，而不是只数页数。
"""

from __future__ import annotations

import pytest
from pypdf import PdfReader

from pdg2pdf.pdfwrite import pnm_bitonal_to_pdf


def _pbm(width: int, height: int, rows: list[bytes]) -> bytes:
    stride = (width + 7) // 8
    body = b"".join(row.ljust(stride, b"\x00")[:stride] for row in rows)
    return b"P4\n%d %d\n" % (width, height) + body


def _image_stream(pdf_bytes: bytes):
    reader = PdfReader(__import__("io").BytesIO(pdf_bytes))
    page = reader.pages[0]
    xobject = page["/Resources"]["/XObject"]["/Im0"].get_object()
    # pypdf 的 get_data() 已经按 /Filter 解过 Flate，别再解一次
    return page, xobject, xobject.get_data()


def test_black_pixels_invert_to_zero():
    """PBM 的 1（黑）必须在 PDF 位流里变成 0。"""
    pbm = _pbm(8, 1, [b"\xff"])  # 整行 8 个黑点
    stream = _image_stream(pnm_bitonal_to_pdf(pbm, 300))[2]
    assert stream == b"\x00"


def test_white_pixels_invert_to_one():
    pbm = _pbm(8, 1, [b"\x00"])  # 整行白
    stream = _image_stream(pnm_bitonal_to_pdf(pbm, 300))[2]
    assert stream == b"\xff"


def test_mixed_bits_keep_position():
    """位序不能镜像：0b1000_0000 是「最左一个黑点」。"""
    pbm = _pbm(8, 1, [b"\x80"])
    stream = _image_stream(pnm_bitonal_to_pdf(pbm, 300))[2]
    assert stream == bytes([0b0111_1111])


def test_partial_byte_row_pads_white():
    """宽度不是 8 的倍数时，补位必须是白（1），否则右边会多一条黑边。"""
    pbm = _pbm(3, 1, [b"\x00"])
    stream = _image_stream(pnm_bitonal_to_pdf(pbm, 300))[2]
    assert stream == bytes([0b111_11111])


def test_page_size_and_depth():
    pdf = pnm_bitonal_to_pdf(_pbm(736, 1120, [b"\x00"] * 1120), 100)
    page, xobject, stream = _image_stream(pdf)
    assert xobject["/BitsPerComponent"] == 1
    assert (xobject["/Width"], xobject["/Height"]) == (736, 1120)
    # 100 dpi：736 px / 100 * 72 = 529.92 pt，1120 px → 806.4 pt
    assert pytest.approx(float(page.mediabox.width), abs=0.01) == 529.92
    assert pytest.approx(float(page.mediabox.height), abs=0.01) == 806.4
    assert len(stream) == ((736 + 7) // 8) * 1120


def test_truncated_body_rejected():
    pbm = b"P4\n16 2\n" + b"\x00" * 2  # 少了 2 字节
    with pytest.raises(ValueError):
        pnm_bitonal_to_pdf(pbm, 300)


def test_non_pbm_rejected():
    with pytest.raises(ValueError):
        pnm_bitonal_to_pdf(b"P5\n4 4\n255\n" + b"\x00" * 16, 300)


def test_multiple_whitespace_in_header():
    """PNM 规范允许 header 用任意空白分隔，不能只认单个空格。"""
    pbm = b"P4\n  8   1\n\xff"
    stream = _image_stream(pnm_bitonal_to_pdf(pbm, 300))[2]
    assert stream == b"\x00"
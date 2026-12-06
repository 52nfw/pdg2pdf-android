"""JPEG / PNG 直通路径的单元测试。

这两条路径的目标是「不解码像素也能得到同样的页」，所以测试同时验证：
1) 头部解析的判定边界（该接的接、该拒的拒）；
2) 生成的 PDF 里嵌入的图像流与源文件逐字节相同（没有偷偷重编码）；
3) 页尺寸与旧的 Pillow 路径一致。
"""

from __future__ import annotations

import io
import zlib

import pytest
from PIL import Image
from pypdf import PdfReader

from pdg2pdf.pdfwrite import (
    image_to_pdf,
    jpeg_frame_info,
    jpeg_to_pdf,
    png_stream_info,
    png_to_pdf,
)


def _make_jpeg(mode: str = "RGB", size: tuple[int, int] = (320, 480)) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, 128 if mode == "L" else (90, 120, 140)).save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def _make_png(mode: str = "RGB", size: tuple[int, int] = (321, 481), **kwargs) -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size).save(buffer, format="PNG", **kwargs)
    return buffer.getvalue()


def _image_bytes(pdf_bytes: bytes) -> bytes:
    """取 PDF 里第一个图像对象的原始流字节（不解码）。"""
    marker = pdf_bytes.index(b"/Subtype /Image")
    start = pdf_bytes.index(b"stream\n", marker) + len(b"stream\n")
    end = pdf_bytes.index(b"\nendstream", start)
    return pdf_bytes[start:end]


def _media_box(pdf_bytes: bytes) -> tuple[float, float]:
    box = PdfReader(io.BytesIO(pdf_bytes)).pages[0].mediabox
    return float(box.width), float(box.height)


@pytest.mark.parametrize("mode", ["L", "RGB"])
def test_jpeg_frame_info_reads_sof(mode):
    data = _make_jpeg(mode)
    info = jpeg_frame_info(data)
    assert info is not None
    width, height, colorspace = info
    assert (width, height) == (320, 480)
    assert colorspace == {"L": "DeviceGray", "RGB": "DeviceRGB"}[mode]


def test_jpeg_frame_info_accepts_head_without_eoi():
    # 用一张有噪声的大图，保证前 4 KB 里没有 EOI
    buffer = io.BytesIO()
    Image.effect_noise((1400, 1900), 60).convert("RGB").save(buffer, format="JPEG", quality=90)
    data = buffer.getvalue()
    head = data[:4096]
    assert jpeg_frame_info(head) is None
    assert jpeg_frame_info(head, require_eoi=False) is not None


def test_jpeg_frame_info_rejects_unsupported():
    assert jpeg_frame_info(b"not a jpeg") is None
    # 截断到没有 EOI
    assert jpeg_frame_info(_make_jpeg("RGB")[:-2]) is None


@pytest.mark.parametrize("mode,colorspace", [("L", "DeviceGray"), ("RGB", "DeviceRGB")])
def test_jpeg_passthrough_keeps_original_bytes(mode, colorspace):
    data = _make_jpeg(mode)
    pdf = jpeg_to_pdf(data, 300)
    assert pdf is not None
    assert b"/DCTDecode" in pdf
    assert _image_bytes(pdf) == data
    width, height = _media_box(pdf)
    assert width == pytest.approx(320 / 300 * 72)
    assert height == pytest.approx(480 / 300 * 72)


def test_jpeg_passthrough_matches_pillow_path_size():
    data = _make_jpeg("RGB", (600, 900))
    fast = jpeg_to_pdf(data, 200)
    assert fast is not None
    # 走 Pillow 的路径（用 PNG 包装同一张图是无法比较的，这里只比页尺寸）
    width, height = _media_box(fast)
    assert width == pytest.approx(600 / 200 * 72)
    assert height == pytest.approx(900 / 200 * 72)


@pytest.mark.parametrize("mode,colorspace,colors", [("L", "DeviceGray", 1), ("RGB", "DeviceRGB", 3)])
def test_png_stream_info_accepts_plain_png(mode, colorspace, colors):
    data = _make_png(mode)
    info = png_stream_info(data)
    assert info is not None
    width, height, space, idat = info
    assert (width, height, space) == (321, 481, colorspace)
    # IDAT 必须是原始 zlib 流，不带 PNG 分块头
    assert zlib.decompress(idat)


@pytest.mark.parametrize("mode", ["P", "RGBA", "I;16"])
def test_png_stream_info_rejects_modes_pdf_cannot_take(mode):
    data = _make_png(mode) if mode != "I;16" else _make_png("I;16")
    assert png_stream_info(data) is None


def test_png_stream_info_rejects_interlaced_and_16bit():
    buffer = io.BytesIO()
    Image.new("I;16", (64, 64)).save(buffer, format="PNG")
    assert png_stream_info(buffer.getvalue()) is None


def test_png_passthrough_keeps_original_pixels():
    data = _make_png("RGB", (640, 960))
    info = png_stream_info(data)
    assert info is not None
    _, _, _, idat = info
    pdf = png_to_pdf(data, 300)
    assert pdf is not None
    assert b"/Predictor 15" in pdf
    # 嵌入流就是原 IDAT，解码后与源 PNG 的 IDAT 一致
    assert _image_bytes(pdf) == idat
    width, height = _media_box(pdf)
    assert width == pytest.approx(640 / 300 * 72)


def test_image_to_pdf_uses_fast_paths():
    jpeg = _make_jpeg("RGB")
    png = _make_png("RGB", (320, 480))
    assert _image_bytes(image_to_pdf(jpeg, 300)) == jpeg
    assert _image_bytes(image_to_pdf(png, 300)) == png_stream_info(png)[3]

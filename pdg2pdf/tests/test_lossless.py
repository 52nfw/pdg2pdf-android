import io
import os
from pathlib import Path
import subprocess

import pikepdf
import pytest
from PIL import Image, ImageDraw, ImageChops

from pdg2pdf.decoder import _probe_ccitt_g4
from pdg2pdf.pdfwrite import ccitt_g4_to_pdf


def _g4_page(size=(600, 800)):
    image = Image.new("L", size, 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((50, 50, 300, 300), fill=0)
    for x in range(0, size[0], 41):
        draw.line((x, 0, x, size[1]), fill=0)
    draw.text((60, 420), "GROUP 4 TEST", fill=0)
    bilevel = image.point(lambda value: 255 if value > 128 else 0).convert("1")
    buffer = io.BytesIO()
    bilevel.save(buffer, format="TIFF", compression="group4")
    tiff = buffer.getvalue()
    tags = Image.open(io.BytesIO(tiff)).tag_v2
    offset, count = tags[273], tags[279]
    offset = offset[0] if isinstance(offset, tuple) else offset
    count = count[0] if isinstance(count, tuple) else count
    return bilevel, tiff[offset : offset + count]


def _render(pdf_bytes, tmp_path):
    source = tmp_path / "page.pdf"
    source.write_bytes(pdf_bytes)
    prefix = tmp_path / "render"
    subprocess.run(
        ["pdftoppm", "-r", "200", "-png", "-singlefile", str(source), str(prefix)],
        check=True,
        capture_output=True,
    )
    return Image.open(tmp_path / "render.png").convert("L")


def test_probe_picks_white_dominant_polarity():
    bilevel, raw = _g4_page()
    white_is_zero = _probe_ccitt_g4(raw, 600, 800)
    assert white_is_zero is not None


def test_ccitt_stream_is_embedded_verbatim():
    _, raw = _g4_page()
    white_is_zero = _probe_ccitt_g4(raw, 600, 800)
    pdf = ccitt_g4_to_pdf(raw, 600, 800, 200, white_is_zero)
    assert raw in pdf, "G4 码流必须原样嵌入，不能重编码"
    with pikepdf.open(io.BytesIO(pdf)) as source:
        image = source.pages[0].images["/Im0"]
        assert image.Filter == pikepdf.Name("/CCITTFaxDecode")
        assert source.pages[0].mediabox[2] == pytest.approx(216.0, abs=0.01)


def test_ccitt_page_renders_with_correct_polarity(tmp_path):
    bilevel, raw = _g4_page()
    white_is_zero = _probe_ccitt_g4(raw, 600, 800)
    pdf = ccitt_g4_to_pdf(raw, 600, 800, 200, white_is_zero)
    rendered = _render(pdf, tmp_path)
    assert rendered.size == bilevel.size
    # 极性正确：页角是白底，矩形区域内是黑
    assert rendered.getpixel((590, 10)) > 230
    assert rendered.getpixel((150, 150)) < 30
    assert rendered.getpixel((100, 700)) > 230


def test_bitonal_bmp_is_embedded_without_expanding_to_gray(tmp_path):
    from pdg2pdf.decoder import pdg_decode_pure_bytes, _decode_size_for_pdg
    from pdg2pdf.pdfwrite import bitonal_bmp_to_pdf

    raw = Path(__file__).parent.joinpath("test_data/000007.pdg").read_bytes()
    width, height = _decode_size_for_pdg(raw)
    bmp, kind = pdg_decode_pure_bytes(raw, width, height)
    assert kind == "bmp"
    pdf = bitonal_bmp_to_pdf(bmp, 200)
    assert b"/BitsPerComponent 1" in pdf
    assert b"/ColorSpace /DeviceGray" in pdf
    # 单页产物应显著小于 8bit 灰度展开（930KB BMP → 约 150KB PDF）
    assert len(pdf) < len(bmp) // 4

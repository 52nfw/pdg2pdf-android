import io
import subprocess
import zlib

import pikepdf
import pytest
from PIL import Image

from pdg2pdf.pdfwrite import image_to_pdf


def _page_size(pdf_bytes):
    with pikepdf.open(io.BytesIO(pdf_bytes)) as pdf:
        box = pdf.pages[0].mediabox
        return float(box[2]) - float(box[0]), float(box[3]) - float(box[1])


def _jpeg_bytes(size=(400, 560), color=(30, 120, 200), mode="RGB"):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


def test_jpeg_is_embedded_without_recompression():
    data = _jpeg_bytes()
    pdf = image_to_pdf(data, 300)
    width, height = _page_size(pdf)
    assert width == pytest.approx(400 / 300 * 72, abs=0.01)
    assert height == pytest.approx(560 / 300 * 72, abs=0.01)
    with pikepdf.open(io.BytesIO(pdf)) as source:
        image = source.pages[0].images["/Im0"]
        assert image.Filter == pikepdf.Name("/DCTDecode")
        raw = bytes(image.read_raw_bytes())
        assert raw == data, "JPEG 应原样嵌入，避免二次压缩"


def test_grayscale_jpeg_uses_device_gray():
    data = _jpeg_bytes(mode="L", color=128)
    pdf = image_to_pdf(data, 150)
    with pikepdf.open(io.BytesIO(pdf)) as source:
        image = source.pages[0].images["/Im0"]
        assert image.ColorSpace == pikepdf.Name("/DeviceGray")


def test_png_with_alpha_is_flattened_and_renders(tmp_path):
    image = Image.new("RGBA", (120, 160), (0, 0, 0, 0))
    image.paste((10, 200, 30, 255), (0, 0, 60, 160))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    pdf = image_to_pdf(buffer.getvalue(), 72)
    assert _page_size(pdf) == pytest.approx((120, 160), abs=0.01)

    out = tmp_path / "page"
    source = tmp_path / "page.pdf"
    source.write_bytes(pdf)
    subprocess.run(
        ["pdftoppm", "-r", "72", "-png", "-singlefile", str(source), str(out)],
        check=True,
        capture_output=True,
    )
    rendered = Image.open(tmp_path / "page.png").convert("RGB")
    assert rendered.getpixel((30, 80))[1] > 150, "绿色区域应保留"
    assert min(rendered.getpixel((90, 80))) > 240, "透明区域应合成为白底"


def test_page_is_a_single_self_contained_page():
    pdf = image_to_pdf(_jpeg_bytes(), 200)
    with pikepdf.open(io.BytesIO(pdf)) as source:
        assert len(source.pages) == 1
        assert source.check_pdf_syntax() == []
    assert pdf.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf[-32:]
    assert zlib  # 保留导入用于说明 Flate 路径

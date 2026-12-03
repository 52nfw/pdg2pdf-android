"""TIFF 兜底解码测试（对应真机上 "decoder libtiff not available" 的跳过）。

Pillow 的 TIFF 读取在 Android 上必须走 libtiff，任何非 raw 压缩都会失败，所以
这些样本在我们自己的兜底实现里必须能解出来，且像素与 Pillow（本机有 libtiff）一致。
"""

from __future__ import annotations

import io
import zipfile

import pytest
from PIL import Image, ImageDraw

from pdg2pdf import tiff_fallback
from pdg2pdf.converter import convert_book


def _sample() -> Image.Image:
    image = Image.new("1", (1200, 1600), 1)
    draw = ImageDraw.Draw(image)
    for index, y in enumerate(range(0, 1600, 160)):
        draw.rectangle((40, y, 1160, y + 80), fill=0)
    draw.rectangle((100, 100, 400, 300), outline=0, width=6)
    return image


def _tiff(compression: str | None) -> bytes:
    image = _sample()
    buffer = io.BytesIO()
    image.save(buffer, format="TIFF", **({} if compression is None else {"compression": compression}))
    return buffer.getvalue()


@pytest.mark.parametrize("compression", ["tiff_lzw", "packbits", "tiff_deflate", None])
def test_non_fax_tiff_matches_pillow(compression):
    raw = _tiff(compression)
    data, kind, _hint = tiff_fallback.render(raw)
    assert kind == "png"
    got = Image.open(io.BytesIO(data)).convert("1")
    ref = Image.open(io.BytesIO(raw)).convert("1")
    assert list(got.getdata()) == list(ref.getdata())


def test_group4_reports_strips_and_rows():
    raw = _tiff("group4")
    data, kind, hint = tiff_fallback.render(raw)
    assert kind == "ccitt"
    assert hint["width"] == 1200 and hint["height"] == 1600
    assert len(hint["strips"]) >= 1
    assert sum(hint["rows"]) == 1600
    # 单条 strip 的情况也要给出 strips，交给多 strip 拼接函数统一处理
    assert hint["strips"][0][:1] and data


def test_converter_converts_all_tiff_variants(tmp_path):
    archive = tmp_path / "tiff.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for index, compression in enumerate(["group4", "tiff_lzw", "packbits", "tiff_deflate", None], 1):
            handle.writestr(f"{index:06d}.pdg", _tiff(compression))
    result = convert_book(archive, tmp_path / "tiff.pdf")
    assert result.page_count == 5
    assert not result.warnings

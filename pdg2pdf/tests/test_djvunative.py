"""内置 DjVu 解码器（libpdg2pdf_djvu.so）的测试。

背景：超星书包里整本都是 DjVu 载荷时，旧版只能找外部 ddjvu，安卓上必然 0 页。
现在解码器随包分发（djvu-rs，MIT），这组测试盯三件事：
1) 库真的能被加载，加载失败时有可读原因；
2) 真页能渲染出与容器声明一致的尺寸，且黑白页给 P4；
3) 坏数据抛 RuntimeError 而不是崩掉进程（Python 侧拿不到段错误，崩了就是闪退）。
另外带一条与 DjVuLibre 的交叉校验：装了 ddjvu 的机器上逐像素比，没装就跳过。
"""

from __future__ import annotations

import pathlib
import shutil
import subprocess

import pytest

from pdg2pdf import decoder, djvunative

DATA = pathlib.Path(__file__).parent / "test_data"

needs_lib = pytest.mark.skipif(not djvunative.available(), reason="内置 DjVu 解码器不可用")


def _payload(name: str) -> tuple[bytes, int, int]:
    raw = (DATA / name).read_bytes()
    width, height = decoder._decode_size_for_pdg(raw)
    payload, kind, _ = decoder.pdg_decode_lossless_bytes(raw, width, height)
    assert kind == "djvu"
    return payload, width, height


def test_load_state_is_explained():
    """可用就要有路径，不可用就要有原因——排障时不能只剩一句 False。"""
    if djvunative.available():
        assert djvunative.library_path()
    else:
        assert djvunative.load_error()


@needs_lib
def test_render_matches_declared_size():
    payload, width, height = _payload("000001.pdg")
    data, out_w, out_h, dpi = djvunative.render_pnm(payload)
    assert (out_w, out_h) == (width, height)
    assert data.startswith((b"P4", b"P5", b"P6"))
    assert dpi > 0


@needs_lib
def test_text_page_is_bitonal():
    """JB2 文字层渲染出来应该是纯黑白，走 P4 才有 1bpc 直通。"""
    payload, _, _ = _payload("000001.pdg")
    data, _, _, _ = djvunative.render_pnm(payload)
    assert data.startswith(b"P4")


@needs_lib
def test_payload_length_is_consistent():
    payload, width, height = _payload("000002.pdg")
    data, _, _, _ = djvunative.render_pnm(payload)
    if data.startswith(b"P4"):
        head, body = data.split(b"\n", 2)[0:3][0], data.split(b"\n", 2)[2]
        assert len(body) == ((width + 7) // 8) * height
    elif data.startswith(b"P5"):
        assert len(data.split(b"\n", 3)[3]) == width * height


@needs_lib
def test_bad_payload_raises_not_crash():
    with pytest.raises(RuntimeError):
        djvunative.render_pnm(b"AT&TFORM\x00\x00\x00\x04DJVU" + b"\x00" * 16)


@needs_lib
def test_corrupt_header_raises():
    with pytest.raises(RuntimeError):
        djvunative.render_pnm(b"not a djvu file at all")


@pytest.mark.skipif(shutil.which("ddjvu") is None, reason="未安装 DjVuLibre，跳过交叉校验")
@needs_lib
def test_pixels_match_djvulibre():
    """与参考实现逐像素一致：这条是「换成 djvu-rs 后画面没变」的证据。"""
    from PIL import Image
    import io

    for name in ("000001.pdg", "000013.pdg", "000041.pdg"):
        payload, _, _ = _payload(name)
        ours, _, _, _ = djvunative.render_pnm(payload)
        theirs = subprocess.run(
            ["ddjvu", "-format=pnm", "-"], input=payload, capture_output=True, check=True
        ).stdout
        a = Image.open(io.BytesIO(ours)).convert("L")
        b = Image.open(io.BytesIO(theirs)).convert("L")
        assert a.size == b.size, name
        assert a.tobytes() == b.tobytes(), name
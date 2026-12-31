"""彩色页（24 位 PDG / BG44）行序翻转的单元测试。

背景：超星把彩色页（封面 cov001、彩插 fow001-008 这类）编码成 24 位的 DjVu，
其 IW44 图像平面是自下而上写的（row 0 = 页面最底行），而同一本书的二值页
（Sjbz）是自上而下。DjVuLibre 参考实现和内置 djvu-rs 都按规范原样输出，
所以彩色页拿到手时是上下颠倒的，需要调用方翻一次。

这里锁三件事：
1. 翻转确实只翻行序，头部（含注释）和尾部多余字节都原样保留；
2. 只有 24 位 PDG 页才翻，1 位页绝不动（动了就会把正文页翻倒）；
3. 数据不完整/不是 PNM 时不做猜测，原样返回。
"""

from __future__ import annotations

import pytest

from pdg2pdf.converter import _flip_pnm_rows, _should_flip_pdg_rows
from pdg2pdf.decoder import _pdg_bit_depth


def _p6(width: int, height: int, rows: list[bytes]) -> bytes:
    body = b"".join(rows)
    return b"P6\n%d %d\n255\n" % (width, height) + body


def _p5(width: int, height: int, rows: list[bytes]) -> bytes:
    body = b"".join(rows)
    return b"P5\n%d %d\n255\n" % (width, height) + body


def test_p6_rows_are_reversed():
    """3 行的 P6 翻过来后，第 0 行必须是原来的第 2 行。"""
    rows = [b"\x01" * 9, b"\x02" * 9, b"\x03" * 9]
    flipped = _flip_pnm_rows(_p6(3, 3, rows))
    assert flipped.startswith(b"P6\n3 3\n255\n")
    body = flipped[len(b"P6\n3 3\n255\n") :]
    assert body == b"\x03" * 9 + b"\x02" * 9 + b"\x01" * 9


def test_p6_idempotent_after_two_flips():
    """翻两次等于没翻——保证只翻一次不会重复生效。"""
    data = _p6(2, 4, [bytes([i]) * 6 for i in range(4)])
    assert _flip_pnm_rows(_flip_pnm_rows(data)) == data


def test_p5_single_channel_reversed():
    """灰度 P5 同样按行翻，通道宽度按 1 字节算。"""
    rows = [b"\x10" * 5, b"\x20" * 5]
    flipped = _flip_pnm_rows(_p5(5, 2, rows))
    assert flipped == b"P5\n5 2\n255\n" + b"\x20" * 5 + b"\x10" * 5


def test_header_comment_preserved():
    """PNM 头部允许 # 注释；解析必须跳过注释并原样保留头部字节。"""
    header = b"P6\n# made by djvu-rs\n4 2\n255\n"
    rows = [b"\xaa" * 12, b"\xbb" * 12]
    flipped = _flip_pnm_rows(header + b"".join(rows))
    assert flipped == header + rows[1] + rows[0]


def test_truncated_raster_is_returned_unchanged():
    """栅格被截断（少于 height×stride）时不做半行翻转，原样返回。"""
    truncated = _p6(4, 3, [b"\x01" * 12, b"\x02" * 12])  # 少了一行
    assert _flip_pnm_rows(truncated) == truncated


def test_non_pnm_is_returned_unchanged():
    """P4（二值）与其它格式不归这条路径管。"""
    pbm = b"P4\n8 1\n\xff"
    assert _flip_pnm_rows(pbm) == pbm
    assert _flip_pnm_rows(b"not an image") == b"not an image"
    assert _flip_pnm_rows(b"") == b""


def _pdg_header(bit_depth: int, width: int = 1124, height: int = 1571) -> bytes:
    header = bytearray(140)
    header[0:2] = b"HH"
    header[2:4] = b"\x02\x44"
    header[15] = 0x05
    header[16:18] = width.to_bytes(2, "little")
    header[18:20] = height.to_bytes(2, "little")
    header[20:24] = bit_depth.to_bytes(4, "little")
    header[24:28] = (140).to_bytes(4, "little")
    return bytes(header)


@pytest.mark.parametrize("bit_depth,expected", [(24, 24), (1, 1), (0x101, 1), (0x201, 1)])
def test_bit_depth_reads_low_byte(bit_depth: int, expected: int):
    """头部 20..23 是小端 u32，低字节才是位深；高位放的是别的标志位。"""
    assert _pdg_bit_depth(_pdg_header(bit_depth)) == expected


def test_bit_depth_of_non_container_is_zero():
    """不是 PDG 容器或长度不足时返回 0（未知），调用方不得据此翻转。"""
    assert _pdg_bit_depth(b"") == 0
    assert _pdg_bit_depth(b"HH" + b"\x00" * 10) == 0
    assert _pdg_bit_depth(b"\x00" * 140) == 0


@pytest.mark.parametrize(
    "bit_depth,kind,expected",
    [
        (24, "pnm", True),   # 超星彩色版 DjVu：要翻
        (24, "jpeg", False), # 24 位但载荷是 JPEG：本来就是正的，不许翻
        (24, "bmp", False),
        (24, "png", False),
        (1, "pnm", False),   # 二值正文页：翻了就全倒
        (1, "jpeg", False),
        (0, "pnm", False),   # 位深未知：不猜
    ],
)
def test_should_flip_requires_color_and_pnm(bit_depth: int, kind: str, expected: bool):
    """判定必须同时满足"24 位"和"DjVu 渲染出的 PNM"，二者缺一就不翻。"""
    assert _should_flip_pdg_rows(_pdg_header(bit_depth), kind) is expected


def test_real_color_jpeg_page_is_not_flipped():
    """用仓库自带的真实样本锁住反例：tests/test_data/000005.pdg 是 24 位彩色页，
    但载荷是 JPEG、方向本来就是正的；按位深就翻会把它翻倒。"""
    from pathlib import Path

    data = Path(__file__).with_name("test_data") / "000005.pdg"
    if not data.exists():
        pytest.skip("样本缺失")
    raw = data.read_bytes()
    assert _pdg_bit_depth(raw) == 24
    assert _should_flip_pdg_rows(raw, "jpeg") is False


def test_real_color_djvu_page_is_flipped():
    """另一个反例面：tests/test_data/000041.pdg 是 24 位彩色页且载荷是 DjVu，
    实测原始解码上下颠倒（《古今成语大词典》封面），必须翻。"""
    from pathlib import Path

    data = Path(__file__).with_name("test_data") / "000041.pdg"
    if not data.exists():
        pytest.skip("样本缺失")
    raw = data.read_bytes()
    assert _pdg_bit_depth(raw) == 24
    assert _should_flip_pdg_rows(raw, "pnm") is True


# ---------------------------------------------------------------------------
# R/B 通道交换（djvu-rs 解出的 IW44 彩色平面是 BGR 采样）
# ---------------------------------------------------------------------------

from pdg2pdf.converter import _swap_pnm_rb  # noqa: E402


def _p6raw(width: int, height: int, pixels: bytes, maxval: int = 255) -> bytes:
    return f"P6\n{width} {height}\n{maxval}\n".encode() + pixels


def test_swap_p6_red_becomes_blue():
    # 两个像素：红 (255,0,0)、绿 (0,255,0)；交换后红变蓝，绿不变
    data = _p6raw(2, 1, bytes([255, 0, 0, 0, 255, 0]))
    out = _swap_pnm_rb(data)
    assert out.startswith(b"P6\n2 1\n255\n")
    assert out[-6:] == bytes([0, 0, 255, 0, 255, 0])


def test_swap_p6_is_idempotent():
    data = _p6raw(2, 2, bytes(range(12)))
    assert _swap_pnm_rb(_swap_pnm_rb(data)) == data


def test_swap_keeps_header_comment():
    data = b"P6\n# c\n1 1\n255\n" + bytes([10, 20, 30])
    out = _swap_pnm_rb(data)
    assert out.startswith(b"P6\n# c\n1 1\n255\n")
    assert out[-3:] == bytes([30, 20, 10])


@pytest.mark.parametrize("header", [b"P5\n1 1\n255\n", b"P4\n1 1\n", b"P3\n1 1\n255\n"])
def test_swap_only_p6raw(header: bytes):
    data = header + b"\x01\x02\x03"
    assert _swap_pnm_rb(data) == data


def test_swap_truncated_raster_unchanged():
    data = _p6raw(4, 4, b"\x00" * 10)  # 栅格不足
    assert _swap_pnm_rb(data) == data


def test_swap_16bit_samples():
    # 1 个像素，R=0x1234, G=0x0000, B=0xABCD（大端 PNM）
    data = _p6raw(1, 1, bytes([0x12, 0x34, 0, 0, 0xAB, 0xCD]), maxval=65535)
    out = _swap_pnm_rb(data)
    assert out[-6:] == bytes([0xAB, 0xCD, 0, 0, 0x12, 0x34])


def test_render_pdg_color_page_is_flipped_and_rb_swapped():
    """端到端锁住接线：000041.pdg 经 _render_pdg 后必须同时完成行翻转与 R/B 交换，
    且输出与"原始 native 渲染 → 翻行 → 换通道"逐字节一致。"""
    from pathlib import Path

    from pdg2pdf import djvunative
    from pdg2pdf.converter import _flip_pnm_rows
    from pdg2pdf.decoder import pdg_decode_lossless_bytes, _decode_size_for_pdg

    data = Path(__file__).with_name("test_data") / "000041.pdg"
    if not data.exists() or not djvunative.available():
        pytest.skip("样本或内置 djvu 原生库缺失")
    raw = data.read_bytes()
    try:
        w, h = _decode_size_for_pdg(raw)
        payload, kind, _ = pdg_decode_lossless_bytes(raw, w, h)
        if kind != "djvu":
            pytest.skip("样本未走 djvu 路径")
        pnm, _, _, _ = djvunative.render_pnm(payload)
    except Exception as exc:  # 解密原生库缺失等环境问题不阻断测试
        pytest.skip(f"前置解码不可用: {exc}")

    from pdg2pdf.converter import _render_pdg

    out, out_kind, _ = _render_pdg("000041.pdg", raw)
    expected = _swap_pnm_rb(_flip_pnm_rows(pnm))
    assert out_kind == "pnm"
    assert out == expected

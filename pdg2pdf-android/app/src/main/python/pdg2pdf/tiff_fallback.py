"""TIFF 兜底解码（Android 上的 Pillow 没有编译 libtiff）。

现象：某些「伪 PDG」文件其实是 TIFF，Pillow 遇到 group4 / LZW 等压缩会抛
"decoder libtiff not available"，整页被跳过。

这里只做扫描件最常见的那几种 TIFF 压缩，解出位图后复用现有 CCITT/位图管线：
- 4  (CCITT G4)：原样交给 ccitt_g4_to_pdf，无损直嵌
- 1  (无压缩 1bit)
- 5  (LZW)
- 8 / 32946 (Deflate)
- 32773 (PackBits)
- 7  (JPEG)：仅当 strip 里已经是完整 JPEG 流时直接取出

G3（compression=3）没有实现，会明确报错而不是静默丢页。
"""

from __future__ import annotations

import io
import struct
import zlib

_TAG_WIDTH = 256
_TAG_HEIGHT = 257
_TAG_COMPRESSION = 259
_TAG_PHOTOMETRIC = 262
_TAG_FILL_ORDER = 266
_TAG_STRIP_OFFSETS = 273
_TAG_SAMPLES = 277
_TAG_ROWS_PER_STRIP = 278
_TAG_STRIP_BYTES = 279
_TAG_PLANAR = 284
_TAG_JPEG_TABLES = 347

_TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


class TiffError(RuntimeError):
    pass


def _parse(raw: bytes):
    if raw[:2] == b"II":
        endian = "<"
    elif raw[:2] == b"MM":
        endian = ">"
    else:
        raise TiffError("不是 TIFF 数据")
    magic, ifd_offset = struct.unpack(endian + "HI", raw[2:8])
    if magic != 42:
        raise TiffError("TIFF 魔数不对")
    count = struct.unpack(endian + "H", raw[ifd_offset : ifd_offset + 2])[0]
    entries = {}
    for index in range(count):
        pos = ifd_offset + 2 + index * 12
        tag, kind, length = struct.unpack(endian + "HHI", raw[pos : pos + 8])
        size = _TYPE_SIZE.get(kind, 0) * length
        payload = raw[pos + 8 : pos + 12] if size <= 4 else raw[
            struct.unpack(endian + "I", raw[pos + 8 : pos + 12])[0] :
        ]
        if kind == 3:
            values = struct.unpack(endian + ("H" * length), payload[: 2 * length])
        elif kind == 4:
            values = struct.unpack(endian + ("I" * length), payload[: 4 * length])
        else:
            values = tuple(payload[:length])
        entries[tag] = values
    return endian, entries, raw


def probe_width(raw: bytes) -> int:
    _endian, entries, _raw = _parse(raw)
    return int(entries[_TAG_WIDTH][0])


def _reverse_bits(data: bytes) -> bytes:
    table = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))
    return bytes(table[b] for b in data)


def _decode_lzw(data: bytes) -> bytes:
    """TIFF LZW（MSB first，clear=256，eoi=257，早变更）。"""
    out = bytearray()
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    code_size = 9
    bit_buffer = 0
    bit_count = 0
    previous = None
    for byte in data:
        bit_buffer = (bit_buffer << 8) | byte
        bit_count += 8
        while bit_count >= code_size:
            bit_count -= code_size
            code = (bit_buffer >> bit_count) & ((1 << code_size) - 1)
            if code == 256:
                table = [bytes([i]) for i in range(256)] + [b"", b""]
                code_size = 9
                previous = None
                continue
            if code == 257:
                return bytes(out)
            if code < len(table) and table[code]:
                entry = table[code]
            elif previous is not None:
                entry = previous + previous[:1]
            else:
                raise TiffError("LZW 码流损坏")
            out += entry
            if previous is not None:
                table.append(previous + entry[:1])
            previous = entry
            if len(table) + 1 >= (1 << code_size) and code_size < 12:
                code_size += 1
    return bytes(out)


def _decode_packbits(data: bytes) -> bytes:
    out = bytearray()
    pos = 0
    while pos < len(data):
        control = data[pos]
        pos += 1
        if control < 128:
            run = control + 1
            out += data[pos : pos + run]
            pos += run
        elif control > 128:
            run = 257 - control
            if pos < len(data):
                out += bytes([data[pos]]) * run
                pos += 1
    return bytes(out)


def _raw_rows_to_bitmap(rows: bytes, width: int, height: int):
    from PIL import Image

    expected = ((width + 7) // 8) * height
    if len(rows) < expected:
        raise TiffError("位图行数据不足")
    return Image.frombytes("1", (width, height), rows[:expected])


def render(raw: bytes):
    """返回 (image_bytes, kind, hint)；kind 与主流程一致（ccitt / png）。"""
    endian, entries, _ = _parse(raw)
    width = int(entries.get(_TAG_WIDTH, (0,))[0])
    height = int(entries.get(_TAG_HEIGHT, (0,))[0])
    compression = int(entries.get(_TAG_COMPRESSION, (1,))[0])
    photometric = int(entries.get(_TAG_PHOTOMETRIC, (1,))[0])
    fill_order = int(entries.get(_TAG_FILL_ORDER, (1,))[0])
    samples = int(entries.get(_TAG_SAMPLES, (1,))[0])
    planar = int(entries.get(_TAG_PLANAR, (1,))[0])
    strip_offsets = [int(v) for v in entries.get(_TAG_STRIP_OFFSETS, ())]
    strip_bytes = [int(v) for v in entries.get(_TAG_STRIP_BYTES, ())]
    if not width or not height:
        raise TiffError("缺少宽高")
    if samples != 1 or planar != 1:
        raise TiffError("只支持单通道")
    if len(strip_offsets) != len(strip_bytes):
        raise TiffError("strip 表不一致")

    # 每个 strip 都是独立压缩流，必须分开解，拼起来再解会立刻错位
    strip_list = [raw[off : off + size] for off, size in zip(strip_offsets, strip_bytes)]
    if fill_order == 2:
        strip_list = [_reverse_bits(item) for item in strip_list]

    white_is_zero = photometric == 0

    if compression == 4:
        rows_per_strip = int(entries.get(_TAG_ROWS_PER_STRIP, (height,))[0]) or height
        rows = [min(rows_per_strip, height - index * rows_per_strip) for index in range(len(strip_list))]
        if sum(rows) != height:
            rows[-1] = height - sum(rows[:-1])
        return b"".join(strip_list), "ccitt", {
            "width": width,
            "height": height,
            "white_is_zero": white_is_zero,
            "strips": strip_list,
            "rows": rows,
        }

    if compression == 3:
        raise TiffError("TIFF G3 压缩暂不支持（本页会跳过）")

    if compression == 7:
        data = b"".join(strip_list)
        if data[:2] == b"\xff\xd8":
            return data, "jpeg", None
        raise TiffError("TIFF 内嵌 JPEG 需要 JPEGTables，暂不支持")

    if compression in (8, 32946):
        rows = b"".join(zlib.decompress(item) for item in strip_list)
    elif compression == 5:
        rows = b"".join(_decode_lzw(item) for item in strip_list)
    elif compression == 32773:
        rows = b"".join(_decode_packbits(item) for item in strip_list)
    elif compression == 1:
        rows = b"".join(strip_list)
    else:
        raise TiffError(f"未支持的 TIFF 压缩方式：{compression}")

    image = _raw_rows_to_bitmap(rows, width, height)
    if white_is_zero:
        from PIL import ImageChops

        image = ImageChops.invert(image)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue(), "png", None

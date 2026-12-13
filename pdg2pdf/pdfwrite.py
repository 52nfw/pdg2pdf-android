"""把单张图片写成单页 PDF 的最小实现（无第三方 PDF 库、无外部二进制）。

替代原项目里的 img2pdf：它声明依赖 pikepdf，而 pikepdf 是 C++ 扩展，
在 Android 上没有可用轮子。这里只做本项目真正需要的事：
一张图片 → 一页 PDF，页面尺寸按 DPI 换算，字节流直接嵌入不重编码（JPEG）。

支持的嵌入方式：
- JPEG：原样嵌入，/DCTDecode，不二次压缩（RGB 与灰度）；
- 其它（PNG/BMP/TIFF/GIF）：解码后按 Flate 压缩嵌入，/FlateDecode，无 predictor。
"""

from __future__ import annotations

import io
import zlib

from PIL import Image


def _prepare(image: Image.Image) -> tuple[bytes, str]:
    """返回 (像素字节, 色彩空间名)。"""
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        background = Image.new("RGB", image.size, (255, 255, 255))
        converted = image.convert("RGBA")
        background.paste(converted, mask=converted.split()[-1])
        image = background
    if image.mode in ("L", "1"):
        if image.mode == "1":
            image = image.convert("L")
        return image.tobytes(), "DeviceGray"
    if image.mode == "RGB":
        return image.tobytes(), "DeviceRGB"
    if image.mode == "CMYK":
        return image.convert("RGB").tobytes(), "DeviceRGB"
    return image.convert("RGB").tobytes(), "DeviceRGB"


_SOF_MARKERS = frozenset(
    {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
)


def jpeg_frame_info(data: bytes, *, require_eoi: bool = True) -> tuple[int, int, str] | None:
    """只扫 JPEG 的 SOF 段拿宽高与色彩空间，不调用 libjpeg 解码。

    返回 (宽, 高, "DeviceGray"|"DeviceRGB")；任何不确定的情况都返回 None，
    让调用方回退到 Pillow 的完整解码路径，保证输出与旧实现一致。
    """
    if not data.startswith(b"\xff\xd8"):
        return None
    if require_eoi and data.rfind(b"\xff\xd9") < 0:
        return None
    pos, total = 2, len(data)
    while pos + 3 < total:
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        if marker == 0xDA:
            return None
        segment = int.from_bytes(data[pos + 2 : pos + 4], "big")
        if segment < 2:
            return None
        if marker in _SOF_MARKERS:
            if pos + 10 > total:
                return None
            precision = data[pos + 4]
            height = int.from_bytes(data[pos + 5 : pos + 7], "big")
            width = int.from_bytes(data[pos + 7 : pos + 9], "big")
            components = data[pos + 9]
            # 高位深、4 分量（CMYK/YCCK）在 PDF 里的处理与 Pillow 路径不同，一律回退
            if precision != 8 or width <= 0 or height <= 0 or components not in (1, 3):
                return None
            return width, height, "DeviceGray" if components == 1 else "DeviceRGB"
        pos += 2 + segment
    return None


def jpeg_to_pdf(data: bytes, dpi: float, info: tuple[int, int, str] | None = None) -> bytes | None:
    """JPEG 直通：不解码像素，只按 SOF 头部信息拼页。返回 None 表示需回退。"""
    if info is None:
        info = jpeg_frame_info(data)
    if info is None:
        return None
    width_px, height_px, colorspace = info
    return _assemble_single_page(
        stream=data,
        width_px=width_px,
        height_px=height_px,
        colorspace=colorspace,
        flate=False,
        dpi=dpi,
    )


def _assemble_single_page(
    *,
    stream: bytes,
    width_px: int,
    height_px: int,
    colorspace: str,
    flate: bool,
    dpi: float,
    bits: int = 8,
    decode_parms: bytes | None = None,
) -> bytes:
    page_width = width_px / dpi * 72.0
    page_height = height_px / dpi * 72.0
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] "
            "/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>"
            % (page_width, page_height)
        ).encode("ascii")
    )
    filter_name = b"/FlateDecode" if flate else b"/DCTDecode"
    extra = decode_parms or b""
    objects.append(
        (
            "<< /Type /XObject /Subtype /Image /Width %d /Height %d "
            "/ColorSpace /%s /BitsPerComponent %d /Filter %s%s /Length %d >>\nstream\n"
            % (width_px, height_px, colorspace, bits, filter_name.decode("ascii"), extra.decode("ascii"), len(stream))
        ).encode("ascii")
        + stream
        + b"\nendstream"
    )
    content = ("q %.4f 0 0 %.4f 0 0 cm /Im0 Do Q\n" % (page_width, page_height)).encode("ascii")
    objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream")
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % index).encode("ascii") + body + b"\nendobj\n"
    xref_at = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += (
        "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_at)
    ).encode("ascii")
    return bytes(out)


def png_stream_info(data: bytes) -> tuple[int, int, str, bytes] | None:
    """读 PNG 的 IHDR 与 IDAT：8 位、非隔行、灰度/RGB 时可以把 IDAT 直接塞进 PDF。

    PNG 的 IDAT 本身就是一个 zlib 流，行首的 filter 字节正好对应 PDF 的
    /Predictor 15，所以这种页能做到零解码、零重压缩。带 alpha、调色板、16 位、
    隔行扫描的一律返回 None 交给 Pillow。
    """
    if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 33:
        return None
    if data[12:16] != b"IHDR":
        return None
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    bit_depth = data[24]
    color_type = data[25]
    interlace = data[28]
    if width <= 0 or height <= 0 or bit_depth != 8 or interlace != 0:
        return None
    if color_type == 0:
        colorspace, colors = "DeviceGray", 1
    elif color_type == 2:
        colorspace, colors = "DeviceRGB", 3
    else:
        return None
    pos, total, idat = 8, len(data), bytearray()
    while pos + 8 <= total:
        length = int.from_bytes(data[pos : pos + 4], "big")
        kind = data[pos + 4 : pos + 8]
        body_start = pos + 8
        body_end = body_start + length
        if body_end > total:
            return None
        if kind == b"IDAT":
            idat += data[body_start:body_end]
        elif kind == b"IEND":
            break
        pos = body_end + 4
    if not idat:
        return None
    parms = "<< /Predictor 15 /Colors %d /BitsPerComponent 8 /Columns %d >>" % (colors, width)
    return width, height, colorspace, bytes(idat)


def png_to_pdf(data: bytes, dpi: float) -> bytes | None:
    info = png_stream_info(data)
    if info is None:
        return None
    width_px, height_px, colorspace, stream = info
    return _assemble_single_page(
        stream=stream,
        width_px=width_px,
        height_px=height_px,
        colorspace=colorspace,
        flate=True,
        dpi=dpi,
        decode_parms=(" /DecodeParms " + "<< /Predictor 15 /Colors %d /BitsPerComponent 8 /Columns %d >>"
                      % (1 if colorspace == "DeviceGray" else 3, width_px)).encode("ascii"),
    )


def image_to_pdf(data: bytes, dpi: float) -> bytes:
    """把一张图片编码成单页 PDF 字节流。

    :param data: 图片原始字节（JPEG/PNG/BMP/TIFF/GIF）
    :param dpi: 像素到点的换算密度，页面宽度 = 像素宽 / dpi * 72
    """
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    if data[:2] == b"\xff\xd8":
        fast = jpeg_to_pdf(data, dpi)
        if fast is not None:
            return fast
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        fast = png_to_pdf(data, dpi)
        if fast is not None:
            return fast
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        width_px, height_px = image.size
        if width_px <= 0 or height_px <= 0:
            raise RuntimeError("decoded page has zero size")
        fmt = (image.format or "").upper()
        mode = image.mode
        if fmt == "JPEG" and mode in ("RGB", "L") and data[:2] == b"\xff\xd8":
            stream = data
            flate = False
            colorspace = "DeviceGray" if mode == "L" else "DeviceRGB"
        else:
            pixels, colorspace = _prepare(image)
            stream = zlib.compress(pixels, 6)
            flate = True

    return _assemble_single_page(
        stream=stream,
        width_px=width_px,
        height_px=height_px,
        colorspace=colorspace,
        flate=flate,
        dpi=dpi,
    )


def ccitt_g4_to_pdf(raw: bytes, width_px: int, height_px: int, dpi: float, white_is_zero: bool) -> bytes:
    """把原始 CCITT Group 4 码流原样嵌入 PDF（零重编码）。

    这是 PDG 双色页的最优路径：不解码成位图、不压缩，页数越多优势越明显。
    """
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    if width_px <= 0 or height_px <= 0:
        raise RuntimeError("ccitt page has zero size")
    page_width = width_px / dpi * 72.0
    page_height = height_px / dpi * 72.0
    # 实测：TIFF 白零(photometric 0) 对应 /BlackIs1 false；黑零对应 true
    black_is_1 = b"false" if white_is_zero else b"true"

    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] "
            "/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>"
            % (page_width, page_height)
        ).encode("ascii")
    )
    objects.append(
        (
            "<< /Type /XObject /Subtype /Image /Width %d /Height %d "
            "/ColorSpace /DeviceGray /BitsPerComponent 1 /Filter /CCITTFaxDecode "
            "/DecodeParms << /K -1 /Columns %d /Rows %d /BlackIs1 %s >> /Length %d >>\nstream\n"
            % (width_px, height_px, width_px, height_px, black_is_1.decode("ascii"), len(raw))
        ).encode("ascii")
        + raw
        + b"\nendstream"
    )
    content = ("q %.4f 0 0 %.4f 0 0 cm /Im0 Do Q\n" % (page_width, page_height)).encode("ascii")
    objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % index).encode("ascii") + body + b"\nendobj\n"
    xref_at = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += (
        "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_at)
    ).encode("ascii")
    return bytes(out)


def ccitt_g4_strips_to_pdf(strips, width_px: int, rows_list, dpi: float, white_is_zero: bool) -> bytes:
    """多 strip 的 G4 页：每条 strip 是独立压缩流，各自作为一个图像对象上下拼接。

    TIFF（libtiff 写的）常把一页切成数条 strip，每条流单独结束；直接拼字节交给
    一个 /Rows 全高的图像会解码错位，所以按 strip 分别放置，仍然零重编码。
    """
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    if width_px <= 0 or not strips or len(strips) != len(rows_list):
        raise RuntimeError("ccitt page has zero size")
    total_rows = sum(rows_list)
    page_width = width_px / dpi * 72.0
    page_height = total_rows / dpi * 72.0
    black_is_1 = b"false" if white_is_zero else b"true"
    count = len(strips)
    content_obj = 4 + count  # 1 目录 2 页树 3 页面 4..(3+count) 图像，最后是内容流

    xobjects = " ".join("/Im%d %d 0 R" % (i, 4 + i) for i in range(count))
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] "
            "/Resources << /XObject << %s >> >> /Contents %d 0 R >>"
            % (page_width, page_height, xobjects, content_obj)
        ).encode("ascii")
    )

    for data, rows in zip(strips, rows_list):
        objects.append(
            (
                "<< /Type /XObject /Subtype /Image /Width %d /Height %d "
                "/ColorSpace /DeviceGray /BitsPerComponent 1 /Filter /CCITTFaxDecode "
                "/DecodeParms << /K -1 /Columns %d /Rows %d /BlackIs1 %s >> /Length %d >>\nstream\n"
                % (width_px, rows, width_px, rows, black_is_1.decode("ascii"), len(data))
            ).encode("ascii")
            + data
            + b"\nendstream"
        )

    content = bytearray()
    y_cursor = page_height
    for index, rows in enumerate(rows_list):
        strip_height = rows / dpi * 72.0
        y_cursor -= strip_height
        content += (
            "q %.4f 0 0 %.4f 0 %.4f cm /Im%d Do Q\n"
            % (page_width, strip_height, y_cursor, index)
        ).encode("ascii")
    objects.append(b"<< /Length %d >>\nstream\n" % len(content) + bytes(content) + b"endstream")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % index).encode("ascii") + body + b"\nendobj\n"
    xref_at = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += (
        "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_at)
    ).encode("ascii")
    return bytes(out)


def _bmp1_rows(bmp_bytes: bytes) -> tuple[bytes, int, int]:
    """把 1bit BMP 的行数据转成 PDF 需要的自上而下、按宽度字节对齐的位流。"""
    if not bmp_bytes.startswith(b"BM"):
        raise ValueError("not a BMP")
    pixel_offset = int.from_bytes(bmp_bytes[10:14], "little")
    width = int.from_bytes(bmp_bytes[18:22], "little", signed=True)
    height = int.from_bytes(bmp_bytes[22:26], "little", signed=True)
    bpp = int.from_bytes(bmp_bytes[28:30], "little")
    if bpp != 1 or width <= 0 or height == 0:
        raise ValueError("BMP is not 1-bit")
    top_down = height < 0
    height = abs(height)
    src_row = ((width + 31) // 32) * 4
    dst_row = (width + 7) // 8
    rows = bytearray(dst_row * height)
    for y in range(height):
        src_y = y if top_down else height - 1 - y
        chunk = bmp_bytes[pixel_offset + src_y * src_row : pixel_offset + src_y * src_row + dst_row]
        rows[y * dst_row : (y + 1) * dst_row] = chunk[:dst_row]
    return bytes(rows), width, height


def _pnm_bitonal_rows(pnm_bytes: bytes) -> tuple[bytes, int, int]:
    """P4（PBM）→ PDF 需要的 1bpc 位流。

    PBM 里 1 = 黑，PDF 的 DeviceGray 1bpc 里 1 = 白，必须逐字节取反；
    两边都是按宽度字节对齐、自上而下，行跨度可以直接照搬。
    """
    if not pnm_bytes.startswith(b"P4"):
        raise ValueError("not a PBM")
    pos = 2
    fields: list[int] = []
    while len(fields) < 2:
        while pos < len(pnm_bytes) and pnm_bytes[pos : pos + 1].isspace():
            pos += 1
        start = pos
        while pos < len(pnm_bytes) and not pnm_bytes[pos : pos + 1].isspace():
            pos += 1
        if start == pos:
            raise ValueError("truncated PBM header")
        fields.append(int(pnm_bytes[start:pos]))
    pos += 1  # 宽度和高度之后恰好一个空白
    width, height = fields
    stride = (width + 7) // 8
    body = pnm_bytes[pos : pos + stride * height]
    if len(body) < stride * height:
        raise ValueError("truncated PBM body")
    inverted = bytearray(stride * height)
    for index, byte in enumerate(body):
        inverted[index] = byte ^ 0xFF
    if width % 8:
        pad = 0xFF << (width % 8) & 0xFF
        for row in range(height):
            inverted[row * stride + stride - 1] |= pad
    return bytes(inverted), width, height


def pnm_bitonal_to_pdf(pnm_bytes: bytes, dpi: float) -> bytes:
    """P4（PBM）→ 单页 PDF，按 1bpc + Flate 嵌入。

    超星 DjVu 页里 289/295 是纯黑白 JB2 文字层，走这条路比展开成 8 位灰度
    小得多，文字边缘也不会被缩放插值糊掉。
    """
    rows, width_px, height_px = _pnm_bitonal_rows(pnm_bytes)
    return _bitonal_rows_to_pdf(rows, width_px, height_px, dpi)


def bitonal_bmp_to_pdf(bmp_bytes: bytes, dpi: float) -> bytes:
    """1bit BMP → 单页 PDF，按 1bpc + Flate 嵌入，不做 RGB 展开。"""
    rows, width_px, height_px = _bmp1_rows(bmp_bytes)
    return _bitonal_rows_to_pdf(rows, width_px, height_px, dpi)


def _bitonal_rows_to_pdf(rows: bytes, width_px: int, height_px: int, dpi: float) -> bytes:
    stream = zlib.compress(rows, 3)
    page_width = width_px / dpi * 72.0
    page_height = height_px / dpi * 72.0
    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.4f %.4f] "
            "/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>"
            % (page_width, page_height)
        ).encode("ascii")
    )
    objects.append(
        (
            "<< /Type /XObject /Subtype /Image /Width %d /Height %d "
            "/ColorSpace /DeviceGray /BitsPerComponent 1 /Filter /FlateDecode /Length %d >>\nstream\n"
            % (width_px, height_px, len(stream))
        ).encode("ascii")
        + stream
        + b"\nendstream"
    )
    content = ("q %.4f 0 0 %.4f 0 0 cm /Im0 Do Q\n" % (page_width, page_height)).encode("ascii")
    objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % index).encode("ascii") + body + b"\nendobj\n"
    xref_at = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += ("%010d 00000 n \n" % offset).encode("ascii")
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref_at)).encode("ascii")
    return bytes(out)

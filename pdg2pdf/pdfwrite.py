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


def image_to_pdf(data: bytes, dpi: float) -> bytes:
    """把一张图片编码成单页 PDF 字节流。

    :param data: 图片原始字节（JPEG/PNG/BMP/TIFF/GIF）
    :param dpi: 像素到点的换算密度，页面宽度 = 像素宽 / dpi * 72
    """
    if dpi <= 0:
        raise ValueError("dpi must be positive")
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
    objects.append(
        (
            "<< /Type /XObject /Subtype /Image /Width %d /Height %d "
            "/ColorSpace /%s /BitsPerComponent 8 /Filter %s /Length %d >>\nstream\n"
            % (width_px, height_px, colorspace, filter_name.decode("ascii"), len(stream))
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


def bitonal_bmp_to_pdf(bmp_bytes: bytes, dpi: float) -> bytes:
    """1bit BMP → 单页 PDF，按 1bpc + Flate 嵌入，不做 RGB 展开。"""
    rows, width_px, height_px = _bmp1_rows(bmp_bytes)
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

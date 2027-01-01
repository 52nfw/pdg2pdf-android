from __future__ import annotations

import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import threading
from concurrent.futures import ThreadPoolExecutor
import zipfile
import zlib
from functools import lru_cache

from . import tiff_fallback, winzip_aes
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable
import unicodedata

from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject
from PIL import Image, UnidentifiedImageError

from . import decoder, djvunative, intake
from .pdfwrite import (
    bitonal_bmp_to_pdf,
    ccitt_g4_strips_to_pdf,
    ccitt_g4_to_pdf,
    image_to_pdf,
    jpeg_frame_info,
    pnm_bitonal_to_pdf,
)

LOG = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = {".pdg", ".pdf", ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".gif"}
ARCHIVE_SUFFIXES = {".zip", ".uvz"}
IMAGE_FORMATS = {"original", "jpeg", "png", "tiff"}


@dataclass(frozen=True)
class ConversionOptions:
    """Conversion settings shared by the command line and GTK front end."""

    dpi: float | None = None
    fixed_width: int | None = None
    image_format: str = "original"
    jpeg_quality: int = 90
    grayscale: bool = False
    include_bookmarks: bool = True
    bookmarks_file: Path | None = None
    # 包里没有 BookContents.dat 时的兜底书签密度：0=不生成，1=每页，10=每 10 页
    bookmark_fallback: int = 1

    def __post_init__(self) -> None:
        if self.dpi is not None and self.dpi <= 0:
            raise ValueError("DPI must be greater than zero")
        if self.fixed_width is not None and self.fixed_width <= 0:
            raise ValueError("fixed width must be greater than zero")
        if self.bookmark_fallback not in (0, 1, 10):
            raise ValueError("bookmark_fallback must be 0, 1 or 10")
        if self.image_format not in IMAGE_FORMATS:
            raise ValueError(f"image format must be one of: {', '.join(sorted(IMAGE_FORMATS))}")
        if not 1 <= self.jpeg_quality <= 100:
            raise ValueError("JPEG quality must be between 1 and 100")


@dataclass(frozen=True)
class Bookmark:
    title: str
    page: int
    level: int = 0


@dataclass(frozen=True)
class ConversionResult:
    output: Path
    page_count: int
    warnings: tuple[str, ...]
    meta: dict = field(default_factory=dict)
    timings: dict = field(default_factory=dict)
    diagnostics: dict = field(default_factory=dict)


def _natural_key(path: Path):
    name = path.name.lower()
    parts = re.split(r"(\d+)", name)
    return tuple(int(part) if part.isdigit() else part for part in parts)


def _natural_key_str(name: str):
    parts = re.split(r"(\d+)", Path(name).name.lower())
    return tuple(int(part) if part.isdigit() else part for part in parts)


# 超星书籍的标准阅读顺序：封面 → 书名页 → 版权页 → 前言 → 目录 → 正文 → 附录 → 封底
_GROUP_COVER, _GROUP_BOK, _GROUP_LEG, _GROUP_PRE, _GROUP_TOC, _GROUP_BODY, _GROUP_ATT, _GROUP_BACK = range(8)


_BANG_COVER = re.compile(r"!\s*0*(\d+)")
_COV_COVER = re.compile(r"(?:cov|cover|fcover)")
_BAC_COVER = re.compile(r"(?:bac|back|bcover)")


def _page_group(name: str, has_cov_family: bool = True) -> int:
    """按超星命名族判定页面角色，编号决定封面/封底。

    兼容 `!00001` / `!0001` / `!1` 等不同位数，避免封面被当成正文排到最后。
    """
    stem = Path(name).name.lower().split(".")[0].strip()
    match = _BANG_COVER.match(stem)
    if match:
        if has_cov_family:
            # 本书同时有 cov001：`!` 页是目录/插页，不是封面封底
            return _GROUP_TOC
        return _GROUP_COVER if int(match.group(1)) == 1 else _GROUP_BACK
    if _COV_COVER.match(stem):
        digits = re.search(r"(\d+)", stem)
        number = int(digits.group(1)) if digits else 1
        return _GROUP_COVER if number == 1 else _GROUP_BACK
    if _BAC_COVER.match(stem):
        return _GROUP_BACK
    if stem.startswith("bok"):
        return _GROUP_BOK
    if stem.startswith("leg"):
        return _GROUP_LEG
    if stem.startswith(("fow", "pre")):
        return _GROUP_PRE
    if stem.startswith(("dir", "toc")):
        return _GROUP_TOC
    if stem.startswith(("att", "idx", "ind")):
        return _GROUP_ATT
    if stem.startswith("!"):
        # 未知的 ! 编号页（书脊、封套等）统一压到封底之后，别插进正文
        return _GROUP_BACK
    return _GROUP_BODY


def _page_sort_key(name: str, has_cov_family: bool = True):
    return (_page_group(name, has_cov_family), _natural_key_str(name))


class _PageRef:
    """一页的引用：名字、原始扫描序号（供书签对齐）、按需读取。"""

    __slots__ = ("name", "order", "_loader", "_head_loader")

    def __init__(self, name: str, order: int, loader: Callable[[], bytes],
                 head_loader: Callable[[int], bytes] | None = None):
        self.name = name
        self.order = order
        self._loader = loader
        self._head_loader = head_loader

    def read(self) -> bytes:
        return self._loader()

    def read_head(self, length: int) -> bytes:
        """只解压前 length 字节：探针阶段量尺寸用，避免整页 inflate 一遍。"""
        if self._head_loader is not None:
            try:
                return self._head_loader(length)
            except Exception:
                pass
        return self._loader()[:length]


class _Book:
    """统一目录 / ZIP / 单文件的输入抽象。"""

    def __init__(
        self,
        pages: list[_PageRef],
        info_bytes: bytes | None,
        contents_bytes: bytes | None,
        closer: Callable[[], None] | None = None,
    ):
        self.pages = pages
        self._info_bytes = info_bytes
        self._contents_bytes = contents_bytes
        self._closer = closer

    def info(self) -> dict[str, str]:
        return _read_info_bytes(self._info_bytes)

    def contents(self) -> bytes | None:
        return self._contents_bytes

    def close(self) -> None:
        if self._closer is not None:
            self._closer()
            self._closer = None


def _read_info_bytes(raw: bytes | None) -> dict[str, str]:
    if not raw:
        return {}
    head = raw.lstrip()[:16]
    if head.startswith(b"<?xml") or head.startswith(b"<meta"):
        return _parse_meta_xml(raw)
    for encoding in ("utf-8-sig", "gb18030", "utf-16"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        return {}
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


_META_XML_KEYS = {
    "title": "书名",
    "creator": "作者",
    "author": "作者",
    "publisher": "出版社",
    "date": "出版日期",
    "pages": "页数",
    "ssid": "SSID",
}


def _parse_meta_xml(raw: bytes) -> dict[str, str]:
    """解析超星包的 meta.xml（不少新包只有它，没有 bookinfo.dat）。"""
    import xml.etree.ElementTree as ET

    try:
        root = ET.fromstring(raw.decode("utf-8-sig", "ignore"))
    except ET.ParseError:
        return {}
    info: dict[str, str] = {}
    for node in root.iter():
        key = node.tag.lower()
        text = (node.text or "").strip()
        if key in _META_XML_KEYS and text:
            info[_META_XML_KEYS[key]] = text
    return info


_META_ALIASES = {
    "书名": "title", "标题": "title",
    "作者": "author", "责任者": "author",
    "出版社": "publisher", "出版者": "publisher",
    "出版日期": "pubdate", "出版时间": "pubdate", "日期": "pubdate",
    "ISBN": "isbn", "isbn": "isbn",
    "SSID": "ssid", "SS号": "ssid", "ssid": "ssid", "ssid号": "ssid",
    "页数": "pages", "中图法分类号": "clc", "分类号": "clc",
}


def _normalize_meta(info: dict[str, str]) -> dict[str, str]:
    """把 bookinfo.dat / meta.xml 的中文键统一成模板变量名，原键一并保留。"""
    result: dict[str, str] = dict(info)
    for raw_key, value in info.items():
        key = raw_key.strip()
        target = _META_ALIASES.get(key) or _META_ALIASES.get(key.lower())
        if target and target not in result:
            result[target] = value.strip()
    if "ssid" not in result:
        ssid = result.get("ssid") or ""
        if not ssid:
            result["ssid"] = ""
    return result


def _is_blank_data(head: bytes) -> bool:
    """整段都是 0xFF 的页：不是 PDG 头，也不是任何图像格式，通常是占位包/空壳包里的空白数据。"""
    return len(head) >= 256 and head.count(b"\xff") == len(head)


def _zip_password_ok(archive: zipfile.ZipFile, member: zipfile.ZipInfo, password: bytes | None) -> bool:
    try:
        archive.setpassword(password or b"")
        with archive.open(member) as handle:
            while handle.read(65536):
                pass
        return True
    except (RuntimeError, zipfile.BadZipFile, ValueError, NotImplementedError, OSError, zlib.error):
        return False


class _ZipSource:
    """统一读 ZipCrypto 与 WinZip AES 两种加密的压缩包。"""

    def __init__(self, archive: zipfile.ZipFile, aes=None) -> None:
        self._archive = archive
        self._aes = aes

    def infolist(self):
        return self._archive.infolist()

    def read(self, info) -> bytes:
        if self._aes is not None and info.compress_type == winzip_aes.AES_METHOD:
            return self._aes.read(info)
        return self._archive.read(info)

    def read_head(self, info, length: int) -> bytes:
        """只解开头 length 字节（探针量尺寸用），不整条解压。"""
        if self._aes is not None and info.compress_type == winzip_aes.AES_METHOD:
            try:
                return self._aes.read_head(info, length)
            except Exception:
                return self._aes.read(info)[:length]
        with self._archive.open(info) as handle:
            return handle.read(length)

    def close(self) -> None:
        if self._aes is not None:
            self._aes.close()
        self._archive.close()


@lru_cache(maxsize=1)
def builtin_passwords() -> list[str]:
    """内置密码表（按命中频率降序：超频 55 条 → 常用 1230 条 → 全表 6 万余条）。"""
    path = Path(__file__).with_name("builtin_passwords.txt")
    if not path.exists():
        return []
    try:
        return intake.read_password_lines(path)
    except OSError:
        return []


def _password_encodings(value: str) -> list[bytes]:
    """密码字节候选：非 ASCII 先按 GBK（读秀密码表的原始语义），再按 UTF-8。

    实测中文密码（如「J建设美丽中国！2035实现民族复兴y」）只有 GBK 能解开 AES 包，
    纯 UTF-8 必然失败——这是早期版本「密码明明对却解不开」的直接原因之一。
    """
    # 老中文压缩工具可能使用 GBK/Big5 字节；UTF-8 放最后，保持新格式规范路径优先。
    return intake.password_byte_candidates(value)


def _name_candidates(path: Path) -> list[bytes]:
    """书名与 SS 号派生的小候选集（几十条，代价可忽略）。"""
    stem = path.stem
    result: list[bytes] = []

    def add(text: str) -> None:
        text = text.strip()
        if not text:
            return
        for form in (text, text.lower(), text.upper()):
            value = form.encode("utf-8")
            if value not in result:
                result.append(value)

    add(stem)
    parts = stem.rsplit("_", 1)
    if len(parts) == 2 and parts[1].isdigit():
        name, ss = parts
        add(ss)
        add(name)
        add(name + ss)
        add(ss + name)
        add(name + "_" + ss)
    return result


def _gbk_candidates(passwords) -> list[bytes]:
    """把密码表按 GBK 再编一遍（只保留与 UTF-8 结果不同的，即含非 ASCII 的条目）。"""
    result: list[bytes] = []
    seen: set[bytes] = set()
    for value in passwords:
        text = value.rstrip("\r\n")
        if not text.strip():
            continue
        try:
            encoded = text.encode("gbk")
        except UnicodeEncodeError:
            continue
        if encoded in seen or encoded == text.encode("utf-8", errors="ignore"):
            continue
        seen.add(encoded)
        result.append(encoded)
    return result


def _case_variants(candidates: list[bytes]) -> list[bytes]:
    """在原有候选之外补大小写变体（去重、保序、跳过纯数字）。"""
    existing = set(candidates)
    result: list[bytes] = []
    for value in candidates:
        for form in (value.lower(), value.upper()):
            if form and form != value and form not in existing:
                existing.add(form)
                result.append(form)
    return result


def _open_zip_archive(
    path: Path,
    passwords: Iterable[str] | None,
    progress: Callable[[int, int, str], None] | None = None,
):
    try:
        archive = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Input archive is not a valid ZIP/UVZ file: {path.name}") from exc
    entries = [item for item in archive.infolist() if not item.is_dir()]
    encrypted = [item for item in entries if item.flag_bits & 0x1]
    if not encrypted:
        return archive
    candidates: list[bytes] = [b""]
    for password in passwords or ():
        value = password.strip()
        if value:
            candidates.extend(_password_encodings(value))
    # 去重但保序，避免密码表里重复项被反复试
    seen: set[bytes] = set()
    candidates = [c for c in candidates if not (c in seen or seen.add(c))]
    # 只按密码表原样试，不做大小写/GBK/书名等变体（用户明确要求）
    variants: list[bytes] = []
    gbk_candidates: list[bytes] = []
    guess_candidates: list[bytes] = []

    aes_infos = [item for item in encrypted if item.compress_type == winzip_aes.AES_METHOD]
    legacy_infos = [item for item in encrypted if item.compress_type != winzip_aes.AES_METHOD]

    aes_reader = None
    if aes_infos:
        aes_reader = winzip_aes.WinZipAesReader(path)
        usable = [candidate for candidate in candidates if candidate]
        matched = aes_reader.find_password(aes_infos, usable, progress=progress) if usable else None
        if matched is None and variants:
            matched = aes_reader.find_password(
                aes_infos, variants, progress=progress, label="正在试密码·大小写变体"
            )
        if matched is None and gbk_candidates:
            matched = aes_reader.find_password(
                aes_infos, gbk_candidates, progress=progress, label="正在试密码·GBK 编码"
            )
        if matched is None and guess_candidates:
            matched = aes_reader.find_password(
                aes_infos, guess_candidates, progress=progress, label="正在试密码·书名/SS号"
            )
        if matched is None:
            aes_reader.close()
            archive.close()
            raise RuntimeError(
                f"压缩包使用 AES 加密（Zip AES-128/192/256），密码表里 {max(0, len(candidates) - 1)} 条密码都试过，都不对"
            )

    if legacy_infos:
        probe = min(legacy_infos, key=lambda item: item.file_size)
        total = len(candidates)
        for index, candidate in enumerate(candidates, 1):
            if _zip_password_ok(archive, probe, candidate):
                archive.setpassword(candidate)
                if progress:
                    progress(total, total, "密码校验通过")
                break
            if progress and (index % 50 == 0 or index == total):
                progress(index, total, f"正在试密码 {index}/{total}")
        else:
            for candidate in variants:
                if _zip_password_ok(archive, probe, candidate):
                    archive.setpassword(candidate)
                    if progress:
                        progress(len(variants), len(variants), "密码校验通过（大小写变体）")
                    break
            else:
                if aes_reader is not None:
                    aes_reader.close()
                archive.close()
                raise RuntimeError("压缩包已加密，密码表里没有可用密码")

    return _ZipSource(archive, aes_reader)
    archive.close()
    raise RuntimeError("压缩包已加密，密码表里没有可用密码")


def _read_head_of(source, item, length: int) -> bytes:
    """统一「只读压缩包成员开头 length 字节」的入口（ZipFile 与 _ZipSource 都适用）。"""
    read_head = getattr(source, "read_head", None)
    if read_head is not None:
        return read_head(item, length)
    with source.open(item) as handle:
        return handle.read(length)


def _collect_zip_pages(
    archive: zipfile.ZipFile,
    progress: Callable[[int, int, str], None] | None,
) -> list[tuple[str, zipfile.ZipInfo]]:
    members: list[tuple[str, zipfile.ZipInfo]] = []
    for item in archive.infolist():
        if item.is_dir():
            continue
        name = _repair_legacy_path_text(unicodedata.normalize("NFC", _zip_member_name(item)))
        if Path(name).suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        if name.startswith("/") or ".." in Path(name).parts:
            raise RuntimeError("Archive contains an unsafe path")
        if progress:
            progress(0, 0, f"正在扫描：{Path(name).name}")
        members.append((name, item))
    return members


def _build_pages(members) -> list[_PageRef]:
    """先按原始扫描顺序编号（书签要对齐这个序号），再按阅读顺序重排。"""
    stems = [Path(member[0]).stem.lower().strip() for member in members]
    has_cov = any(_COV_COVER.match(stem) or _BAC_COVER.match(stem) for stem in stems)
    ordered: list[_PageRef] = []
    for order, member in enumerate(sorted(members, key=lambda item: _natural_key_str(item[0]))):
        name, loader = member[0], member[1]
        head_loader = member[2] if len(member) > 2 else None
        ordered.append(_PageRef(name, order, loader, head_loader))
    return sorted(ordered, key=lambda page: _page_sort_key(page.name, has_cov))


def open_book(
    source: str | Path,
    *,
    temp: Path | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    passwords: Iterable[str] | None = None,
) -> _Book:
    """打开目录 / ZIP(UVZ) / 单个文件，统一返回可迭代的书源。"""
    source = Path(source).expanduser()
    file_sniff = None
    if source.is_file():
        try:
            with source.open("rb") as handle:
                file_sniff = intake.sniff_bytes(handle.read(68), source.suffix)
        except OSError:
            file_sniff = None
    if source.is_dir():
        members: list[tuple[str, Callable[[], bytes]]] = []
        if progress:
            progress(0, 0, "正在扫描目录")
        for path in source.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
                continue
            if progress:
                progress(0, 0, f"正在扫描：{_repair_legacy_path_text(path.name)}")
            relative = str(path.relative_to(source))
            members.append((relative, path.read_bytes, (lambda n, p=path: p.open("rb").read(n))))
        if not members:
            raise ValueError("No supported image or PDG pages were found")
        info_path = next(
            (p for p in source.iterdir() if p.is_file() and p.name.lower() in {"bookinfo.dat", "bookinfo.txt"}),
            None,
        )
        meta_path = next(
            (p for p in source.iterdir() if p.is_file() and p.name.lower() == "meta.xml"),
            None,
        )
        contents_path = next(
            (p for p in source.iterdir() if p.is_file() and p.name.lower() == "bookcontents.dat"),
            None,
        )
        info_raw = info_path.read_bytes() if info_path else (meta_path.read_bytes() if meta_path else None)
        return _Book(
            _build_pages(members),
            info_raw,
            contents_path.read_bytes() if contents_path else None,
        )

    if source.is_file() and (zipfile.is_zipfile(source) or source.suffix.lower() in ARCHIVE_SUFFIXES):
        archive = _open_zip_archive(source, passwords, progress=progress)
        members = []
        # 共用句柄 + 锁：实测「每线程重开一个句柄」并行解压反而更慢（36 MB 的包整包 inflate
        # 只要 0.3 s，多句柄让读偏移来回跳，总耗时上升），所以保持单句柄串行解压。
        read_lock = threading.Lock()

        def _make_loaders(item):
            def load() -> bytes:
                with read_lock:
                    return archive.read(item)

            def load_head(length: int) -> bytes:
                with read_lock:
                    return _read_head_of(archive, item, length)

            return load, load_head

        for name, item in _collect_zip_pages(archive, progress):
            load, load_head = _make_loaders(item)
            members.append((name, load, load_head))
        if not members:
            non_book = intake.classify_non_book_zip(item.filename for item in archive.infolist())
            archive.close()
            if non_book:
                raise ValueError(f"这是{non_book}，不是包含 PDG/图片页的书籍压缩包")
            raise ValueError("No supported image or PDG pages were found")
        info_bytes = contents_bytes = None
        meta_bytes = None
        for item in archive.infolist():
            lower = Path(_zip_member_name(item)).name.lower()
            if lower in {"bookinfo.dat", "bookinfo.txt"}:
                info_bytes = archive.read(item)
            elif lower == "meta.xml":
                meta_bytes = archive.read(item)
            elif lower == "bookcontents.dat":
                contents_bytes = archive.read(item)
        if info_bytes is None:
            info_bytes = meta_bytes
        return _Book(_build_pages(members), info_bytes, contents_bytes, closer=archive.close)

    if source.is_file() and source.suffix.lower() in SUPPORTED_SUFFIXES:
        parent = source.parent
        info_path = next(
            (p for p in parent.iterdir() if p.is_file() and p.name.lower() in {"bookinfo.dat", "bookinfo.txt"}),
            None,
        )
        contents_path = next(
            (p for p in parent.iterdir() if p.is_file() and p.name.lower() == "bookcontents.dat"),
            None,
        )
        pages = [_PageRef(source.name, 1, source.read_bytes,
                          lambda n: source.open("rb").read(n))]
        return _Book(
            pages,
            info_path.read_bytes() if info_path else None,
            contents_path.read_bytes() if contents_path else None,
        )

    if file_sniff is not None and not file_sniff.supported:
        detail = f"{file_sniff.label}暂不支持"
        if file_sniff.hint:
            detail += f"：{file_sniff.hint}"
        raise ValueError(detail)
    raise ValueError("Input must be a directory, a ZIP/UVZ archive, or a single PDG/image file")


def _magic(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"GIF8"):
        return "gif"
    if data.startswith(b"BM"):
        return "bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if data.startswith(b"AT&TFORM") and len(data) >= 16 and data[12:16] in (b"DJVU", b"DJVM"):
        return "djvu"
    return None


def _ddjvu_executable() -> str | None:
    candidates = [
        Path(getattr(sys, "_MEIPASS", "")) / "ddjvu",
        Path(sys.executable).resolve().parent / "ddjvu",
        Path(sys.executable).resolve().parent.parent / "Frameworks" / "ddjvu",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ddjvu")


# 先按 2 KB 探；JPEG 的 SOF 可能排在 APP/DQT 之后扫不到，再退一档 64 KB，
# 最后才整页解压（整页解压是探针阶段最贵的回退，尽量别走到）
_PROBE_HEAD_BYTES = 2048
_PROBE_HEAD_RETRY = 65536


def _probe_image_width(raw: bytes) -> int:
    """只读图片头部拿宽度，避免为了量尺寸把整页解码一遍。"""
    if raw.startswith(b"\xff\xd8"):
        # 探针只给了前 2 KB，不可能有 EOI，这里不能用完整性校验
        info = jpeg_frame_info(raw, require_eoi=False)
        if info is not None:
            return info[0]
    if raw.startswith((b"II*\x00", b"MM\x00*")):
        try:
            return tiff_fallback.probe_width(raw)
        except Exception:
            pass
    with Image.open(io.BytesIO(raw)) as image:
        return image.width


def _tiff_fallback_bytes(raw: bytes):
    """Pillow 在 Android 上没有 libtiff，group4/LZW 等压缩会直接失败，这里自己解。"""
    if not raw.startswith((b"II*\x00", b"MM\x00*")):
        return None
    try:
        return tiff_fallback.render(raw)
    except Exception:
        return None


def _worker_count(page_count: int) -> int:
    if os.environ.get("PDG2PDF_SINGLE_THREAD"):
        return 1
    try:
        cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        cpus = os.cpu_count() or 1
    return max(1, min(4, cpus, max(1, page_count)))


def _page_parts(page: _PageRef, options: "ConversionOptions", dpi: float, read_lock, warnings,
                raw: bytes | None = None, stats: Callable[[str, float], None] | None = None
                ) -> tuple[list[bytes], str | None]:
    """渲染并封装单页（在线程池里跑，FFI 与 zlib 会释放 GIL）。

    raw 为预读缓存：预检阶段已经解压过一次的页直接复用，省掉第二次 inflate。
    """
    def mark(key: str, since: float) -> None:
        if stats is not None:
            stats(key, time.perf_counter() - since)

    try:
        started = time.perf_counter()
        if raw is None:
            if read_lock is None:
                raw = page.read()
            else:
                with read_lock:
                    raw = page.read()
        mark("read", started)
        started = time.perf_counter()
        kind = _magic(raw)
        if kind == "pdf":
            parts: list[bytes] = []
            for part_page in PdfReader(io.BytesIO(raw)).pages:
                buffer = io.BytesIO()
                writer = PdfWriter()
                writer.add_page(part_page)
                writer.write(buffer)
                parts.append(buffer.getvalue())
            return parts, None
        image_hint = None
        if kind:
            image_data, image_kind = raw, kind
        elif raw.startswith(b"HH"):
            image_data, image_kind, image_hint = _render_pdg(page.name, raw)
        else:
            raise RuntimeError("unrecognized file")
        if image_kind == "tiff":
            fallback = _tiff_fallback_bytes(image_data)
            if fallback is not None:
                image_data, image_kind, image_hint = fallback
        mark("decode", started)
        started = time.perf_counter()
        if (
            image_kind == "bmp"
            and image_data[:2] == b"BM"
            and image_data[28] == 1
            and options.image_format == "original"
            and not options.grayscale
        ):
            part_bytes = bitonal_bmp_to_pdf(image_data, dpi)
        elif (
            image_kind == "pnm"
            and image_data[:2] == b"P4"
            and options.image_format == "original"
            and not options.grayscale
        ):
            part_bytes = pnm_bitonal_to_pdf(image_data, dpi)
        elif (
            image_kind == "ccitt"
            and image_hint
            and image_hint.get("strips")
            and len(image_hint["strips"]) > 1
            and options.image_format == "original"
            and not options.grayscale
        ):
            part_bytes = ccitt_g4_strips_to_pdf(
                image_hint["strips"],
                image_hint["width"],
                image_hint["rows"],
                dpi,
                image_hint["white_is_zero"],
            )
        elif image_kind == "ccitt" and image_hint and options.image_format == "original" and not options.grayscale:
            part_bytes = ccitt_g4_to_pdf(
                image_data,
                image_hint["width"],
                image_hint["height"],
                dpi,
                image_hint["white_is_zero"],
            )
        else:
            image_data = _image_bytes(image_data, image_kind, options)
            part_bytes = image_to_pdf(image_data, dpi)
        mark("part", started)
        return [part_bytes], None
    except Exception as exc:  # noqa: BLE001 - 单页失败不影响整本
        return [], str(exc)

def _failure_summary(warnings: list[str], details: str) -> str:
    """整本 0 页可转时的结论文案。

    真实场景：295 页全是 DjVu 载荷、手机上没有解码器，旧实现会把同一句英文原因
    复读 295 遍，用户只能看到一屏噪音。这里把「原因完全相同」的情况收成一句结论，
    真要逐页排查的场合（原因各异）仍然保留原样明细。
    """
    parsed = [item.split(": ", 1) for item in warnings if ": " in item]
    reasons = {reason for _, reason in parsed}
    if len(reasons) == 1:
        only = next(iter(reasons))
        if len(parsed) == 1:
            # 单页失败时页码/文件名是唯一有用的定位信息，不能为了合并句子丢掉
            return f"{parsed[0][0]} 无法转换：{only}"
        return f"这本书 {len(parsed)} 页全部无法转换，原因相同：{only}"
    return f"No pages could be converted. {details}" if details else "No pages could be converted"


def _should_flip_pdg_rows(raw: bytes, kind: str) -> bool:

    """是否需要把这一页的行序翻正。

    只对"24 位 PDG 页 + DjVu 渲染出来的 P5/P6"生效，两个条件缺一不可：

    - 24 位是超星"彩色版(快速版)DjVu"的标志，这类页的 IW44 平面自下而上写；
    - 但 24 位的 PDG 里也可能是 JPEG/BMP/PNG（例如 tests/test_data/000005.pdg，
      24 位彩色漫画页，载荷是 JPEG，方向本来就是正的），这些一律不翻。

    二值页(1 位)永远不翻，否则正文会整体倒过来。
    """

    if kind != "pnm":

        return False

    return decoder._pdg_bit_depth(raw) == 24


def _flip_pnm_rows(data: bytes) -> bytes:

    """把 P5/P6(PNM) 的行序上下翻转，头部原样保留。

    为什么需要它：超星"彩色版(快速版)DjVu"里的 IW44 图像平面是自下而上写进去的
    （row 0 是页面最底行），而同一本书里的二值页(Sjbz)是自上而下。实测 10476343.zip
    的封面 cov001 与 fow001-008 共 9 页全部是"精确的上下镜像"（左右顺序不变、字形不镜像），
    这种形态不可能是把纸放反了扫出来的，只能是编码时的行序约定；DjVuLibre 参考实现
    （本机自编译 3.5.28 的 ddjvuapi）与内置 djvu-rs 解码器的输出逐像素完全一致，
    因此翻转只能由调用方补：读取到 24 位 PDG 页时翻一次，输出才是阅读方向。

    非 PNM 数据、头部损坏、栅格被截断三种情况都原样返回，不做猜测。
    """

    if len(data) < 3 or data[0:1] != b"P" or data[1:2] not in (b"5", b"6"):

        return data

    tokens: list[int] = []

    pos = 2

    while len(tokens) < 3:

        while pos < len(data) and data[pos] in b" \t\r\n\x0b\x0c":

            pos += 1

        if pos < len(data) and data[pos] == 0x23:  # '#': PNM 注释，官方允许出现在头部

            while pos < len(data) and data[pos] not in b"\r\n":

                pos += 1

            continue

        start = pos

        while pos < len(data) and data[pos] not in b" \t\r\n\x0b\x0c":

            pos += 1

        if start == pos:

            return data

        try:

            tokens.append(int(data[start:pos]))

        except ValueError:

            return data

    width, height, maxval = tokens

    if width <= 0 or height <= 0 or maxval <= 0:

        return data

    channels = 3 if data[1:2] == b"6" else 1

    sample_bytes = 2 if maxval > 255 else 1

    header_end = pos + 1  # maxval 之后必须有一个空白字符，栅格从下一个字节开始

    stride = width * channels * sample_bytes

    raster = data[header_end:]

    if len(raster) < stride * height:

        return data

    flipped = b"".join(raster[i * stride:(i + 1) * stride] for i in range(height - 1, -1, -1))

    tail = raster[stride * height:]

    return data[:header_end] + flipped + tail


def _swap_pnm_rb(data: bytes) -> bytes:
    """交换 P6 彩色 PNM 每个像素的 R/B 采样（BGR→RGB），头部原样保留。

    只处理 P6；P5/P4（灰度/二值）、非 PNM、头部损坏或栅格截断一律原样返回。
    支持 8 位与 16 位采样（内置解码器固定输出 8 位，16 位仅为健壮性）。
    """

    if len(data) < 3 or data[0:2] != b"P6":
        return data

    tokens: list[int] = []
    pos = 2
    while len(tokens) < 3:
        while pos < len(data) and data[pos] in b" \t\r\n\x0b\x0c":
            pos += 1
        if pos < len(data) and data[pos] == 0x23:
            while pos < len(data) and data[pos] not in b"\r\n":
                pos += 1
            continue
        start = pos
        while pos < len(data) and data[pos] not in b" \t\r\n\x0b\x0c":
            pos += 1
        if start == pos:
            return data
        try:
            tokens.append(int(data[start:pos]))
        except ValueError:
            return data

    width, height, maxval = tokens
    if width <= 0 or height <= 0 or maxval <= 0 or maxval > 65535:
        return data

    sample_bytes = 2 if maxval > 255 else 1
    pixel_bytes = 3 * sample_bytes
    header_end = pos + 1
    stride = width * pixel_bytes
    raster_len = stride * height
    raster = data[header_end:]
    if len(raster) < raster_len:
        return data

    buf = bytearray(raster[:raster_len])
    if sample_bytes == 1:
        for i in range(0, raster_len, 3):
            buf[i], buf[i + 2] = buf[i + 2], buf[i]
    else:
        # 16 位采样：R 与 B 各占 2 字节，整体交换两个采样
        for i in range(0, raster_len, pixel_bytes):
            r0, r1 = buf[i], buf[i + 1]
            b0, b1 = buf[i + 4], buf[i + 5]
            buf[i], buf[i + 1] = b0, b1
            buf[i + 4], buf[i + 5] = r0, r1

    return data[:header_end] + bytes(buf) + raster[raster_len:]


def _render_pdg(name: str, raw: bytes) -> tuple[bytes, str, dict | None]:
    width, height = decoder._decode_size_for_pdg(raw)
    decoded, kind, hint = decoder.pdg_decode_lossless_bytes(raw, width, height)
    native_rendered = False
    if kind == "djvu":
        # 先试随包分发的内置解码器（djvu-rs，MIT）：桌面和安卓走同一条路，
        # 用户不需要再装 DjVuLibre。装不了（架构不符/文件缺失）才退回外部 ddjvu。
        native_error = None
        if djvunative.available():
            try:
                decoded, hint_w, hint_h, hint_dpi = djvunative.render_pnm(decoded)
            except RuntimeError as exc:
                native_error = str(exc)
            else:
                hint = {"width": hint_w, "height": hint_h, "dpi": hint_dpi} if hint_w and hint_h else None
                kind = "pnm"
                native_rendered = True
        if kind == "djvu":
            executable = _ddjvu_executable()
            if not executable:
                detail = f"内置解码器报错：{native_error}。" if native_error else ""
                raise RuntimeError(
                    "这本书的页面是 DjVu 编码，但当前环境没有可用的 DjVu 解码器"
                    f"（内置 libpdg2pdf_djvu.so 未加载，也没找到 ddjvu）。{detail}"
                    "桌面版可安装 DjVuLibre 后重试：apt install djvulibre-bin / brew install djvulibre。"
                )
            proc = subprocess.run(
                [executable, "-format=pnm", "-"], input=decoded, capture_output=True, check=False, timeout=120
            )
            if proc.returncode:
                raise RuntimeError(f"ddjvu could not render {name}: {proc.stderr.decode(errors='replace').strip()}")
            decoded, kind, hint = proc.stdout, "pnm", None
    if _should_flip_pdg_rows(raw, kind):

        # 24 位页 = 超星彩色版(快速版)DjVu：数据行序自下而上，需要翻回阅读方向。
        # 1 位页(二值 Sjbz)不做任何处理，否则会把本来正的正文页翻倒。
        decoded = _flip_pnm_rows(decoded)

        # 内置 djvu-rs 路径下，IW44 彩色平面解出的三字节顺序是 B,G,R（与
        # ShadowPress pdg-codec 独立实现的结论一致：Windows DIB 自底向上 + BGR），
        # 直接按 P6 的 RGB 写出会导致红蓝互换（蓝天变橙、红砖变青）。
        # 仅内置渲染器需要交换；外部 ddjvu 回退输出的是标准 RGB，不能再换。
        if native_rendered:
            decoded = _swap_pnm_rb(decoded)

    if kind is None:
        type_byte = raw[15] if len(raw) > 15 else 0
        raise RuntimeError(f"Unsupported or encrypted PDG variant in {name} (type 0x{type_byte:02x})")
    return decoded, kind, hint


def _image_bytes(raw: bytes, kind: str, options: ConversionOptions) -> bytes:
    if options.image_format == "original" and not options.grayscale and kind in {"jpeg", "png", "tiff", "bmp"}:
        return raw
    try:
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            if options.grayscale:
                image = image.convert("L")
            elif kind in {"jpeg", "bmp"} or options.image_format == "jpeg":
                image = image.convert("RGB")
            target = options.image_format if options.image_format != "original" else ("png" if kind == "gif" else kind)
            target = {"jpeg": "JPEG", "png": "PNG", "tiff": "TIFF", "bmp": "BMP"}.get(target, "PNG")
            encoded = io.BytesIO()
            save_kwargs = {}
            if target == "JPEG":
                save_kwargs = {"quality": options.jpeg_quality, "optimize": True}
            elif target == "PNG":
                save_kwargs = {"optimize": True}
            elif target == "TIFF":
                save_kwargs = {"compression": "tiff_lzw"}
            image.save(encoded, format=target, **save_kwargs)
            return encoded.getvalue()
    except (UnidentifiedImageError, OSError) as exc:
        raise RuntimeError("decoded page is not a valid image") from exc


def _decode_bookcontents(raw: bytes) -> str:
    for offset in range(len(raw)):
        if raw[offset : offset + 2] not in (b"\x78\x01", b"\x78\x5e", b"\x78\x9c", b"\x78\xda"):
            continue
        try:
            return zlib.decompress(raw[offset:]).decode("gb18030", errors="replace")
        except zlib.error:
            continue
    return ""


def _parse_bookmark_lines(lines: Iterable[str], page_count: int) -> list[Bookmark]:
    """解析超星 BookContents.dat。

    真实格式（用 15213071 的目录逐行核对过）：
        书名|层级码|起始页码|?|?|
        第一辑  家里人|00|3|0|6|
        生命·布·奶奶|0000|3|0|6|
        煮肉|0001|14|0|6|
    第二个字段是层级码：2 个字符是第 0 层，4 个字符是第 1 层，以此类推；
    第三个字段是十进制页码（0 基）。旧实现把页码按十六进制读、把第 5 列当层级，
    结果页码全错、层级全平，等于没解析。
    """
    result: list[Bookmark] = []
    for line in lines:
        cols = line.rstrip("\r\n").split("|")
        if len(cols) < 3 or not cols[0].strip():
            continue
        code = cols[1].strip()
        level = max(0, len(code) // 2 - 1) if code.isdigit() else 0
        page_text = cols[2].strip()
        try:
            page = int(page_text, 10)
        except ValueError:
            # 兼容旧式十六进制目录（个别导出工具会这么写）
            try:
                page = int(page_text, 16)
            except ValueError:
                continue
        if 0 <= page < page_count:
            result.append(Bookmark(cols[0].strip(), page, level))
    return result


def _fallback_bookmarks(pages: Iterable[_PageRef], step: int) -> list[Bookmark]:
    """包里没有目录时，按页兜底生成书签（step=1 每页，step=10 每 10 页）。

    序号用真实阅读顺序（_PageRef.order），标题用「第 N 页」，封面/封底单独点名。
    """
    result: list[Bookmark] = []
    items = list(pages)
    last = len(items) - 1
    for index, page in enumerate(items):
        stem = Path(page.name).stem.lower().strip()
        is_cover = bool(_COV_COVER.match(stem))
        is_back = bool(_BAC_COVER.match(stem))
        # 超星常把封底也命名成 cov002，所以按位置判定：首张=封面、末张=封底
        if index == 0 and is_cover:
            title = "封面"
        elif index == last and (is_back or is_cover):
            title = "封底"
        elif (is_cover or is_back) or index % step != 0:
            continue
        else:
            title = f"第 {index + 1} 页"
        result.append(Bookmark(title, page.order, 0))
    return result


def _inner_folder_title(pages: Iterable[_PageRef]) -> str:
    """压缩包内只有一个顶层目录时，用这个目录名当书名。

    不少书源把书名藏在这一层（`大迷宫 奇境历险系列 神奇幻境_13580000/`），而
    压缩包本身是纯数字 SS 号（`13580000.zip`），直接拿包名当 PDF 名等于没名字。
    纯数字目录名不采信，避免把 `13580000/` 这类壳目录当书名。
    """
    tops: set[str] = set()
    for page in pages:
        parts = page.name.replace("\\", "/").split("/")
        if len(parts) < 2:
            return ""
        tops.add(parts[0].strip())
    if len(tops) != 1:
        return ""
    top = tops.pop()
    if not top or top.isdigit():
        return ""
    return _repair_legacy_path_text(unicodedata.normalize("NFC", top))


def _resolve_bookmarks(
    bookmarks: Iterable[Bookmark],
    pages: Iterable[_PageRef],
    source_page_map: dict[int, int],
    *,
    by_number: bool = True,
) -> list[tuple[str, int, int]]:
    """把目录里的页码折算成 PDF 页序号（(标题, 层级, PDF 页序号)）。

    BookContents.dat 里的页码是超星自己的页码，等于页面文件名的数字部分
    （000003.pdg ↔ 第 3 页），而 `_PageRef.order` 是按文件名自然排序得到的序号，
    封面/扉页(`cov001`/`fow001`/`!00001`) 的序号与阅读位置相差可达几十页，
    直接用 page 查 `source_page_map` 会把书签整体错位。这里先按文件名数字匹配，
    匹配不到再退回阅读顺序下标（1-based），最后才当 0-based 兜底。
    """
    items = list(pages)
    if not by_number:
        # 兜底书签的 page 已经是 _PageRef.order，不能再按文件名数字折算一次
        return [
            (bm.title, bm.level, source_page_map[bm.page])
            for bm in bookmarks
            if bm.page in source_page_map
        ]
    numeric: dict[int, int] = {}
    reading_index: dict[int, int] = {}
    for index, page in enumerate(items):
        reading_index[page.order] = index
        stem = Path(page.name).stem.strip()
        if stem.isdigit():
            numeric.setdefault(int(stem), page.order)
    resolved: list[tuple[str, int, int]] = []
    for bookmark in bookmarks:
        order = numeric.get(bookmark.page)
        if order is None and 1 <= bookmark.page <= len(items):
            order = items[bookmark.page - 1].order
        if order is None:
            order = bookmark.page
        target = source_page_map.get(order)
        if target is None and order in reading_index:
            # 目标页损坏被跳过时，顺延到后面第一张真正进了 PDF 的页
            for page in items[reading_index[order] + 1:]:
                target = source_page_map.get(page.order)
                if target is not None:
                    break
        if target is None:
            continue
        resolved.append((bookmark.title, bookmark.level, target))
    return resolved


def _read_bookmarks(contents: bytes | None, page_count: int, override: Path | None = None) -> list[Bookmark]:
    if override:
        raw = override.read_text(encoding="utf-8-sig")
        if override.suffix.lower() == ".json":
            data = json.loads(raw)
            return [
                Bookmark(str(item["title"]), int(item["page"]), max(0, int(item.get("level", 0))))
                for item in data
                if 0 <= int(item["page"]) < page_count and str(item["title"]).strip()
            ]
        return _parse_bookmark_lines(raw.splitlines(), page_count)
    if not contents:
        return []
    return _parse_bookmark_lines(_decode_bookcontents(contents).splitlines(), page_count)


def write_bookmarks(path: str | Path, bookmarks: Iterable[Bookmark]) -> None:
    target = Path(path).expanduser()
    values = list(bookmarks)
    if target.suffix.lower() == ".json":
        target.write_text(
            json.dumps([{"title": item.title, "page": item.page, "level": item.level} for item in values], ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        return
    target.write_text("\n".join(f"{item.level}|{item.page}|{item.title}" for item in values) + "\n", encoding="utf-8")


def export_bookmarks(source: str | Path, target: str | Path, passwords: Iterable[str] | None = None) -> int:
    source = Path(source).expanduser().resolve()
    book = open_book(source, passwords=passwords)
    try:
        bookmarks = _read_bookmarks(book.contents(), len(book.pages))
    finally:
        book.close()
    write_bookmarks(Path(target).expanduser(), bookmarks)
    return len(bookmarks)


def _repair_legacy_chinese_text(value: str) -> str:
    """Recover Chinese text that was decoded as CP437 instead of GB18030."""
    if not value or any("\u4e00" <= char <= "\u9fff" for char in value):
        return value
    if not any(ord(char) >= 0x80 for char in value):
        return value
    try:
        recovered = value.encode("cp437").decode("gb18030")
    except UnicodeError:
        return value
    if any("\u4e00" <= char <= "\u9fff" for char in recovered):
        return recovered
    return value


def _repair_legacy_path_text(value: str) -> str:
    return "/".join(_repair_legacy_chinese_text(part) for part in value.split("/"))


def _zip_member_name(info: zipfile.ZipInfo) -> str:
    """Recover GBK names from older Chinese ZIP/UVZ archives."""
    return _repair_legacy_path_text(info.filename)


def _page_width(page) -> float:
    box = page.mediabox
    return float(box[2]) - float(box[0])


def _scale_pages_to_width(pdf: PdfWriter, target_width: float) -> None:
    for page in pdf.pages:
        box = page.mediabox
        width = float(box[2]) - float(box[0])
        height = float(box[3]) - float(box[1])
        if width <= 0 or abs(width - target_width) < 0.01:
            continue
        scale = target_width / width
        page.add_transformation(Transformation().scale(scale, scale))
        new_box = RectangleObject([0, 0, target_width, height * scale])
        page.mediabox = new_box
        page.cropbox = new_box


def convert_book(
    source: str | Path,
    output: str | Path,
    *,
    title: str | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    options: ConversionOptions | None = None,
    dpi: float | None = None,
    fixed_width: int | None = None,
    image_format: str = "original",
    jpeg_quality: int = 90,
    grayscale: bool = False,
    bookmarks_file: str | Path | None = None,
    no_bookmarks: bool = False,
    passwords: Iterable[str] | None = None,
) -> ConversionResult:
    options = options or ConversionOptions(
        dpi=dpi,
        fixed_width=fixed_width,
        image_format=image_format,
        jpeg_quality=jpeg_quality,
        grayscale=grayscale,
        include_bookmarks=not no_bookmarks,
        bookmarks_file=Path(bookmarks_file).expanduser() if bookmarks_file else None,
    )
    source, output = Path(source).expanduser(), Path(output).expanduser().resolve()
    # Android 通过 SAF 的 /proc/self/fd/N 直接读原文件，resolve() 会跟到真实路径反而不可读
    if not str(source).startswith("/proc/self/fd"):
        source = source.resolve()
    if not source.exists():
        raise FileNotFoundError(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    timings = {key: 0.0 for key in ("open", "probe", "read", "decode", "part", "assemble", "write")}
    timing_lock = threading.Lock()

    def _stat(key: str, seconds: float) -> None:
        with timing_lock:
            timings[key] += seconds

    with tempfile.TemporaryDirectory(prefix="pdg2pdf-") as tmp:
        started = time.perf_counter()
        book = open_book(source, temp=Path(tmp), progress=progress, passwords=passwords)
        _stat("open", time.perf_counter() - started)
        try:
            files = book.pages
            number_gaps = intake.detect_numeric_gaps(page.name for page in files)
            image_widths: list[int] = []
            valid_files: list[_PageRef] = []
            blank_pages = 0
            effective_dpi = 0
            workers = 0
            bookmark_count = 0
            for page in files:
                probe_started = time.perf_counter()
                relative_name = unicodedata.normalize("NFC", _repair_legacy_path_text(page.name))
                if progress:
                    progress(0, len(files), f"准备：{relative_name}")
                try:
                    # 只解压头部若干字节量尺寸：整页 inflate 留给并行渲染阶段，全书只解压一次
                    head = page.read_head(_PROBE_HEAD_BYTES)
                    kind = _magic(head)
                    if kind == "pdf":
                        raw = page.read()
                        with io.BytesIO(raw) as stream:
                            if not PdfReader(stream).pages:
                                raise RuntimeError("PDF contains no pages")
                    elif kind:
                        try:
                            image_widths.append(_probe_image_width(head))
                        except Exception:
                            try:
                                image_widths.append(_probe_image_width(page.read_head(_PROBE_HEAD_RETRY)))
                            except Exception:
                                image_widths.append(_probe_image_width(page.read()))
                    elif head.startswith(b"HH"):
                        image_widths.append(decoder._decode_size_for_pdg(page.read_head(160))[0])
                    elif _is_blank_data(head):
                        blank_pages += 1
                        continue
                    else:
                        warnings.append(f"Skipped unrecognized file: {relative_name}")
                        continue
                    valid_files.append(page)
                except Exception as exc:
                    warnings.append(f"Skipped page {relative_name}: failed to inspect: {exc}")
                finally:
                    _stat("probe", time.perf_counter() - probe_started)
            effective_dpi = options.dpi or (100 if image_widths and max(image_widths) < 1200 else 300)
            info = book.info()
            pdf = PdfWriter()
            source_page_map: dict[int, int] = {}
            workers = _worker_count(len(valid_files))
            window = workers * 2
            pending: dict[int, object] = {}
            read_lock = threading.Lock()  # 单句柄串行解压，保证 zipfile 不并发 seek

            def _submit(target: ThreadPoolExecutor, idx: int, page: _PageRef) -> None:
                pending[idx] = target.submit(
                    _page_parts, page, options, effective_dpi, read_lock, warnings,
                    stats=_stat,
                )

            with ThreadPoolExecutor(max_workers=workers) as pool:
                for index, page in enumerate(valid_files, 1):
                    relative_name = unicodedata.normalize("NFC", _repair_legacy_path_text(page.name))
                    _submit(pool, index - 1, page)
                    if len(pending) < window and index < len(valid_files):
                        continue
                    while pending:
                        ready = min(pending)
                        parts, error = pending.pop(ready).result()
                        assemble_started = time.perf_counter()
                        target_page = valid_files[ready]
                        target_name = unicodedata.normalize("NFC", _repair_legacy_path_text(target_page.name))
                        page_start = len(pdf.pages)
                        if error is None:
                            try:
                                for part_bytes in parts:
                                    for part_page in PdfReader(io.BytesIO(part_bytes)).pages:
                                        pdf.add_page(part_page)
                                source_page_map[target_page.order] = page_start
                            except Exception as exc:
                                if len(pdf.pages) > page_start:
                                    del pdf.pages[page_start:]
                                warnings.append(f"Skipped page {target_name}: {exc}")
                        else:
                            warnings.append(f"Skipped page {target_name}: {error}")
                        _stat("assemble", time.perf_counter() - assemble_started)
                        if progress:
                            progress(ready + 1, len(valid_files), target_name)
            if not pdf.pages:
                if blank_pages and not warnings:
                    raise RuntimeError(
                        f"包内 {blank_pages} 页全部是纯空白数据（每页都是 0xFF）："
                        "这个包没有正文，通常是占位包、下载不完整的壳包，或被人替换过内容的包"
                    )
                details = "; ".join(warnings)
                if blank_pages:
                    details = f"{blank_pages} 页为纯空白数据；{details}" if details else f"{blank_pages} 页为纯空白数据"
                raise RuntimeError(_failure_summary(warnings, details))

            widths = [_page_width(page) for page in pdf.pages]
            target_width = max(widths)
            if options.fixed_width:
                target_dpi = options.dpi or (100 if options.fixed_width < 1200 else 300)
                target_width = options.fixed_width / target_dpi * 72
            _scale_pages_to_width(pdf, target_width)

            inner_title = _inner_folder_title(files)
            final_title = (
                title
                or info.get("书名", "").strip()
                or inner_title
                or source.stem
            )
            info = dict(info)
            info["book_title"] = final_title
            if inner_title:
                info["inner_title"] = inner_title
            metadata = {"/Title": final_title, "/Creator": "pdg2pdf", "/Producer": "pdg2pdf"}
            author = info.get("作者", "").strip()
            if author:
                metadata["/Author"] = author
            subject = " / ".join(
                value for value in (info.get("出版社", "").strip(), info.get("出版日期", "").strip()) if value
            )
            if subject:
                metadata["/Subject"] = subject
            pdf.add_metadata(metadata)
            if options.include_bookmarks:
                bookmarks = _read_bookmarks(book.contents(), len(files), options.bookmarks_file)
                generated = False
                if not bookmarks and options.bookmark_fallback:
                    bookmarks = _fallback_bookmarks(files, options.bookmark_fallback)
                    generated = True
                if bookmarks:
                    parents: list = [None]
                    for title, raw_level, target in _resolve_bookmarks(
                        bookmarks, files, source_page_map, by_number=not generated
                    ):
                        level = min(raw_level, len(parents) - 1)
                        parents = parents[: level + 1]
                        item = pdf.add_outline_item(title=title, page_number=target, parent=parents[-1])
                        parents.append(item)
                    bookmark_count = len(bookmarks)
            write_started = time.perf_counter()
            with open(output, "wb") as output_file:
                pdf.write(output_file)
                page_count = len(pdf.pages)
            _stat("write", time.perf_counter() - write_started)
        finally:
            book.close()
    return ConversionResult(
        output,
        page_count,
        tuple(warnings),
        _normalize_meta(info),
        {key: round(value, 3) for key, value in timings.items()},
        {
            "input_pages": len(files),
            "valid_pages": len(valid_files),
            "skipped_pages": len(warnings),
            "blank_pages": blank_pages,
            "bookmarks": bookmark_count,
            "workers": workers,
            "effective_dpi": round(effective_dpi, 1) if effective_dpi else 0,
            "image_width_min": min(image_widths) if image_widths else 0,
            "image_width_max": max(image_widths) if image_widths else 0,
            "number_gaps": number_gaps,
        },
    )

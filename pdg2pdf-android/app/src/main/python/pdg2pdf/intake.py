"""输入包识别、文本编码、编号缺口与诊断脱敏等无副作用工具。

本模块只处理可独立复查的输入层规则，不直接解码页面，便于用构造样本做单元测试。
规则参考 ShadowPress ``archive/sniff.rs`` 的魔数分流思路，但实现针对 pdg2pdf 自身输入模型。
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path
from typing import Iterable


ZIP_MAGIC = b"PK\x03\x04"
ZIP_EMPTY_MAGIC = b"PK\x05\x06"
SEVENZ_MAGIC = b"7z\xbc\xaf\x27\x1c"
RAR4_MAGIC = b"Rar!\x1a\x07\x00"
RAR5_MAGIC = b"Rar!\x1a\x07\x01\x00"
PDZ_MAGIC = b"%pdgz"
GZIP_MAGIC = b"\x1f\x8b"

JUNK_FILE_NAMES = {
    "thumbs.db",
    "desktop.ini",
    ".ds_store",
    "icon\r",
}

NON_BOOK_ZIP_RULES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("epub", ("mimetype", "meta-inf/container.xml"), "EPUB 电子书"),
    ("docx", ("[content_types].xml", "word/document.xml"), "Word 文档"),
    ("xlsx", ("[content_types].xml", "xl/workbook.xml"), "Excel 表格"),
    ("pptx", ("[content_types].xml", "ppt/presentation.xml"), "PowerPoint 演示文稿"),
    ("apk", ("androidmanifest.xml", "classes.dex"), "Android APK 安装包"),
    ("jar", ("meta-inf/manifest.mf",), "Java JAR 包"),
)

_BODY_NUMBER_RE = re.compile(r"(?<![0-9])(\d{3,})(?![0-9])")
_STEM_RE = re.compile(r"^(.*?)(\d+)$")


@dataclass(frozen=True)
class ContainerSniff:
    kind: str
    supported: bool
    label: str
    hint: str = ""

    def to_dict(self) -> dict[str, str | bool]:
        return {
            "kind": self.kind,
            "supported": self.supported,
            "label": self.label,
            "hint": self.hint,
        }


def sniff_bytes(head: bytes, suffix: str = "") -> ContainerSniff:
    """按文件头判断容器；后缀只在魔数不足时作为兜底。"""
    suffix = (suffix or "").lower()
    head = head or b""

    if head.startswith(PDZ_MAGIC):
        return ContainerSniff("pdz", False, "PDZ 加密书库", "当前版本尚未接入 PDZ 解密与内层转换")
    if head.startswith(SEVENZ_MAGIC):
        return ContainerSniff("7z", False, "7z/CB7 压缩包", "请先在电脑上解压为 ZIP 或文件夹；当前安卓引擎未内置 7z 解码")
    if head.startswith((RAR4_MAGIC, RAR5_MAGIC)):
        return ContainerSniff("rar", False, "RAR/CBR 压缩包", "请先解压为 ZIP 或文件夹；RAR 原生解码尚未接入")
    if head.startswith((ZIP_MAGIC, ZIP_EMPTY_MAGIC)):
        return ContainerSniff("zip", True, "ZIP/UVZ/CBZ 压缩包")
    if head.startswith(b"%PDF-"):
        return ContainerSniff("pdf", True, "PDF 文件")
    if head.startswith(b"\xff\xd8\xff"):
        return ContainerSniff("jpeg", True, "JPEG 图片")
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ContainerSniff("png", True, "PNG 图片")
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return ContainerSniff("tiff", True, "TIFF 图片")
    if head.startswith(b"GIF8"):
        return ContainerSniff("gif", True, "GIF 图片")
    if head.startswith(b"BM"):
        return ContainerSniff("bmp", True, "BMP 图片")
    if head.startswith(GZIP_MAGIC):
        return ContainerSniff("gzip", False, "GZIP/TAR.GZ 压缩包", "请先解压后再选择内部书籍文件")

    suffix_map = {
        ".zip": ("zip", True, "ZIP/UVZ/CBZ 压缩包"),
        ".uvz": ("zip", True, "ZIP/UVZ/CBZ 压缩包"),
        ".cbz": ("zip", True, "ZIP/UVZ/CBZ 压缩包"),
        ".7z": ("7z", False, "7z/CB7 压缩包"),
        ".cb7": ("7z", False, "7z/CB7 漫画包"),
        ".rar": ("rar", False, "RAR/CBR 压缩包"),
        ".cbr": ("rar", False, "RAR/CBR 漫画包"),
        ".pdf": ("pdf", True, "PDF 文件"),
        ".pdg": ("pdg", True, "超星 PDG 页面"),
    }
    if suffix in suffix_map:
        kind, supported, label = suffix_map[suffix]
        hint = "" if supported else "文件头与扩展名不一致或格式尚未接入；请先在电脑上解压验证"
        return ContainerSniff(kind, supported, label, hint)
    return ContainerSniff("unknown", False, "未知文件类型", "请确认文件已完整下载，且选择的是 PDG 页面、图片或 ZIP/UVZ 包")


def is_junk_member(name: str) -> bool:
    """判断压缩包/目录扫描中应忽略的系统垃圾文件。"""
    normalized = (name or "").replace("\\", "/").strip().lower()
    if not normalized:
        return True
    parts = [part for part in normalized.split("/") if part]
    if any(part == "__macosx" for part in parts):
        return True
    base = parts[-1]
    if base in JUNK_FILE_NAMES:
        return True
    if base.startswith("._"):
        return True
    if base.endswith(".tmp") or base.endswith(".crdownload") or base.endswith(".part"):
        return True
    return False


def classify_non_book_zip(names: Iterable[str]) -> str | None:
    """识别本质为 Office/EPUB/APK 等非 PDG 的 ZIP；返回人类可读类型。"""
    lowered = {
        (name or "").replace("\\", "/").strip().lstrip("/").lower()
        for name in names
        if name
    }
    for _kind, required, label in NON_BOOK_ZIP_RULES:
        for marker in required:
            if marker in lowered:
                return label
    # EPUB 的 mimetype 可能位于任意层级之外，但规范要求在首文件；这里兼容路径后缀。
    if any(name.endswith("/mimetype") and "application/epub" in name for name in lowered):
        return "EPUB 电子书"
    return None


def decode_text_bytes(raw: bytes) -> str:
    """按 BOM/常见中文编码解码密码表、书签等文本；不静默丢弃非法字节。"""
    if raw is None:
        return ""
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    for encoding in ("utf-8", "gb18030", "big5", "utf-16"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def read_password_lines(path: str | Path) -> list[str]:
    """读取密码表；只去掉行首尾空白和空行。

    不把 ``#`` 当注释：密码本身可能以 ``#`` 开头，注释语法会造成无法登录。
    """
    raw = Path(path).read_bytes()
    text = decode_text_bytes(raw)
    return [line.strip() for line in text.splitlines() if line.strip()]


def password_byte_candidates(password: str) -> list[bytes]:
    """老中文压缩工具可能使用 GBK/Big5 字节，AES 标准路径仍以 UTF-8 为主。"""
    result: list[bytes] = []
    for encoding in ("utf-8", "gbk", "big5"):
        try:
            encoded = password.encode(encoding)
        except (UnicodeEncodeError, LookupError):
            continue
        if encoded not in result:
            result.append(encoded)
    return result


def detect_numeric_gaps(names: Iterable[str], min_digits: int = 3) -> list[dict[str, object]]:
    """检测同前缀、固定位宽数字页号中的缺号区间。

    只分析类似 ``000123.pdg`` 的正文数字页；``cov001``、``!00001`` 等带字母/符号前缀的
    命名族不参与，避免把封面、目录插页误报为缺页。
    """
    groups: dict[tuple[str, int], list[int]] = {}
    for raw_name in names:
        name = Path(str(raw_name).replace("\\", "/")).name.lower()
        stem = name.rsplit(".", 1)[0]
        match = _STEM_RE.match(stem)
        if not match:
            continue
        prefix, digits = match.groups()
        if prefix or len(digits) < min_digits or not digits.isdigit():
            continue
        number = int(digits)
        groups.setdefault((prefix, len(digits)), []).append(number)

    gaps: list[dict[str, object]] = []
    for (prefix, width), numbers in groups.items():
        unique = sorted(set(numbers))
        if len(unique) < 2:
            continue
        for previous, current in zip(unique, unique[1:]):
            missing = current - previous - 1
            if missing <= 0:
                continue
            gaps.append({
                "prefix": prefix,
                "width": width,
                "before": previous,
                "after": current,
                "missing_count": missing,
                "missing_from": previous + 1,
                "missing_to": current - 1,
                "label": f"{previous:0{width}d} → {current:0{width}d}，缺少 {missing} 个编号",
            })
    return gaps


def redact_diagnostic_text(text: str) -> str:
    """脱敏诊断文本中的密码、账号、证书和常见本机绝对路径。"""
    if not text:
        return ""
    result = str(text)
    # 键值形式的敏感字段
    result = re.sub(
        r"(?i)((?:password|passwd|pwd|密码|bookkey|hddinfo|hdd|certificate|证书|token|secret)\s*[:=]\s*)[^\s;,，；]+",
        r"\1<redacted>",
        result,
    )
    # 邮箱/QQ 账号样式
    result = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "<account-redacted>", result)
    result = re.sub(r"\b[1-9]\d{4,11}@qq\.com\b", "<qq-redacted>", result)
    # Linux/Android 用户目录
    result = re.sub(r"/(?:home|Users|storage/emulated/0|data/data)/[^/\s]+", "<path-redacted>", result)
    return result


def build_diagnostic_report(
    *,
    app_version: str = "",
    android_version: str = "",
    abi: str = "",
    source_name: str = "",
    sniff: ContainerSniff | None = None,
    page_count: int = 0,
    valid_pages: int = 0,
    skipped: Iterable[str] = (),
    gaps: Iterable[dict[str, object]] = (),
    encryption: str = "",
    decoder: str = "",
    timings: dict[str, float] | None = None,
    warnings: Iterable[str] = (),
) -> str:
    """生成可直接复制给售后排查的纯文本报告；调用方不得传入密码原文。"""
    lines = [
        "pdg2pdf 诊断报告",
        f"App: {app_version or '<unknown>'}",
        f"Android: {android_version or '<unknown>'}",
        f"ABI: {abi or '<unknown>'}",
        f"文件: {Path(source_name).name if source_name else '<unknown>'}",
    ]
    if sniff is not None:
        lines.append(f"容器: {sniff.label} ({sniff.kind}, supported={sniff.supported})")
        if sniff.hint:
            lines.append(f"识别提示: {sniff.hint}")
    if encryption:
        lines.append(f"加密: {encryption}")
    if decoder:
        lines.append(f"解码路径: {decoder}")
    lines.extend([
        f"页数: 输入 {page_count} / 可处理 {valid_pages}",
        f"跳过: {len(list(skipped)) if not isinstance(skipped, list) else len(skipped)}",
    ])
    gap_list = list(gaps)
    if gap_list:
        lines.append("编号缺口:")
        lines.extend(f"  - {item.get('label', item)}" for item in gap_list)
    if timings:
        lines.append("耗时(秒): " + ", ".join(f"{key}={value:.3f}" for key, value in timings.items()))
    warning_list = list(warnings)
    if warning_list:
        lines.append("警告/错误:")
        lines.extend(f"  - {redact_diagnostic_text(item)}" for item in warning_list[:50])
    return redact_diagnostic_text("\n".join(lines))


OUTPUT_POLICIES = {"number", "skip", "overwrite", "ask"}


def plan_output_name(existing_names: Iterable[str], base_name: str, policy: str = "number") -> tuple[str, str]:
    """根据 SAF/MediaStore 已存在文件名决定输出动作。

    返回 ``(action, file_name)``：action 为 create/skip/overwrite。
    ``number`` 保持历史行为：``书名.pdf``、``书名-2.pdf``。
    """
    if policy not in OUTPUT_POLICIES:
        policy = "number"
    target = f"{base_name}.pdf"
    existing = {name for name in existing_names if name}
    if target not in existing:
        return "create", target
    if policy == "skip":
        return "skip", target
    if policy == "overwrite":
        return "overwrite", target
    index = 2
    while True:
        candidate = f"{base_name}-{index}.pdf"
        if candidate not in existing:
            return "create", candidate
        index += 1

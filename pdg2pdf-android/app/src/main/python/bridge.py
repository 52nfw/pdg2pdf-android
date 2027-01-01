"""Android 桥接层：给 Java 端暴露最简的转换入口。

约定：
- source 可以是 ZIP/UVZ 文件、单个 .pdg/.jpg/.png/.pdf 文件，或一个装有 .pdg 的目录。
- Java 端先把用户通过 SAF 选中的内容复制到应用缓存目录，再传本地路径。
- 输出写到应用缓存目录，Java 端再写入用户选定的 SAF 位置。
- 进度写到一个文本文件，避免 Java 线程反复跨 GIL 调用 Python。
- passwords_file 为可选的密码表（一行一个密码），用于带加密的 ZIP。
"""

from __future__ import annotations

import json
import os
import tempfile
import time

_state = {"current": 0, "total": 0, "message": ""}
_state_file = ""


def _write_state() -> None:
    if not _state_file:
        return
    payload = "%d\n%d\n%s\n" % (_state["current"], _state["total"], _state["message"])
    tmp = _state_file + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp, _state_file)
    except OSError:
        pass


def _progress(current: int, total: int, message: str) -> None:
    _state["current"] = int(current)
    _state["total"] = int(total)
    _state["message"] = message or ""
    _write_state()


def read_passwords(path: str) -> list[str]:
    """读取密码表：自动识别 UTF-8 BOM/UTF-16/GB18030/Big5，保留 # 等密码字符。"""
    if not path or not os.path.exists(path):
        return []
    try:
        from pdg2pdf.intake import read_password_lines
        return read_password_lines(path)
    except Exception:
        words: list[str] = []
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    word = line.strip()
                    if word:
                        words.append(word)
        except OSError:
            return []
        return words


def password_count(path: str) -> int:
    return len(read_passwords(path))


def set_native_library(path: str) -> str:
    """宿主把 nativeLibraryDir 里的 libpdg57f10.so 绝对路径传进来，避免只在 dlopen 搜索路径里撞运气。"""
    from pdg2pdf import decoder
    ok = decoder.set_native_library(path)
    return decoder.native_engine() if ok else "python"


def engine_name() -> str:
    from pdg2pdf import decoder
    return decoder.native_engine()


def _clean_title(title: str) -> str | None:
    """包名是纯数字 SS 号（13580000.zip）时不要拿它当书名，交给 engine 从内层目录/书名里取。"""
    name = (title or "").strip()
    if not name or name.isdigit():
        return None
    return name


def convert(
    source: str,
    output: str,
    state_file: str,
    title: str = "",
    passwords_file: str = "",
    manual_password: str = "",
    fast_password_only: bool = False,
    bookmark_fallback: int = 1,
) -> str:
    """转换一本书，返回 JSON 结果字符串。"""
    global _state_file
    _state_file = state_file
    _progress(0, 0, "正在准备")
    tempfile.tempdir = os.path.dirname(os.path.abspath(state_file))

    from pdg2pdf.converter import ConversionOptions, convert_book

    started = time.time()
    from pdg2pdf.converter import builtin_passwords

    # 内置表先行（前 1.3k 条覆盖绝大多数书源），用户自己的表随后补充，去重保序
    builtin_words = list(builtin_passwords())
    custom_words = read_passwords(passwords_file)
    merged: list[str] = []
    seen: set[str] = set()
    for word in builtin_words + custom_words:
        if word not in seen:
            seen.add(word)
            merged.append(word)
    passwords = merged
    if fast_password_only:
        # 只试最高频的一小段（内置表前 1285 条：ultra 55 + fast 1230），批量转换时省时间
        passwords = passwords[:1285]
    if manual_password:
        # 手动输入的密码优先试，密码表随后兜底
        passwords = [manual_password] + [p for p in passwords if p != manual_password]
    result = convert_book(
        source,
        output,
        title=_clean_title(title),
        progress=_progress,
        passwords=passwords or None,
        options=ConversionOptions(bookmark_fallback=int(bookmark_fallback)),
    )
    _progress(result.page_count, result.page_count, "转换完成")
    return json.dumps(
        {
            "page_count": result.page_count,
            "warnings": list(result.warnings),
            "seconds": round(time.time() - started, 1),
            "passwords": len(passwords),
            "password_sources": {
                "builtin_available": len(builtin_words),
                "custom_file": len(custom_words),
                "manual": bool(manual_password),
                "fast_only": bool(fast_password_only),
            },
            "engine": engine_name(),
            "meta": {k: v for k, v in (result.meta or {}).items() if isinstance(v, str)},
            "timings": dict(getattr(result, "timings", {}) or {}),
            "diagnostics": dict(getattr(result, "diagnostics", {}) or {}),
            "title": title.strip(),
            "book_title": (result.meta or {}).get("book_title", ""),
            "inner_title": (result.meta or {}).get("inner_title", ""),
        },
        ensure_ascii=False,
    )

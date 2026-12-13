"""内置 DjVu 解码器（libpdg2pdf_djvu.so）。

超星书包里有相当一部分页面是 DjVu 载荷（JB2 文字层 + IW44 背景层），原先只能靠
外部的 DjVuLibre（ddjvu 可执行文件）渲染，Android 上根本没有这个东西，于是整本
被跳过、最后报 "No pages could be converted"。

这里把解码器做成随包分发的原生库：Rust 写的 djvu-rs（MIT，按 DjVu v3 公开规范
重写，与 GPL 的 DjVuLibre 没有任何代码关系），交叉编译成 arm64 的 .so，Python
用 ctypes 直接调。桌面版同一个 .so 也能用，装不装 DjVuLibre 都能转。

对外只暴露 render_pnm()：输入单页 DjVu 字节，输出 PNM（P4/P5/P6）与原图尺寸。
P4 的结果会走引擎既有的单色通路（1bpc Flate），比先展开成 8 位灰度小一大截。
"""

from __future__ import annotations

import ctypes
import os
import sys

__all__ = ["available", "render_pnm", "library_path"]

# Android 上 Chaquopy 会把 jniLibs 里的 .so 解到 nativeLibraryDir 并加进
# LD_LIBRARY_PATH，所以裸文件名就能被 linker 找到；桌面版再按相对路径兜底。
_BARE_NAME = "libpdg2pdf_djvu.so"
_LIB: ctypes.CDLL | None = None
_LOAD_FAILED = False
_LOAD_ERROR = ""


def _candidates() -> list[str]:
    paths = [_BARE_NAME]
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (here, os.path.dirname(here), os.path.dirname(os.path.dirname(here))):
        paths.append(os.path.join(base, _BARE_NAME))
        paths.append(os.path.join(base, "native", _BARE_NAME))
        paths.append(os.path.join(base, "jniLibs", "arm64-v8a", _BARE_NAME))
    # Android：Chaquopy 把 jniLibs 解到 nativeLibraryDir 并写进 LD_LIBRARY_PATH，
    # 这里按目录逐个拼绝对路径，比依赖 linker 的 soname 搜索更稳。
    for entry in (os.environ.get("LD_LIBRARY_PATH") or "").split(os.pathsep):
        if entry:
            paths.append(os.path.join(entry, _BARE_NAME))
    return paths


def _load() -> ctypes.CDLL | None:
    global _LIB, _LOAD_FAILED, _LOAD_ERROR
    if _LIB is not None or _LOAD_FAILED:
        return _LIB
    last = ""
    for path in _candidates():
        try:
            lib = ctypes.CDLL(path)
        except OSError as exc:  # 找不到/架构不符都走这里
            last = str(exc)
            continue
        lib.pdg_djvu_to_pnm.restype = ctypes.POINTER(ctypes.c_ubyte)
        lib.pdg_djvu_to_pnm.argtypes = [
            ctypes.c_char_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_size_t),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        ]
        lib.pdg_djvu_free_pnm.argtypes = [ctypes.POINTER(ctypes.c_ubyte), ctypes.c_size_t]
        lib.pdg_djvu_last_error.restype = ctypes.c_char_p
        _LIB = lib
        return lib
    _LOAD_FAILED = True
    _LOAD_ERROR = last or "libpdg2pdf_djvu.so not found"
    return None


def available() -> bool:
    """内置解码器是否可用。"""
    return _load() is not None


def library_path() -> str:
    """内置解码器的实际加载路径（不可用时为空串），方便排障时写进日志。"""
    lib = _load()
    if lib is None:
        return ""
    try:
        return getattr(lib, "_name", "") or ""
    except Exception:  # noqa: BLE001 - 只是排障信息
        return ""


def load_error() -> str:
    """加载失败的原因（可用时返回空串）。"""
    _load()
    return _LOAD_ERROR


def render_pnm(payload: bytes) -> tuple[bytes, int, int, int]:
    """把单页 DjVu 渲染成 PNM。

    返回 (pnm 字节, 宽, 高, dpi)。解码失败抛 RuntimeError，原因来自原生库。
    """
    lib = _load()
    if lib is None:
        raise RuntimeError(load_error() or "libpdg2pdf_djvu.so 不可用")
    out_len = ctypes.c_size_t()
    width = ctypes.c_int()
    height = ctypes.c_int()
    dpi = ctypes.c_int()
    buffer = payload if isinstance(payload, bytes) else bytes(payload)
    ptr = lib.pdg_djvu_to_pnm(
        buffer,
        len(buffer),
        ctypes.byref(out_len),
        ctypes.byref(width),
        ctypes.byref(height),
        ctypes.byref(dpi),
    )
    if not ptr:
        message = lib.pdg_djvu_last_error()
        raise RuntimeError(message.decode("utf-8", "replace") if message else "DjVu 解码失败")
    try:
        data = ctypes.string_at(ptr, out_len.value)
    finally:
        lib.pdg_djvu_free_pnm(ptr, out_len.value)
    return data, width.value, height.value, dpi.value
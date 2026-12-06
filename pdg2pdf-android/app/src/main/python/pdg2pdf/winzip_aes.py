"""WinZip AES（AE-1 / AE-2）解析与解密。

Python 标准库 zipfile 只能读传统 ZipCrypto，遇到 compress_type=99 的 AES 条目会直接
抛 NotImplementedError。很多新的超星包用的就是 AES-256，所以这里自己实现：

- 从中央目录拿到 header_offset，读本地头与 0x9901 扩展字段（版本 / 强度 / 真实压缩方法）
- 盐长度按强度取 8 / 12 / 16，尾部 2 字节是密码校验值，AE-2 另带 10 字节认证码
- 密钥 = PBKDF2-HMAC-SHA1(密码, 盐, 1000 轮, 2×密钥长度 + 2)：
  前 key_len 字节是 AES 密钥，中间 key_len 字节是 HMAC 密钥，最后 2 字节是密码校验值
- 数据 = AES-CTR（128 位小端计数器，初值 1）解出的密文，再按真实方法 inflate
  （小端这点用 pyzipper 生成的真实包逐字节对过，自己按大端写会全解不开）

AES 与 inflate 都是 C/标准库实现：AES 走 libpdg57f10.so 的 pdg_aes_ctr_decrypt，
PBKDF2 走 hashlib（都是释放 GIL 的调用）。
"""

from __future__ import annotations

import ctypes
import hashlib
import hmac
import os
import struct
from concurrent.futures import ThreadPoolExecutor
import zlib
from typing import BinaryIO

AES_EXTRA_ID = 0x9901
AES_METHOD = 99
_SALT_LEN = {1: 8, 2: 12, 3: 16}
_KEY_LEN = {1: 16, 2: 24, 3: 32}
_ITERATIONS = 1000


def load_aes_function():
    """返回 (库对象, 函数) 或 None。"""
    candidates = []
    env = os.environ.get("PDG57F10_LIB")
    if env:
        candidates.append(env)
    here = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(here, "libpdg57f10.so"))
    candidates.append("libpdg57f10.so")
    for candidate in candidates:
        try:
            lib = ctypes.CDLL(candidate)
            fn = lib.pdg_aes_ctr_decrypt
        except (OSError, AttributeError):
            continue
        fn.argtypes = [
            ctypes.POINTER(ctypes.c_ubyte),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_ubyte),
            ctypes.c_size_t,
        ]
        fn.restype = ctypes.c_int
        return lib, fn
    return None


_NATIVE = load_aes_function()


class AesEntry:
    __slots__ = ("info", "version", "strength", "method", "salt", "verifier", "payload_offset", "payload_len")

    def __init__(self, info, version, strength, method, salt, verifier, payload_offset, payload_len):
        self.info = info
        self.version = version
        self.strength = strength
        self.method = method
        self.salt = salt
        self.verifier = verifier
        self.payload_offset = payload_offset
        self.payload_len = payload_len


def _find_aes_extra(extra: bytes):
    pos = 0
    while pos + 4 <= len(extra):
        tag, size = struct.unpack_from("<HH", extra, pos)
        if tag == AES_EXTRA_ID and size >= 7:
            body = extra[pos + 4 : pos + 4 + size]
            version, _vendor = struct.unpack_from("<HH", body, 0)
            strength = body[4]
            method = struct.unpack_from("<H", body, 5)[0]
            if strength in _SALT_LEN:
                return version, strength, method
        pos += 4 + size
    return None


def parse_aes_entry(handle: BinaryIO, info) -> AesEntry | None:
    if info.compress_type != AES_METHOD:
        return None
    handle.seek(info.header_offset)
    header = handle.read(30)
    if len(header) < 30 or header[:4] != b"PK\x03\x04":
        return None
    name_len, extra_len = struct.unpack_from("<HH", header, 26)
    handle.seek(info.header_offset + 30 + name_len)
    extra = handle.read(extra_len)
    found = _find_aes_extra(extra)
    if not found:
        return None
    version, strength, method = found
    salt_len = _SALT_LEN[strength]
    data_offset = info.header_offset + 30 + name_len + extra_len
    handle.seek(data_offset)
    salt = handle.read(salt_len)
    verifier = handle.read(2)
    tail = 10 if version == 2 else 0
    payload_len = info.compress_size - salt_len - 2 - tail
    if payload_len <= 0:
        return None
    return AesEntry(info, version, strength, method, salt, verifier, data_offset + salt_len + 2, payload_len)


def derive_key(password: bytes, salt: bytes, strength: int) -> tuple[bytes, bytes, bytes]:
    """返回 (AES 密钥, HMAC 密钥, 密码校验值)，推导长度必须是 2×key_len + 2。"""
    key_len = _KEY_LEN[strength]
    material = hashlib.pbkdf2_hmac("sha1", password, salt, _ITERATIONS, 2 * key_len + 2)
    return material[:key_len], material[key_len : 2 * key_len], material[2 * key_len :]


def password_verifier(password: bytes, salt: bytes, strength: int) -> bytes:
    """密码校验值 = PBKDF2 输出的最后 2 字节。

    实测 hashlib 算 66 字节（AES-256）0.92ms/条，自己按块算要 1.3ms，标准库更快，
    所以批量试密码直接用 hashlib，多线程并行（它释放 GIL）。
    """
    key_len = _KEY_LEN[strength]
    return hashlib.pbkdf2_hmac("sha1", password, salt, _ITERATIONS, 2 * key_len + 2)[2 * key_len :]


def check_password(entry: AesEntry, password: bytes) -> bool:
    return password_verifier(password, entry.salt, entry.strength) == entry.verifier


class WinZipAesReader:
    """同一个压缩包内所有 AES 条目共用一个密码。"""

    def __init__(self, path):
        self._path = str(path)
        self._handle = open(path, "rb")
        self._password: bytes | None = None
        self._entries: dict[int, AesEntry] = {}
        # 每个成员一份派生密钥缓存：PBKDF2 1000 轮，逐页重算会把整本书拖慢几百毫秒
        self._keys: dict[int, bytes] = {}
        self._verified = False

    def entries(self, infos) -> list[AesEntry]:
        result = []
        for info in infos:
            if info.compress_type != AES_METHOD:
                continue
            entry = self._entries.get(info.header_offset)
            if entry is None:
                entry = parse_aes_entry(self._handle, info)
                if entry is None:
                    continue
                self._entries[info.header_offset] = entry
            result.append(entry)
        return result

    def try_password(self, password: bytes, infos) -> bool:
        aes_entries = self.entries(infos)
        if not aes_entries:
            return False
        for entry in aes_entries:
            if not check_password(entry, password):
                return False
        self._password = password
        self._verified = True
        self._keys.clear()
        return True

    def find_password(self, infos, candidates, progress=None, workers: int | None = None, label: str = "正在试密码") -> bytes | None:
        """按密码表顺序批量试密码。

        一个 AES 包有 N 个成员，每个成员都有自己的盐；逐条密码 × 全部成员校验会把
        成本放大 N 倍。这里先用第一条成员做粗筛（每条密码只算一次 PBKDF2），命中后
        再对全部成员复核。PBKDF2 是 C 实现会释放 GIL，所以按块并行有效。
        """
        aes_entries = self.entries(infos)
        if not aes_entries:
            return None
        probe = aes_entries[0]
        # 2 字节校验值误报率 1/65536，200 页的书里 6 万条密码会产生上百次假命中，
        # 假命中再逐条复核全部成员会白白多花十几秒，所以先用另外两页做二次筛。
        guards = aes_entries[1:3]
        total = len(candidates)
        if workers is None:
            try:
                workers = max(1, min(8, len(os.sched_getaffinity(0))))
            except AttributeError:
                workers = max(1, min(8, os.cpu_count() or 1))
        chunk_size = max(64, workers * 32)
        tried = 0

        def check_one(candidate: bytes) -> bytes | None:
            return candidate if check_password(probe, candidate) else None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            found_any = None
            for start in range(0, total, chunk_size):
                chunk = candidates[start : start + chunk_size]
                found = next((hit for hit in pool.map(check_one, chunk) if hit), None)
                tried += len(chunk)
                if found is not None and all(check_password(g, found) for g in guards):
                    for entry in aes_entries:
                        if not check_password(entry, found):
                            break
                    else:
                        self._password = found
                        self._verified = True
                        if progress:
                            progress(total, total, "密码校验通过")
                        return found
                if progress:
                    progress(tried, total, f"{label} {tried}/{total}")
        if progress:
            progress(total, total, f"密码表 {total} 条全部不对")
        return None

    def _aes_key(self, entry: AesEntry) -> bytes:
        key = self._keys.get(entry.payload_offset)
        if key is None:
            key, _mac, _verifier = derive_key(self._password, entry.salt, entry.strength)
            self._keys[entry.payload_offset] = key
        return key

    def read_head(self, info, length: int) -> bytes:
        """只解出开头 length 字节：探针量尺寸用，不为 2 KB 把整页解压一遍。"""
        if not self._verified or self._password is None:
            raise RuntimeError("AES 条目尚未通过密码校验")
        entry = self._entries.get(info.header_offset)
        if entry is None:
            entry = parse_aes_entry(self._handle, info)
        if entry is None:
            return self.read(info)[:length]
        if entry.method != 8 or _NATIVE is None:
            return self.read(info)[:length]
        block = 16
        want = min(entry.payload_len, ((length + block - 1) // block) * block + block)
        self._handle.seek(entry.payload_offset)
        payload = bytearray(self._handle.read(want))
        _lib, fn = _NATIVE
        key = self._aes_key(entry)
        buffer = (ctypes.c_ubyte * len(payload)).from_buffer(payload)
        key_buffer = (ctypes.c_ubyte * len(key)).from_buffer_copy(key)
        if fn(key_buffer, len(key), buffer, len(payload)) != 0:
            raise RuntimeError("AES-CTR 解密失败")
        engine = zlib.decompressobj(-15)
        return engine.decompress(bytes(payload), length)

    def read(self, info) -> bytes:
        if not self._verified or self._password is None:
            raise RuntimeError("AES 条目尚未通过密码校验")
        entry = self._entries.get(info.header_offset)
        if entry is None:
            entry = parse_aes_entry(self._handle, info)
        if entry is None:
            raise RuntimeError(f"无法解析 AES 条目：{info.filename}")
        self._handle.seek(entry.payload_offset)
        payload = bytearray(self._handle.read(entry.payload_len))
        if _NATIVE is None:
            raise RuntimeError("缺少 AES 原生库 libpdg57f10.so，无法解密")
        _lib, fn = _NATIVE
        key = self._aes_key(entry)
        buffer = (ctypes.c_ubyte * len(payload)).from_buffer(payload)
        key_buffer = (ctypes.c_ubyte * len(key)).from_buffer_copy(key)
        if fn(key_buffer, len(key), buffer, len(payload)) != 0:
            raise RuntimeError("AES-CTR 解密失败")
        data = bytes(payload)
        if entry.method == 8:
            return zlib.decompress(data, -15)
        if entry.method == 0:
            return data
        raise RuntimeError(f"不支持的 AES 内层压缩方法：{entry.method}")

    def close(self):
        try:
            self._handle.close()
        except OSError:
            pass

"""测试辅助：手工生成 WinZip AES（AE-2）加密 ZIP。

标准库 zipfile 不会写 AES，7-Zip 在测试机上也没有，所以这里按 WinZip AES 规范
自己拼字节：0x9901 扩展字段 + 盐 + 2 字节校验值 + AES-CTR 密文 + 10 字节认证码。
仅用于测试，AES 侧用 pycryptodome 作为独立参考实现。
"""

from __future__ import annotations

import hashlib
import hmac
import os
import struct
import zlib

from Crypto.Cipher import AES
from Crypto.Util import Counter


def _derive(password: bytes, salt: bytes, strength: int = 3):
    """WinZip AES 规范：PBKDF2 输出 2×key_len + 2 字节，依次是 AES 密钥、HMAC 密钥、校验值。"""
    key_len = {1: 16, 2: 24, 3: 32}[strength]
    material = hashlib.pbkdf2_hmac("sha1", password, salt, 1000, 2 * key_len + 2)
    return material[:key_len], material[key_len : 2 * key_len], material[2 * key_len :]


def _deflate(data: bytes) -> bytes:
    compressor = zlib.compressobj(6, zlib.DEFLATED, -15)
    return compressor.compress(data) + compressor.flush()


def write_aes_zip(path, members: dict[str, bytes], password: str) -> None:
    """members: 文件名 -> 原始内容；全部用 AES-256 + deflate。"""
    pw = password.encode("utf-8")
    crypto = []
    for name, data in members.items():
        compressed = _deflate(data)
        salt = os.urandom(16)
        key, mac_key, verifier = _derive(pw, salt, 3)
        cipher = AES.new(key, AES.MODE_CTR, counter=Counter.new(128, initial_value=1, little_endian=True))
        encrypted = cipher.encrypt(compressed)
        mac = hmac.new(mac_key, encrypted, hashlib.sha1).digest()[:10]
        payload = salt + verifier + encrypted + mac
        extra = struct.pack("<HHHHBH", 0x9901, 7, 2, 0x4145, 3, 8)
        crypto.append((name, data, payload, extra))

    # 时间戳固化，保证可重复生成
    dos_time, dos_date = 0, (2024 - 1980) << 9 | 1 << 5 | 1
    out = bytearray()
    central = []
    for name, data, payload, extra in crypto:
        name_bytes = name.encode("utf-8")
        crc = zlib.crc32(data) & 0xFFFFFFFF
        offset = len(out)
        out += struct.pack(
            "<IHHHHHIIIHH", 0x04034B50, 45, 0x0801, 99, dos_time, dos_date,
            crc, len(payload), len(data), len(name_bytes), len(extra),
        )
        out += name_bytes + extra + payload
        central.append((name_bytes, extra, crc, len(payload), len(data), offset))

    start = len(out)
    for name_bytes, extra, crc, comp_size, size, offset in central:
        out += struct.pack(
            "<IHHHHHHIIIHHHHHII", 0x02014B50, 0x031E, 45, 0x0801, 99, dos_time, dos_date,
            crc, comp_size, size, len(name_bytes), len(extra), 0, 0, 0, 0, offset,
        )
        out += name_bytes + extra
    end = len(out)
    out += struct.pack(
        "<IHHHHIIH", 0x06054B50, 0, 0, len(central), len(central), end - start, start, 0
    )
    with open(path, "wb") as handle:
        handle.write(out)

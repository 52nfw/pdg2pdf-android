"""真实第三方实现（pyzipper）生成的 AES-256 包，用作规范回归向量。

之前自造包与解码器共用了错误的推导规则（密钥长度 key_len+2、CTR 大端计数器），
两边自洽所以测试全绿，但真实包一条密码都试不出来。这个夹具字节来自 pyzipper
（独立实现，遵循 WinZip AES 规范），锁定两件事：

1. PBKDF2 输出 2×key_len + 2 字节：AES 密钥 / HMAC 密钥 / 2 字节校验值；
2. AES-CTR 计数器 128 位小端、初值 1。
"""

from __future__ import annotations

import io
import zipfile

import pytest

from pdg2pdf import winzip_aes

FIXTURE_HEX = (
    "504b0304140001006300c314835d000000006d000000510000000a000b003030303030312e706467"
    "01990700020041450300003bb36fc869657c2d7154eba57183582e65b2522bf776242098acfccbe0"
    "4680c98f315b22b03c202f320949e96adddcc15804d8ae974be9d16f880b9a4c8125c7a33f44c053"
    "0cd4ed1ad6986e4b8af5ae750576e1aa011f4b91b82cf07b1ae36178b2ea268a8b3a4d57b9ca4f59"
    "504b01021403140001006300c314835d000000006d000000510000000a000b000000000000000000"
    "8001000000003030303030312e7064670199070002004145030000504b050600000000010001004300"
    "0000a00000000000"
)
PLAINTEXT = b"PDG page fixture 0123456789" * 3
PASSWORD = b"fixture-pw"


def test_real_world_aes256_zip_from_pyzipper(tmp_path):
    path = tmp_path / "pyzipper.zip"
    path.write_bytes(bytes.fromhex(FIXTURE_HEX))
    infos = zipfile.ZipFile(io.BytesIO(path.read_bytes())).infolist()

    reader = winzip_aes.WinZipAesReader(path)
    try:
        assert reader.find_password(infos, [b"wrong-password"]) is None
        assert reader.find_password(infos, [b"wrong-password", PASSWORD]) == PASSWORD
        assert reader.read(infos[0]) == PLAINTEXT
    finally:
        reader.close()


@pytest.mark.skipif(winzip_aes._NATIVE is None, reason="需要 libpdg57f10.so")
def test_password_verifier_matches_full_pbkdf2():
    import hashlib

    password, salt = b"abc123", b"\x02" * 16
    full = hashlib.pbkdf2_hmac("sha1", password, salt, 1000, 2 * 32 + 2)
    assert winzip_aes.password_verifier(password, salt, 3) == full[-2:]

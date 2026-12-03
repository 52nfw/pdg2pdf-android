/* WinZip AES (AE-1/AE-2) 的唯一底层运算：AES-CTR 解密。
 * 只做 AES 块加密 + 128 位大端计数器从 1 开始的自增计数器模式，
 * 与 pyzipper / WinZip 的实现一致（nonce 全零，initial_value = 1）。 */

#include <stdint.h>
#include <string.h>
#include <stddef.h>

static const uint8_t sbox[256] = {
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16};

static uint8_t xtime(uint8_t x) { return (uint8_t)((x << 1) ^ ((x >> 7) * 0x1b)); }

static uint32_t sub_word(uint32_t w)
{
    return ((uint32_t)sbox[(w >> 24) & 0xff] << 24) | ((uint32_t)sbox[(w >> 16) & 0xff] << 16) |
           ((uint32_t)sbox[(w >> 8) & 0xff] << 8) | (uint32_t)sbox[w & 0xff];
}

static uint32_t rot_word(uint32_t w) { return (w << 8) | (w >> 24); }

/* 返回轮数；扩展密钥写入 round_keys（最多 (14+1)*16 字节） */
static int aes_expand(const uint8_t *key, int keylen, uint8_t round_keys[240])
{
    int nk = keylen / 4;
    int nr = nk + 6;
    uint32_t w[60];
    for (int i = 0; i < nk; i++)
        w[i] = ((uint32_t)key[4 * i] << 24) | ((uint32_t)key[4 * i + 1] << 16) |
               ((uint32_t)key[4 * i + 2] << 8) | (uint32_t)key[4 * i + 3];
    uint8_t rcon = 1;
    for (int i = nk; i < 4 * (nr + 1); i++) {
        uint32_t temp = w[i - 1];
        if (i % nk == 0) {
            temp = sub_word(rot_word(temp)) ^ ((uint32_t)rcon << 24);
            rcon = xtime(rcon);
        } else if (nk > 6 && i % nk == 4) {
            temp = sub_word(temp);
        }
        w[i] = w[i - nk] ^ temp;
    }
    for (int i = 0; i < 4 * (nr + 1); i++) {
        round_keys[4 * i] = (uint8_t)(w[i] >> 24);
        round_keys[4 * i + 1] = (uint8_t)(w[i] >> 16);
        round_keys[4 * i + 2] = (uint8_t)(w[i] >> 8);
        round_keys[4 * i + 3] = (uint8_t)w[i];
    }
    return nr;
}

static void aes_encrypt_block(const uint8_t round_keys[240], int nr, const uint8_t in[16], uint8_t out[16])
{
    uint8_t s[16];
    memcpy(s, in, 16);
    for (int i = 0; i < 16; i++)
        s[i] ^= round_keys[i];
    for (int round = 1; round <= nr; round++) {
        /* SubBytes + ShiftRows（按列存，s[4*c+r]） */
        uint8_t t[16];
        for (int c = 0; c < 4; c++)
            for (int r = 0; r < 4; r++)
                t[4 * c + r] = sbox[s[4 * ((c + r) % 4) + r]];
        /* MixColumns（最后一轮不做） */
        if (round != nr) {
            for (int c = 0; c < 4; c++) {
                uint8_t a0 = t[4 * c], a1 = t[4 * c + 1], a2 = t[4 * c + 2], a3 = t[4 * c + 3];
                uint8_t sum = a0 ^ a1 ^ a2 ^ a3;
                s[4 * c] = a0 ^ sum ^ xtime(a0 ^ a1);
                s[4 * c + 1] = a1 ^ sum ^ xtime(a1 ^ a2);
                s[4 * c + 2] = a2 ^ sum ^ xtime(a2 ^ a3);
                s[4 * c + 3] = a3 ^ sum ^ xtime(a3 ^ a0);
            }
        } else {
            memcpy(s, t, 16);
        }
        for (int i = 0; i < 16; i++)
            s[i] ^= round_keys[16 * round + i];
    }
    memcpy(out, s, 16);
}

/* 原地解密：data 为密文，写出明文。
 * WinZip AES 的 CTR 计数器是 128 位 **小端**（低字节在前，见 pyzipper / 7-Zip 实现），
 * 初值 1 即 counter[0]=1；之前写反成大端，只有自己造的包能对上，真实包全解不开。 */
int pdg_aes_ctr_decrypt(const uint8_t *key, int keylen, uint8_t *data, size_t len)
{
    if (keylen != 16 && keylen != 24 && keylen != 32)
        return -1;
    uint8_t round_keys[240];
    int nr = aes_expand(key, keylen, round_keys);
    uint8_t counter[16] = {0};
    counter[0] = 1; /* 初值 1（小端） */
    uint8_t stream[16];
    size_t done = 0;
    while (done < len) {
        aes_encrypt_block(round_keys, nr, counter, stream);
        size_t chunk = len - done < 16 ? len - done : 16;
        for (size_t i = 0; i < chunk; i++)
            data[done + i] ^= stream[i];
        done += chunk;
        for (int i = 0; i < 16; i++) {
            if (++counter[i] != 0)
                break;
        }
    }
    return 0;
}

/* 57F10 双色页解码器（C 版），行为对齐 pdg2pdf/decoder.py 的同名 Python 实现。 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "pdg57f10_tables.h"

typedef struct {
    const uint8_t *data;
    int len;
    int pos;
    uint64_t buf;
    int bits;
} BitReader;

static void br_fill(BitReader *b, int n) {
    while (b->bits < n && b->pos < b->len) {
        b->buf = (b->buf << 8) | b->data[b->pos++];
        b->bits += 8;
    }
}

static int64_t br_peek(BitReader *b, int n) {
    br_fill(b, n);
    if (b->bits < n) return -1;
    uint64_t mask = (n >= 64) ? ~0ULL : ((1ULL << n) - 1);
    return (int64_t)((b->buf >> (b->bits - n)) & mask);
}

static void br_drop(BitReader *b, int n) {
    b->bits -= n;
    if (b->bits <= 0) {
        b->bits = 0;
        b->buf = 0;
    } else {
        b->buf &= (1ULL << b->bits) - 1;
    }
}

static long br_remaining(BitReader *b) {
    return (long)b->bits + (long)(b->len - b->pos) * 8;
}

static int dec_mode(BitReader *b) {
    int64_t idx = br_peek(b, 10);
    if (idx < 0) return 13;
    int len = mode_len[idx];
    if (len) {
        br_drop(b, len);
        return mode_sym[idx];
    }
    return 13;
}

static int dec_white(BitReader *b) {
    int64_t idx = br_peek(b, 13);
    if (idx < 0) return -1;
    int len = white_len[idx];
    if (len) {
        br_drop(b, len);
        return white_sym[idx];
    }
    return -1;
}

static int dec_black(BitReader *b) {
    int64_t idx = br_peek(b, 12);
    if (idx < 0) return -1;
    int len = black_len[idx];
    if (len) {
        br_drop(b, len);
        return black_sym[idx];
    }
    return -1;
}

static long dec_white_run(BitReader *b) {
    long total = 0;
    for (int loops = 0; loops < 256; loops++) {
        int v = dec_white(b);
        if (v < 0) return -1;
        total += v;
        if (v < 64) return total;
    }
    return -1;
}

static long dec_black_run(BitReader *b) {
    long total = 0;
    for (int loops = 0; loops < 256; loops++) {
        int v = dec_black(b);
        if (v < 0) return -1;
        total += v;
        if (v < 64) return total;
    }
    return -1;
}

#define RUNS 8192

static int pr_value(const int *prev, int i, int width) {
    if (i < 0) return 0;
    if (i >= RUNS) return width;
    return prev[i];
}

static int dec_line(BitReader *b, const int *prev, int *curr, int width) {
    long v4 = 0;
    int idx = 0;
    int ref_idx = 0;
    int v7 = 0;
    long steps = 0;
    long max_steps = width * 128L;
    if (max_steps < 65536L) max_steps = 65536L;

    while (1) {
        if (++steps > max_steps) return -1;
        int mode = dec_mode(b);
        if (mode == 1) {
            v4 = pr_value(prev, ref_idx + 1, width);
            ref_idx += 2;
        } else if (mode == 2) {
            long d1, d2, v12;
            if (v7) {
                d1 = dec_black_run(b);
                if (d1 < 0) return -1;
                v12 = d1 + v4;
                curr[idx] = (int)v12;
                d2 = dec_white_run(b);
            } else {
                d1 = dec_white_run(b);
                if (d1 < 0) return -1;
                v12 = d1 + v4;
                curr[idx] = (int)v12;
                d2 = dec_black_run(b);
            }
            if (d2 < 0) return -1;
            v4 = d2 + v12;
            idx += 2;
            if (idx - 1 >= RUNS) return -1;
            curr[idx - 1] = (int)v4;
            while (ref_idx < RUNS - 2 && pr_value(prev, ref_idx, width) <= v4) ref_idx += 2;
        } else if (mode == 3) {
            v4 = pr_value(prev, ref_idx, width);
            ref_idx += 1;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 4) {
            v4 = pr_value(prev, ref_idx, width) + 1;
            ref_idx += 1;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 5) {
            v4 = pr_value(prev, ref_idx, width) + 2;
            ref_idx += 1;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 6) {
            v4 = pr_value(prev, ref_idx, width) + 3;
            ref_idx += 1;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 7) {
            v4 = pr_value(prev, ref_idx, width);
            ref_idx += 1;
            if (v4) v4 -= 1;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 8) {
            long t = pr_value(prev, ref_idx, width);
            ref_idx += 1;
            v4 = (t < 2) ? 0 : t - 2;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 9) {
            long t = pr_value(prev, ref_idx, width);
            ref_idx += 1;
            v4 = (t < 3) ? 0 : t - 3;
            if (idx >= RUNS) return -1;
            curr[idx++] = (int)v4;
            v7 = !v7;
        } else if (mode == 13) {
            if (br_remaining(b) <= 64) {
                v4 = pr_value(prev, ref_idx, width);
                ref_idx += 1;
                if (idx >= RUNS) return -1;
                curr[idx++] = (int)v4;
                v7 = !v7;
            } else {
                return -1;
            }
        }
        if (v4 >= width) {
            if (idx + 4 > RUNS) return -1;
            curr[idx] = (int)v4;
            curr[idx + 1] = (int)v4;
            curr[idx + 2] = (int)v4;
            curr[idx + 3] = (int)v4;
            return idx;
        }
    }
}

static void fill_row(const int *runs, int n, uint8_t *out, int row_bytes) {
    memset(out, 0, (size_t)row_bytes);
    if (n - 1 <= 0) return;
    int pairs = ((n - 2) >> 1) + 1;
    int p = 0;
    int max_bit = 8 * row_bytes;
    for (int k = 0; k < pairs; k++) {
        int e = runs[p + 1];
        int s = runs[p];
        if (e > max_bit) e = max_bit;
        if (s < e) {
            int s_bit = s & 7;
            int s_byte = s >> 3;
            int v13 = (255 >> s_bit) & 0xFF;
            int e_byte = e >> 3;
            int v16 = (~(255 >> (e & 7))) & 0xFF;
            if (e_byte == s_byte) {
                out[s_byte] |= (uint8_t)((v16 & v13) & 0xFF);
            } else {
                out[s_byte] |= (uint8_t)v13;
                if (v16) out[e_byte] |= (uint8_t)v16;
                int gap = e_byte - s_byte;
                if (gap > 1) memset(out + s_byte + 1, 0xFF, (size_t)(gap - 1));
            }
        }
        p += 2;
    }
}

/* 返回 0 表示成功；out 为自上而下、按 row_bytes 行对齐的 1bit 位流。 */
int pdg57f10_decode(const uint8_t *payload, int payload_len, int width, int height, uint8_t *out) {
    if (width <= 0 || height <= 0 || !payload || !out) return -1;
    int row_words = (width >> 5) + ((width & 0x1F) ? 1 : 0);
    int row_bytes = row_words * 4;

    uint8_t *padded = (uint8_t *)malloc((size_t)payload_len + 8);
    if (!padded) return -2;
    memcpy(padded, payload, (size_t)payload_len);
    memset(padded + payload_len, 0, 8);

    int *prev = (int *)malloc(sizeof(int) * RUNS);
    int *curr = (int *)malloc(sizeof(int) * RUNS);
    if (!prev || !curr) {
        free(padded); free(prev); free(curr);
        return -2;
    }
    prev[0] = 0;
    for (int i = 1; i < RUNS; i++) prev[i] = width;

    BitReader br = {padded, payload_len + 8, 0, 0, 0};
    int ok = 0;
    for (int y = 0; y < height; y++) {
        int n = dec_line(&br, prev, curr, width);
        if (n < 0) { ok = -3; break; }
        fill_row(curr, n, out + (size_t)y * row_bytes, row_bytes);
        int *tmp = prev;
        prev = curr;
        curr = tmp;
    }

    free(padded); free(prev); free(curr);
    return ok;
}

/* 与 Python `_tea_like_decrypt_block_16` 完全对齐的 16 字节块解密。 */
void pdg_tea_decrypt(uint8_t *buffer, int length, const uint32_t *key) {
    const uint32_t delta = 0x61C88647u;
    int blocks = length & ~0xF;
    for (int i = 0; i < blocks; i += 16) {
        uint32_t v5 = 0xE3779B90u;
        uint8_t *p = buffer + i;
        uint32_t v0 = (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
        uint32_t v1 = (uint32_t)p[4] | ((uint32_t)p[5] << 8) | ((uint32_t)p[6] << 16) | ((uint32_t)p[7] << 24);
        uint32_t v2 = (uint32_t)p[8] | ((uint32_t)p[9] << 8) | ((uint32_t)p[10] << 16) | ((uint32_t)p[11] << 24);
        uint32_t v3 = (uint32_t)p[12] | ((uint32_t)p[13] << 8) | ((uint32_t)p[14] << 16) | ((uint32_t)p[15] << 24);
        for (int round = 0; round < 4; round++) {
            v3 -= (v0 + v5) ^ (key[1] + (v0 >> 5)) ^ (key[2] + (v0 << 4));
            v2 -= (v3 + v5) ^ (key[3] + (v3 >> 5)) ^ (key[0] + (v3 << 4));
            v1 -= (v2 + v5) ^ (key[2] + (v2 << 4)) ^ (key[3] + (v2 >> 5));
            v0 -= (v1 + v5) ^ (key[1] + (v1 >> 5)) ^ (key[0] + (v1 << 4));
            v5 += delta;
            v3 -= (v0 + v5) ^ (key[1] + (v0 >> 5)) ^ (key[2] + (v0 << 4));
            v2 -= (v3 + v5) ^ (key[3] + (v3 >> 5)) ^ (key[0] + (v3 << 4));
            v1 -= (v2 + v5) ^ (key[2] + (v2 << 4)) ^ (key[3] + (v2 >> 5));
            v0 -= (v1 + v5) ^ (key[1] + (v1 >> 5)) ^ (key[0] + (v1 << 4));
            v5 += delta;
            v3 -= (v0 + v5) ^ (key[1] + (v0 >> 5)) ^ (key[2] + (v0 << 4));
            v2 -= (v3 + v5) ^ (key[3] + (v3 >> 5)) ^ (key[0] + (v3 << 4));
            v1 -= (v2 + v5) ^ (key[2] + (v2 << 4)) ^ (key[3] + (v2 >> 5));
            v0 -= (v1 + v5) ^ (key[1] + (v1 >> 5)) ^ (key[0] + (v1 << 4));
            v5 += delta;
            v3 -= (v0 + v5) ^ (key[1] + (v0 >> 5)) ^ (key[2] + (v0 << 4));
            v2 -= (v3 + v5) ^ (key[3] + (v3 >> 5)) ^ (key[0] + (v3 << 4));
            v1 -= (v2 + v5) ^ (key[2] + (v2 << 4)) ^ (key[3] + (v2 >> 5));
            v0 -= (v1 + v5) ^ (key[1] + (v1 >> 5)) ^ (key[0] + (v1 << 4));
            v5 += delta;
        }
        p[0] = (uint8_t)(v0 & 0xFF); p[1] = (uint8_t)((v0 >> 8) & 0xFF);
        p[2] = (uint8_t)((v0 >> 16) & 0xFF); p[3] = (uint8_t)((v0 >> 24) & 0xFF);
        p[4] = (uint8_t)(v1 & 0xFF); p[5] = (uint8_t)((v1 >> 8) & 0xFF);
        p[6] = (uint8_t)((v1 >> 16) & 0xFF); p[7] = (uint8_t)((v1 >> 24) & 0xFF);
        p[8] = (uint8_t)(v2 & 0xFF); p[9] = (uint8_t)((v2 >> 8) & 0xFF);
        p[10] = (uint8_t)((v2 >> 16) & 0xFF); p[11] = (uint8_t)((v2 >> 24) & 0xFF);
        p[12] = (uint8_t)(v3 & 0xFF); p[13] = (uint8_t)((v3 >> 8) & 0xFF);
        p[14] = (uint8_t)((v3 >> 16) & 0xFF); p[15] = (uint8_t)((v3 >> 24) & 0xFF);
    }
}

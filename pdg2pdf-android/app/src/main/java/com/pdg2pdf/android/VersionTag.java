package com.pdg2pdf.android;

/**
 * 版本号比较（纯 Java，可脱离 Android 在 host JVM 上跑测试）。
 *
 * GitHub 的 tag 可能写成 v1.22.0、1.22、V1.22.0-beta，本机是 "1.22.0"，
 * 所以先归一化再逐段比数字——字符串直接比会把 1.9 判成比 1.10 新。
 */
public final class VersionTag {

    private VersionTag() {
    }

    /** "v1.22.0" / "V1.22" / "1.22.0-beta" → "1.22.0" / "1.22" / "1.22.0" */
    public static String normalize(String version) {
        if (version == null) {
            return "";
        }
        String out = version.trim();
        if (out.startsWith("v") || out.startsWith("V")) {
            out = out.substring(1);
        }
        int cut = out.indexOf('-');
        if (cut > 0) {
            out = out.substring(0, cut);
        }
        return out.trim();
    }

    /** 大于返回 1，相等 0，小于 -1；缺的段按 0 处理（1.22 == 1.22.0）。 */
    public static int compare(String left, String right) {
        String[] a = normalize(left).split("\\.");
        String[] b = normalize(right).split("\\.");
        int n = Math.max(a.length, b.length);
        for (int i = 0; i < n; i++) {
            int x = i < a.length ? segment(a[i]) : 0;
            int y = i < b.length ? segment(b[i]) : 0;
            if (x != y) {
                return x > y ? 1 : -1;
            }
        }
        return 0;
    }

    private static int segment(String value) {
        try {
            return Integer.parseInt(value.replaceAll("[^0-9]", ""));
        } catch (Exception ignored) {
            return 0;
        }
    }
}

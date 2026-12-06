package com.pdg2pdf.android;

import java.util.Map;

/**
 * PDF 输出文件名规则（纯 Java，无 Android 依赖，可脱离真机在 host JVM 上跑测试）。
 *
 * mode:
 *   zip    沿用压缩包名（不做任何改写）
 *   smart  书名_SS号（SS 号缺失就只用书名）
 *   custom 自定义模板，支持 {title}{author}{publisher}{pubdate}{isbn}{ssid}{pages}{clc}
 */
public final class NameRules {

    public static final String KEY_TEMPLATE = "{title}_{author}";

    private static final String[] VARS = {
            "title", "author", "publisher", "pubdate", "isbn", "ssid", "clc"
    };

    private NameRules() {
    }

    public static String render(String mode, String template,
                                Map<String, String> meta, int pages, String fallback) {
        String title = value(meta, "title");
        if (title.isEmpty()) {
            title = fallback == null ? "" : fallback;
        }
        if ("zip".equals(mode)) {
            return sanitize(fallback == null ? title : fallback);
        }
        if ("smart".equals(mode)) {
            String ssid = value(meta, "ssid");
            return sanitize(ssid.isEmpty() ? title : title + "_" + ssid);
        }
        String pattern = template == null || template.trim().isEmpty() ? KEY_TEMPLATE : template.trim();
        String filled = pattern;
        for (String key : VARS) {
            String v = key.equals("title") ? title : value(meta, key);
            filled = filled.replace("{" + key + "}", v);
        }
        filled = filled.replace("{pages}", String.valueOf(pages));
        // 变量为空时会出现 "__"、"_-"、"a__b" 这类残渣，收缩成一个分隔符，再去掉首尾分隔符
        String cleaned = filled.replaceAll("[_\\- ]{2,}", "_")
                .replaceAll("^[_\\- ]+", "")
                .replaceAll("[_\\- ]+$", "")
                .trim();
        if (cleaned.isEmpty()) {
            cleaned = title;
        }
        return sanitize(cleaned);
    }

    /**
     * 「沿用压缩包名」模式下，如果包名是纯数字 SS 号（13580000.zip），
     * 而包内顶层目录/书名给得出真名字，就用真名字，避免一堆 13580000.pdf。
     */
    public static String preferBookName(String zipName, String bookTitle) {
        String zipped = zipName == null ? "" : zipName.trim();
        String book = bookTitle == null ? "" : bookTitle.trim();
        if (zipped.isEmpty()) {
            return book;
        }
        if (!zipped.matches("\\d{5,}")) {
            return zipped;
        }
        return book.isEmpty() ? zipped : book;
    }

    /** 去掉文件系统不允许的字符，控制长度；结果为空时给个兜底名。 */
    public static String sanitize(String name) {
        if (name == null) {
            return "book";
        }
        String cleaned = name.replaceAll("[\\\\/:*?\"<>|\\r\\n\\t]", "_").trim();
        if (cleaned.length() > 90) {
            cleaned = cleaned.substring(0, 90).trim();
        }
        return cleaned.isEmpty() ? "book" : cleaned;
    }

    private static String value(Map<String, String> meta, String key) {
        if (meta == null) {
            return "";
        }
        String v = meta.get(key);
        return v == null ? "" : v.trim();
    }
}

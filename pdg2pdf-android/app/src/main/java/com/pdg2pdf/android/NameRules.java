package com.pdg2pdf.android;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * PDF 输出文件名规则（纯 Java，无 Android 依赖，可脱离真机在 host JVM 上跑测试）。
 *
 * mode:
 *   zip    沿用压缩包名（见 {@link #pickName}：包名没信息量时改用包内书名）
 *   custom 自定义模板，支持 {title}{author}{publisher}{pubdate}{isbn}{ssid}{pages}{clc}
 */
public final class NameRules {

    public static final String KEY_TEMPLATE = "{title}_{author}";

    private static final String[] VARS = {
            "title", "author", "publisher", "pubdate", "isbn", "ssid", "clc"
    };

    /**
     * 「没有信息量」的文件名。判不出来源时宁可报错，也别拿这些当书名——
     * 一个文件夹里躺着一排 input.pdf / input-3.pdf / 新建文件夹.pdf，比报错还难查。
     */
    private static final Set<String> GENERIC = new HashSet<>(Arrays.asList(
            "input", "output", "download", "downloads", "new", "newfolder", "folder",
            "file", "files", "document", "doc", "documents", "book", "books", "ebook",
            "ebooks", "pdf", "pdg", "zip", "rar", "archive", "data", "temp", "tmp",
            "test", "untitled", "unnamed", "noname", "unknown", "sample", "copy",
            "新建文件夹", "新建文本文档", "新建压缩文件", "新建", "未命名", "未命名文件夹",
            "无标题", "下载", "下载文件", "百度网盘", "网盘下载", "文件夹", "压缩包",
            "电子书", "书籍", "书", "文档", "资料", "副本", "书籍下载", "电子书下载"
    ));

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
     * 「沿用压缩包名」模式下的取名：包名 → 包内顶层目录名 → bookinfo 书名 → 包名（兜底）。
     *
     * 顺序不是拍脑袋定的：
     *  1. 包名有意义就用包名 —— 用户自己改过的名字最可信，不该被覆盖；
     *  2. 包名是纯数字 / input / 新建文件夹 / download(2) 这类，说明是下载器或网盘自动生成的，
     *     这时才去包里找真名字；
     *  3. 包里也找不到像样的名字，就地退回包名 —— **宁可难看，也不能自己编**，
     *     否则同一个文件夹里会出现一堆认不出来源的 PDF。
     *
     * @param zipName    压缩包显示名（可带或不带扩展名）
     * @param innerTitle 包内唯一的顶层目录名
     * @param bookTitle  bookinfo.dat / meta.xml 里的书名
     */
    public static String pickName(String zipName, String innerTitle, String bookTitle) {
        String zip = trimName(zipName);
        String inner = trimName(innerTitle);
        String book = trimName(bookTitle);

        if (meaningful(zip)) {
            return sanitize(zip);
        }
        if (meaningful(inner)) {
            return sanitize(inner);
        }
        if (meaningful(book)) {
            return sanitize(book);
        }
        // 全都没信息量：按用户要求退回压缩包名，不拼凑、不加编号
        if (!zip.isEmpty()) {
            return sanitize(zip);
        }
        return sanitize(inner.isEmpty() ? book : inner);
    }

    /** 这个名字是否携带了「这是哪本书」的信息。 */
    public static boolean meaningful(String raw) {
        String base = trimName(raw);
        if (base.isEmpty()) {
            return false;
        }
        String core = dropCopyIndex(base)
                .replaceAll("(?i)\\.(zip|uvz|cbz|rar|7z|pdg|pdf|jpg|jpeg|png|tif|tiff)$", "");
        String key = core.toLowerCase(Locale.ROOT).replaceAll("[\\s_\\-.·]+", "");
        if (key.isEmpty()) {
            return false;
        }
        if (key.matches("\\d+")) {
            return false;               // 纯数字：SS 号、页码、时间戳
        }
        if (GENERIC.contains(key)) {
            return false;
        }
        return true;
    }

    /** 去掉下载器加的副本序号：`input-3`、`input (2)`、`input（2）`、`input_4`。 */
    public static String dropCopyIndex(String name) {
        String out = name.trim();
        String stripped = out
                .replaceAll("[\\s_\\-]*[(（]\\d{1,2}[)）]$", "")
                .replaceAll("[\\s_\\-]+\\d{1,2}$", "");
        return stripped.trim().isEmpty() ? out : stripped.trim();
    }

    /** 「沿用压缩包名」模式下，如果包名是纯数字 SS 号（13580000.zip），优先用包内书名。 */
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

    private static String trimName(String name) {
        if (name == null) {
            return "";
        }
        String out = name.trim();
        if (out.endsWith(".")) {
            out = out.substring(0, out.length() - 1).trim();
        }
        return out;
    }

    private static String value(Map<String, String> meta, String key) {
        if (meta == null) {
            return "";
        }
        String v = meta.get(key);
        return v == null ? "" : v.trim();
    }
}

package com.pdg2pdf.android;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.PrintWriter;
import java.io.StringWriter;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Iterator;
import java.util.Locale;
import java.util.regex.Pattern;

/**
 * 转换诊断日志构造与导出渲染。
 *
 * <p>只做本机排障信息整理：限制单字段长度、对异常文本中的密钥/账号/路径做兜底脱敏，
 * 并把 JSONL 转成用户可直接发送的文本。不包含网络上报逻辑。
 */
public final class DiagnosticLog {

    static final int MAX_NOTE = 4_000;
    static final int MAX_WARNING = 1_000;
    static final int MAX_WARNINGS_TOTAL = 16_000;
    static final int MAX_STACK = 10_000;
    static final int MAX_RAW_LINE = 20_000;

    private static final Pattern SECRET_KV = Pattern.compile(
            "(?i)((?:password|passwd|pwd|密码|bookkey|hddinfo|hdd|certificate|证书|token|secret)\\s*[:=]\\s*)[^\\s;,，；\"]+");
    private static final Pattern EMAIL = Pattern.compile(
            "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}");
    private static final Pattern APP_DATA_PATH = Pattern.compile(
            "/data/(?:data|user/0)/[^/\\s\"']+");
    private static final Pattern SHARED_STORAGE_PATH = Pattern.compile(
            "/storage/emulated/0");
    private static final Pattern REMOVABLE_STORAGE_PATH = Pattern.compile(
            "/storage/[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}");
    private static final Pattern HOME_PATH = Pattern.compile(
            "/(?:home|Users)/[^/\\s\"']+");

    private DiagnosticLog() {
    }

    public static String now() {
        return new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date());
    }

    /** 供 Java 调用点安全追加上下文字段，避免每个调用点重复 try/catch。 */
    public static JSONObject context() {
        return new JSONObject();
    }

    public static JSONObject put(JSONObject object, String key, Object value) {
        if (object == null || key == null) {
            return object;
        }
        try {
            if (value == null) {
                object.put(key, JSONObject.NULL);
            } else {
                object.put(key, value);
            }
        } catch (Exception ignored) {
            // JSONObject 只在非法数值等极端情况下失败；日志不能影响转换主流程。
        }
        return object;
    }

    public static String clip(String text, int max) {
        if (text == null) {
            return "";
        }
        String value = text.trim();
        if (value.length() <= max) {
            return value;
        }
        return value.substring(0, Math.max(0, max - 24)) + "\n…（内容过长，已截断）";
    }

    public static String redact(String text) {
        if (text == null || text.isEmpty()) {
            return "";
        }
        String result = SECRET_KV.matcher(text).replaceAll("$1<redacted>");
        result = EMAIL.matcher(result).replaceAll("<account-redacted>");
        result = APP_DATA_PATH.matcher(result).replaceAll("<app-data>");
        result = SHARED_STORAGE_PATH.matcher(result).replaceAll("<shared-storage>");
        result = REMOVABLE_STORAGE_PATH.matcher(result).replaceAll("<removable-storage>");
        result = HOME_PATH.matcher(result).replaceAll("<home>");
        return result;
    }

    static String stackTrace(Throwable error) {
        if (error == null) {
            return "";
        }
        StringWriter writer = new StringWriter();
        error.printStackTrace(new PrintWriter(writer));
        return clip(redact(writer.toString()), MAX_STACK);
    }

    /** 扫描、删除源文件等没有引擎 JSON 的事件记录。 */
    public static String eventRecord(String time, String book, int pages, double seconds,
                              String engine, String status, String note) {
        JSONObject root = new JSONObject();
        put(root, "time", time);
        put(root, "book", clip(redact(book), 300));
        put(root, "pages", pages);
        put(root, "seconds", seconds);
        put(root, "engine", engine == null ? "" : engine);
        put(root, "status", status);
        put(root, "note", clip(redact(note), MAX_NOTE));
        return root.toString();
    }

    public static String conversionRecord(String book, String engineJson, String status,
                                   String fallbackMessage, Throwable error) {
        return conversionRecord(book, engineJson, status, fallbackMessage, error, null);
    }

    /**
     * 转换成功/失败记录。成功时从 bridge JSON 中提取警告、分阶段耗时和诊断字段；
     * Java 层额外传入文件大小、准备/解码/落盘耗时、批量序号和设置项。
     */
    public static String conversionRecord(String book, String engineJson, String status,
                                   String fallbackMessage, Throwable error, JSONObject context) {
        JSONObject root = new JSONObject();
        try {
            put(root, "time", now());
            put(root, "book", clip(redact(book), 300));
            put(root, "status", status);
            if (context != null && context.length() > 0) {
                put(root, "java", sanitizeJson(context));
            }

            JSONObject json = null;
            if (engineJson != null && !engineJson.trim().isEmpty()) {
                try {
                    json = new JSONObject(engineJson);
                } catch (Exception ignored) {
                    put(root, "raw_engine_result", clip(redact(engineJson), MAX_RAW_LINE));
                }
            }

            if (json != null) {
                put(root, "pages", json.optInt("page_count", 0));
                put(root, "seconds", json.optDouble("seconds", 0));
                put(root, "engine", json.optString("engine", ""));
                put(root, "password_count", json.optInt("passwords", 0));
                copyObject(root, "warnings", json);
                copyObject(root, "timings", json);
                copyObject(root, "diagnostics", json);
                copyObject(root, "password_sources", json);
                copyObject(root, "meta", json);
            } else {
                put(root, "pages", 0);
                put(root, "seconds", 0);
                put(root, "engine", "");
            }

            String message = fallbackMessage;
            if ((message == null || message.isEmpty()) && error != null) {
                message = error.getMessage();
            }
            put(root, "note", clip(redact(message), MAX_NOTE));

            if (error != null) {
                put(root, "error_type", error.getClass().getName());
                put(root, "stack", stackTrace(error));
            }
        } catch (Exception ignored) {
            // 兜底：至少保证 appendLog 不会因为日志构造失败而影响转换流程。
        }
        return root.toString();
    }

    private static void copyObject(JSONObject target, String key, JSONObject source) {
        Object value = source.opt(key);
        if (value == null || JSONObject.NULL.equals(value)) {
            return;
        }
        try {
            if (value instanceof JSONObject) {
                put(target, key, sanitizeJson((JSONObject) value));
            } else if (value instanceof JSONArray) {
                put(target, key, sanitizeArray((JSONArray) value));
            } else {
                put(target, key, clip(redact(String.valueOf(value)), MAX_RAW_LINE));
            }
        } catch (Exception error) {
            try {
                put(target, key + "_raw", clip(redact(value.toString()), MAX_RAW_LINE));
            } catch (Exception ignored) {
                // 最后兜底：无法序列化的字段直接放弃，不影响主日志。
            }
        }
    }

    private static JSONObject sanitizeJson(JSONObject source) {
        JSONObject target = new JSONObject();
        if (source == null) {
            return target;
        }
        Iterator<String> keys = source.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            Object value = source.opt(key);
            if (value instanceof JSONObject) {
                put(target, key, sanitizeJson((JSONObject) value));
            } else if (value instanceof JSONArray) {
                put(target, key, sanitizeArray((JSONArray) value));
            } else if (value instanceof Number || value instanceof Boolean) {
                put(target, key, value);
            } else if (value == null || JSONObject.NULL.equals(value)) {
                put(target, key, JSONObject.NULL);
            } else {
                put(target, key, clip(redact(String.valueOf(value)), MAX_RAW_LINE));
            }
        }
        return target;
    }

    private static JSONArray sanitizeArray(JSONArray source) {
        JSONArray target = new JSONArray();
        if (source == null) {
            return target;
        }
        for (int i = 0; i < source.length(); i++) {
            Object value = source.opt(i);
            if (value instanceof JSONObject) {
                target.put(sanitizeJson((JSONObject) value));
            } else if (value instanceof JSONArray) {
                target.put(sanitizeArray((JSONArray) value));
            } else if (value instanceof Number || value instanceof Boolean) {
                target.put(value);
            } else if (value == null || JSONObject.NULL.equals(value)) {
                target.put(JSONObject.NULL);
            } else {
                target.put(clip(redact(String.valueOf(value)), MAX_WARNING));
            }
        }
        return target;
    }

    /** 将 JSONL 转成可阅读文本；无法解析的旧日志按原文保留。 */
    public static String renderReport(String jsonl, String appVersion, String androidVersion, String abi) {
        return renderReport(jsonl, appVersion, androidVersion, abi, "all", "", "", "");
    }

    public static String renderReport(String jsonl, String appVersion, String androidVersion,
                                      String abi, String filter) {
        return renderReport(jsonl, appVersion, androidVersion, abi, filter, "", "", "");
    }

    public static String renderReport(String jsonl, String appVersion, String androidVersion,
                                      String abi, String filter, String versionCode,
                                      String deviceModel, String freeStorage) {
        return renderReport(jsonl, appVersion, androidVersion, abi, filter, versionCode,
                deviceModel, freeStorage, true);
    }

    public static String renderReport(String jsonl, String appVersion, String androidVersion,
                                      String abi, String filter, String versionCode,
                                      String deviceModel, String freeStorage,
                                      boolean includePrivacyNote) {
        String activeFilter = filter == null ? "all" : filter;
        StringBuilder out = new StringBuilder();
        out.append("PDG2PDF 详细诊断报告\n");
        out.append("App: ").append(display(appVersion));
        if (versionCode != null && !versionCode.isEmpty()) {
            out.append(" (").append(versionCode).append(')');
        }
        out.append('\n');
        out.append("Android: ").append(display(androidVersion)).append('\n');
        out.append("设备: ").append(display(deviceModel)).append('\n');
        out.append("ABI: ").append(display(abi)).append('\n');
        if (freeStorage != null && !freeStorage.isEmpty()) {
            out.append("可用存储: ").append(freeStorage).append('\n');
        }
        out.append("筛选: ").append(filterLabel(activeFilter)).append('\n');
        if (includePrivacyNote) {
            out.append("说明: 日志只保存在本机。正常转换记录书名、页数、文件大小、耗时、解码/跳过/缺页统计、设置项和异常栈；")
                    .append("不记录密码原文，只记录候选数量、来源和是否手动提供。正常流程不收集账号、邮箱或 Token；")
                    .append("仅当异常文本意外包含 key=密码、邮箱或本机目录时尝试打码。书名和文件名仍会保留，外发前请再确认。\n");
        }
        out.append('\n');

        if (jsonl == null || jsonl.trim().isEmpty()) {
            out.append("暂无转换记录。\n");
            return out.toString();
        }

        String[] lines = jsonl.split("\n");
        int index = 0;
        int shown = 0;
        for (String rawLine : lines) {
            if (rawLine.trim().isEmpty()) {
                continue;
            }
            index++;
            JSONObject record = null;
            try {
                record = new JSONObject(rawLine);
            } catch (Exception ignored) {
                // 旧格式日志只在“全部”里展示，避免失败筛选时丢失历史信息。
            }
            if (!matchesFilter(activeFilter, record)) {
                continue;
            }
            shown++;
            out.append("────────────────────────────\n");
            if (record != null) {
                appendField(out, shown, record);
            } else {
                out.append('[').append(shown).append("] 旧格式/非 JSON 记录\n");
                out.append(clip(redact(rawLine), MAX_RAW_LINE)).append('\n');
            }
            out.append('\n');
        }
        if (shown == 0) {
            out.append("当前筛选下没有记录。\n");
        }
        return clip(out.toString(), 160_000);
    }

    private static String display(String value) {
        return value == null || value.isEmpty() ? "<unknown>" : value;
    }

    private static String filterLabel(String filter) {
        if ("fail".equals(filter)) return "失败";
        if ("warn".equals(filter)) return "警告/缺页";
        if ("ok".equals(filter)) return "成功";
        return "全部";
    }

    private static boolean matchesFilter(String filter, JSONObject record) {
        if ("all".equals(filter) || filter == null) {
            return true;
        }
        if (record == null) {
            return false;
        }
        String status = record.optString("status", "");
        boolean failed = "fail".equals(status)
                || !record.optString("error_type", "").isEmpty()
                || !record.optString("stack", "").isEmpty();
        JSONArray warnings = record.optJSONArray("warnings");
        boolean hasWarnings = warnings != null && warnings.length() > 0;
        boolean hasGaps = hasNumberGaps(record.optJSONObject("diagnostics"));
        boolean warning = "warn".equals(status) || hasWarnings || hasGaps;
        if ("fail".equals(filter)) {
            return failed;
        }
        if ("warn".equals(filter)) {
            return !failed && warning;
        }
        if ("ok".equals(filter)) {
            return "ok".equals(status) && !failed && !warning;
        }
        return true;
    }

    private static boolean hasNumberGaps(JSONObject diagnostics) {
        if (diagnostics == null) {
            return false;
        }
        JSONArray gaps = diagnostics.optJSONArray("number_gaps");
        return gaps != null && gaps.length() > 0;
    }

    private static void appendField(StringBuilder out, int index, JSONObject record) {
        String status = record.optString("status", "unknown");
        String time = record.optString("time", "");
        String book = record.optString("book", "");
        out.append('[').append(index).append("] ").append(time).append(" · ").append(status);
        if (!book.isEmpty()) {
            out.append(" · ").append(book);
        }
        out.append('\n');

        appendLineIfPresent(out, record, "pages", "输出页数");
        appendLineIfPresent(out, record, "seconds", "引擎耗时(秒)");
        appendLineIfPresent(out, record, "engine", "解码引擎");
        appendPasswordSources(out, record);
        appendMeta(out, record);
        appendDiagnostics(out, record.optJSONObject("diagnostics"));
        appendJsonArray(out, record.optJSONArray("warnings"), "跳过页/警告");
        appendTimings(out, record.optJSONObject("timings"));
        appendJavaContext(out, record.optJSONObject("java"));
        appendLineIfPresent(out, record, "note", "信息");
        appendLineIfPresent(out, record, "error_type", "异常类型");
        appendLineIfPresent(out, record, "stack", "异常栈");
        if (!record.has("diagnostics") && !record.has("java") && !record.has("timings")) {
            out.append("记录完整度: 旧版本精简记录；用当前版本重新转换同一本书后，才会有文件大小、阶段耗时和页面统计。\n");
        }
    }

    private static void appendLineIfPresent(StringBuilder out, JSONObject record, String key, String label) {
        if (!record.has(key) || JSONObject.NULL.equals(record.opt(key))) {
            return;
        }
        String value = record.optString(key, "");
        if (!value.isEmpty()) {
            out.append(label).append(": ").append(value).append('\n');
        }
    }

    private static void appendPasswordSources(StringBuilder out, JSONObject record) {
        JSONObject sources = record.optJSONObject("password_sources");
        int count = record.optInt("password_count", 0);
        if (sources == null && count == 0) {
            return;
        }
        out.append("密码: ");
        boolean first = true;
        if (count > 0) {
            out.append("候选 ").append(count).append(" 条");
            first = false;
        }
        if (sources != null) {
            int builtin = sources.optInt("builtin_available", -1);
            int custom = sources.optInt("custom_file", -1);
            boolean manual = sources.optBoolean("manual", false);
            boolean fastOnly = sources.optBoolean("fast_only", false);
            if (builtin >= 0) {
                if (!first) out.append("；");
                out.append("内置表 ").append(builtin).append(" 条");
                first = false;
            }
            if (custom >= 0) {
                if (!first) out.append("；");
                out.append("自选表 ").append(custom).append(" 条");
                first = false;
            }
            if (manual) {
                if (!first) out.append("；");
                out.append("本次手动提供 1 条（不记录原文）");
                first = false;
            }
            if (fastOnly) {
                if (!first) out.append("；");
                out.append("批量快速模式");
            }
        }
        out.append('\n');
    }

    private static void appendMeta(StringBuilder out, JSONObject record) {
        JSONObject meta = record.optJSONObject("meta");
        if (meta == null || meta.length() == 0) {
            return;
        }
        String[] preferred = {"book_title", "inner_title", "书名", "作者", "出版社", "出版日期", "ISBN", "ssid"};
        boolean wroteHeader = false;
        for (String key : preferred) {
            String value = meta.optString(key, "");
            if (value.isEmpty()) {
                continue;
            }
            if (!wroteHeader) {
                out.append("书籍信息:\n");
                wroteHeader = true;
            }
            out.append("  - ").append(metaLabel(key)).append(": ")
                    .append(clip(redact(value), 300)).append('\n');
        }
    }

    private static String metaLabel(String key) {
        if ("book_title".equals(key)) return "最终书名";
        if ("inner_title".equals(key)) return "包内书名";
        if ("ssid".equals(key)) return "SS号";
        if ("ISBN".equals(key)) return "ISBN";
        return key;
    }

    private static void appendDiagnostics(StringBuilder out, JSONObject diagnostics) {
        if (diagnostics == null || diagnostics.length() == 0) {
            return;
        }
        out.append("页面统计:\n");
        appendNumber(out, diagnostics, "input_pages", "输入成员");
        appendNumber(out, diagnostics, "valid_pages", "可处理页");
        appendNumber(out, diagnostics, "skipped_pages", "跳过/警告数");
        appendNumber(out, diagnostics, "blank_pages", "纯空白页");
        appendNumber(out, diagnostics, "bookmarks", "书签数");
        appendNumber(out, diagnostics, "workers", "解码线程");
        appendNumber(out, diagnostics, "effective_dpi", "生效DPI");
        appendWidthRange(out, diagnostics);

        JSONArray gaps = diagnostics.optJSONArray("number_gaps");
        if (gaps != null && gaps.length() > 0) {
            out.append("  编号缺口:\n");
            int limit = Math.min(gaps.length(), 100);
            for (int i = 0; i < limit; i++) {
                JSONObject gap = gaps.optJSONObject(i);
                String label = gap != null ? gap.optString("label", "") : String.valueOf(gaps.opt(i));
                out.append("    * ").append(clip(redact(label), 300)).append('\n');
            }
            if (gaps.length() > limit) {
                out.append("    * …另有 ").append(gaps.length() - limit).append(" 段\n");
            }
        }

        Iterator<String> keys = diagnostics.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            if (isKnownDiagnosticKey(key)) {
                continue;
            }
            Object value = diagnostics.opt(key);
            out.append("  - ").append(key).append(": ")
                    .append(clip(redact(String.valueOf(value)), 500)).append('\n');
        }
    }

    private static boolean isKnownDiagnosticKey(String key) {
        return "input_pages".equals(key) || "valid_pages".equals(key)
                || "skipped_pages".equals(key) || "blank_pages".equals(key)
                || "bookmarks".equals(key) || "workers".equals(key)
                || "effective_dpi".equals(key) || "image_width_min".equals(key)
                || "image_width_max".equals(key) || "number_gaps".equals(key);
    }

    private static void appendNumber(StringBuilder out, JSONObject object, String key, String label) {
        if (!object.has(key) || JSONObject.NULL.equals(object.opt(key))) {
            return;
        }
        out.append("  - ").append(label).append(": ")
                .append(object.opt(key)).append('\n');
    }

    private static void appendWidthRange(StringBuilder out, JSONObject diagnostics) {
        int min = diagnostics.optInt("image_width_min", 0);
        int max = diagnostics.optInt("image_width_max", 0);
        if (max <= 0) {
            return;
        }
        out.append("  - 探测图像宽度: ");
        if (min > 0 && min != max) {
            out.append(min).append("–").append(max).append(" px\n");
        } else {
            out.append(max).append(" px\n");
        }
    }

    private static void appendJsonArray(StringBuilder out, JSONArray array, String label) {
        if (array == null || array.length() == 0) {
            return;
        }
        out.append(label).append(":\n");
        int limit = Math.min(array.length(), 200);
        for (int i = 0; i < limit; i++) {
            out.append("  - ").append(clip(redact(array.optString(i, "")), MAX_WARNING)).append('\n');
        }
        if (array.length() > limit) {
            out.append("  - …另有 ").append(array.length() - limit).append(" 条，已截断\n");
        }
    }

    private static void appendTimings(StringBuilder out, JSONObject timings) {
        if (timings == null || timings.length() == 0) {
            return;
        }
        out.append("分阶段耗时（累计工作秒数，多线程可能大于墙钟）:\n");
        String[][] labels = {
                {"open", "打开容器"}, {"probe", "探测文件头"}, {"read", "读取数据"},
                {"decode", "解码"}, {"part", "页面封装"}, {"assemble", "组装PDF"}, {"write", "写PDF"}
        };
        for (String[] pair : labels) {
            if (timings.has(pair[0])) {
                out.append("  - ").append(pair[1]).append(": ")
                        .append(timings.optDouble(pair[0], 0)).append(" s\n");
            }
        }
        Iterator<String> keys = timings.keys();
        while (keys.hasNext()) {
            String key = keys.next();
            boolean known = false;
            for (String[] pair : labels) {
                if (pair[0].equals(key)) {
                    known = true;
                    break;
                }
            }
            if (!known) {
                out.append("  - ").append(key).append(": ")
                        .append(timings.optDouble(key, 0)).append(" s\n");
            }
        }
    }

    private static void appendJavaContext(StringBuilder out, JSONObject java) {
        if (java == null || java.length() == 0) {
            return;
        }
        out.append("本机执行上下文:\n");
        appendContextText(out, java, "phase", "最后阶段");
        appendContextText(out, java, "source_kind", "输入类型");
        appendContextBytes(out, java, "source_size_bytes", "源文件大小");
        appendContextBytes(out, java, "output_size_bytes", "输出文件大小");
        appendContextMs(out, java, "prepare_ms", "复制/准备耗时");
        appendContextMs(out, java, "convert_ms", "Python转换耗时");
        appendContextMs(out, java, "save_ms", "写入目标耗时");
        appendContextMs(out, java, "total_java_ms", "Java侧总耗时");
        if (java.has("batch_index") && !JSONObject.NULL.equals(java.opt("batch_index"))) {
            out.append("  - 批量位置: ").append(java.optInt("batch_index") + 1)
                    .append('/').append(java.optInt("batch_total")).append('\n');
        }
        appendContextText(out, java, "output_target", "输出位置类型");

        JSONObject options = java.optJSONObject("options");
        if (options != null && options.length() > 0) {
            out.append("  - 设置:");
            Iterator<String> keys = options.keys();
            boolean first = true;
            while (keys.hasNext()) {
                String key = keys.next();
                if (!first) {
                    out.append("；");
                }
                first = false;
                out.append(optionLabel(key)).append('=').append(options.opt(key));
            }
            out.append('\n');
        }
    }

    private static String optionLabel(String key) {
        if ("fast_password".equals(key)) return "快速密码";
        if ("auto_bookmarks".equals(key)) return "书签兜底";
        if ("recursive".equals(key)) return "递归扫描";
        if ("delete_source".equals(key)) return "转换后删源";
        if ("failure_list".equals(key)) return "失败清单";
        if ("write_log".equals(key)) return "写日志";
        if ("password_file".equals(key)) return "自选密码表";
        return key;
    }

    private static void appendContextText(StringBuilder out, JSONObject object, String key, String label) {
        if (!object.has(key) || JSONObject.NULL.equals(object.opt(key))) {
            return;
        }
        String value = object.optString(key, "");
        if (!value.isEmpty()) {
            out.append("  - ").append(label).append(": ").append(value).append('\n');
        }
    }

    private static void appendContextBytes(StringBuilder out, JSONObject object, String key, String label) {
        if (!object.has(key) || JSONObject.NULL.equals(object.opt(key))) {
            return;
        }
        long bytes = object.optLong(key, 0);
        if (bytes > 0) {
            out.append("  - ").append(label).append(": ").append(formatBytes(bytes)).append('\n');
        }
    }

    private static void appendContextMs(StringBuilder out, JSONObject object, String key, String label) {
        if (!object.has(key) || JSONObject.NULL.equals(object.opt(key))) {
            return;
        }
        long ms = object.optLong(key, 0);
        if (ms > 0) {
            out.append("  - ").append(label).append(": ").append(ms).append(" ms\n");
        }
    }

    private static String formatBytes(long bytes) {
        if (bytes < 1024) {
            return bytes + " B";
        }
        double value = bytes;
        String[] units = {"KB", "MB", "GB"};
        int unit = -1;
        do {
            value /= 1024.0;
            unit++;
        } while (value >= 1024 && unit < units.length - 1);
        return String.format(Locale.US, "%.2f %s", value, units[unit]);
    }
}

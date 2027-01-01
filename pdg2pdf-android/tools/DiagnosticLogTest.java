import com.pdg2pdf.android.DiagnosticLog;

import org.json.JSONObject;

public class DiagnosticLogTest {
    static int pass = 0, fail = 0;

    static void check(String label, boolean ok, String detail) {
        if (ok) {
            pass++;
            System.out.println("[PASS] " + label);
        } else {
            fail++;
            System.out.println("[FAIL] " + label + " -> " + detail);
        }
    }

    public static void main(String[] args) throws Exception {
        String event = DiagnosticLog.eventRecord(
                "2027-01-01 16:00:00", "a\"b\nc", 3, 1.25, "c", "scan", "note\nline");
        JSONObject eventJson = new JSONObject(event);
        check("事件日志是合法 JSON", "scan".equals(eventJson.optString("status")), event);
        check("事件日志转义书名换行", eventJson.optString("book").contains("a\"b"), event);

        String engineJson = "{"
                + "\"page_count\":12,"
                + "\"seconds\":2.5,"
                + "\"engine\":\"c\","
                + "\"passwords\":3,"
                + "\"warnings\":[\"Skipped page bad.pdg: truncated\"],"
                + "\"password_sources\":{\"builtin_available\":1285,\"custom_file\":7,\"manual\":true,\"fast_only\":false},"
                + "\"meta\":{\"book_title\":\"测试书\",\"作者\":\"作者甲\"},"
                + "\"timings\":{\"decode\":1.2},"
                + "\"diagnostics\":{\"input_pages\":13,\"valid_pages\":12,\"blank_pages\":1,"
                + "\"workers\":4,\"effective_dpi\":300,\"image_width_min\":1200,\"image_width_max\":1240,"
                + "\"number_gaps\":[{\"label\":\"002→004，缺少 1 个编号\"}]}"
                + "}";
        JSONObject context = DiagnosticLog.context();
        DiagnosticLog.put(context, "source_size_bytes", 10_485_760L);
        DiagnosticLog.put(context, "convert_ms", 8200L);
        DiagnosticLog.put(context, "batch_index", 2);
        DiagnosticLog.put(context, "batch_total", 5);
        JSONObject options = DiagnosticLog.context();
        DiagnosticLog.put(options, "fast_password", true);
        DiagnosticLog.put(context, "options", options);
        String okRecord = DiagnosticLog.conversionRecord("book", engineJson, "ok", "", null, context);
        JSONObject okJson = new JSONObject(okRecord);
        check("成功记录保留页数", okJson.optInt("pages") == 12, okRecord);
        check("成功记录保留警告数组",
                okJson.optJSONArray("warnings").length() == 1, okRecord);
        check("成功记录保留缺页诊断",
                okJson.optJSONObject("diagnostics").optInt("input_pages") == 13, okRecord);
        check("成功记录保留耗时",
                okJson.optJSONObject("timings").optDouble("decode") == 1.2, okRecord);
        check("成功记录保留密码来源",
                okJson.optJSONObject("password_sources").optInt("custom_file") == 7, okRecord);
        check("成功记录保留书籍元数据",
                "测试书".equals(okJson.optJSONObject("meta").optString("book_title")), okRecord);
        check("成功记录保留 Java 上下文",
                okJson.optJSONObject("java").optLong("convert_ms") == 8200L, okRecord);

        Exception error = new RuntimeException("password=secret123 /data/data/com.pdg2pdf.android");
        String failRecord = DiagnosticLog.conversionRecord("failbook", "{}", "fail", "", error);
        JSONObject failJson = new JSONObject(failRecord);
        check("失败记录保存异常类型",
                "java.lang.RuntimeException".equals(failJson.optString("error_type")), failRecord);
        check("失败记录保存栈", failJson.optString("stack").contains("RuntimeException"), failRecord);
        check("异常消息密码脱敏", !failJson.optString("stack").contains("secret123"), failRecord);
        check("异常路径脱敏", !failJson.optString("stack").contains("com.pdg2pdf.android"), failRecord);

        String report = DiagnosticLog.renderReport(
                okRecord + "\n" + failRecord, "1.26.1", "16", "arm64-v8a");
        check("报告含版本头", report.contains("1.26.1") && report.contains("arm64-v8a"), report);
        check("报告含缺页区间", report.contains("002→004"), report);
        check("报告含跳过页", report.contains("truncated"), report);
        check("报告含人类可读页面统计", report.contains("纯空白页: 1") && report.contains("生效DPI: 300"), report);
        check("报告含文件大小和阶段耗时", report.contains("10.00 MB") && report.contains("Python转换耗时: 8200 ms"), report);
        check("报告含密码来源", report.contains("内置表 1285 条") && report.contains("自选表 7 条") && report.contains("手动提供"), report);
        check("报告含批量位置", report.contains("批量位置: 3/5"), report);
        check("报告不含明文密码", !report.contains("secret123"), report);
        check("旧记录提示重新转换", report.contains("旧版本精简记录"), report);
        check("说明不再声称收集 Token", report.contains("正常流程不收集账号、邮箱或 Token"), report);

        String gapJson = "{\"page_count\":3,\"diagnostics\":{\"number_gaps\":[{\"label\":\"010→012，缺少 1 个编号\"}]}}";
        String gapRecord = DiagnosticLog.conversionRecord("gapbook", gapJson, "ok", "", null);
        String gapWarn = DiagnosticLog.renderReport(gapRecord, "1.26.1", "16", "arm64", "warn");
        check("仅有缺页也进入警告筛选", gapWarn.contains("010→012"), gapWarn);
        String gapOk = DiagnosticLog.renderReport(gapRecord, "1.26.1", "16", "arm64", "ok");
        check("缺页记录不算完全成功", gapOk.contains("当前筛选下没有记录"), gapOk);

        String detailedHeader = DiagnosticLog.renderReport(
                okRecord, "1.26.1", "16", "arm64", "all", "41", "Test Phone X", "12.34 GB");
        check("报告含版本号设备和存储", detailedHeader.contains("(41)") && detailedHeader.contains("Test Phone X")
                && detailedHeader.contains("12.34 GB"), detailedHeader);

        String compactViewer = DiagnosticLog.renderReport(
                okRecord, "1.26.1", "16", "arm64", "all", "41", "Test Phone X", "12.34 GB", false);
        check("应用内视图可隐藏长说明", !compactViewer.contains("正常流程不收集账号"), compactViewer);
        check("隐藏说明不影响日志正文", compactViewer.contains("页面统计") && compactViewer.contains("密码:"), compactViewer);

        String failOnly = DiagnosticLog.renderReport(
                okRecord + "\n" + failRecord, "1.26.1", "16", "arm64", "fail");
        check("失败筛选包含异常", failOnly.contains("RuntimeException"), failOnly);
        check("失败筛选排除普通警告", !failOnly.contains("truncated"), failOnly);

        String warnOnly = DiagnosticLog.renderReport(
                okRecord + "\n" + failRecord, "1.26.1", "16", "arm64", "warn");
        check("警告筛选包含跳过页", warnOnly.contains("truncated"), warnOnly);
        check("警告筛选排除失败栈", !warnOnly.contains("RuntimeException"), warnOnly);

        String okOnly = DiagnosticLog.renderReport(
                okRecord + "\n" + failRecord, "1.26.1", "16", "arm64", "ok");
        check("成功筛选排除有跳过页的记录", okOnly.contains("当前筛选下没有记录"), okOnly);

        String clipped = DiagnosticLog.clip("x".repeat(5000), 100);
        check("长文本截断", clipped.length() <= 100 && clipped.contains("已截断"), String.valueOf(clipped.length()));

        System.out.println("pass=" + pass + " fail=" + fail);
        if (fail > 0) {
            System.exit(1);
        }
    }
}

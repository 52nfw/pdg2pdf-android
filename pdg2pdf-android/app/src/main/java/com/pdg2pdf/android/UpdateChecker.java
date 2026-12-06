package com.pdg2pdf.android;

import android.os.Handler;
import android.os.Looper;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * 检查 GitHub Releases 上有没有新版本。
 *
 * 只在两处被调用：App 启动时（受设置开关控制）和用户点「检查更新」时。
 * 除此之外 App 不发起任何网络请求——其余功能全部离线。
 *
 * 只用 HttpURLConnection，不引第三方库：省一个依赖，省一份体积，也省一次混淆。
 */
public final class UpdateChecker {

    private static final String API =
            "https://api.github.com/repos/52nfw/pdg2pdf-android/releases/latest";
    private static final String USER_AGENT = "pdg2pdf-android-update-check";

    /** 检查结果。error 不为空时其余字段无意义。 */
    public static final class Info {
        public final boolean newer;
        public final String latest;
        public final String url;
        public final String notes;
        public final String published;
        public final String error;

        Info(boolean newer, String latest, String url, String notes, String published,
             String error) {
            this.newer = newer;
            this.latest = latest;
            this.url = url;
            this.notes = notes;
            this.published = published;
            this.error = error;
        }

        static Info failed(String message) {
            return new Info(false, "", "", "", "", message);
        }
    }

    public interface Callback {
        void onResult(Info info);
    }

    private UpdateChecker() {
    }

    /** 后台线程拉取，回调切回主线程；任何异常都收敛成 info.error，不抛给调用方。 */
    public static void check(final String currentVersion, final Callback callback) {
        final Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            Info result;
            HttpURLConnection conn = null;
            try {
                conn = (HttpURLConnection) new URL(API).openConnection();
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(8000);
                conn.setRequestProperty("User-Agent", USER_AGENT);
                conn.setRequestProperty("Accept", "application/vnd.github+json");
                int code = conn.getResponseCode();
                if (code == 403 || code == 429) {
                    result = Info.failed("GitHub 限流了，过一会儿再试");
                } else if (code != 200) {
                    result = Info.failed("GitHub 返回 HTTP " + code);
                } else {
                    StringBuilder sb = new StringBuilder();
                    try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                            conn.getInputStream(), StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = reader.readLine()) != null) {
                            sb.append(line);
                        }
                    }
                    JSONObject json = new JSONObject(sb.toString());
                    String tag = json.optString("tag_name", "").trim();
                    String url = json.optString("html_url", "").trim();
                    String notes = json.optString("body", "");
                    String published = json.optString("published_at", "");
                    if (published.length() >= 10) {
                        published = published.substring(0, 10);   // 2026-12-07T01:32:28Z
                    }
                    String latest = normalize(tag);
                    if (latest.isEmpty()) {
                        result = Info.failed("没读到版本号（tag 为空）");
                    } else {
                        result = new Info(compare(latest, normalize(currentVersion)) > 0,
                                "v" + latest, url, notes, published, null);
                    }
                }
            } catch (Exception error) {
                result = Info.failed(error.getMessage() == null ? error.toString() : error.getMessage());
            } finally {
                if (conn != null) {
                    conn.disconnect();
                }
            }
            final Info deliver = result;
            main.post(() -> callback.onResult(deliver));
        }, "update-check").start();
    }

    static String normalize(String version) {
        return VersionTag.normalize(version);
    }

    static int compare(String left, String right) {
        return VersionTag.compare(left, right);
    }
}

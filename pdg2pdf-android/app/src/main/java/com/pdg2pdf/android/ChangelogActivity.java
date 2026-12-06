package com.pdg2pdf.android;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.TextView;
import android.widget.Toast;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

/**
 * 新版本日志。
 *
 * 1.25.0 起侧边栏的「检查更新」改叫「新版本日志」：点进来先看到每个版本改了什么
 * （assets/changelog.html，由 tools/build_changelog.py 从仓库 CHANGELOG.md 渲染，离线可看）。
 * 如果启动时已经查到线上有更新的版本，或者在这里手动点「检查更新」查到了，
 * 就在列表最上面插一张「vX.Y.Z 可更新」的卡片——仍然不强制，装不装随你。
 *
 * 页面本身是本地 HTML；只有「检查更新」这一个动作会联网，逻辑仍在 UpdateChecker 里。
 */
public class ChangelogActivity extends Activity {

    public static final String EXTRA_NEWER = "newer";
    public static final String EXTRA_LATEST = "latest";
    public static final String EXTRA_NOTES = "notes";
    public static final String EXTRA_URL = "url";
    public static final String EXTRA_PUBLISHED = "published";

    private WebView web;
    private String latest = "";
    private String notes = "";
    private String url = "";
    private String published = "";
    private boolean autoChecked = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_changelog);
        getWindow().setStatusBarColor(0xFFF7F9FE);
        getWindow().setNavigationBarColor(0xFFF7F9FE);
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                        | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);

        final View root = findViewById(R.id.changelog_root);
        final int baseLeft = root.getPaddingLeft();
        final int baseTop = root.getPaddingTop();
        final int baseRight = root.getPaddingRight();
        final int baseBottom = root.getPaddingBottom();
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            view.setPadding(baseLeft, baseTop + insets.getSystemWindowInsetTop(),
                    baseRight, baseBottom + insets.getSystemWindowInsetBottom());
            return insets;
        });
        root.requestApplyInsets();

        findViewById(R.id.btn_changelog_up).setOnClickListener(v -> finish());

        TextView check = findViewById(R.id.btn_changelog_check);
        check.setOnClickListener(v -> manualCheck());

        web = findViewById(R.id.web_changelog);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBuiltInZoomControls(false);
        settings.setSupportZoom(false);
        settings.setTextZoom(100);
        web.setBackgroundColor(0xFFF7F9FE);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri == null ? "" : uri.getScheme();
                if ("http".equals(scheme) || "https".equals(scheme)) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, uri));
                    } catch (Exception ignored) {
                    }
                    return true;
                }
                return false;
            }
        });

        Intent it = getIntent();
        if (it != null && it.getBooleanExtra(EXTRA_NEWER, false)) {
            latest = safe(it.getStringExtra(EXTRA_LATEST));
            notes = safe(it.getStringExtra(EXTRA_NOTES));
            url = safe(it.getStringExtra(EXTRA_URL));
            published = safe(it.getStringExtra(EXTRA_PUBLISHED));
        }
        render();
        // 没带更新信息（比如启动时没查、或开关关着）也要能自动拿到那一版的更新日志：
        // 进页面静默问一次 GitHub，拿到了就把卡片插到最上面；失败就当作只看历史版本
        if (latest.isEmpty()) {
            autoCheck();
        }
    }

    private void autoCheck() {
        if (autoChecked) {
            return;
        }
        autoChecked = true;
        UpdateChecker.check(currentVersion(), info -> {
            if (info.error != null || !info.newer) {
                return;
            }
            latest = safe(info.latest);
            notes = safe(info.notes);
            url = safe(info.url);
            published = safe(info.published);
            render();
        });
    }

    private static String safe(String s) {
        return s == null ? "" : s;
    }

    private String currentVersion() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception ignored) {
            return "";
        }
    }

    /** 手动再问一次 GitHub：有新版本就重渲染（顶部多一张卡片），没有就一句 Toast。 */
    private void manualCheck() {
        Toast.makeText(this, "正在检查…", Toast.LENGTH_SHORT).show();
        UpdateChecker.check(currentVersion(), info -> {
            if (info.error != null) {
                Toast.makeText(this, "没能连上 GitHub：" + info.error, Toast.LENGTH_LONG).show();
                return;
            }
            if (!info.newer) {
                Toast.makeText(this, "已是最新版本 v" + currentVersion(), Toast.LENGTH_SHORT).show();
                return;
            }
            latest = safe(info.latest);
            notes = safe(info.notes);
            url = safe(info.url);
            published = safe(info.published);
            render();
            Toast.makeText(this, "有新版本 " + latest + "，日志已更新", Toast.LENGTH_SHORT).show();
        });
    }

    private void render() {
        String html = readAsset("changelog.html");
        if (html.isEmpty()) {
            Toast.makeText(this, "版本日志读取失败", Toast.LENGTH_LONG).show();
            return;
        }
        String cur = currentVersion();
        if (!cur.isEmpty()) {
            // 给"你正在用的这一版"打标，CSS 里会描边并补一句「当前版本」
            html = html.replace("data-ver=\"" + cur + "\"", "data-ver=\"" + cur + "\" data-cur=\"1\"");
        }
        if (!latest.isEmpty()) {
            html = injectBanner(html);
        }
        web.loadDataWithBaseURL("file:///android_asset/", html, "text/html; charset=utf-8", "UTF-8", null);
    }

    /** 在正文最前面插一张"vX 更新日志"的卡片：版本号、发布日、GitHub 上那一版的原文、下载按钮。 */
    private String injectBanner(String html) {
        StringBuilder b = new StringBuilder();
        b.append("<section class=\"card ver newer\"><div class=\"vhead\">")
                .append("<span class=\"vtag\">v").append(esc(latest)).append("</span>")
                .append("<span class=\"vdate\">")
                .append(published.isEmpty() ? "最新版本" : esc(published) + " 发布")
                .append("</span></div>");
        String body = ReleaseNotes.toHtml(notes);
        if (body.isEmpty()) {
            b.append("<p class=\"tagline\">这一版没写更新说明，点下面的按钮去 Release 页看。</p>");
        } else {
            b.append("<div class=\"notes\">").append(body).append("</div>");
        }
        b.append("<a class=\"dl\" href=\"").append(esc(url.isEmpty()
                        ? "https://github.com/52nfw/pdg2pdf-android/releases/latest" : url))
                .append("\">下载 APK</a></section>");
        int at = html.indexOf("<p class=\"ph\">");
        if (at < 0) {
            at = html.indexOf("<body>");
            at = at < 0 ? 0 : html.indexOf('>', at) + 1;
        }
        return html.substring(0, at) + b + "\n" + html.substring(at);
    }

    private static String esc(String s) {
        return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\"", "&quot;");
    }

    private String readAsset(String name) {
        StringBuilder sb = new StringBuilder();
        try (BufferedReader r = new BufferedReader(new InputStreamReader(
                getAssets().open(name), StandardCharsets.UTF_8))) {
            String line;
            while ((line = r.readLine()) != null) {
                sb.append(line).append('\n');
            }
        } catch (Exception e) {
            return "";
        }
        return sb.toString();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (web != null) {
            web.destroy();
        }
    }
}

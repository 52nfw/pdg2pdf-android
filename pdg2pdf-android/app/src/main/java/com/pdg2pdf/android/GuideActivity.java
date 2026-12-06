package com.pdg2pdf.android;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/**
 * 内置文档页：使用教程 / 常见问题。
 *
 * 两个入口是两个独立页面（1.24.0 起）：使用教程读 assets/guide.html，常见问题读 assets/faq.html，
 * 都由 tools/build_guide.py 与 docs/GUIDE.md 一起生成——侧边栏点哪一项，进来就是哪一份，
 * 不再共用同一页靠锚点跳转。页面是纯本地文件，不需要网络；正文里的 http 链接交由系统浏览器打开。
 */
public class GuideActivity extends Activity {

    /** 打开哪一页："guide"（默认）或 "faq"。 */
    public static final String EXTRA_PAGE = "page";

    /** 兼容旧调用：页内锚点（如 faq / errors），为空则从头看。 */
    public static final String EXTRA_SECTION = "section";

    public static final String PAGE_GUIDE = "guide";
    public static final String PAGE_FAQ = "faq";

    private static String assetFor(String page) {
        return PAGE_FAQ.equals(page) ? "file:///android_asset/faq.html"
                : "file:///android_asset/guide.html";
    }

    private static String titleFor(String page) {
        return PAGE_FAQ.equals(page) ? "常见问题" : "使用教程";
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_guide);
        getWindow().setStatusBarColor(0xFFF7F9FE);
        getWindow().setNavigationBarColor(0xFFF7F9FE);
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                        | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);

        final View root = findViewById(R.id.guide_root);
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

        findViewById(R.id.btn_guide_up).setOnClickListener(v -> finish());

        WebView web = findViewById(R.id.web_guide);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(false);          // 纯静态文档，不需要脚本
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
        // 侧边栏「使用教程」「常见问题」各自打开独立页面（guide.html / faq.html）；
        // EXTRA_SECTION 只作为旧入口的兼容锚点保留
        Intent it = getIntent();
        String page = it == null ? null : it.getStringExtra(EXTRA_PAGE);
        String section = it == null ? null : it.getStringExtra(EXTRA_SECTION);
        if (page == null || page.trim().isEmpty()) {
            // 旧调用若只给了 section=faq，也视为要常见问题页
            page = "faq".equals(section == null ? "" : section.trim()) ? PAGE_FAQ : PAGE_GUIDE;
            section = null;
        }
        android.widget.TextView title = findViewById(R.id.guide_title);
        if (title != null) {
            title.setText(titleFor(page));
        }
        String url = assetFor(page);
        if (section != null && !section.trim().isEmpty()) {
            url = url + "#" + section.trim();
        }
        web.loadUrl(url);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        WebView web = findViewById(R.id.web_guide);
        if (web != null) {
            web.destroy();
        }
    }
}

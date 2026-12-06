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
 * 使用教程 · 常见问题。
 *
 * 正文放在 assets/guide.html，由 tools/build_guide.py 与 docs/GUIDE.md 一起生成——
 * App 里看到的、GitHub 上读到的永远是同一份内容，不会各说各话。
 * 页面本身是纯本地文件，不需要网络；正文里的 http 链接交由系统浏览器打开。
 */
public class GuideActivity extends Activity {

    /** 打开时跳到哪一节（见 tools/build_guide.py 里的 SLUGS），为空则从头看。 */
    public static final String EXTRA_SECTION = "section";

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
        // 侧边栏拆成「使用教程」「常见问题」两个入口，落在同一份文档的不同锚点：
        // 内容同源，不用维护两套；链接里的 #faq 由 WebView 自己滚动定位
        String section = getIntent() == null ? null : getIntent().getStringExtra(EXTRA_SECTION);
        String url = "file:///android_asset/guide.html";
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

package com.pdg2pdf.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.PopupWindow;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** 应用内诊断日志查看、筛选、复制、导出与清空。 */
public class LogViewerActivity extends Activity {

    private static final int REQ_EXPORT_REPORT = 71;

    private TextView contentView;
    private TextView summaryView;
    private String rawJsonl = "";
    private String renderedReport = "";
    private String filter = "all";
    private String appVersion = "";
    private String versionCode = "";
    private String abi = "";
    private String freeStorage = "";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_log_viewer);
        getWindow().setStatusBarColor(0xFFF8FAFF);
        getWindow().setNavigationBarColor(0xFFF8FAFF);
        getWindow().getDecorView().setSystemUiVisibility(
                android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                        | android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        applySystemBarInsets();

        contentView = findViewById(R.id.tv_log_content);
        summaryView = findViewById(R.id.tv_log_summary);

        findViewById(R.id.btn_log_back).setOnClickListener(v -> finish());
        findViewById(R.id.btn_log_more).setOnClickListener(this::showActionsMenu);

        bindFilter(R.id.btn_filter_all, "all");
        bindFilter(R.id.btn_filter_fail, "fail");
        bindFilter(R.id.btn_filter_warn, "warn");
        bindFilter(R.id.btn_filter_ok, "ok");

        reload();
    }

    private void applySystemBarInsets() {
        final android.view.View root = findViewById(R.id.log_root);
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
    }

    private void bindFilter(int buttonId, String value) {
        Button button = findViewById(buttonId);
        button.setOnClickListener(v -> {
            filter = value;
            updateFilterChips();
            render();
        });
    }

    private void updateFilterChips() {
        setChip(R.id.btn_filter_all, "all");
        setChip(R.id.btn_filter_fail, "fail");
        setChip(R.id.btn_filter_warn, "warn");
        setChip(R.id.btn_filter_ok, "ok");
    }

    private void setChip(int id, String value) {
        Button button = findViewById(id);
        boolean active = filter.equals(value);
        button.setBackgroundResource(active ? R.drawable.chip_on : R.drawable.chip_off);
        button.setTextColor(getColor(active ? R.color.brand_primary : R.color.ink_500));
    }

    private void reload() {
        File file = new File(getFilesDir(), MainActivity.LOG_FILE);
        int count = 0;
        if (file.exists() && file.length() > 0) {
            try {
                rawJsonl = new String(readAll(file), "UTF-8");
                for (String line : rawJsonl.split("\n")) {
                    if (!line.trim().isEmpty()) {
                        count++;
                    }
                }
            } catch (Exception error) {
                rawJsonl = "";
                Toast.makeText(this, "读取日志失败：" + error.getMessage(), Toast.LENGTH_LONG).show();
            }
        } else {
            rawJsonl = "";
        }
        summaryView.setText("最近 30 次转换 · " + count + " 条记录");
        updateFilterChips();
        render();
    }

    private void render() {
        try {
            android.content.pm.PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            appVersion = info.versionName;
            versionCode = String.valueOf(info.versionCode);
        } catch (Exception ignored) {
        }
        abi = Build.SUPPORTED_ABIS != null && Build.SUPPORTED_ABIS.length > 0
                ? Build.SUPPORTED_ABIS[0] : "";
        try {
            long free = getCacheDir().getUsableSpace();
            freeStorage = free > 0
                    ? String.format(java.util.Locale.US, "%.2f GB", free / 1024.0 / 1024 / 1024)
                    : "";
        } catch (Exception ignored) {
            freeStorage = "";
        }
        renderedReport = buildReport(false);
        contentView.setText(renderedReport);
    }

    private String buildReport(boolean includePrivacyNote) {
        return DiagnosticLog.renderReport(
                rawJsonl, appVersion, Build.VERSION.RELEASE, abi, filter,
                versionCode, Build.MANUFACTURER + " " + Build.MODEL, freeStorage,
                includePrivacyNote);
    }

    /** 应用内统一操作菜单，避免系统 PopupMenu 在不同 ROM 上字号、圆角和阴影不一致。 */
    private void showActionsMenu(View anchor) {
        LinearLayout menu = new LinearLayout(this);
        menu.setOrientation(LinearLayout.VERTICAL);
        menu.setBackgroundResource(R.drawable.bg_log_action_menu);
        menu.setPadding(0, dp(5), 0, dp(5));
        menu.setElevation(dp(4));
        menu.setClipToOutline(true);

        int width = dp(196);
        PopupWindow popup = new PopupWindow(menu, width, ViewGroup.LayoutParams.WRAP_CONTENT, true);
        popup.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        popup.setOutsideTouchable(true);
        popup.setElevation(dp(4));

        int normalColor = getColor(R.color.ink_700);
        int dangerColor = getColor(R.color.danger);

        menu.addView(buildActionItem(R.drawable.ic_log_copy, "复制报告", normalColor, v -> {
            popup.dismiss();
            copyReport();
        }));
        menu.addView(buildActionItem(R.drawable.ic_log_export, "导出 TXT", normalColor, v -> {
            popup.dismiss();
            chooseExportDestination();
        }));

        View divider = new View(this);
        LinearLayout.LayoutParams dividerParams =
                new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1);
        dividerParams.leftMargin = dp(14);
        dividerParams.rightMargin = dp(14);
        dividerParams.topMargin = dp(5);
        dividerParams.bottomMargin = dp(5);
        divider.setLayoutParams(dividerParams);
        divider.setBackgroundColor(getColor(R.color.line));
        menu.addView(divider);

        menu.addView(buildActionItem(R.drawable.ic_log_delete, "清空日志", dangerColor, v -> {
            popup.dismiss();
            confirmClear();
        }));

        popup.showAsDropDown(anchor, anchor.getWidth() - width, dp(6));
    }

    private View buildActionItem(int iconRes, String text, int textColor, View.OnClickListener click) {
        View item = LayoutInflater.from(this).inflate(R.layout.item_log_action, null, false);
        ImageView icon = item.findViewById(R.id.iv_log_action_icon);
        TextView label = item.findViewById(R.id.tv_log_action_text);
        icon.setImageResource(iconRes);
        icon.setColorFilter(textColor);
        label.setText(text);
        label.setTextColor(textColor);
        item.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(42)));
        item.setOnClickListener(click);
        return item;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void copyReport() {
        if (renderedReport == null || renderedReport.isEmpty()) {
            Toast.makeText(this, "暂无内容可复制", Toast.LENGTH_SHORT).show();
            return;
        }
        ClipboardManager clipboard = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (clipboard != null) {
            clipboard.setPrimaryClip(ClipData.newPlainText("PDG2PDF diagnostic report", renderedReport));
            Toast.makeText(this, "诊断报告已复制", Toast.LENGTH_SHORT).show();
        }
    }

    private void chooseExportDestination() {
        if (rawJsonl == null || rawJsonl.trim().isEmpty()) {
            Toast.makeText(this, "还没有日志，先转换一次再来", Toast.LENGTH_SHORT).show();
            return;
        }
        String stamp = new SimpleDateFormat("yyyyMMdd-HHmm", Locale.US).format(new Date());
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        intent.putExtra(Intent.EXTRA_TITLE, "pdg2pdf-diagnostic-" + filter + "-" + stamp + ".txt");
        startActivityForResult(intent, REQ_EXPORT_REPORT);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_EXPORT_REPORT || resultCode != RESULT_OK
                || data == null || data.getData() == null) {
            return;
        }
        Uri target = data.getData();
        try (OutputStream output = getContentResolver().openOutputStream(target)) {
            if (output != null) {
                output.write(buildReport(true).getBytes("UTF-8"));
                output.flush();
            }
            Toast.makeText(this, "诊断报告已导出", Toast.LENGTH_SHORT).show();
        } catch (Exception error) {
            Toast.makeText(this, "导出失败：" + error.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private void confirmClear() {
        if (rawJsonl == null || rawJsonl.trim().isEmpty()) {
            Toast.makeText(this, "日志已经是空的", Toast.LENGTH_SHORT).show();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("清空本机日志？")
                .setMessage("只会删除应用私有目录中的最近转换记录，不影响已生成的 PDF 和导出的报告。")
                .setNegativeButton("取消", null)
                .setPositiveButton("清空", (dialog, which) -> {
                    File file = new File(getFilesDir(), MainActivity.LOG_FILE);
                    boolean deleted = !file.exists() || file.delete();
                    if (deleted) {
                        rawJsonl = "";
                        render();
                        summaryView.setText("最近 30 次转换 · 0 条记录");
                        Toast.makeText(this, "日志已清空", Toast.LENGTH_SHORT).show();
                    } else {
                        Toast.makeText(this, "删除失败，请在系统设置中清除应用数据", Toast.LENGTH_LONG).show();
                    }
                })
                .show();
    }

    private byte[] readAll(File file) throws Exception {
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        try (FileInputStream input = new FileInputStream(file)) {
            byte[] chunk = new byte[8192];
            int read;
            while ((read = input.read(chunk)) != -1) {
                buffer.write(chunk, 0, read);
            }
        }
        return buffer.toByteArray();
    }
}

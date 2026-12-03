package com.pdg2pdf.android;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Button;
import android.widget.EditText;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.Switch;
import android.widget.Toast;

import java.io.File;
import java.io.OutputStream;

/** 设置页：命名规则、密码策略、日志与失败清单。修改即写 SharedPreferences。 */
public class SettingsActivity extends Activity {

    static final String KEY_NAME_MODE = "pdf_name_mode";       // zip | smart | custom
    static final String KEY_NAME_TEMPLATE = "pdf_name_template";
    static final String KEY_FAST_PASSWORD = "fast_password";
    static final String KEY_FAILURE_LIST = "failure_list_file";
    static final String KEY_WRITE_LOG = "write_log";
    static final String KEY_RECURSIVE = "folder_recursive";
    static final String KEY_DELETE_SOURCE = "delete_source_after";

    private static final int REQ_EXPORT_LOG = 41;

    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_settings);
        getWindow().setStatusBarColor(0xFFF7F9FE);
        getWindow().setNavigationBarColor(0xFFF7F9FE);
        getWindow().getDecorView().setSystemUiVisibility(
                android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                        | android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);

        applySystemBarInsets();

        prefs = getSharedPreferences("pdg2pdf_prefs", MODE_PRIVATE);

        RadioGroup group = findViewById(R.id.rg_name_mode);
        RadioButton rbZip = findViewById(R.id.rb_name_zip);
        RadioButton rbSmart = findViewById(R.id.rb_name_smart);
        RadioButton rbCustom = findViewById(R.id.rb_name_custom);
        EditText template = findViewById(R.id.et_name_template);
        Switch recursive = findViewById(R.id.sw_recursive);
        Switch deleteSource = findViewById(R.id.sw_delete_source);
        Switch fast = findViewById(R.id.sw_fast_password);
        Switch failureList = findViewById(R.id.sw_failure_list);
        Switch writeLog = findViewById(R.id.sw_write_log);

        String mode = prefs.getString(KEY_NAME_MODE, "zip");
        if ("smart".equals(mode)) {
            rbSmart.setChecked(true);
        } else if ("custom".equals(mode)) {
            rbCustom.setChecked(true);
        } else {
            rbZip.setChecked(true);
        }
        template.setText(prefs.getString(KEY_NAME_TEMPLATE, "{title}_{author}_{pages}"));
        recursive.setChecked(prefs.getBoolean(KEY_RECURSIVE, false));
        deleteSource.setChecked(prefs.getBoolean(KEY_DELETE_SOURCE, false));
        fast.setChecked(prefs.getBoolean(KEY_FAST_PASSWORD, false));
        failureList.setChecked(prefs.getBoolean(KEY_FAILURE_LIST, true));
        writeLog.setChecked(prefs.getBoolean(KEY_WRITE_LOG, true));

        // 每个控件改动即时落盘：用户常常是开完开关直接按系统返回，不点「完成」
        recursive.setOnCheckedChangeListener((b, checked) ->
                prefs.edit().putBoolean(KEY_RECURSIVE, checked).apply());
        deleteSource.setOnCheckedChangeListener((b, checked) ->
                prefs.edit().putBoolean(KEY_DELETE_SOURCE, checked).apply());
        fast.setOnCheckedChangeListener((b, checked) ->
                prefs.edit().putBoolean(KEY_FAST_PASSWORD, checked).apply());
        failureList.setOnCheckedChangeListener((b, checked) ->
                prefs.edit().putBoolean(KEY_FAILURE_LIST, checked).apply());
        writeLog.setOnCheckedChangeListener((b, checked) ->
                prefs.edit().putBoolean(KEY_WRITE_LOG, checked).apply());

        group.setOnCheckedChangeListener((g, checkedId) -> {
            String picked = checkedId == R.id.rb_name_smart ? "smart"
                    : checkedId == R.id.rb_name_custom ? "custom" : "zip";
            prefs.edit().putString(KEY_NAME_MODE, picked).apply();
            template.setEnabled(checkedId == R.id.rb_name_custom);
            template.setAlpha(checkedId == R.id.rb_name_custom ? 1f : 0.45f);
        });
        template.addTextChangedListener(new android.text.TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {
            }

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
            }

            @Override
            public void afterTextChanged(android.text.Editable s) {
                String text = s == null ? "" : s.toString().trim();
                if (text.isEmpty()) {
                    text = "{title}_{author}_{pages}";
                }
                prefs.edit().putString(KEY_NAME_TEMPLATE, text).apply();
            }
        });
        template.setEnabled(rbCustom.isChecked());
        template.setAlpha(rbCustom.isChecked() ? 1f : 0.45f);

        findViewById(R.id.btn_settings_back).setOnClickListener(v -> saveAndFinish());
        findViewById(R.id.btn_settings_up).setOnClickListener(v -> saveAndFinish());
        findViewById(R.id.btn_export_log).setOnClickListener(v -> exportLog());
        if (getIntent() != null && getIntent().getBooleanExtra("export_log", false)) {
            findViewById(R.id.btn_export_log).post(this::exportLog);
        }
    }

    /** targetSdk 36 强制 edge-to-edge，不补内边距标题会钻进状态栏。 */
    private void applySystemBarInsets() {
        final android.view.View root = findViewById(R.id.settings_root);
        final int baseTop = root.getPaddingTop();
        final int baseBottom = root.getPaddingBottom();
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            view.setPadding(view.getPaddingLeft(), baseTop + insets.getSystemWindowInsetTop(),
                    view.getPaddingRight(), baseBottom + insets.getSystemWindowInsetBottom());
            return insets;
        });
        root.requestApplyInsets();
    }

    private void saveAndFinish() {
        // 所有项在控件回调里已经写盘，这里只兜一次底再返回
        prefs.edit()
                .putBoolean(KEY_FAST_PASSWORD, ((Switch) findViewById(R.id.sw_fast_password)).isChecked())
                .putBoolean(KEY_FAILURE_LIST, ((Switch) findViewById(R.id.sw_failure_list)).isChecked())
                .putBoolean(KEY_WRITE_LOG, ((Switch) findViewById(R.id.sw_write_log)).isChecked())
                .putBoolean(KEY_RECURSIVE, ((Switch) findViewById(R.id.sw_recursive)).isChecked())
                .putBoolean(KEY_DELETE_SOURCE, ((Switch) findViewById(R.id.sw_delete_source)).isChecked())
                .apply();
        finish();
    }

    private void exportLog() {
        File log = new File(getFilesDir(), MainActivity.LOG_FILE);
        if (!log.exists()) {
            Toast.makeText(this, "还没有日志，先转换一次再来", Toast.LENGTH_SHORT).show();
            return;
        }
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("text/plain");
        intent.putExtra(Intent.EXTRA_TITLE, "pdg2pdf-log.txt");
        startActivityForResult(intent, REQ_EXPORT_LOG);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_EXPORT_LOG || resultCode != RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        Uri target = data.getData();
        try (OutputStream output = getContentResolver().openOutputStream(target)) {
            File log = new File(getFilesDir(), MainActivity.LOG_FILE);
            byte[] bytes = readAll(log);
            if (output != null) {
                output.write(bytes);
                output.flush();
            }
            Toast.makeText(this, "日志已导出", Toast.LENGTH_SHORT).show();
        } catch (Exception error) {
            Toast.makeText(this, "导出失败：" + error.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private byte[] readAll(File file) throws Exception {
        java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
        try (java.io.FileInputStream input = new java.io.FileInputStream(file)) {
            byte[] chunk = new byte[8192];
            int read;
            while ((read = input.read(chunk)) != -1) {
                buffer.write(chunk, 0, read);
            }
        }
        return buffer.toByteArray();
    }
}

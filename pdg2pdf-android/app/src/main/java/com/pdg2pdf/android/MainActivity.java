package com.pdg2pdf.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowManager;
import android.content.ContentValues;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.os.PowerManager;
import android.os.Build;
import android.provider.DocumentsContract;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.util.Log;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
import java.util.Collections;
import java.util.List;
import java.io.RandomAccessFile;
import java.io.OutputStream;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public class MainActivity extends Activity {

    /** 开源仓库地址，抽屉菜单与关于页共用同一处定义。 */
    static final String REPO_URL = "https://github.com/52nfw/pdg2pdf-android";
    static final String RELEASES_URL = "https://github.com/52nfw/pdg2pdf-android/releases/latest";

    /** 用系统浏览器打开链接；没有浏览器时给出提示而不是崩溃。 */
    static void openUrl(Activity activity, String url) {
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception e) {
            android.widget.Toast.makeText(activity, "没有找到可用的浏览器", android.widget.Toast.LENGTH_SHORT).show();
        }
    }

    static {
        try {
            System.loadLibrary("pdg57f10");
        } catch (Throwable ignored) {
            // 加载失败时 Python 侧会自动回退纯 Python 解码
        }
    }

    private static final String TAG = "Pdg2Pdf";
    private static final int REQ_ZIP = 21;
    private static final int REQ_FOLDER = 22;
    private static final int REQ_SINGLE = 23;
    private static final int REQ_PASSWORD = 24;
    private static final int REQ_OUTPUT = 25;

    private Uri sourceUri;
    private int sourceKind = 0; // 1=zip 2=folder 3=single
    private String sourceName = "";
    private static final String PREFS = "pdg2pdf_prefs";
    private static final String KEY_PASSWORD_URI = "password_uri";
    private static final String KEY_PASSWORD_NAME = "password_name";
    private static final String KEY_MANUAL_PASSWORD = "manual_password";
    private static final String KEY_OUTPUT_TREE = "output_tree";
    private static final String KEY_OUTPUT_NAME = "output_tree_name";
    static final String LOG_FILE = "conversion-log.jsonl";
    private static final int LOG_KEEP = 30;

    private SharedPreferences prefs;
    private Uri passwordUri;
    private String passwordName = "";
    private int passwordCount = 0;
    private Uri lastOutputUri;
    private Uri outputTreeUri;
    private String outputTreeName = "";
    private boolean busy = false;
    private volatile String batchLabel = null;
    private PowerManager.WakeLock wakeLock;
    private ParcelFileDescriptor sourceFd;

    private Button btnZip;
    private Button btnFolder;
    private Button btnSingle;
    private Button btnPassword;
    private Button btnOutput;
    private Button btnStart;
    private TextView tvBook;
    private TextView tvPassword;
    private String manualPassword = "";
    private TextView tvOutput;
    private TextView tvStatus;
    private TextView tvLog;
    private ProgressBar progress;

    private final Handler handler = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);
        getWindow().setStatusBarColor(0xFFF7F9FE);
        getWindow().setNavigationBarColor(0xFFE9EFFA);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        applySystemBarInsets();

        btnZip = findViewById(R.id.btn_pick_zip);
        btnFolder = findViewById(R.id.btn_pick_folder);
        btnSingle = findViewById(R.id.btn_pick_single);
        btnPassword = findViewById(R.id.btn_pick_password);
        btnOutput = findViewById(R.id.btn_output);
        btnStart = findViewById(R.id.btn_start);
        tvBook = findViewById(R.id.tv_book);
        tvPassword = findViewById(R.id.tv_password);
        tvOutput = findViewById(R.id.tv_output);
        tvStatus = findViewById(R.id.tv_status);
        tvLog = findViewById(R.id.tv_log);
        progress = findViewById(R.id.progress);

        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        restoreSavedTargets();

        btnZip.setOnClickListener(v -> pickFile(REQ_ZIP, new String[]{"application/zip", "application/octet-stream", "*/*"}));
        btnFolder.setOnClickListener(v -> pickFolder());
        btnSingle.setOnClickListener(v -> pickFile(REQ_SINGLE, new String[]{"*/*"}));
        btnPassword.setOnClickListener(v -> pickFile(REQ_PASSWORD, new String[]{"text/plain", "*/*"}));
        btnPassword.setOnLongClickListener(v -> {
            showPasswordDialog();
            return true;
        });
        // 长按下方那行说明文字：清空密码表（弹窗里不再放第三个按钮，避免按钮挤一行）
        tvPassword.setOnLongClickListener(v -> {
            if (passwordUri == null) {
                return false;
            }
            showSheet("清除密码表", "移除已记住的密码表（手动密码保留）。", "清除", () -> {
                clearPasswordTable();
                refreshPasswordLabel();
            }, "取消", null, false, null, null);
            return true;
        });
        btnOutput.setOnClickListener(v -> pickOutput());
        btnStart.setOnClickListener(v -> startConversion());
        findViewById(R.id.btn_menu).setOnClickListener(v -> showDrawer());
        requestNotificationPermission();
        updateStartButton();
        silentCheckUpdate();
    }

    // ===== 更新检测（只在启动与手动点击时联网，其余功能全离线） =====

    private UpdateChecker.Info pendingUpdate;

    private String currentVersionName() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception ignored) {
            return "0";
        }
    }

    /** 启动时静默问一次 GitHub；失败就算了，不打扰，也不弹任何东西。 */
    private void silentCheckUpdate() {
        if (!prefs.getBoolean(SettingsActivity.KEY_CHECK_UPDATE, true)) {
            return;
        }
        UpdateChecker.check(currentVersionName(), info -> {
            if (info.error == null && info.newer) {
                pendingUpdate = info;
            }
        });
    }

    /** 手动点「检查更新」：查一次，有新版本就弹窗（弹窗里直接显示该版本的更新日志）。 */
    private void manualCheckUpdate() {
        android.widget.Toast.makeText(this, "正在检查…", android.widget.Toast.LENGTH_SHORT).show();
        UpdateChecker.check(currentVersionName(), info -> {
            if (info.error != null) {
                showSheet("检查更新失败", "没能连上 GitHub：" + info.error
                                + "\n\n不影响使用，转换功能完全离线。",
                        "知道了", null, null, null, false, null, null);
                return;
            }
            if (info.newer) {
                pendingUpdate = info;
                showUpdateSheet(info);
            } else {
                showSheet("已是最新版本", "当前 v" + currentVersionName() + "，GitHub 上没有更新的版本。",
                        "知道了", null, null, null, false, null, null);
            }
        });
    }

    /**
     * 发现新版本时的弹窗：正文就是该版本 Release 里写的更新日志（GitHub 上写什么，这里显示什么），
     * Markdown 由 ReleaseNotes 转成 HTML，用 TextView 渲染成可滚动的一屏。
     * 顶部一行是「当前 → 最新 · 发布日期」；仍然不强制，装不装随你。
     */
    private void showUpdateSheet(UpdateChecker.Info info) {
        String head = "当前 v" + currentVersionName() + " → 最新 " + info.latest;
        if (info.published != null && info.published.length() >= 10) {
            head += " · 发布于 " + info.published.substring(0, 10);
        }
        String html = ReleaseNotes.updateDialogHtml(head, info.notes);
        CharSequence message = android.text.Html.fromHtml(html, android.text.Html.FROM_HTML_MODE_COMPACT);
        showSheet("发现新版本 " + info.latest, message,
                "去下载", () -> openUrl(this, info.url.isEmpty() ? RELEASES_URL : info.url),
                "以后再说", null, false, null, null);
    }

    /** targetSdk 35+ 会强制 edge-to-edge，内容会画到状态栏下面；这里按系统栏高度补 padding。 */
    private void applySystemBarInsets() {
        final View root = findViewById(R.id.root);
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

    private void pickFile(int request, String[] mimeTypes) {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        if (mimeTypes.length > 1) {
            intent.putExtra(Intent.EXTRA_MIME_TYPES, mimeTypes);
        }
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, request);
    }

    private void pickFolder() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(intent, REQ_FOLDER);
    }

    /** 只选一次目录，之后每次转换按书名自动生成文件名。 */
    private void pickOutput() {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
        startActivityForResult(intent, REQ_OUTPUT);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            return;
        }
        Uri uri = data.getData();
        try {
            getContentResolver().takePersistableUriPermission(
                    uri, data.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION
                            | Intent.FLAG_GRANT_WRITE_URI_PERMISSION));
        } catch (SecurityException ignored) {
            // 部分文件提供方不支持持久化授权，单次会话内仍可用。
        }
        if (requestCode == REQ_ZIP) {
            sourceUri = uri;
            sourceKind = 1;
            sourceName = queryDisplayName(uri);
            tvBook.setText("压缩包 · " + sourceName + "\n（直接读取原文件，不复制）");
        } else if (requestCode == REQ_FOLDER) {
            sourceUri = uri;
            sourceKind = 2;
            sourceName = queryDisplayName(uri);
            boolean rec = prefs.getBoolean(SettingsActivity.KEY_RECURSIVE, false);
            tvBook.setOnClickListener(v -> startActivity(new Intent(this, SettingsActivity.class)));
            tvBook.setText("文件夹 · " + sourceName + "\n（子文件夹：" + (rec ? "扫" : "不扫")
                    + " · 里面有压缩包就逐个批量转，否则按单本页面文件夹转）");
        } else if (requestCode == REQ_SINGLE) {
            sourceUri = uri;
            sourceKind = 3;
            sourceName = queryDisplayName(uri);
            tvBook.setText("单页 · " + sourceName + "\n（直接读取原文件，不复制）");
        } else if (requestCode == REQ_PASSWORD) {
            passwordUri = uri;
            passwordName = queryDisplayName(uri);
            prefs.edit().putString(KEY_PASSWORD_URI, uri.toString())
                    .putString(KEY_PASSWORD_NAME, passwordName).apply();
            new Thread(() -> {
                final int count = countLines(uri);
                runOnUiThread(() -> {
                    if (!uri.equals(passwordUri)) {
                        return;
                    }
                    passwordCount = count;
                    tvPassword.setText("密码表 · " + passwordName + " · " + count + " 条"
                            + (manualPassword.isEmpty() ? "" : " · 另有手动密码"));

                });
            }).start();
        } else if (requestCode == REQ_OUTPUT) {
            outputTreeUri = uri;
            outputTreeName = queryDisplayName(uri);
            prefs.edit().putString(KEY_OUTPUT_TREE, uri.toString())
                    .putString(KEY_OUTPUT_NAME, outputTreeName).apply();
            tvOutput.setText("导出到 · " + outputTreeName + "\n（文件名按书的书名自动生成）");
        }
        updateStartButton();
    }

    private void updateStartButton() {
        btnStart.setEnabled(!busy && sourceUri != null && (outputTreeUri != null || mediaStoreAvailable()));
    }

    /** 只查系统真正持久化下来的授权，不能拿 openInputStream 试（目录 URI 不是文档 URI，必然失败）。 */
    private boolean hasPersistedPermission(Uri uri, boolean needWrite) {
        if (uri == null) {
            return false;
        }
        boolean existed = false;
        for (android.content.UriPermission permission : getContentResolver().getPersistedUriPermissions()) {
            if (!permission.getUri().equals(uri)) {
                continue;
            }
            if (needWrite ? permission.isWritePermission() : permission.isReadPermission()) {
                existed = true;
            }
        }
        if (existed) {
            return true;
        }
        // 个别提供方（部分网盘）不支持持久授权，退回一次性检查，至少本次会话可用
        try {
            if (needWrite) {
                return DocumentsContract.isTreeUri(uri);
            }
            getContentResolver().openInputStream(uri).close();
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    /** 密码表与导出目录都是“设一次就好”，只在本地偏好里存 URI，并检查授权是否还在。 */
    private void restoreSavedTargets() {
        String savedOutput = prefs.getString(KEY_OUTPUT_TREE, "");
        if (!savedOutput.isEmpty()) {
            Uri uri = Uri.parse(savedOutput);
            if (hasPersistedPermission(uri, true)) {
                outputTreeUri = uri;
                outputTreeName = prefs.getString(KEY_OUTPUT_NAME, queryDisplayName(uri));
                tvOutput.setText("导出到 · " + outputTreeName + "\n（文件名按书的书名自动生成）");
            } else {
                prefs.edit().remove(KEY_OUTPUT_TREE).remove(KEY_OUTPUT_NAME).apply();
                tvOutput.setText(mediaStoreAvailable()
                        ? "未选择目录，将默认保存到 下载/PDG2PDF"
                        : "请选择导出目录（只需选一次，之后一直沿用）");
            }
        }
        String savedPassword = prefs.getString(KEY_PASSWORD_URI, "");
        if (!savedPassword.isEmpty()) {
            final Uri uri = Uri.parse(savedPassword);
            if (!hasPersistedPermission(uri, false)) {
                prefs.edit().remove(KEY_PASSWORD_URI).remove(KEY_PASSWORD_NAME).apply();
                tvPassword.setText("内置密码表 61366 条已就绪 · 内置解不开就换自己的密码表（长按可输入手动密码）");
                return;
            }
            passwordUri = uri;
            passwordName = prefs.getString(KEY_PASSWORD_NAME, queryDisplayName(uri));
            manualPassword = prefs.getString(KEY_MANUAL_PASSWORD, "");
            tvPassword.setText("密码表 · " + passwordName + "（正在统计条数…）");
            new Thread(() -> {
                final int count = countLines(uri);
                runOnUiThread(() -> {
                    if (!uri.equals(passwordUri)) {
                        return;
                    }
                    passwordCount = count;
                    tvPassword.setText("密码表 · " + passwordName + " · " + count + " 条"
                            + (manualPassword.isEmpty() ? "" : " · 另有手动密码"));

                });
            }).start();
        }
    }

    /** 文件名里去掉路径分隔符等非法字符。 */
    private String safeFileName(String name) {
        String base = name == null ? "" : name.replaceAll("[\\\\/:*?\\\"<>|\\r\\n]", "_").trim();
        if (base.isEmpty()) {
            base = "book";
        }
        return base.length() > 80 ? base.substring(0, 80) : base;
    }

    /** 长按密码区：可以直接手输一条已知密码，也可以清掉整张密码表。 */
    private void showPasswordDialog() {
        showSheet("手动密码", "只存在本机，试密码时先用它。留空表示不用手动密码。",
                "保存", null, "取消", null, true, "输入这本包的密码", value -> {
                    manualPassword = value == null ? "" : value;
                    prefs.edit().putString(KEY_MANUAL_PASSWORD, manualPassword).apply();
                    refreshPasswordLabel();
                });
    }

    /**
     * 统一的自定义对话框：圆角卡片 + 左侧渐变竖条 + 胶囊按钮，替掉系统原生灰底框。
     * input=true 时显示输入框，确定后把文本回调出去。
     */
    private AlertDialog showSheet(String title, CharSequence message,
                                  String positiveText, Runnable onPositive,
                                  String secondaryText, Runnable onSecondary,
                                  boolean input, String inputHint,
                                  java.util.function.Consumer<String> onInput) {
        View view = getLayoutInflater().inflate(R.layout.dialog_sheet, null, false);
        TextView titleView = view.findViewById(R.id.tv_dialog_title);
        TextView messageView = view.findViewById(R.id.tv_dialog_message);
        View inputBox = view.findViewById(R.id.box_dialog_input);
        EditText inputView = view.findViewById(R.id.et_dialog_input);
        Button primary = view.findViewById(R.id.btn_dialog_primary);
        Button secondary = view.findViewById(R.id.btn_dialog_secondary);

        titleView.setText(title);
        if (message == null || message.length() == 0) {
            messageView.setVisibility(View.GONE);
        } else {
            messageView.setText(message);
            messageView.setMovementMethod(android.text.method.LinkMovementMethod.getInstance());
        }
        if (input) {
            inputBox.setVisibility(View.VISIBLE);
            inputView.setHint(inputHint == null ? "请输入" : inputHint);
            inputView.setText(manualPassword);
            inputView.setSelection(inputView.getText().length());
        }
        if (positiveText == null) {
            primary.setVisibility(View.GONE);
        } else {
            primary.setText(positiveText);
        }
        if (secondaryText == null) {
            secondary.setVisibility(View.GONE);
        } else {
            secondary.setText(secondaryText);
        }

        AlertDialog dialog = new AlertDialog.Builder(this).setView(view).create();
        dialog.setCanceledOnTouchOutside(true);
        dialog.show();

        Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            float density = getResources().getDisplayMetrics().density;
            WindowManager.LayoutParams params = window.getAttributes();
            int screenWidth = getResources().getDisplayMetrics().widthPixels;
            params.width = Math.min(screenWidth - (int) (44 * density), (int) (420 * density));
            window.setAttributes(params);
        }
        // 更新日志可能很长：正文区最高占屏幕一半，超出部分在弹窗里滚动
        final View messageScroll = view.findViewById(R.id.sv_dialog_scroll);
        if (messageScroll != null) {
            messageScroll.post(() -> {
                int screenHeight = getResources().getDisplayMetrics().heightPixels;
                int max = (int) (screenHeight * 0.5);
                if (messageScroll.getHeight() > max) {
                    ViewGroup.LayoutParams lp = messageScroll.getLayoutParams();
                    lp.height = max;
                    messageScroll.setLayoutParams(lp);
                }
            });
        }

        primary.setOnClickListener(v -> {
            if (input && onInput != null) {
                onInput.accept(inputView.getText().toString().trim());
            }
            dialog.dismiss();
            if (onPositive != null) {
                onPositive.run();
            }
        });
        secondary.setOnClickListener(v -> {
            dialog.dismiss();
            if (onSecondary != null) {
                onSecondary.run();
            }
        });
        return dialog;
    }

    private void refreshPasswordLabel() {
        if (passwordUri == null) {
            tvPassword.setText(manualPassword.isEmpty()
                    ? "内置密码表 61366 条已就绪 · 内置解不开就换自己的密码表（长按可输入手动密码）"
                    : "手动密码已设置 + 内置密码表 61366 条（长按修改）");
            return;
        }
        tvPassword.setText("密码表 · " + passwordName + " · " + passwordCount + " 条 + 内置 61366 条"
                + (manualPassword.isEmpty() ? "" : " · 另有手动密码"));
    }

    private void clearPasswordTable() {
        passwordUri = null;
        passwordName = "";
        passwordCount = 0;
        prefs.edit().remove(KEY_PASSWORD_URI).remove(KEY_PASSWORD_NAME).apply();
        tvPassword.setText("已清空自选表 · 内置密码表 61366 条仍然可用");
    }

    /** 在已授权的目录里建文件，同名自动加 -2、-3。 */
    private boolean mediaStoreAvailable() {
        return Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q;
    }

    /** 没有目录授权时兜底写进「下载/PDG2PDF」，避免每次都要重选目录。 */
    private Uri createInDownloads(String baseName, String fileName) throws IllegalIOException {
        ContentValues values = new ContentValues();
        values.put(MediaStore.Downloads.DISPLAY_NAME, fileName);
        values.put(MediaStore.Downloads.MIME_TYPE, "application/pdf");
        values.put(MediaStore.Downloads.RELATIVE_PATH, "Download/PDG2PDF");
        values.put(MediaStore.Downloads.IS_PENDING, 1);
        Uri target;
        try {
            target = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        } catch (Exception error) {
            throw new IllegalIOException("无法在下载目录里创建文件：" + error.getMessage());
        }
        if (target == null) {
            throw new IllegalIOException("无法在下载目录里创建文件");
        }
        return target;
    }

    private Uri createTargetDocument(String baseName) throws IllegalIOException {
        if (outputTreeUri == null) {
            if (!mediaStoreAvailable()) {
                throw new IllegalIOException("请选择导出目录");
            }
            return createInDownloads(baseName, baseName + ".pdf");
        }
        String treeId = DocumentsContract.getTreeDocumentId(outputTreeUri);
        Uri parent = DocumentsContract.buildDocumentUriUsingTree(outputTreeUri, treeId);
        String name = baseName + ".pdf";
        Set<String> existing = new HashSet<>();
        try {
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(outputTreeUri, treeId);
            try (Cursor cursor = getContentResolver().query(children,
                    new String[]{DocumentsContract.Document.COLUMN_DISPLAY_NAME}, null, null, null)) {
                while (cursor != null && cursor.moveToNext()) {
                    String child = cursor.getString(0);
                    if (child != null) {
                        existing.add(child);
                    }
                }
            }
        } catch (Exception ignored) {
        }
        int index = 2;
        while (existing.contains(name)) {
            name = baseName + "-" + index + ".pdf";
            index++;
        }
        try {
            return DocumentsContract.createDocument(getContentResolver(), parent, "application/pdf", name);
        } catch (Exception error) {
            throw new IllegalIOException("无法在导出目录里创建文件：" + error.getMessage());
        }
    }

    private String queryDisplayName(Uri uri) {
        try (Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (index >= 0) {
                    String name = cursor.getString(index);
                    if (name != null && !name.isEmpty()) {
                        return name;
                    }
                }
            }
        } catch (Exception ignored) {
        }
        String last = uri.getLastPathSegment();
        return last == null ? "book" : last;
    }

    private int countLines(Uri uri) {
        int count = 0;
        try (InputStream input = getContentResolver().openInputStream(uri);
             BufferedReader reader = new BufferedReader(new InputStreamReader(input, "UTF-8"))) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (!line.trim().isEmpty()) {
                    count++;
                }
            }
        } catch (Exception error) {
            Log.w(TAG, "读取密码表失败", error);
        }
        return count;
    }

    private String stripSuffix(String name) {
        int dot = name.lastIndexOf('.');
        return dot > 0 ? name.substring(0, dot) : name;
    }

    private void startConversion() {
        if (busy || sourceUri == null || (outputTreeUri == null && !mediaStoreAvailable())) {
            return;
        }
        busy = true;
        updateStartButton();
        tvLog.setText("");
        progress.setVisibility(View.VISIBLE);
        progress.setProgress(0);
        tvStatus.setText("准备中…");
        startConvertService();
        acquireWakeLock();

        final Uri srcUri = sourceUri;
        final int kind = sourceKind;
        final Uri passwordSrc = passwordUri;
        final String title = stripSuffix(sourceName);
        final File stateFile = new File(getCacheDir(), "progress.txt");
        final File cache = getCacheDir();

        new Thread(() -> {
            // 息屏/切后台时，普通线程会被调度器压到小核并按 nice 0 公平排队，
            // 提到前台优先级后与前台进程同档，实测能明显减少熄屏后的降速
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_FOREGROUND);
            if (kind == 2) {
                List<ZipItem> zips = listZipDocuments(srcUri, prefs.getBoolean(SettingsActivity.KEY_RECURSIVE, false));
                if (!zips.isEmpty()) {
                    runBatch(zips, passwordSrc, cache, stateFile);
                    return;
                }
            }
            File source = null;
            File outputFile = new File(cache, "output.pdf");
            File passwordFile = null;
            long prepareMs = 0;
            long convertMs = 0;
            long saveMs = 0;
            long sourceSize = 0;
            String phase = "prepare";
            final long totalStart = System.currentTimeMillis();
            final JSONObject logContext = DiagnosticLog.context();
            DiagnosticLog.put(logContext, "source_kind", sourceKindLabel(kind));
            DiagnosticLog.put(logContext, "output_target", outputTreeUri == null ? "media_store_downloads" : "saf_tree");
            DiagnosticLog.put(logContext, "options", conversionOptionsJson(passwordUri != null));
            if (stateFile.exists() && !stateFile.delete()) {
                Log.w(TAG, "旧进度文件删除失败");
            }
            try {
                long prepareStart = System.currentTimeMillis();
                runOnUiThread(() -> tvStatus.setText(kind == 2 ? "正在检查文件夹里的压缩包…" : "正在打开书源…"));
                if (kind == 1 || kind == 3) {
                    source = openSeekableSource(srcUri);
                    if (source == null) {
                        runOnUiThread(() -> tvStatus.setText("该网盘不支持直接读取，正在复制…"));
                        if (kind == 1) {
                            source = new File(cache, "input.zip");
                            deleteTree(source);
                copyUriToFile(srcUri, source);
                        } else {
                            source = new File(cache, "input" + suffixOf(sourceName));
                            deleteTree(source);
                            copyUriToFile(srcUri, source);
                        }
                    }
                } else {
                    source = new File(cache, "bookdir");
                    deleteTree(source);
                    if (!source.mkdirs()) {
                        throw new IllegalIOException("无法创建缓存目录");
                    }
                    int copied = copyTree(srcUri, source);
                    if (copied == 0) {
                        throw new IllegalIOException("文件夹里没有找到可用的页面文件"
                                + (scanReport.isEmpty() ? "" : "\n" + scanReport));
                    }
                }
                if (passwordSrc != null) {
                    passwordFile = new File(cache, "passwords.txt");
                    copyUriToFile(passwordSrc, passwordFile);
                }

                prepareMs = System.currentTimeMillis() - prepareStart;
                sourceSize = source != null && source.isFile() ? source.length() : 0;
                phase = "convert";
                long convertStart = System.currentTimeMillis();
                runOnUiThread(() -> tvStatus.setText("正在解码页面…"));
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(getApplicationContext()));
                }
                PyObject bridge = Python.getInstance().getModule("bridge");
                try {
                    // 直接给出 nativeLibraryDir 里的绝对路径，避免 ctypes 只按 "libxxx.so" 撞 dlopen 搜索路径而静默回退纯 Python
                    bridge.callAttr("set_native_library",
                            getApplicationInfo().nativeLibraryDir + "/libpdg57f10.so");
                } catch (Throwable error) {
                    Log.w(TAG, "原生库路径注入失败，将使用纯 Python 解码", error);
                }
                PyObject result = bridge.callAttr("convert",
                        source.getAbsolutePath(),
                        outputFile.getAbsolutePath(),
                        stateFile.getAbsolutePath(),
                        title,
                        passwordFile == null ? "" : passwordFile.getAbsolutePath(),
                        manualPassword,
                        prefs.getBoolean(SettingsActivity.KEY_FAST_PASSWORD, false),
                        (prefs.getBoolean(SettingsActivity.KEY_AUTO_BOOKMARKS, true) ? 1 : 0));

                convertMs = System.currentTimeMillis() - convertStart;
                final long engineMs = System.currentTimeMillis() - prepareStart - prepareMs;
                String jsonResult = result == null ? "{}" : result.toString();
                phase = "save";
                long saveStart = System.currentTimeMillis();
                runOnUiThread(() -> tvStatus.setText("正在写入 PDF…"));
                final String baseName = safeFileName(outputBaseName(jsonResult, title));
                Uri dstUri = createTargetDocument(baseName);
                lastOutputUri = dstUri;
                copyFileToUri(outputFile, dstUri);
                saveMs = System.currentTimeMillis() - saveStart;
                phase = "done";
                if (outputTreeUri == null && mediaStoreAvailable()) {
                    ContentValues done = new ContentValues();
                    done.put(MediaStore.Downloads.IS_PENDING, 0);
                    try {
                        getContentResolver().update(dstUri, done, null, null);
                    } catch (Exception ignored) {
                    }
                }
                final String savedName = baseName + ".pdf";
                final String folderLabel = outputTreeUri == null ? "下载/PDG2PDF" : outputTreeName;
                String json = jsonResult;
                if (deleteSourceEnabled()) {
                    deleteSourceDocument(srcUri, title);
                }
                final long prepareFinal = prepareMs;
                DiagnosticLog.put(logContext, "phase", phase);
                DiagnosticLog.put(logContext, "source_size_bytes", sourceSize);
                DiagnosticLog.put(logContext, "output_size_bytes", outputFile.length());
                DiagnosticLog.put(logContext, "prepare_ms", prepareMs);
                DiagnosticLog.put(logContext, "convert_ms", convertMs);
                DiagnosticLog.put(logContext, "save_ms", saveMs);
                DiagnosticLog.put(logContext, "total_java_ms", System.currentTimeMillis() - totalStart);
                appendLog(DiagnosticLog.conversionRecord(baseName, json, "ok", "", null, logContext));
                runOnUiThread(() -> finishSuccess(json, prepareFinal, engineMs, savedName, folderLabel));
            } catch (Throwable error) {
                Log.e(TAG, "转换失败", error);
                String message = error.getMessage();
                if (message == null || message.isEmpty()) {
                    message = error.toString();
                }
                final String shown = message;
                DiagnosticLog.put(logContext, "phase", phase);
                DiagnosticLog.put(logContext, "source_size_bytes", sourceSize);
                DiagnosticLog.put(logContext, "output_size_bytes", outputFile != null && outputFile.exists() ? outputFile.length() : 0);
                DiagnosticLog.put(logContext, "prepare_ms", prepareMs);
                DiagnosticLog.put(logContext, "convert_ms", convertMs);
                DiagnosticLog.put(logContext, "save_ms", saveMs);
                DiagnosticLog.put(logContext, "total_java_ms", System.currentTimeMillis() - totalStart);
                appendLog(DiagnosticLog.conversionRecord(title, "{}", "fail", shown, error, logContext));
                runOnUiThread(() -> finishFailure(shown));
            } finally {
                closeSourceFd();
                releaseWakeLock();
                stopConvertService();
            }
        }).start();

        pollProgress(stateFile);
    }

    // ===== 后台能力：前台服务 + 唤醒锁 =====

    private void startConvertService() {
        try {
            Intent intent = new Intent(this, ConvertService.class);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(intent);
            } else {
                startService(intent);
            }
        } catch (Throwable error) {
            Log.w(TAG, "前台服务启动失败（不影响转换，只是切后台更容易被冻结）", error);
        }
    }

    private void stopConvertService() {
        try {
            stopService(new Intent(this, ConvertService.class));
        } catch (Throwable ignored) {
        }
    }

    private void acquireWakeLock() {
        try {
            if (wakeLock == null) {
                PowerManager power = (PowerManager) getSystemService(POWER_SERVICE);
                wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "pdg2pdf:convert");
                wakeLock.setReferenceCounted(false);
            }
            // 批量转换可能连跑几小时，锁给足 6 小时，结束即释放
            wakeLock.acquire(6L * 60 * 60 * 1000);
        } catch (Throwable error) {
            Log.w(TAG, "唤醒锁获取失败", error);
        }
    }

    private void releaseWakeLock() {
        try {
            if (wakeLock != null && wakeLock.isHeld()) {
                wakeLock.release();
            }
        } catch (Throwable ignored) {
        }
    }

    private void requestNotificationPermission() {
        if (Build.VERSION.SDK_INT < 33) {
            return;
        }
        try {
            if (checkSelfPermission("android.permission.POST_NOTIFICATIONS") != 0) {
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 99);
            }
        } catch (Throwable ignored) {
        }
    }

    private PyObject ensureBridge() {
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(getApplicationContext()));
        }
        PyObject bridge = Python.getInstance().getModule("bridge");
        try {
            bridge.callAttr("set_native_library",
                    getApplicationInfo().nativeLibraryDir + "/libpdg57f10.so");
        } catch (Throwable error) {
            Log.w(TAG, "原生库路径注入失败", error);
        }
        return bridge;
    }

    // ===== 文件夹批量模式：把这个文件夹下的压缩包一本一本转 =====

    private static class ZipItem {
        final Uri uri;
        final String name;

        ZipItem(Uri uri, String name) {
            this.uri = uri;
            this.name = name;
        }
    }

    private List<ZipItem> listZipDocuments(Uri treeUri, boolean recursive) {
        List<ZipItem> result = new ArrayList<>();
        scanTruncated = false;
        if (recursive) {
            runOnUiThread(() -> tvStatus.setText("正在扫描子文件夹…"));
        }
        ScanGuard guard = new ScanGuard(MAX_SCAN_ENTRIES);
        collectZipDocuments(treeUri, treeUri, 0, recursive, result, guard);
        Collections.sort(result, (left, right) -> left.name.compareToIgnoreCase(right.name));
        scanReport = "扫描 " + guard.visited().size() + " 个目录 / " + guard.entries() + " 条，"
                + "命中 " + result.size() + " 个压缩包"
                + (recursive ? "（含子文件夹）" : "（只看当前一层）")
                + (guard.isTruncated() ? "，已达上限 " + MAX_SCAN_ENTRIES + " 条" : "");
        appendLog(logLine("文件夹扫描", 0, 0, "", guard.isTruncated() ? "warn" : "scan", scanReport));
        return result;
    }

    /** 深度上限 25 层；真正兜底的是条目预算，防止误选存储根目录时扫穿整张卡。 */
    private static final int MAX_SCAN_ENTRIES = 50000;

    /** 最近一次文件夹扫描的统计，失败时会拼进提示，方便判断是没扫到还是根本没进去。 */
    private volatile String scanReport = "";

    /** 扫描被预算截断时为真，批量开始前给用户一句提示。 */
    private volatile boolean scanTruncated = false;

    /** 按 SAF 逐层下钻；已访问的目录 id 去重，避免 MTP/网盘上的环状引用递归不收敛。 */
    private void collectZipDocuments(Uri treeUri, Uri dirUri, int depth, boolean recursive,
                                     List<ZipItem> result, ScanGuard guard) {
        try {
            // 注意：不能用 DocumentsContract.isTreeUri 判断——它对 tree 作用域下的 document uri
            // 也返回 true，会把子目录误判成根目录，递归只扫第一层。
            String dirId = dirIdOf(dirUri);
            if (!guard.enterDir(dirId, depth)) {
                return;
            }
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, dirId);
            String[] projection = new String[]{
                    DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                    DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                    DocumentsContract.Document.COLUMN_MIME_TYPE
            };
            try (Cursor cursor = getContentResolver().query(children, projection, null, null, null)) {
                while (cursor != null && cursor.moveToNext()) {
                    if (!guard.takeEntry()) {
                        scanTruncated = true;
                        return;
                    }
                    String id = cursor.getString(0);
                    String name = cursor.getString(1);
                    String mime = cursor.getString(2);
                    if (name == null || id == null) {
                        continue;
                    }
                    Uri doc = DocumentsContract.buildDocumentUriUsingTree(treeUri, id);
                    String lowerMime = mime == null ? "" : mime.toLowerCase(java.util.Locale.ROOT);
                    boolean looksDir = DocumentsContract.Document.MIME_TYPE_DIR.equals(lowerMime)
                            || lowerMime.contains("directory")
                            || lowerMime.equals("inode/directory")
                            || (lowerMime.isEmpty() && recursive);
                    if (looksDir) {
                        if (recursive) {
                            collectZipDocuments(treeUri, doc, depth + 1, true, result, guard);
                        }
                        continue;
                    }
                    String lower = name.toLowerCase(java.util.Locale.ROOT);
                    if (lower.endsWith(".zip") || lower.endsWith(".uvz") || lower.endsWith(".cbz")) {
                        result.add(new ZipItem(doc, name));
                    }
                }
            }
        } catch (Throwable error) {
            Log.w(TAG, "扫描文件夹里的压缩包失败（深度 " + depth + "）", error);
        }
    }

    /** 取当前目录的 documentId：纯 tree uri 用 treeId，tree 作用域 document uri 用 docId。 */
    private String dirIdOf(Uri uri) {
        String treeId = null;
        String docId = null;
        try {
            treeId = DocumentsContract.getTreeDocumentId(uri);
        } catch (Exception ignored) {
        }
        try {
            docId = DocumentsContract.getDocumentId(uri);
        } catch (Exception ignored) {
        }
        return DocumentIds.resolve(uri.getPathSegments(), treeId, docId);
    }

    private void runBatch(List<ZipItem> zips, Uri passwordSrc, File cache, File stateFile) {
        int total = zips.size();
        batchLabel = "共 " + total + " 本";
        final int count = total;
        runOnUiThread(() -> {
            progress.setMax(count);
            progress.setProgress(0);
            tvStatus.setText(scanTruncated
                    ? "批量模式 · 共 " + count + " 本（已达扫描上限 " + MAX_SCAN_ENTRIES + " 条，未扫完）"
                    : "批量模式 · 共 " + count + " 本压缩包");
            ConvertService.update(this, "批量转换 · 共 " + count + " 本");
        });

        File passwordFile = null;
        if (passwordSrc != null) {
            try {
                passwordFile = new File(cache, "passwords.txt");
                copyUriToFile(passwordSrc, passwordFile);
            } catch (Exception error) {
                Log.w(TAG, "密码表复制失败", error);
                passwordFile = null;
            }
        }

        PyObject bridge = ensureBridge();
        List<String> done = new ArrayList<>();
        List<String> failed = new ArrayList<>();
        int totalPages = 0;
        double totalSeconds = 0;
        String engine = "";

        for (int i = 0; i < total; i++) {
            ZipItem item = zips.get(i);
            String title = stripSuffix(item.name);
            batchLabel = "第 " + (i + 1) + "/" + total + " 本";
            final String label = batchLabel;
            final String shownTitle = title;
            final int indexNow = i;
            runOnUiThread(() -> {
                progress.setMax(count);
                progress.setProgress(indexNow);
                tvStatus.setText(label + " · " + shownTitle);
                ConvertService.update(this, label + " · " + shownTitle);
            });

            File outputFile = new File(cache, "batch-" + i + ".pdf");
            if (stateFile.exists() && !stateFile.delete()) {
                Log.w(TAG, "旧进度文件删除失败");
            }
            String phase = "prepare";
            long itemStart = System.currentTimeMillis();
            long prepareMs = 0;
            long convertMs = 0;
            long saveMs = 0;
            long sourceSize = 0;
            final JSONObject batchContext = DiagnosticLog.context();
            DiagnosticLog.put(batchContext, "source_kind", "archive_batch");
            DiagnosticLog.put(batchContext, "output_target", outputTreeUri == null ? "media_store_downloads" : "saf_tree");
            DiagnosticLog.put(batchContext, "batch_index", i);
            DiagnosticLog.put(batchContext, "batch_total", total);
            DiagnosticLog.put(batchContext, "options", conversionOptionsJson(passwordFile != null));
            try {
                long prepareStart = System.currentTimeMillis();
                File source = openSeekableSource(item.uri);
                if (source == null) {
                    source = new File(cache, "input.zip");
                    deleteTree(source);
                    copyUriToFile(item.uri, source);
                }
                prepareMs = System.currentTimeMillis() - prepareStart;
                sourceSize = source.isFile() ? source.length() : 0;
                phase = "convert";
                long convertStart = System.currentTimeMillis();
                PyObject result = bridge.callAttr("convert",
                        source.getAbsolutePath(),
                        outputFile.getAbsolutePath(),
                        stateFile.getAbsolutePath(),
                        title,
                        passwordFile == null ? "" : passwordFile.getAbsolutePath(),
                        manualPassword,
                        prefs.getBoolean(SettingsActivity.KEY_FAST_PASSWORD, false),
                        (prefs.getBoolean(SettingsActivity.KEY_AUTO_BOOKMARKS, true) ? 1 : 0));
                convertMs = System.currentTimeMillis() - convertStart;
                String json = result == null ? "{}" : result.toString();
                int pages = parseInt(json, "page_count");
                double seconds = parseDouble(json, "seconds");
                String eng = parseString(json, "engine");
                if (!eng.isEmpty()) {
                    engine = eng;
                }
                phase = "save";
                long saveStart = System.currentTimeMillis();
                String baseName = safeFileName(outputBaseName(json, title));
                Uri dstUri = createTargetDocument(baseName);
                lastOutputUri = dstUri;
                copyFileToUri(outputFile, dstUri);
                saveMs = System.currentTimeMillis() - saveStart;
                phase = "done";
                if (outputTreeUri == null && mediaStoreAvailable()) {
                    ContentValues doneValues = new ContentValues();
                    doneValues.put(MediaStore.Downloads.IS_PENDING, 0);
                    try {
                        getContentResolver().update(dstUri, doneValues, null, null);
                    } catch (Exception ignored) {
                    }
                }
                done.add(shownTitle + "（" + pages + " 页）");
                totalPages += pages;
                totalSeconds += seconds;
                DiagnosticLog.put(batchContext, "phase", phase);
                DiagnosticLog.put(batchContext, "source_size_bytes", sourceSize);
                DiagnosticLog.put(batchContext, "output_size_bytes", outputFile.length());
                DiagnosticLog.put(batchContext, "prepare_ms", prepareMs);
                DiagnosticLog.put(batchContext, "convert_ms", convertMs);
                DiagnosticLog.put(batchContext, "save_ms", saveMs);
                DiagnosticLog.put(batchContext, "total_java_ms", System.currentTimeMillis() - itemStart);
                appendLog(DiagnosticLog.conversionRecord(shownTitle, json, "ok", "", null, batchContext));
                Log.i(TAG, "批量完成 " + shownTitle + " " + pages + " 页 " + seconds + "s");
                if (deleteSourceEnabled()) {
                    deleteSourceDocument(item.uri, shownTitle);
                }
            } catch (Throwable error) {
                Log.e(TAG, "批量转换失败：" + title, error);
                String message = error.getMessage();
                if (message == null || message.isEmpty()) {
                    message = error.toString();
                }
                failed.add(shownTitle + "：" + message);
                DiagnosticLog.put(batchContext, "phase", phase);
                DiagnosticLog.put(batchContext, "source_size_bytes", sourceSize);
                DiagnosticLog.put(batchContext, "output_size_bytes", outputFile.exists() ? outputFile.length() : 0);
                DiagnosticLog.put(batchContext, "prepare_ms", prepareMs);
                DiagnosticLog.put(batchContext, "convert_ms", convertMs);
                DiagnosticLog.put(batchContext, "save_ms", saveMs);
                DiagnosticLog.put(batchContext, "total_java_ms", System.currentTimeMillis() - itemStart);
                appendLog(DiagnosticLog.conversionRecord(shownTitle, "{}", "fail", message, error, batchContext));
            } finally {
                closeSourceFd();
                outputFile.delete();
            }
        }

        batchLabel = null;
        final int pagesFinal = totalPages;
        final double secondsFinal = totalSeconds;
        final String engineFinal = engine;
        final List<String> doneFinal = done;
        final List<String> failedFinal = failed;
        if (!failed.isEmpty() && prefs.getBoolean(SettingsActivity.KEY_FAILURE_LIST, true)) {
            String stamp = new java.text.SimpleDateFormat("yyyyMMdd-HHmm",
                    java.util.Locale.US).format(new java.util.Date());
            writeTextToOutputDir("失败清单_" + stamp, String.join("\n", failed));
        }
        runOnUiThread(() -> finishBatch(count, pagesFinal, secondsFinal, engineFinal, doneFinal, failedFinal));
    }

    private void finishBatch(int total, int pages, double seconds, String engine,
                             List<String> done, List<String> failed) {
        busy = false;
        updateStartButton();
        releaseWakeLock();
        stopConvertService();
        progress.setProgress(progress.getMax());
        String engineLabel = "c".equals(engine) ? "C 原生" : "纯 Python";
        tvStatus.setText("批量完成 · 成功 " + done.size() + "/" + total + " 本 · 共 " + pages
                + " 页 · 引擎 " + engineLabel);
        StringBuilder message = new StringBuilder();
        message.append("成功 ").append(done.size()).append(" 本，失败 ").append(failed.size())
                .append(" 本，共 ").append(pages).append(" 页 · 纯转换耗时 ")
                .append(String.format(java.util.Locale.US, "%.1f", seconds)).append(" 秒。");
        if (!failed.isEmpty()) {
            message.append("\n\n失败清单：\n");
            for (String item : failed) {
                message.append("· ").append(item).append('\n');
            }
        }
        String folderLabel = outputTreeUri == null ? "下载/PDG2PDF" : outputTreeName;
        message.append("\n保存位置：").append(folderLabel);
        tvLog.setText(failed.isEmpty() ? "全部转换成功" : "有 " + failed.size() + " 本失败，见上方清单");
        showSheet(failed.isEmpty() ? "批量转换完成" : "批量转换完成（有失败）",
                message.toString(), "打开 PDF", this::openOutput, "关闭", null, false, null, null);
    }

    /** 侧边抽屉：左侧滑入，命中区域之外的整块画面点击即关。 */
    private void showDrawer() {
        final Dialog dialog = new Dialog(this, R.style.DrawerTheme);
        dialog.setContentView(R.layout.dialog_drawer);
        dialog.setCanceledOnTouchOutside(true);
        final android.view.View panel = dialog.findViewById(R.id.drawer_panel);

        Window window = dialog.getWindow();
        if (window != null) {
            window.setGravity(Gravity.START);
            window.setLayout(WindowManager.LayoutParams.MATCH_PARENT,
                    WindowManager.LayoutParams.MATCH_PARENT);
            window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(
                    android.graphics.Color.TRANSPARENT));
            window.setDimAmount(0.35f);
            window.setFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND,
                    WindowManager.LayoutParams.FLAG_DIM_BEHIND);
        }

        // 面板宽度按屏宽算，右侧留出可点击的关闭区
        final int screenWidth = getResources().getDisplayMetrics().widthPixels;
        final int panelWidth = Math.min((int) dp(300), (int) (screenWidth * 0.78f));
        if (panel != null) {
            android.view.ViewGroup.LayoutParams params = panel.getLayoutParams();
            params.width = panelWidth;
            panel.setLayoutParams(params);
            panel.setOnClickListener(v -> {
                // 吃掉面板内空白点击，避免误关
            });
            // 状态栏 / 导航栏内边距，避免标题顶到状态栏里
            final int baseTop = panel.getPaddingTop();
            final int baseBottom = panel.getPaddingBottom();
            panel.setOnApplyWindowInsetsListener((view, insets) -> {
                view.setPadding(view.getPaddingLeft(), baseTop + insets.getSystemWindowInsetTop(),
                        view.getPaddingRight(), baseBottom + insets.getSystemWindowInsetBottom());
                return insets;
            });
            panel.requestApplyInsets();
        }
        android.view.View root = dialog.findViewById(R.id.drawer_root);
        if (root != null) {
            root.setOnClickListener(v -> dialog.dismiss());
            root.setOnTouchListener((v, event) -> {
                // 面板外的手指落在 root 上：按下即关，跟原生抽屉一致
                if (event.getActionMasked() == MotionEvent.ACTION_DOWN
                        && event.getX() > panelWidth) {
                    dialog.dismiss();
                    return true;
                }
                return false;
            });
        }

        TextView version = dialog.findViewById(R.id.drawer_version);
        if (version != null) {
            String hint = pendingUpdate == null
                    ? "v" + currentVersionName() + " · 作者 小小随风"
                    : "v" + currentVersionName() + " · 有新版本 " + pendingUpdate.latest + "，点这里看日志";
            version.setText(hint);
            if (pendingUpdate != null) {
                version.setTextColor(0xFF2E63DC);
                version.setOnClickListener(v -> {
                    dialog.dismiss();
                    showUpdateSheet(pendingUpdate);
                });
            }
        }
        View badge = dialog.findViewById(R.id.badge_update);
        if (badge != null) {
            badge.setVisibility(pendingUpdate == null ? View.GONE : View.VISIBLE);
        }
        dialog.findViewById(R.id.menu_settings).setOnClickListener(v -> {
            dialog.dismiss();
            startActivity(new Intent(this, SettingsActivity.class));
        });
        dialog.findViewById(R.id.menu_guide).setOnClickListener(v -> {
            dialog.dismiss();
            startActivity(new Intent(this, GuideActivity.class)
                    .putExtra(GuideActivity.EXTRA_PAGE, GuideActivity.PAGE_GUIDE));
        });
        dialog.findViewById(R.id.menu_faq).setOnClickListener(v -> {
            dialog.dismiss();
            startActivity(new Intent(this, GuideActivity.class)
                    .putExtra(GuideActivity.EXTRA_PAGE, GuideActivity.PAGE_FAQ));
        });
        dialog.findViewById(R.id.menu_update).setOnClickListener(v -> {
            dialog.dismiss();
            if (pendingUpdate != null) {
                showUpdateSheet(pendingUpdate);
            } else {
                manualCheckUpdate();
            }
        });
        dialog.findViewById(R.id.menu_about).setOnClickListener(v -> {
            dialog.dismiss();
            startActivity(new Intent(this, AboutActivity.class));
        });
        dialog.findViewById(R.id.menu_repo).setOnClickListener(v -> {
            dialog.dismiss();
            openUrl(this, REPO_URL);
        });
        dialog.findViewById(R.id.menu_export_log).setOnClickListener(v -> {
            dialog.dismiss();
            startActivity(new Intent(this, LogViewerActivity.class));
        });
        dialog.show();
        if (panel != null) {
            panel.setTranslationX(-panelWidth);
            panel.animate().translationX(0f).setDuration(200).start();
        }
    }

    // ===== 左边缘右滑打开抽屉，关闭靠点击画面空白处 =====

    private float edgeDownX = -1f;
    private float edgeDownY = -1f;

    private float dp(float value) {
        return value * getResources().getDisplayMetrics().density;
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                edgeDownX = event.getX();
                edgeDownY = event.getY();
                break;
            case MotionEvent.ACTION_MOVE:
                if (edgeDownX >= 0 && edgeDownX < dp(26)
                        && event.getX() - edgeDownX > dp(90)
                        && Math.abs(event.getY() - edgeDownY) < dp(70)) {
                    edgeDownX = -1f;
                    showDrawer();
                    return true;
                }
                break;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                edgeDownX = -1f;
                break;
            default:
                break;
        }
        return super.dispatchTouchEvent(event);
    }

    // ===== 转换后删除原文件 =====

    private boolean deleteSourceEnabled() {
        return prefs.getBoolean(SettingsActivity.KEY_DELETE_SOURCE, false);
    }

    /** 只删单个文档（压缩包/单个 pdg），目录不动——删树不可逆，不给它一键开关。 */
    private void deleteSourceDocument(Uri uri, String label) {
        if (uri == null) {
            return;
        }
        try {
            boolean deleted = DocumentsContract.deleteDocument(getContentResolver(), uri);
            if (!deleted) {
                appendLog(logLine(label, 0, 0, "", "warn", "原文件删除被拒绝（可能只有只读权限）"));
            }
        } catch (Throwable error) {
            String message = error.getMessage() == null ? error.toString() : error.getMessage();
            appendLog(logLine(label, 0, 0, "", "warn", "原文件删除失败：" + message));
            Log.w(TAG, "删除原文件失败", error);
        }
    }

    // ===== 输出文件名规则 =====

    private String outputBaseName(String json, String fallback) {
        String mode = prefs.getString(SettingsActivity.KEY_NAME_MODE, "zip");
        if (!"zip".equals(mode) && !"custom".equals(mode)) {
            // 1.21.3 起「智能取名」已下线：没进过设置页的老用户这里也兜一次，避免落到模板分支
            mode = "zip";
            prefs.edit().putString(SettingsActivity.KEY_NAME_MODE, mode).apply();
        }
        Map<String, String> meta = new HashMap<>();
        int pages = 0;
        String innerTitle = "";
        String bookTitle = "";
        try {
            JSONObject root = new JSONObject(json);
            pages = root.optInt("page_count", 0);
            // 包内唯一顶层目录名（用户视角的「解压后的文件夹名」）优先当书名
            innerTitle = root.optString("inner_title", "");
            bookTitle = root.optString("book_title", "");
            JSONObject obj = root.optJSONObject("meta");
            if (obj != null) {
                for (java.util.Iterator<String> it = obj.keys(); it.hasNext(); ) {
                    String key = it.next();
                    meta.put(key, obj.optString(key, ""));
                }
            }
        } catch (Exception ignored) {
        }
        if (bookTitle.isEmpty()) {
            bookTitle = meta.containsKey("书名") ? meta.get("书名") : "";
        }
        if (innerTitle.isEmpty() && meta.containsKey("book_title")) {
            innerTitle = meta.get("book_title");
        }
        // 包名 / 包内目录名 / bookinfo 书名，三选一，全都不可信时退回包名（见 NameRules.pickName）
        String best = NameRules.pickName(fallback, innerTitle, bookTitle);
        if ("zip".equals(mode)) {
            return best;
        }
        if (meta.containsKey("title") && !meta.get("title").isEmpty()) {
            meta.put("title", NameRules.sanitize(meta.get("title")));
        }
        return NameRules.render(mode, prefs.getString(SettingsActivity.KEY_NAME_TEMPLATE, NameRules.KEY_TEMPLATE),
                meta, pages, best);
    }

    // ===== 转换日志 =====

    private String sourceKindLabel(int kind) {
        if (kind == 1) return "archive";
        if (kind == 2) return "folder_or_batch";
        if (kind == 3) return "single_file";
        return "unknown";
    }

    private JSONObject conversionOptionsJson(boolean hasPasswordFile) {
        JSONObject options = DiagnosticLog.context();
        DiagnosticLog.put(options, "fast_password",
                prefs.getBoolean(SettingsActivity.KEY_FAST_PASSWORD, false));
        DiagnosticLog.put(options, "auto_bookmarks",
                prefs.getBoolean(SettingsActivity.KEY_AUTO_BOOKMARKS, true));
        DiagnosticLog.put(options, "recursive",
                prefs.getBoolean(SettingsActivity.KEY_RECURSIVE, false));
        DiagnosticLog.put(options, "delete_source",
                deleteSourceEnabled());
        DiagnosticLog.put(options, "failure_list",
                prefs.getBoolean(SettingsActivity.KEY_FAILURE_LIST, true));
        DiagnosticLog.put(options, "write_log",
                prefs.getBoolean(SettingsActivity.KEY_WRITE_LOG, true));
        DiagnosticLog.put(options, "password_file", hasPasswordFile);
        DiagnosticLog.put(options, "manual_password",
                manualPassword != null && !manualPassword.isEmpty());
        return options;
    }

    private void appendLog(String entry) {
        if (!prefs.getBoolean(SettingsActivity.KEY_WRITE_LOG, true)) {
            return;
        }
        try {
            File file = new File(getFilesDir(), LOG_FILE);
            // DiagnosticLog 已保证一条记录是一个无裸换行的 JSON 对象；这里不能再替换转义后的 \n。
            String line = entry + "\n";
            String old = "";
            if (file.exists()) {
                old = new String(readAllBytes(file), "UTF-8");
            }
            String merged = old + line;
            String[] lines = merged.split("\n");
            if (lines.length > LOG_KEEP) {
                StringBuilder tail = new StringBuilder();
                for (int i = lines.length - LOG_KEEP; i < lines.length; i++) {
                    tail.append(lines[i]).append('\n');
                }
                merged = tail.toString();
            }
            try (FileOutputStream output = new FileOutputStream(file)) {
                output.write(merged.getBytes("UTF-8"));
            }
        } catch (Exception ignored) {
        }
    }

    private byte[] readAllBytes(File file) throws Exception {
        java.io.ByteArrayOutputStream buffer = new java.io.ByteArrayOutputStream();
        try (FileInputStream input = new FileInputStream(file)) {
            byte[] chunk = new byte[8192];
            int read;
            while ((read = input.read(chunk)) != -1) {
                buffer.write(chunk, 0, read);
            }
        }
        return buffer.toByteArray();
    }

    private String logLine(String name, int pages, double seconds, String engine, String status, String note) {
        return DiagnosticLog.eventRecord(DiagnosticLog.now(), name, pages, seconds, engine, status, note);
    }

    // ===== 导出目录写文本（失败清单 / 日志）=====

    private void writeTextToOutputDir(String baseName, String content) {
        try {
            Uri target;
            if (outputTreeUri != null) {
                String treeId = DocumentsContract.getTreeDocumentId(outputTreeUri);
                Uri parent = DocumentsContract.buildDocumentUriUsingTree(outputTreeUri, treeId);
                String name = baseName + ".txt";
                target = DocumentsContract.createDocument(getContentResolver(), parent, "text/plain", name);
            } else if (mediaStoreAvailable()) {
                ContentValues values = new ContentValues();
                values.put(MediaStore.Downloads.DISPLAY_NAME, baseName + ".txt");
                values.put(MediaStore.Downloads.MIME_TYPE, "text/plain");
                values.put(MediaStore.Downloads.RELATIVE_PATH, "Download/PDG2PDF");
                values.put(MediaStore.Downloads.IS_PENDING, 1);
                target = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            } else {
                return;
            }
            if (target == null) {
                return;
            }
            try (OutputStream output = getContentResolver().openOutputStream(target)) {
                if (output != null) {
                    output.write(content.getBytes("UTF-8"));
                    output.flush();
                }
            }
            if (outputTreeUri == null && mediaStoreAvailable()) {
                ContentValues done = new ContentValues();
                done.put(MediaStore.Downloads.IS_PENDING, 0);
                getContentResolver().update(target, done, null, null);
            }
        } catch (Exception error) {
            Log.w(TAG, "写文本文件失败", error);
        }
    }

    private void pollProgress(File stateFile) {
        handler.postDelayed(new Runnable() {
            @Override
            public void run() {
                if (!busy) {
                    return;
                }
                String[] lines = readState(stateFile);
                if (lines.length >= 3) {
                    int current;
                    int total;
                    try {
                        current = Integer.parseInt(lines[0].trim());
                        total = Integer.parseInt(lines[1].trim());
                    } catch (NumberFormatException ignored) {
                        current = 0;
                        total = 0;
                    }
                    String message = lines[2].trim();
                    if (total > 0) {
                        progress.setMax(total);
                        progress.setProgress(Math.min(current, total));
                        String prefix = batchLabel == null ? "" : batchLabel + " · ";
                        tvStatus.setText(prefix + message + "  " + current + "/" + total);
                    } else {
                        tvStatus.setText(message);
                    }
                }
                handler.postDelayed(this, 1000);
            }
        }, 1000);
    }

    private String readText(File file) throws Exception {
        StringBuilder builder = new StringBuilder();
        try (InputStream input = new FileInputStream(file)) {
            byte[] buffer = new byte[4096];
            int read;
            while ((read = input.read(buffer)) != -1) {
                builder.append(new String(buffer, 0, read, "UTF-8"));
            }
        }
        return builder.toString();
    }

    private String[] readState(File file) {
        if (!file.exists()) {
            return new String[0];
        }
        try {
            return readText(file).split("\n");
        } catch (Exception ignored) {
            return new String[0];
        }
    }

    private void finishSuccess(String json, long prepareMs, long engineMs, String savedName, String folder) {
        busy = false;
        updateStartButton();
        progress.setProgress(progress.getMax());
        int pageCount = parseInt(json, "page_count");
        double seconds = parseDouble(json, "seconds");
        int usedPasswords = parseInt(json, "passwords");
        String warnings = parseWarnings(json);
        String engine = parseString(json, "engine");
        String engineLabel = "c".equals(engine) ? "C 原生" : "纯 Python";
        tvStatus.setText("完成 · " + pageCount + " 页 · 准备 " + (prepareMs / 1000.0) + "s · 转换 " + seconds + "s · 引擎 " + engineLabel);
        if (!warnings.isEmpty()) {
            tvLog.setText("跳过的页：\n" + warnings);
        }
        StringBuilder message = new StringBuilder();
        message.append(pageCount).append(" 页已保存。\n准备 ").append(prepareMs / 1000.0)
                .append(" 秒 · 转换 ").append(seconds).append(" 秒。");
        if (usedPasswords > 0) {
            message.append("\n密码表已加载 ").append(usedPasswords).append(" 条。");
        }
        message.append("\n解码引擎：").append(engineLabel);
        if (!"c".equals(engine)) {
            message.append("（原生库没加载成功，页数多时会明显慢）");
        }
        message.append("\n保存为：").append(savedName).append("（").append(folder).append("）");
        String timings = timingLine(json);
        if (!timings.isEmpty()) {
            message.append("\n").append(timings);
        }
        message.append("\n").append(warnings.isEmpty() ? "没有跳过的页。" : "部分页跳过：\n" + warnings);
        showSheet("转换完成", message.toString(), "打开 PDF", this::openOutput, "关闭", null, false, null, null);
    }

    /** 引擎分阶段耗时（秒）。解码/封装/读取是多线程合计，不等于墙钟。 */
    private String timingLine(String json) {
        try {
            JSONObject t = new JSONObject(json).optJSONObject("timings");
            if (t == null) {
                return "";
            }
            return String.format(java.util.Locale.CHINA,
                    "引擎明细：打开 %.2f · 探测 %.2f · 解压读取 %.2f · 解码 %.2f · 封装 %.2f · 合并 %.2f · 写盘 %.2f（秒，后四项为多线程合计）",
                    t.optDouble("open", 0), t.optDouble("probe", 0), t.optDouble("read", 0),
                    t.optDouble("decode", 0), t.optDouble("part", 0),
                    t.optDouble("assemble", 0), t.optDouble("write", 0));
        } catch (Exception error) {
            return "";
        }
    }

    private void finishFailure(String message) {
        busy = false;
        updateStartButton();
        tvStatus.setText("失败：" + message);
        showSheet("转换失败", message, "知道了", null, null, null, false, null, null);
    }

    private void openOutput() {
        if (lastOutputUri == null) {
            return;
        }
        Intent intent = new Intent(Intent.ACTION_VIEW);
        intent.setDataAndType(lastOutputUri, "application/pdf");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(intent);
        } catch (Exception error) {
            showSheet("没有可用的 PDF 阅读器", "文件已保存，你可以用任意阅读器打开它。",
                    "知道了", null, null, null, false, null, null);
        }
    }

    private int parseInt(String json, String key) {
        try {
            return new org.json.JSONObject(json).optInt(key, 0);
        } catch (Exception error) {
            return 0;
        }
    }

    private double parseDouble(String json, String key) {
        try {
            return new org.json.JSONObject(json).optDouble(key, 0);
        } catch (Exception error) {
            return 0;
        }
    }

    private String parseString(String json, String key) {
        try {
            return new org.json.JSONObject(json).optString(key, "");
        } catch (Exception ignored) {
            return "";
        }
    }

    private String parseWarnings(String json) {
        try {
            org.json.JSONArray array = new org.json.JSONObject(json).optJSONArray("warnings");
            if (array == null || array.length() == 0) {
                return "";
            }
            StringBuilder builder = new StringBuilder();
            for (int i = 0; i < array.length(); i++) {
                builder.append("· ").append(array.optString(i)).append('\n');
            }
            return builder.toString().trim();
        } catch (Exception error) {
            return "";
        }
    }

    private String suffixOf(String name) {
        int dot = name.lastIndexOf('.');
        if (dot < 0 || dot == name.length() - 1) {
            return ".pdg";
        }
        return name.substring(dot).toLowerCase();
    }

    /** 直接用 SAF 文件描述符读取（/proc/self/fd/N 在 Python 里可 seek），省掉整包复制。 */
    private File openSeekableSource(Uri uri) {
        try {
            ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(uri, "r");
            if (pfd == null) {
                return null;
            }
            String path = "/proc/self/fd/" + pfd.getFd();
            RandomAccessFile probe = null;
            try {
                probe = new RandomAccessFile(path, "r");
                if (probe.length() <= 0) {
                    pfd.close();
                    return null;
                }
            } catch (Exception error) {
                pfd.close();
                Log.w(TAG, "该提供方不支持随机读取，回退到复制", error);
                return null;
            } finally {
                if (probe != null) {
                    try {
                        probe.close();
                    } catch (IOException ignored) {
                    }
                }
            }
            closeSourceFd();
            sourceFd = pfd;
            return new File(path);
        } catch (Exception error) {
            Log.w(TAG, "打开书源失败", error);
            return null;
        }
    }

    private void closeSourceFd() {
        if (sourceFd != null) {
            try {
                sourceFd.close();
            } catch (IOException ignored) {
            }
            sourceFd = null;
        }
    }

    private void copyUriToFile(Uri uri, File target) throws Exception {
        try (InputStream input = getContentResolver().openInputStream(uri)) {
            if (input == null) {
                throw new IllegalIOException("无法读取所选文件");
            }
            try (OutputStream output = new FileOutputStream(target)) {
                copy(input, output);
            }
        }
    }

    private int copyTree(Uri treeUri, File targetDir) throws Exception {
        String rootId = DocumentsContract.getTreeDocumentId(treeUri);
        List<String> pendingIds = new ArrayList<>();
        List<File> pendingDirs = new ArrayList<>();
        pendingIds.add(rootId);
        pendingDirs.add(targetDir);
        int copied = 0;
        while (!pendingIds.isEmpty()) {
            String docId = pendingIds.remove(0);
            File dir = pendingDirs.remove(0);
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(treeUri, docId);
            try (Cursor cursor = getContentResolver().query(children,
                    new String[]{
                            DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                            DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                            DocumentsContract.Document.COLUMN_MIME_TYPE
                    }, null, null, null)) {
                if (cursor == null) {
                    continue;
                }
                while (cursor.moveToNext()) {
                    String childId = cursor.getString(0);
                    String name = cursor.getString(1);
                    String mime = cursor.getString(2);
                    if (DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                        File sub = new File(dir, name);
                        if (sub.mkdirs() || sub.isDirectory()) {
                            pendingIds.add(childId);
                            pendingDirs.add(sub);
                        }
                        continue;
                    }
                    if (!isPageFile(name)) {
                        continue;
                    }
                    File out = new File(dir, name);
                    Uri fileUri = DocumentsContract.buildDocumentUriUsingTree(treeUri, childId);
                    copyUriToFile(fileUri, out);
                    copied++;
                    if (copied % 20 == 0) {
                        final int shown = copied;
                        runOnUiThread(() -> tvStatus.setText("正在复制文件夹… 已复制 " + shown + " 个文件"));
                    }
                }
            }
        }
        return copied;
    }

    private boolean isPageFile(String name) {
        String lower = name.toLowerCase();
        return lower.endsWith(".pdg") || lower.endsWith(".jpg") || lower.endsWith(".jpeg")
                || lower.endsWith(".png") || lower.endsWith(".bmp") || lower.endsWith(".tif")
                || lower.endsWith(".tiff") || lower.equals("bookinfo.dat") || lower.equals("bookcontents.dat");
    }

    private void deleteTree(File file) {
        if (!file.exists()) {
            return;
        }
        if (file.isDirectory()) {
            File[] children = file.listFiles();
            if (children != null) {
                for (File child : children) {
                    deleteTree(child);
                }
            }
        }
        if (!file.delete()) {
            Log.w(TAG, "无法删除 " + file.getAbsolutePath());
        }
    }

    private void copyFileToUri(File source, Uri target) throws Exception {
        try (OutputStream output = getContentResolver().openOutputStream(target, "w")) {
            if (output == null) {
                throw new IllegalIOException("无法写入所选位置");
            }
            try (InputStream input = new FileInputStream(source)) {
                copy(input, output);
            }
        }
    }

    private void copy(InputStream input, OutputStream output) throws Exception {
        byte[] buffer = new byte[65536];
        int read;
        while ((read = input.read(buffer)) != -1) {
            output.write(buffer, 0, read);
        }
        output.flush();
    }

    private static class IllegalIOException extends Exception {
        IllegalIOException(String message) {
            super(message);
        }
    }
}

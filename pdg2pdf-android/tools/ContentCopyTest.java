import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.List;

/**
 * 应用内文案与当前代码能力的契约测试。
 *
 * 这些检查不验证 UI 美观，但能防止旧版本说明（已下线的智能取名、设置页密码表、
 * 错误的密码变体顺序、错误的 # 注释示例、设置页重复日志入口）再次回流。
 */
public class ContentCopyTest {
    private static int pass = 0;
    private static int fail = 0;

    public static void main(String[] args) throws Exception {
        Path root = locateAndroidRoot();
        Path strings = root.resolve("app/src/main/res/values/strings.xml");
        Path about = root.resolve("app/src/main/java/com/pdg2pdf/android/AboutActivity.java");
        Path guide = root.resolve("app/src/main/assets/guide.html");
        Path faq = root.resolve("app/src/main/assets/faq.html");
        Path settings = root.resolve("app/src/main/res/layout/activity_settings.xml");
        Path drawer = root.resolve("app/src/main/res/layout/dialog_drawer.xml");
        Path mainLayout = root.resolve("app/src/main/res/layout/activity_main.xml");
        Path aboutLayout = root.resolve("app/src/main/res/layout/activity_about.xml");
        Path colors = root.resolve("app/src/main/res/values/colors.xml");
        Path mainActivity = root.resolve("app/src/main/java/com/pdg2pdf/android/MainActivity.java");
        Path passwords = root.resolve("app/src/main/python/pdg2pdf/builtin_passwords.txt");

        String stringsText = read(strings);
        String aboutText = read(about);
        String guideText = read(guide);
        String faqText = read(faq);
        String settingsText = read(settings);
        String drawerText = read(drawer);
        String mainLayoutText = read(mainLayout);
        String aboutLayoutText = read(aboutLayout);
        String colorsText = read(colors);
        String mainText = read(mainActivity);

        long passwordCount;
        try (var lines = Files.lines(passwords, StandardCharsets.UTF_8)) {
            passwordCount = lines.map(String::trim).filter(s -> !s.isEmpty()).count();
        }
        String count = Long.toString(passwordCount);

        check("首页单文件按钮不再写成只支持 PDG",
                stringsText.contains("name=\"pick_single\">单文件<"),
                "pick_single should be 单文件");
        check("首页初始密码文案使用真实条数",
                stringsText.contains("内置 " + count + " 条"),
                "expected builtin count " + count);
        check("首页说明文案已压缩以减少孤字换行",
                stringsText.contains("单个 PDG/图片/PDF")
                        && stringsText.contains("长按可手输")
                        && stringsText.contains("也可自选目录"),
                "home helper copy should stay concise");
        check("首页旧的 6 万模糊密码文案已移除",
                !stringsText.contains("已内置 6 万余条常见密码"),
                "stale password summary remains");

        check("关于页不再宣传已下线的智能书名",
                !aboutText.contains("智能书名"),
                "AboutActivity still mentions 智能书名");
        check("关于页密码条数与密码表一致",
                aboutText.contains(count),
                "AboutActivity should contain " + count);
        check("关于页说明 CBZ 与格式边界",
                aboutText.contains("CBZ") && aboutText.contains("7z/CB7"),
                "format boundary copy missing");
        check("关于页说明日志统一入口",
                aboutText.contains("日志与诊断"),
                "diagnostic entry copy missing");

        check("教程包含独立日志诊断章节",
                guideText.contains("id=\"logs\""),
                "guide logs section missing");
        check("教程密码入口是首页密码卡片而不是设置页",
                guideText.contains("长按首页密码卡片")
                        && guideText.contains("首页第 2 步「密码表（可选）」"),
                "password entry copy is stale");
        check("教程密码编码顺序与 intake 实现一致",
                guideText.contains("UTF-8、GBK、Big5"),
                "password encoding order missing");
        check("教程明确当前不做大小写/书名派生变体",
                guideText.contains("不会额外生成大小写变体")
                        && guideText.contains("不会用书名或 SS 号自动派生密码"),
                "stale password variant claims remain");
        check("教程不再把 # 当作密码表注释示例",
                !guideText.contains("# passwords.txt"),
                "password table # comment example is wrong");
        check("教程不再保留未经验证的固定手机耗时",
                !guideText.contains("287 页的书在手机上大约 1～3 秒"),
                "unverified phone timing remains");
        check("教程不再声称进入日志页会自动补查更新",
                !guideText.contains("进日志页时如果还没有拿到线上信息"),
                "stale update-on-log-view behavior remains");

        check("FAQ 不再笼统否定简单 PDF 输入",
                !faqText.contains("纯文字层的原始 PDF 不需要这个工具")
                        && faqText.contains("简单、未加密"),
                "FAQ PDF support contradiction remains");

        check("设置布局没有重复的日志查看/导出按钮",
                !settingsText.contains("@+id/btn_view_log")
                        && !settingsText.contains("@+id/btn_export_log"),
                "duplicate log buttons remain in settings");
        check("设置保留诊断日志开关",
                settingsText.contains("@+id/sw_write_log")
                        && settingsText.contains("转换诊断日志"),
                "diagnostic log switch missing");
        check("MainActivity 已移除设置页日志导出回调常量",
                !mainText.contains("REQ_EXPORT_LOG"),
                "REQ_EXPORT_LOG still present");
        check("抽屉日志项的无障碍描述正确",
                drawerText.contains("android:contentDescription=\"日志与诊断\""),
                "drawer content description stale");
        check("抽屉不再长期显示冗余关闭提示",
                !drawerText.contains("@+id/menu_hint")
                        && !drawerText.contains("点画面右侧空白处关闭"),
                "drawer close hint should be removed");

        int drawerVersion = drawerText.indexOf("@+id/drawer_version");
        String drawerHeader = drawerVersion > 0 ? drawerText.substring(0, drawerVersion) : drawerText;
        check("抽屉头部图标与首页一样无衬底色块",
                drawerHeader.contains("@drawable/ic_brand_mark")
                        && !drawerHeader.contains("@drawable/logo_tile")
                        && drawerHeader.contains("android:layout_width=\"38dp\"")
                        && drawerHeader.contains("android:layout_height=\"38dp\""),
                "drawer brand icon should match home size and have no tile background");
        check("抽屉标题与首页字号字重一致",
                drawerHeader.contains("android:textSize=\"21sp\"")
                        && drawerHeader.contains("android:fontFamily=\"sans-serif-medium\"")
                        && !drawerHeader.contains("android:textStyle=\"bold\""),
                "drawer title typography should match home");

        int spacerId = mainLayoutText.indexOf("@+id/footer_spacer");
        int copyrightId = mainLayoutText.indexOf("@+id/tv_copyright");
        check("首页版权声明前存在弹性底部间隔",
                spacerId > 0 && copyrightId > spacerId,
                "weighted footer spacer must precede copyright");
        if (spacerId > 0) {
            int spacerEnd = mainLayoutText.indexOf("/>", spacerId);
            String spacerTag = spacerEnd > spacerId
                    ? mainLayoutText.substring(spacerId, spacerEnd) : "";
            check("底部间隔使用 weight 吸收剩余高度",
                    spacerTag.contains("android:layout_height=\"0dp\"")
                            && spacerTag.contains("android:layout_weight=\"1\""),
                    spacerTag);
        }
        if (copyrightId > 0) {
            int copyrightEnd = mainLayoutText.indexOf("/>", copyrightId);
            String copyrightTag = copyrightEnd > copyrightId
                    ? mainLayoutText.substring(copyrightId, copyrightEnd) : "";
            check("版权声明不使用卡片边框背景",
                    !copyrightTag.contains("android:background"),
                    "copyright should be plain footer text, not a bordered card");
        }
        check("首页根布局保留底部安全留白",
                mainLayoutText.contains("android:paddingBottom=\"26dp\""),
                "root bottom padding prevents footer from touching navigation bar");

        int progressId = mainLayoutText.indexOf("@+id/progress");
        if (progressId > 0) {
            int progressEnd = mainLayoutText.indexOf("/>", progressId);
            String progressTag = progressEnd > progressId
                    ? mainLayoutText.substring(progressId, progressEnd) : "";
            check("空闲进度条初始隐藏，避免被误认为加载中",
                    progressTag.contains("android:visibility=\"gone\""),
                    "progress should be gone until conversion starts");
        }
        check("开始转换时重新显示进度条",
                mainText.contains("progress.setVisibility(View.VISIBLE)"),
                "startConversion must show the progress bar");

        check("底部版权文字使用更高对比度颜色",
                colorsText.contains("name=\"ink_550\"")
                        && colorsText.contains("#5B6678")
                        && copyrightId > 0
                        && mainLayoutText.substring(copyrightId,
                                mainLayoutText.indexOf("/>", copyrightId))
                        .contains("@color/ink_550"),
                "footer should use ink_550");

        check("设置页标题与教程/日志页同为 22sp",
                settingsText.contains("android:text=\"设置\"")
                        && settingsText.contains("android:textSize=\"22sp\"")
                        && !settingsText.contains("android:textSize=\"27sp\""),
                "settings title should not be 27sp");
        check("关于页标题收敛到 22sp",
                aboutLayoutText.contains("关于 PDG 转 PDF")
                        && aboutLayoutText.contains("android:textSize=\"22sp\"")
                        && !aboutLayoutText.contains("android:textSize=\"24sp\""),
                "about title should be 22sp");

        System.out.println("\nContentCopyTest: " + pass + " passed, " + fail + " failed");
        if (fail > 0) {
            System.exit(1);
        }
    }

    private static Path locateAndroidRoot() {
        Path cwd = Paths.get("").toAbsolutePath();
        if (Files.exists(cwd.resolve("app/src/main/AndroidManifest.xml"))) {
            return cwd;
        }
        Path nested = cwd.resolve("pdg2pdf-android");
        if (Files.exists(nested.resolve("app/src/main/AndroidManifest.xml"))) {
            return nested;
        }
        throw new IllegalStateException("Cannot locate pdg2pdf-android root from " + cwd);
    }

    private static String read(Path path) throws Exception {
        if (!Files.exists(path)) {
            throw new IllegalStateException("Missing file: " + path);
        }
        return new String(Files.readAllBytes(path), StandardCharsets.UTF_8);
    }

    private static void check(String label, boolean ok, String detail) {
        if (ok) {
            pass++;
            System.out.println("[PASS] " + label);
        } else {
            fail++;
            System.out.println("[FAIL] " + label + " -> " + detail);
        }
    }
}

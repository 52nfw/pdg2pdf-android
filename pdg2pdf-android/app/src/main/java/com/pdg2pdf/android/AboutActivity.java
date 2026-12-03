package com.pdg2pdf.android;

import android.app.Activity;
import android.os.Bundle;
import android.widget.Button;
import android.widget.TextView;

/** 开源说明与许可页：点主界面底部版权行进入。 */
public class AboutActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_about);
        getWindow().setStatusBarColor(0xFFF7F9FE);
        getWindow().setNavigationBarColor(0xFFF7F9FE);
        getWindow().getDecorView().setSystemUiVisibility(
                android.view.View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                        | android.view.View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);

        applySystemBarInsets();
        TextView body = findViewById(R.id.tv_about_body);
        body.setText(buildText());
        Button close = findViewById(R.id.btn_about_close);
        close.setOnClickListener(v -> finish());
        findViewById(R.id.row_repo).setOnClickListener(v -> MainActivity.openUrl(this, MainActivity.REPO_URL));
    }

    /** targetSdk 35+ 强制 edge-to-edge：不加状态栏/导航栏内边距，正文会顶进状态栏。 */
    private void applySystemBarInsets() {
        final android.view.View root = findViewById(R.id.about_root);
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

    private String buildText() {
        String version = "";
        try {
            version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception ignored) {
        }
        StringBuilder text = new StringBuilder();
        text.append("版本 ").append(version).append("\n")
                .append("作者：小小随风（本项目与其全部自研代码的维护者）\n\n")

                .append("一、这个软件做什么\n")
                .append("把超星「读秀」导出的 PDG 扫描页（ZIP/UVZ 包、含 .pdg 的文件夹、单个 .pdg 或图片）")
                .append("无损转成 PDF：单色页按 CCITT G4 / 1-bit Flate 原样嵌入，彩色页保留 JPEG 原样，")
                .append("不做二次重编码，所以体积小、字迹不糊。附带书签（bookcontents.dat、meta.xml）、")
                .append("书名/作者/出版社元数据、全书统一页宽，以及文件夹批量转换与后台运行。\n\n")

                .append("二、转换流程（可对照源码复查）\n")
                .append("1) 解析输入：ZIP 成员按超星命名族排序（cov001 封面、!0000x、bok/leg/fow/dir、bac 封底）；\n")
                .append("2) 解密码：内置 61366 条读秀密码表（按命中频率排序），AES 包用 PBKDF2-SHA1 + AES-CTR 校验；\n")
                .append("3) 解码页面：PDG 头 140 字节判断类型（57F10 / 00H / 02H / 10H / 6xH），")
                .append("走 C 原生库 libpdg57f10.so，失败才回退纯 Python；\n")
                .append("4) 组装 PDF：pypdf 写页、挂书签与元数据、按最大页宽等比缩放。\n\n")

                .append("三、用到的开源项目与第三方组件\n")
                .append("· pdg2pdf-linux（dandelions，MIT）：Linux 端转换骨架、PDF 组装思路，本项目在其基础上改写；\n")
                .append("· pdg_decoder（100apps，MIT）：PDG 解密算法（TEA 类变换、头部字段含义）的 Python 参考实现；\n")
                .append("· Chaquopy（MIT，开源版）：把 CPython 3.12 跑进 Android，提供 Java↔Python 桥；\n")
                .append("· Python 3.12（PSF License）与 zlib（zlib License）：解释器与 Deflate 解压；\n")
                .append("· pypdf 5.x（BSD-3-Clause）：PDF 文档对象、页树、书签与元数据写入；\n")
                .append("· Pillow（HPND License）：JPEG/PNG/BMP 等图片读取与尺寸探测的兜底路径；\n")
                .append("· 读秀密码表：参考 ShadowLibrary（SophIA）公开整理的密码表与「按 GBK 编码试密码」的做法，")
                .append("仅使用公开密码数据，未引入其代码；其依赖的 Windows 闭源 PdgView.dll 也未使用。\n\n")

                .append("四、本项目自研部分\n")
                .append("· libpdg57f10.so：C 语言 PDG 解码器（arm64），覆盖 57F10 与 00H/02H 双色页，")
                .append("直接产出可嵌入 PDF 的 1-bit 位流，避免 Python 逐块解密的百倍开销；\n")
                .append("· WinZip AES 解密：0x9901 扩展解析、PBKDF2-SHA1、128 位小端计数器 AES-CTR，")
                .append("经 pyzipper 交叉验证三种强度逐字节一致；\n")
                .append("· TIFF 回退：Android 上 Pillow 没有 libtiff，自行实现 G4 条带零重编码、LZW/PackBits 解码；\n")
                .append("· 批量与后台：文件夹内压缩包逐个转换、前台服务 + 唤醒锁保证切后台全速。\n\n")

                .append("五、v1.18 新增的设置项\n")
                .append("· PDF 文件名规则：沿用压缩包名 / 智能「书名_SS号」/ 自定义模板")
                .append("（{title} {author} {publisher} {pubdate} {isbn} {ssid} {pages} {clc}）；\n")
                .append("· 快速密码模式：只试内置表命中率最高的 1285 条，批量时明显省时间；\n")
                .append("· 失败清单：批量结束后把没转成功的书与原因写到导出目录；\n")
                .append("· 转换日志：jsonl 记最近 30 条（书名/页数/耗时/引擎/异常），可一键导出。\n\n")

                .append("六、许可与署名\n")
                .append("本项目自研代码以 MIT 许可发布，版权归 小小随风 所有；源码地址 ")
                .append(MainActivity.REPO_URL).append(" ，")
                .append("上游 MIT 项目的原始版权声明按要求保留在 assets/licenses/LICENSE-pdg2pdf.txt，")
                .append("第三方组件清单见 assets/licenses/THIRD_PARTY_NOTICES.md。\n")
                .append("PDG 解码算法来自公开的 MIT 项目，仅用于格式兼容；请勿用于侵犯版权的内容。");
        return text.toString();
    }
}

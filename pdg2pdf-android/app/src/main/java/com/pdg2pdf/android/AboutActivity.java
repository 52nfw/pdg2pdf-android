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
        getWindow().setStatusBarColor(0xFFF8FAFF);
        getWindow().setNavigationBarColor(0xFFF8FAFF);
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

        return "当前版本：v" + version + "\n"
                + "维护者：小小随风\n\n"

                + "这个工具做什么\n"
                + "把超星/读秀体系常见的 PDG 扫描页和图片素材整理成本地 PDF。支持 ZIP、UVZ、CBZ、"
                + "含页面文件的文件夹，以及单个 PDG、JPEG、PNG、BMP、TIFF、GIF 和简单 PDF；"
                + "文件夹可递归扫描并串行批量转换。\n\n"

                + "转换过程在本机完成，支持后台服务、失败清单、诊断日志、书名元数据和书签保留。"
                + "日志与诊断页可按全部、失败、警告/缺页、成功筛选，并可复制报告或导出 TXT。\n\n"

                + "页面与编码兼容\n"
                + "· 单色扫描页优先按 CCITT G4 / 1-bit Flate 方式嵌入，减少二次压缩造成的字迹发虚；\n"
                + "· 彩色 JPEG 页尽量原样直通，避免不必要的重编码；\n"
                + "· 内置 arm64 原生解码库，并保留 Python 兼容处理路径；\n"
                + "· 支持 PDG 内 DjVu 载荷、TIFF/G4、LZW/PackBits 等历史扫描格式；\n"
                + "· 可识别部分非书籍 ZIP、7z/RAR、EPUB/Office 误选和密码表编码问题并给出提示。\n\n"

                + "格式边界\n"
                + "7z/CB7、RAR/CBR、GZIP/TAR、独立 .djvu 文件和 EPUB/Office 流式文档暂不直接转换；"
                + "EPUB、DOCX、XLSX 等不会重排成 PDF。未加密且结构简单的 PDF 可作为页面素材参与组装，"
                + "复杂加密 PDF、表单和重排版不在主要支持范围内。\n\n"

                + "加密包与密码\n"
                + "内置 61366 条常见密码，可在首页追加自选 TXT 密码表，也可长按密码卡片临时输入一条密码。"
                + "传统 ZipCrypto 与 WinZip AES-128/192/256 分别校验；中文密码会尝试 UTF-8、GBK、Big5 字节。"
                + "密码只在本机内存和解包流程中使用，诊断报告不记录密码原文。\n\n"

                + "书签、书名与输出\n"
                + "包内存在 BookContents.dat、meta.xml 等信息时，会尽量保留层级书签和书名、作者、出版社、"
                + "出版日期、ISBN 等元数据；没有目录数据时按设置生成基础页码书签。文件名可沿用有信息量的"
                + "包名/包内书名，也可使用自定义模板；默认写入下载目录的 PDG2PDF 文件夹，也可自选 SAF 目录。\n\n"

                + "项目来源与第三方组件\n"
                + "本项目在公开的 PDG 转换、解码与密码整理成果基础上持续改写，主要包括：\n"
                + "· pdg2pdf-linux（dandelions，MIT）：早期 Linux 转换骨架与 PDF 组装思路；\n"
                + "· pdg_decoder（100apps，MIT）：PDG 头字段与变换算法参考；\n"
                + "· djvu-rs（MIT）：DjVu 解码能力参考/内置实现；\n"
                + "· Chaquopy、Python、pypdf、Pillow 等运行与文档处理组件，许可以其官方声明为准。\n\n"

                + "自研修改与许可\n"
                + "Android 界面、SAF 输出、批量服务、AES 解密、TIFF 回退、原生解码接入、文件名规则、"
                + "日志诊断、彩色页方向与通道修正等代码由本项目维护者编写或修改。自研代码按 MIT 许可发布，"
                + "完整源码、上游版权声明和第三方许可文本可在仓库及 assets/licenses 中查看。\n\n"

                + "使用边界\n"
                + "本软件仅用于处理用户合法持有、有权转换的文档和格式兼容研究。请遵守当地法律法规、"
                + "版权约定及原平台服务条款；因使用来源不明或侵权内容产生的责任由使用者自行承担。\n\n"

                + "源码地址：" + MainActivity.REPO_URL;
    }
}

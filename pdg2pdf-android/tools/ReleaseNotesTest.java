import com.pdg2pdf.android.ReleaseNotes;

/**
 * ReleaseNotes 的回归测试：GitHub Release 说明转 HTML。
 *
 * 用两个真实样本喂：一是本仓库 v1.24.0 的 Release 正文（节选），
 * 二是典型的 GitHub 自动生成式说明（标题 + 列表 + 代码），
 * 剩下的用例是边界：空串、只有标题、未闭合代码块、表格、裸链接、HTML 转义。
 */
public class ReleaseNotesTest {
    static int pass = 0, fail = 0;

    static void ok(String label, boolean cond, String detail) {
        if (cond) {
            pass++;
            System.out.println("[PASS] " + label);
        } else {
            fail++;
            System.out.println("[FAIL] " + label + " :: " + detail);
        }
    }

    static void has(String label, String html, String needle) {
        ok(label, html.contains(needle), "缺少 " + needle + " -> " + html);
    }

    static void notHas(String label, String html, String needle) {
        ok(label, !html.contains(needle), "不该出现 " + needle + " -> " + html);
    }

    public static void main(String[] args) {
        // ---- 真实 Release 正文（v1.24.0 的写法：## 小标题 + - 列表 + **粗体** + `代码`）
        String real = ""
                + "## 这次改的是「App 里那两页」\n\n"
                + "**「使用教程」和「常见问题」现在是两个独立页面。**\n\n"
                + "- 侧边栏点「使用教程」→ 只进教程（`guide.html`，13 节）\n"
                + "- 侧边栏点「常见问题」→ 只进问答（`faq.html`，8 条）\n\n"
                + "## 安装\n\n"
                + "`arm64-v8a`、Android 7.0+。debug 签名，覆盖安装不会丢设置。\n";
        String h = ReleaseNotes.toHtml(real);
        has("## 变 h3", h, "<h3>这次改的是「App 里那两页」</h3>");
        has("粗体段落", h, "<p><b>「使用教程」和「常见问题」现在是两个独立页面。</b></p>");
        has("列表两项", h, "<li>侧边栏点「使用教程」→ 只进教程（<code>guide.html</code>，13 节）</li>");
        has("列表闭合", h, "</ul>");
        has("段落与列表数量正确", h, "<li>侧边栏点「常见问题」→ 只进问答（<code>faq.html</code>，8 条）</li>");
        has("代码行内", h, "<code>arm64-v8a</code>");
        notHas("不残留 markdown 井号", h, "## ");
        notHas("不残留反引号", h, "`");

        // ---- 有序列表 + 引用 + 裸链接 + 行内链接
        String mix = ""
                + "1. 先做 A\n"
                + "2. 再做 B\n\n"
                + "> 引用一句\n\n"
                + "详见 [更新日志](https://github.com/52nfw/pdg2pdf-android/blob/main/CHANGELOG.md)\n"
                + "或者直接看 https://github.com/52nfw/pdg2pdf-android/releases\n";
        String m = ReleaseNotes.toHtml(mix);
        has("有序列表", m, "<ol><li>先做 A</li><li>再做 B</li></ol>");
        has("引用", m, "<blockquote>引用一句</blockquote>");
        has("行内链接", m, "<a href=\"https://github.com/52nfw/pdg2pdf-android/blob/main/CHANGELOG.md\">更新日志</a>");
        has("裸链接", m, "<a href=\"https://github.com/52nfw/pdg2pdf-android/releases\">https://github.com/52nfw/pdg2pdf-android/releases</a>");
        ok("链接没有被套两层", !m.contains("<a href=\"<a href="), m);
        ok("行内链接只出现一次", m.split("blob/main/CHANGELOG.md\">更新日志", -1).length == 2, m);

        // ---- 代码块：保留内容并转义，不能当 HTML 执行
        String code = "```\n<div class=\"x\"> & </div>\n```\n";
        String c = ReleaseNotes.toHtml(code);
        has("代码块包裹", c, "<pre><code>");
        notHas("代码里的标签被转义", c, "<div class=");
        has("代码里的尖括号被转义", c, "&lt;div class=&quot;x&quot;&gt;");

        // ---- 未闭合代码块也要收尾
        String open = "```\nawk -F, '{print $1}'\n";
        String o = ReleaseNotes.toHtml(open);
        has("未闭合代码块有 </code>", o, "</code></pre>");

        // ---- 表格与分隔线被丢掉（保留前后段落）
        String table = "前文\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n后文\n";
        String t = ReleaseNotes.toHtml(table);
        has("表格前段落", t, "<p>前文</p>");
        has("表格后段落", t, "<p>后文</p>");
        notHas("表格内容被丢掉", t, "<table");
        notHas("不出现竖线残留", t, "| a | b |");

        // ---- 空与 null
        ok("空串返回空", ReleaseNotes.toHtml("").isEmpty(), "not empty");
        ok("null 返回空", ReleaseNotes.toHtml(null).isEmpty(), "not empty");
        ok("全是空白返回空", ReleaseNotes.toHtml("   \n\n  ").isEmpty(), "not empty");

        // ---- 段落折行会被合并成一段（GitHub 说明里常见）
        String wrap = "这是一句很长的说明，\n在文件里被折成了两行。\n\n下一段。\n";
        String w = ReleaseNotes.toHtml(wrap);
        has("折行合并为一段", w, "<p>这是一句很长的说明，在文件里被折成了两行。</p>");

        // ---- 标题层级：# / ## 用 h3，### 起用 h4
        String heads = "# 一级\n\n### 三级\n";
        String hd = ReleaseNotes.toHtml(heads);
        has("h1 → h3", hd, "<h3>一级</h3>");
        has("h3 → h4", hd, "<h4>三级</h4>");

        // ---- 更新弹窗正文：一行版本信息 + Release 说明 + 覆盖安装提示
        String dlg = ReleaseNotes.updateDialogHtml("当前 v1.25.0 → 最新 1.25.1 · 发布于 2026-12-07",
                "## 这次改的是「更新提示」\n\n- 弹窗正文换成 Release 原文\n");
        has("弹窗正文有版本行", dlg, "<p>当前 v1.25.0 → 最新 1.25.1 · 发布于 2026-12-07</p>");
        has("弹窗正文渲染了日志标题", dlg, "<h3>这次改的是「更新提示」</h3>");
        has("弹窗正文渲染了列表", dlg, "<li>弹窗正文换成 Release 原文</li>");
        has("弹窗正文带覆盖安装提示", dlg, "覆盖安装即可，设置和已经转好的 PDF 都不受影响。");
        String emptyDlg = ReleaseNotes.updateDialogHtml("当前 v1.0 → 最新 1.1", "");
        has("说明为空时给兜底文案", emptyDlg, "这一版没写更新说明，可以去 Release 页看。");
        ok("说明为空不出现空 <p></p>", !emptyDlg.contains("<p></p>"), emptyDlg);
        String unsafe = ReleaseNotes.updateDialogHtml("当前 v1.0 <script>alert(1)</script> → 最新 1.1", "");
        ok("版本行被转义", unsafe.contains("&lt;script&gt;") && !unsafe.contains("<script>"), unsafe);
        ok("null 说明不炸", ReleaseNotes.updateDialogHtml(null, null).contains("没写更新说明"), "null");

        System.out.println("\n结果：" + pass + " passed, " + fail + " failed");
        if (fail > 0) {
            System.exit(1);
        }
    }
}

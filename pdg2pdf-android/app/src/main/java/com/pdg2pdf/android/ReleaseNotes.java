package com.pdg2pdf.android;

/**
 * 把 GitHub Release 的说明（Markdown 片段）转成能塞进页面的 HTML。
 *
 * 只做"够读"的子集：标题、无序/有序列表、引用、代码块、粗体、行内代码、链接；
 * 表格与分隔线直接丢掉（Release 说明里很少用，硬转反而更乱）。
 *
 * 不依赖 Android SDK，可以在 host JVM 上直接跑测试（tools/ReleaseNotesTest.java）。
 */
public final class ReleaseNotes {

    private ReleaseNotes() {
    }

    public static String toHtml(String markdown) {
        if (markdown == null) {
            return "";
        }
        String text = markdown.replace("\r\n", "\n").replace('\r', '\n').trim();
        if (text.isEmpty()) {
            return "";
        }

        StringBuilder out = new StringBuilder();
        StringBuilder para = new StringBuilder();
        StringBuilder code = new StringBuilder();
        String list = null;      // "ul" / "ol" / null
        boolean inCode = false;

        for (String raw : text.split("\n", -1)) {
            String line = raw.trim();

            if (inCode) {
                if (line.startsWith("```")) {
                    out.append("<pre><code>").append(code).append("</code></pre>");
                    code.setLength(0);
                    inCode = false;
                } else {
                    if (code.length() > 0) {
                        code.append('\n');
                    }
                    code.append(escape(raw));   // 代码块保留原缩进，只转义
                }
                continue;
            }

            if (line.startsWith("```")) {
                flushPara(out, para);
                list = closeList(out, list);
                inCode = true;
                continue;
            }

            if (line.isEmpty()) {
                flushPara(out, para);
                list = closeList(out, list);
                continue;
            }

            // 表格与分隔线：跳过
            if (line.startsWith("|") || line.matches("^[-*_]{3,}$")) {
                flushPara(out, para);
                list = closeList(out, list);
                continue;
            }

            java.util.regex.Matcher h = HEADING.matcher(line);
            if (h.matches()) {
                flushPara(out, para);
                list = closeList(out, list);
                int level = h.group(1).length();
                String tag = level <= 2 ? "h3" : "h4";
                out.append('<').append(tag).append('>')
                        .append(inline(h.group(2)))
                        .append("</").append(tag).append('>');
                continue;
            }

            if (line.startsWith("> ")) {
                flushPara(out, para);
                list = closeList(out, list);
                out.append("<blockquote>").append(inline(line.substring(2))).append("</blockquote>");
                continue;
            }

            java.util.regex.Matcher ul = BULLET.matcher(line);
            if (ul.matches()) {
                flushPara(out, para);
                if (!"ul".equals(list)) {
                    list = closeList(out, list);
                    out.append("<ul>");
                    list = "ul";
                }
                out.append("<li>").append(inline(ul.group(1))).append("</li>");
                continue;
            }

            java.util.regex.Matcher ol = ORDERED.matcher(line);
            if (ol.matches()) {
                flushPara(out, para);
                if (!"ol".equals(list)) {
                    list = closeList(out, list);
                    out.append("<ol>");
                    list = "ol";
                }
                out.append("<li>").append(inline(ol.group(1))).append("</li>");
                continue;
            }

            list = closeList(out, list);
            if (para.length() > 0 && !cjkJoin(para.charAt(para.length() - 1), line.charAt(0))) {
                para.append(' ');   // 英文折行补空格；中文折行不能补，否则会多出个空隙
            }
            para.append(line);
        }

        if (inCode) {   // 没闭合的代码块也要收尾，别把后面的内容吞掉
            out.append("<pre><code>").append(code).append("</code></pre>");
        }
        flushPara(out, para);
        closeList(out, list);
        return out.toString();
    }

    private static final java.util.regex.Pattern HEADING =
            java.util.regex.Pattern.compile("^(#{1,6})\\s+(.*)$");
    private static final java.util.regex.Pattern BULLET =
            java.util.regex.Pattern.compile("^[-*+]\\s+(.*)$");
    private static final java.util.regex.Pattern ORDERED =
            java.util.regex.Pattern.compile("^\\d+[.)]\\s+(.*)$");
    private static final java.util.regex.Pattern LINK =
            java.util.regex.Pattern.compile("\\[([^\\]]+)\\]\\((https?://[^)\\s]+)\\)");
    private static final java.util.regex.Pattern BARE_URL =
            java.util.regex.Pattern.compile("(https?://[^\\s<]+)");

    /** 两侧都是中日韩字符（含全角标点）时，折行直接拼，不加空格。 */
    static boolean cjkJoin(char left, char right) {
        return isCjk(left) && isCjk(right);
    }

    private static boolean isCjk(char c) {
        return (c >= 0x4E00 && c <= 0x9FFF)      // 汉字
                || (c >= 0x3000 && c <= 0x303F)  // 中文标点
                || (c >= 0xFF00 && c <= 0xFFEF)  // 全角符号
                || (c >= 0x3040 && c <= 0x30FF); // 假名
    }

    private static void flushPara(StringBuilder out, StringBuilder para) {
        if (para.length() == 0) {
            return;
        }
        out.append("<p>").append(inline(para.toString())).append("</p>");
        para.setLength(0);
    }

    private static String closeList(StringBuilder out, String list) {
        if (list != null) {
            out.append("</").append(list).append('>');
        }
        return null;
    }

    /** 行内：**粗体**、`代码`、[文字](链接)、裸链接。输入是原始文本（含 HTML 字符）。 */
    static String inline(String raw) {
        String s = escape(raw);
        s = s.replaceAll("\\*\\*(.+?)\\*\\*", "<b>$1</b>");
        s = s.replaceAll("`([^`]+?)`", "<code>$1</code>");

        // 先把 markdown 链接抽出来占位，免得裸链接规则把 <a href="..."> 里的地址再包一层
        java.util.List<String> anchors = new java.util.ArrayList<>();
        java.util.regex.Matcher m = LINK.matcher(s);
        StringBuilder sb = new StringBuilder();
        while (m.find()) {
            anchors.add("<a href=\"" + m.group(2) + "\">" + m.group(1) + "</a>");
            m.appendReplacement(sb, "\u0001" + (anchors.size() - 1) + "\u0001");
        }
        m.appendTail(sb);
        s = BARE_URL.matcher(sb.toString()).replaceAll("<a href=\"$1\">$1</a>");
        for (int i = 0; i < anchors.size(); i++) {
            s = s.replace("\u0001" + i + "\u0001", anchors.get(i));
        }
        return s;
    }

    static String escape(String s) {
        return s.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace("\"", "&quot;");
    }

    /**
     * 更新弹窗的正文：一行「当前 → 最新 · 发布日期」，中间是该版本 Release 说明渲染出来的内容，
     * 末尾一句覆盖安装的说明。说明为空时给一句兜底，不留空白。
     */
    public static String updateDialogHtml(String head, String markdown) {
        StringBuilder out = new StringBuilder();
        out.append("<p>").append(escape(head == null ? "" : head)).append("</p>");
        String body = toHtml(markdown);
        if (body.isEmpty()) {
            out.append("<p>这一版没写更新说明，可以去 Release 页看。</p>");
        } else {
            out.append(body);
        }
        out.append("<p>覆盖安装即可，设置和已经转好的 PDF 都不受影响。</p>");
        return out.toString();
    }
}

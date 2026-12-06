import com.pdg2pdf.android.NameRules;
import java.util.HashMap;
import java.util.Map;

public class NameRulesTest {
    static int pass = 0, fail = 0;

    static void check(String label, String expect, String actual) {
        if (expect.equals(actual)) { pass++; System.out.println("[PASS] " + label + " -> " + actual); }
        else { fail++; System.out.println("[FAIL] " + label + " expect=" + expect + " actual=" + actual); }
    }

    public static void main(String[] args) {
        Map<String, String> meta = new HashMap<>();
        meta.put("title", "最后一个舅舅");
        meta.put("author", "李某某");
        meta.put("publisher", "人民文学出版社");
        meta.put("pubdate", "2019-06");
        meta.put("ssid", "15213071");
        meta.put("isbn", "");

        // zip 模式：不读 meta，沿用压缩包名
        check("zip 模式", "15213071", NameRules.render("zip", null, meta, 198, "15213071"));
        // 纯数字包名（SS 号）优先用包内目录名/书名
        check("纯数字包名+内层名", "大迷宫 奇境历险系列 神奇幻境_13580000",
                NameRules.preferBookName("13580000", "大迷宫 奇境历险系列 神奇幻境_13580000"));
        check("纯数字包名+无名", "13580000", NameRules.preferBookName("13580000", ""));
        check("非数字包名不被覆盖", "黎族文化适应的心理学研究_15385371",
                NameRules.preferBookName("黎族文化适应的心理学研究_15385371", "别的书名"));

        // 智能模式
        check("smart 模式", "最后一个舅舅_15213071", NameRules.render("smart", null, meta, 198, "15213071"));
        // 智能模式但无 SS 号
        Map<String, String> noSsid = new HashMap<>(meta);
        noSsid.remove("ssid");
        check("smart 无 SS 号", "最后一个舅舅", NameRules.render("smart", null, noSsid, 198, "x"));
        // 自定义模板，isbn 为空要塌陷掉多余分隔符
        check("模板 isbn 空", "最后一个舅舅_李某某_198",
                NameRules.render("custom", "{title}_{author}{isbn}_{pages}", meta, 198, "x"));
        check("模板多余下划线", "最后一个舅舅_198",
                NameRules.render("custom", "{title}__{isbn}__{pages}", meta, 198, "x"));
        // 非法字符清洗
        meta.put("title", "书/名:第*1?册");
        check("非法字符", "书_名_第_1_册_198", NameRules.render("custom", "{title}_{pages}", meta, 198, "x"));
        // 超长截断
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 200; i++) sb.append('长');
        meta.put("title", sb.toString());
        check("超长截断 90", String.valueOf(true), String.valueOf(NameRules.render("custom", "{title}", meta, 1, "x").length() == 90));
        // 空标题兜底
        Map<String, String> empty = new HashMap<>();
        check("空标题", "15213071", NameRules.render("custom", "{title}", empty, 1, "15213071"));

        System.out.println("pass=" + pass + " fail=" + fail);
        if (fail > 0) System.exit(1);
    }
}

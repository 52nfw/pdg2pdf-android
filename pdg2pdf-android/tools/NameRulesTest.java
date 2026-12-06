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

        // ===== v1.23.0：包名没信息量时改用包内书名，全都没有才退回包名 =====
        check("input + 书名", "百苗图抄本汇编", NameRules.pickName("input", "", "百苗图抄本汇编"));
        check("input-3 + 内层名", "百苗图抄本汇编", NameRules.pickName("input-3", "百苗图抄本汇编", ""));
        check("input (2) + 书名", "百苗图抄本汇编", NameRules.pickName("input (2)", "", "百苗图抄本汇编"));
        check("input.zip 带扩展名", "百苗图抄本汇编", NameRules.pickName("input.zip", "", "百苗图抄本汇编"));
        check("新建文件夹 + 内层名", "大迷宫 奇境历险系列 神奇幻境_13580000",
                NameRules.pickName("新建文件夹", "大迷宫 奇境历险系列 神奇幻境_13580000", ""));
        check("download + 书名", "黎族文化适应的心理学研究", NameRules.pickName("download", "", "黎族文化适应的心理学研究"));
        check("纯数字包名 + 书名", "最后一个舅舅", NameRules.pickName("12048959", "", "最后一个舅舅"));
        check("内层名是纯数字→跳过", "书名甲", NameRules.pickName("input", "12048959", "书名甲"));
        check("全无信息量→退回包名", "input", NameRules.pickName("input", "input", ""));
        check("全空→退回包名", "input", NameRules.pickName("input", "", ""));
        check("好包名不被覆盖", "黎族文化适应的心理学研究_15385371",
                NameRules.pickName("黎族文化适应的心理学研究_15385371", "别的书名", "又一个"));
        check("带书名号原样保留", "《百苗图汇考》_12426696",
                NameRules.pickName("《百苗图汇考》_12426696", "", "百苗图汇考"));
        check("meaningful(input)=false", "false", String.valueOf(NameRules.meaningful("input")));
        check("meaningful(15385371)=false", "false", String.valueOf(NameRules.meaningful("15385371")));
        check("meaningful(书名)=true", "true", String.valueOf(NameRules.meaningful("百苗图抄本汇编")));
        check("dropCopyIndex(input-3)", "input", NameRules.dropCopyIndex("input-3"));
        check("dropCopyIndex(书名_2)", "书名", NameRules.dropCopyIndex("书名_2"));
        check("dropCopyIndex(不误伤 ISBN)", "9787020002207", NameRules.dropCopyIndex("9787020002207"));

        // 「智能取名」已下线（1.21.3），render 不再有 smart 分支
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

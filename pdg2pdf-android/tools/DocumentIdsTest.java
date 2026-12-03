import com.pdg2pdf.android.DocumentIds;
import java.util.Arrays;

public class DocumentIdsTest {
    static int pass = 0, fail = 0;

    static void check(String label, String expect, String actual) {
        if ((expect == null && actual == null) || (expect != null && expect.equals(actual))) {
            pass++; System.out.println("[PASS] " + label + " -> " + actual);
        } else {
            fail++; System.out.println("[FAIL] " + label + " expect=" + expect + " actual=" + actual);
        }
    }

    public static void main(String[] args) {
        // 纯 tree uri：content://auth/tree/rootId
        check("纯 tree uri 取根目录",
                "rootId",
                DocumentIds.resolve(Arrays.asList("tree", "rootId"), "rootId", null));

        // tree 作用域 document uri：content://auth/tree/rootId/document/child001
        // 这就是原 bug：这里必须拿到 child001，不能是 rootId
        check("tree 作用域 document uri 取子目录",
                "child001",
                DocumentIds.resolve(Arrays.asList("tree", "rootId", "document", "child001"),
                        "rootId", "child001"));

        // 普通 document uri：content://auth/document/123
        check("普通 document uri",
                "123",
                DocumentIds.resolve(Arrays.asList("document", "123"), null, "123"));

        // 取不到 documentId 时宁可放弃这个目录，也不能用 treeId 冒充：
        // 冒充会让所有子目录都被去重成根目录、静默只扫一层，比报空更难查
        check("缺 documentId 时放弃该目录",
                null,
                DocumentIds.resolve(Arrays.asList("tree", "rootId", "document", "x"),
                        "rootId", null));

        // 空路径不崩
        check("空 segments", null, DocumentIds.resolve(Arrays.asList(), "a", "b"));

        System.out.println("pass=" + pass + " fail=" + fail);
        if (fail > 0) System.exit(1);
    }
}

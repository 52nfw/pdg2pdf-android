import com.pdg2pdf.android.ScanGuard;

public class ScanGuardTest {
    static int pass = 0, fail = 0;

    static void check(String label, boolean expect, boolean actual) {
        if (expect == actual) { pass++; System.out.println("[PASS] " + label); }
        else { fail++; System.out.println("[FAIL] " + label + " expect=" + expect + " actual=" + actual); }
    }

    public static void main(String[] args) {
        // 1. 深度边界：25 允许，26 拒绝
        ScanGuard g = new ScanGuard(20000);
        check("深度 25 允许", true, g.enterDir("/dir25", 25));
        check("深度 26 拒绝", false, g.enterDir("/dir26", 26));

        // 2. 同一目录重复下钻只算一次（防环）
        ScanGuard g2 = new ScanGuard(20000);
        check("目录首次进入", true, g2.enterDir("/a", 1));
        check("目录二次进入被拒", false, g2.enterDir("/a", 2));
        check("visited 里只有一条", true, g2.visited().size() == 1);

        // 3. 空 id 直接拒
        check("null 目录 id 拒绝", false, new ScanGuard(10).enterDir(null, 0));

        // 4. 条目预算：恰好耗尽后截断
        ScanGuard g3 = new ScanGuard(3);
        check("第 1 条", true, g3.takeEntry());
        check("第 2 条", true, g3.takeEntry());
        check("第 3 条", true, g3.takeEntry());
        check("第 4 条被拦", false, g3.takeEntry());
        check("标记为截断", true, g3.isTruncated());
        check("计数停在 3", true, g3.entries() == 3);

        // 5. 未超预算不标记截断
        ScanGuard g4 = new ScanGuard(5);
        for (int i = 0; i < 5; i++) g4.takeEntry();
        check("正好用完不算截断", false, g4.isTruncated());

        System.out.println("pass=" + pass + " fail=" + fail);
        if (fail > 0) System.exit(1);
    }
}

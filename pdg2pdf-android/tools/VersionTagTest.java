import com.pdg2pdf.android.VersionTag;

public class VersionTagTest {
    static int pass = 0, fail = 0;

    static void check(String label, String expect, String actual) {
        if (expect.equals(actual)) { pass++; System.out.println("[PASS] " + label + " -> " + actual); }
        else { fail++; System.out.println("[FAIL] " + label + " expect=" + expect + " actual=" + actual); }
    }

    static void cmp(String label, int expect, String a, String b) {
        check(label, String.valueOf(expect), String.valueOf(VersionTag.compare(a, b)));
    }

    public static void main(String[] args) {
        check("normalize(v1.22.0)", "1.22.0", VersionTag.normalize("v1.22.0"));
        check("normalize(V1.9)", "1.9", VersionTag.normalize("V1.9"));
        check("normalize(1.22.0-beta)", "1.22.0", VersionTag.normalize("1.22.0-beta"));
        check("normalize(空)", "", VersionTag.normalize(""));
        check("normalize(null)", "", VersionTag.normalize(null));

        cmp("1.23.0 > 1.22.0", 1, "1.23.0", "1.22.0");
        cmp("1.22.0 == 1.22", 0, "1.22.0", "1.22");
        cmp("1.9.0 < 1.10.0", -1, "1.9.0", "1.10.0");
        cmp("tag 带 v 也能比", 1, "v1.22.1", "1.22.0");
        cmp("2.0.0 > 1.99.99", 1, "2.0.0", "1.99.99");
        cmp("同版本 0", 0, "1.22.0", "1.22.0");

        System.out.println("pass=" + pass + " fail=" + fail);
        if (fail > 0) System.exit(1);
    }
}

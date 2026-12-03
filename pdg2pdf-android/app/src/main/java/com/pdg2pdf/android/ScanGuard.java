package com.pdg2pdf.android;

import java.util.HashSet;
import java.util.Set;

/**
 * 文件夹递归扫描的护栏（纯 Java，无 Android 依赖，可在 host JVM 上测）。
 *
 * 三道限制：
 *  1. 深度上限 {@link #MAX_DEPTH}；
 *  2. 同一目录 documentId 只下钻一次（MTP/网盘可能存在环状引用，不去重会递归不收敛）；
 *  3. 条目预算：累计读到的子项数量，超了就不再继续，避免误选存储根目录扫穿整张卡。
 */
public final class ScanGuard {

    public static final int MAX_DEPTH = 25;

    private final int maxEntries;
    private final Set<String> visited = new HashSet<>();
    private int entries;
    private boolean truncated;

    public ScanGuard(int maxEntries) {
        this.maxEntries = maxEntries > 0 ? maxEntries : Integer.MAX_VALUE;
    }

    /** 登记一个待下钻的目录；返回 false 表示这个目录不该再扫（太深或已访问过）。 */
    public boolean enterDir(String dirId, int depth) {
        if (dirId == null) {
            return false;
        }
        if (depth > MAX_DEPTH) {
            return false;
        }
        return visited.add(dirId);
    }

    /** 每读到一个子项消耗一次预算；返回 false 表示预算已耗尽，调用方应停止扫描。 */
    public boolean takeEntry() {
        if (entries >= maxEntries) {
            truncated = true;
            return false;
        }
        entries++;
        return true;
    }

    public int entries() {
        return entries;
    }

    public boolean isTruncated() {
        return truncated;
    }

    public Set<String> visited() {
        return visited;
    }
}

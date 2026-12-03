package com.pdg2pdf.android;

import java.util.List;

/**
 * 从 SAF URI 里推出「当前这个目录」的 documentId（纯逻辑，可脱离 Android 在 host JVM 上测）。
 *
 * 坑点：`DocumentsContract.isTreeUri()` 对 tree 作用域下的 document URI
 * （`content://auth/tree/<treeId>/document/<docId>`，四段）也返回 true，
 * 因为它只判断第一段是不是 "tree"。若照它走 `getTreeDocumentId()`，拿回来的是根目录 id，
 * 子目录全被当成根目录、被去重集合拦掉，递归就永远只扫一层。
 */
public final class DocumentIds {

    private DocumentIds() {
    }

    /**
     * @param segments        uri.getPathSegments()，例如 ["tree","rootId","document","childId"]
     * @param treeDocumentId  getTreeDocumentId() 的结果，取不到给 null
     * @param documentId      getDocumentId() 的结果，取不到给 null
     */
    public static String resolve(List<String> segments, String treeDocumentId, String documentId) {
        if (segments == null || segments.isEmpty()) {
            return null;
        }
        if ("tree".equals(segments.get(0))) {
            // 四段及以上：tree 作用域的 document uri，要的是 document 那一段。
            // 拿不到 docId 就返回 null 放弃该目录，绝不用 treeId 冒充——冒充会让
            // 所有子目录被去重成根目录，表现成"静默只扫第一层"，比报空更难排查。
            if (segments.size() >= 4 && "document".equals(segments.get(2))) {
                return documentId;
            }
            // 两段：纯 tree uri，就是根目录
            if (segments.size() == 2) {
                return treeDocumentId;
            }
        }
        return documentId != null ? documentId : treeDocumentId;
    }
}

"""书签解析与兜底生成的单元测试。

样本取自真实超星包 15213071 的 BookContents.dat（AES 解密后逐行核对），
旧实现把页码当十六进制读、把第 5 列当层级，这里把正确结果锁死。
"""

from __future__ import annotations

from pdg2pdf.converter import Bookmark, _PageRef, _fallback_bookmarks, _parse_bookmark_lines

REAL_LINES = """第一辑  家里人|00|3|0|6|
生命·布·奶奶|0000|3|0|6|
煮肉|0001|14|0|6|
忆参军|0002|19|0|6|
第二辑  亲戚群|01|77|0|6|
最后一个舅舅|0100|77|0|6|
后记|04|187|0|6|
""".splitlines()


def test_parse_bookcontents_uses_decimal_page_and_level_by_code_length():
    result = _parse_bookmark_lines(REAL_LINES, 198)
    assert [b.title for b in result][:4] == ["第一辑  家里人", "生命·布·奶奶", "煮肉", "忆参军"]
    assert [b.page for b in result][:4] == [3, 3, 14, 19]
    # 2 字符层级码 = 第 0 层，4 字符 = 第 1 层
    assert [b.level for b in result][:4] == [0, 1, 1, 1]
    assert result[-1] == Bookmark("后记", 187, 0)


def test_parse_bookcontents_drops_out_of_range_pages():
    result = _parse_bookmark_lines(["越界|0000|300|0|6|"], 198)
    assert result == []


def test_parse_bookcontents_keeps_legacy_hex_compat():
    result = _parse_bookmark_lines(["旧式|00|0a|0|6|"], 198)
    assert result[0].page == 10


def test_fallback_bookmarks_every_ten_pages():
    pages = [_PageRef(f"{i:06d}.pdg", i, lambda: b"") for i in range(287)]
    result = _fallback_bookmarks(pages, 10)
    assert len(result) == 29
    assert result[0].title == "第 1 页"
    assert result[1].title == "第 11 页"
    assert all(b.page == int(b.title[2:].split(" 页")[0]) - 1 for b in result)


def test_fallback_bookmarks_every_page_counts_all():
    pages = [_PageRef(f"{i:06d}.pdg", i, lambda: b"") for i in range(50)]
    assert len(_fallback_bookmarks(pages, 1)) == 50


def test_fallback_bookmarks_names_cover_pages():
    pages = [
        _PageRef("cov001.pdg", 0, lambda: b""),
        _PageRef("000001.pdg", 1, lambda: b""),
        _PageRef("bac001.pdg", 2, lambda: b""),
    ]
    result = _fallback_bookmarks(pages, 10)
    # 每 10 页时只保留封面/封底这两个特殊页，中间的普通页不落在步长上
    assert [b.title for b in result] == ["封面", "封底"]


def test_resolve_bookmarks_uses_stem_number_over_order():
    """封面/扉页序号与阅读位置差几十页时，按文件名数字对齐，而不是按 order。"""
    from pdg2pdf.converter import _resolve_bookmarks

    pages = [
        _PageRef("book/fow001.pdg", 195, lambda: b""),   # 阅读顺序第 1 页，序号 195
        _PageRef("book/000001.pdg", 0, lambda: b""),
        _PageRef("book/000002.pdg", 1, lambda: b""),
    ]
    m = {195: 0, 0: 1, 1: 2}
    got = _resolve_bookmarks([Bookmark("正文第 2 页", 2, 0)], pages, m)
    assert got == [("正文第 2 页", 0, 2)]


def test_resolve_bookmarks_falls_back_to_reading_index():
    from pdg2pdf.converter import _resolve_bookmarks

    pages = [_PageRef("a/cov001.pdg", 9, lambda: b""), _PageRef("a/p1.pdg", 0, lambda: b"")]
    m = {9: 0, 0: 1}
    assert _resolve_bookmarks([Bookmark("第二页", 0, 0)], pages, m) == [("第二页", 0, 1)]


def test_fallback_bookmarks_are_not_remapped_by_filename_number():
    """兜底书签的 page 是 order（封面可能 order=287），不能再按文件名数字折算，
    否则「第 11 页」会被解析到最后一张。"""
    from pdg2pdf.converter import _resolve_bookmarks

    pages = [_PageRef("b/000001.pdg", 0, lambda: b""), _PageRef("b/000002.pdg", 1, lambda: b"")]
    pages.append(_PageRef("b/cov002.pdg", 287, lambda: b""))
    pages = [pages[2]] + pages[:2]          # 阅读顺序：封底在前？这里模拟错位序号
    m = {287: 0, 0: 1, 1: 2}
    bms = [Bookmark("第 1 页", 287, 0), Bookmark("第 2 页", 0, 0)]
    got = _resolve_bookmarks(bms, pages, m, by_number=False)
    assert got == [("第 1 页", 0, 0), ("第 2 页", 0, 1)]

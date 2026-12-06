"""书名推导：压缩包名是纯数字 SS 号时，用包内唯一的顶层目录名。"""

from pdg2pdf.converter import _PageRef, _inner_folder_title


def _pages(*names):
    return [_PageRef(n, i, lambda: b"") for i, n in enumerate(names)]


def test_single_cjk_top_folder_used():
    assert _inner_folder_title(_pages(
        "大迷宫 奇境历险系列 神奇幻境_13580000/cov001.pdg",
        "大迷宫 奇境历险系列 神奇幻境_13580000/000001.pdg",
    )) == "大迷宫 奇境历险系列 神奇幻境_13580000"


def test_numeric_top_folder_ignored():
    assert _inner_folder_title(_pages("13580000/000001.pdg")) == ""


def test_flat_archive_ignored():
    assert _inner_folder_title(_pages("000001.pdg", "000002.pdg")) == ""


def test_multiple_top_folders_ignored():
    assert _inner_folder_title(_pages("甲/000001.pdg", "乙/000002.pdg")) == ""

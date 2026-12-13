"""整本 0 页可转时的文案。

真实触发场景：一本 295 页的书全是 DjVu 载荷，而运行环境没有解码器。旧实现会把
同一句原因写成 295 条 `Skipped page …`，用户看到一屏噪音也读不出结论。这里锁的是
「原因相同就合并成一句结论，原因不同仍给明细」这条界线。
"""

from __future__ import annotations

from pdg2pdf.converter import _failure_summary


def test_single_page_keeps_reason():
    text = _failure_summary(["Skipped page cov001.pdg: 页面是 DjVu 编码"], "x")
    assert text == "Skipped page cov001.pdg 无法转换：页面是 DjVu 编码"


def test_same_reason_collapses_with_count():
    warnings = [f"Skipped page {i:06d}.pdg: 页面是 DjVu 编码" for i in range(295)]
    text = _failure_summary(warnings, "x")
    assert text == "这本书 295 页全部无法转换，原因相同：页面是 DjVu 编码"
    assert "Skipped page" not in text


def test_different_reasons_keep_details():
    warnings = ["Skipped page a.pdg: 原因一", "Skipped page b.pdg: 原因二"]
    text = _failure_summary(warnings, "Skipped page a.pdg: 原因一; Skipped page b.pdg: 原因二")
    assert text.startswith("No pages could be converted.")
    assert "原因二" in text


def test_no_reason_payload_falls_back():
    assert _failure_summary([], "") == "No pages could be converted"

from pathlib import Path

from pdg2pdf import intake


def test_sniff_detects_mislabeled_7z_rar_pdz_and_office_zip():
    assert intake.sniff_bytes(b"7z\xbc\xaf\x27\x1c\x00").kind == "7z"
    assert intake.sniff_bytes(b"Rar!\x1a\x07\x01\x00").kind == "rar"
    assert intake.sniff_bytes(b"%pdgz\x00\x00").kind == "pdz"
    assert intake.sniff_bytes(b"PK\x03\x04").supported is True
    assert intake.sniff_bytes(b"not a real file", ".rar").kind == "rar"


def test_junk_members_are_filtered():
    assert intake.is_junk_member("__MACOSX/._000001.pdg")
    assert intake.is_junk_member("book/Thumbs.db")
    assert intake.is_junk_member("book/desktop.ini")
    assert not intake.is_junk_member("000001.pdg")


def test_classify_non_book_zip():
    assert intake.classify_non_book_zip([
        "[Content_Types].xml", "_rels/.rels", "word/document.xml"
    ]) == "Word 文档"
    assert intake.classify_non_book_zip(["mimetype", "META-INF/container.xml"]) == "EPUB 电子书"
    assert intake.classify_non_book_zip(["000001.pdg", "BookContents.dat"]) is None


def test_decode_password_file_bom_and_gbk(tmp_path: Path):
    path = tmp_path / "passwords.txt"
    path.write_bytes("第一行\n#not-a-comment-password\n  second  \n".encode("gb18030"))
    assert intake.read_password_lines(path) == ["第一行", "#not-a-comment-password", "second"]

    bom = tmp_path / "bom.txt"
    bom.write_bytes(b"\xef\xbb\xbfutf8-password")
    assert intake.read_password_lines(bom) == ["utf8-password"]


def test_password_candidates_include_legacy_chinese_encodings():
    encoded = intake.password_byte_candidates("中文密码")
    assert "中文密码".encode("utf-8") in encoded
    assert "中文密码".encode("gbk") in encoded
    assert len(encoded) >= 2


def test_detect_numeric_gaps_only_for_plain_number_pages():
    gaps = intake.detect_numeric_gaps([
        "000001.pdg", "000002.pdg", "000005.pdg",
        "cov001.pdg", "cov002.pdg", "!00001.pdg",
    ])
    assert len(gaps) == 1
    assert gaps[0]["before"] == 2
    assert gaps[0]["after"] == 5
    assert gaps[0]["missing_count"] == 2


def test_detect_numeric_gaps_ignores_short_or_prefixed_sequences():
    assert intake.detect_numeric_gaps(["1.pdg", "3.pdg"]) == []
    assert intake.detect_numeric_gaps(["cov001.pdg", "cov009.pdg"]) == []


def test_redact_diagnostic_text():
    text = "password=secret123\naccount 960500677@qq.com\n/home/user/book.zip"
    redacted = intake.redact_diagnostic_text(text)
    assert "secret123" not in redacted
    assert "960500677" not in redacted
    assert "/home/user/book.zip" not in redacted
    assert "<redacted>" in redacted


def test_diagnostic_report_contains_gap_and_no_password():
    report = intake.build_diagnostic_report(
        app_version="test",
        source_name="secret.zip",
        sniff=intake.ContainerSniff("zip", True, "ZIP"),
        page_count=5,
        valid_pages=4,
        skipped=["bad page"],
        gaps=[{"label": "000002 → 000004，缺少 1 个编号"}],
        warnings=["password=should-not-appear"],
    )
    assert "ZIP" in report
    assert "缺少 1 个编号" in report
    assert "should-not-appear" not in report


def test_output_policy_number_skip_overwrite():
    existing = ["book.pdf", "book-2.pdf"]
    assert intake.plan_output_name(existing, "book", "number") == ("create", "book-3.pdf")
    assert intake.plan_output_name(existing, "book", "skip") == ("skip", "book.pdf")
    assert intake.plan_output_name(existing, "book", "overwrite") == ("overwrite", "book.pdf")
    assert intake.plan_output_name([], "new", "skip") == ("create", "new.pdf")

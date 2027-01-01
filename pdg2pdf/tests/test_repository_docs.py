"""仓库文档、发布工程配置与 Python 副本的一致性检查。

这些用例不验证转换算法，但能防止 GitHub 首页、安全说明、贡献指南和 Gradle
同步路径再次回到与当前目录结构/权限模型不一致的旧版本。
"""

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
ANDROID = ROOT / "pdg2pdf-android"


def read(relative: str) -> str:
    path = ROOT / relative
    assert path.is_file(), f"缺少文件: {relative}"
    return path.read_text(encoding="utf-8")


def test_github_visible_docs_match_current_permission_and_output_model():
    readme = read("README.md")
    security = read("SECURITY.md")
    architecture = read("docs/ARCHITECTURE.md")

    # 克隆后存在两层同名目录，README 的 cd 路径必须保留两层。
    assert "cd pdg2pdf-android/pdg2pdf-android" in readme
    assert "日志与诊断" in readme
    assert "导出日志 / 开源地址" not in readme

    assert "Download/BaiduNetdisk" not in security
    assert "不申请 `INTERNET` 权限" not in security
    assert "下载/PDG2PDF" in security
    assert "api.github.com" in security
    assert "conversion-log.jsonl" in security

    assert "intake.sniff_bytes()" in architecture
    assert "DiagnosticLog" in architecture
    assert "UTF-8、GBK、Big5" in architecture


def test_contributing_and_pr_template_use_repo_root_test_commands():
    contributing = read("CONTRIBUTING.md")
    pr_template = read(".github/PULL_REQUEST_TEMPLATE.md")
    issue_template = read(".github/ISSUE_TEMPLATE/bug_report.yml")

    assert "PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests" in contributing
    assert "JSON_JAR" in contributing
    assert "pdg2pdf-android/app/src/main/python/pdg2pdf/" in contributing

    assert "PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests" in pr_template
    assert "tools/build_guide.py" in pr_template

    assert "日志与诊断" in issue_template
    assert "密码原文" in issue_template
    assert "1.19.6" not in issue_template


def test_gradle_python_sync_points_to_flat_package_directory():
    build_gradle = read("pdg2pdf-android/app/build.gradle.kts")
    assert 'rootProject.file("../pdg2pdf")' in build_gradle
    assert '"../pdg2pdf/pdg2pdf"' not in build_gradle

    build_doc = read("docs/BUILD.md")
    assert "../pdg2pdf`" in build_doc
    assert "../pdg2pdf/pdg2pdf" not in build_doc


def test_bundled_python_engine_copy_is_not_drifted():
    bundled_dir = ANDROID / "app/src/main/python/pdg2pdf"
    if not bundled_dir.is_dir():
        pytest.skip("非完整 Android 仓库检出，跳过内置 Python 副本比对")

    for name in ("converter.py", "intake.py"):
        source = ROOT / "pdg2pdf" / name
        bundled = bundled_dir / name

        assert source.is_file(), f"源文件不存在: {source}"
        assert bundled.is_file(), f"APK 内置副本不存在: {bundled}"
        assert source.read_bytes() == bundled.read_bytes(), (
            f"{name} 根目录版本与 Android 内置副本不一致；"
            "请同步到 app/src/main/python/pdg2pdf/ 后再构建"
        )

## 这个 PR 做了什么

<!-- 一句话说清；修 bug 请附 issue 链接。 -->

## 复现 / 验证

<!-- 贴实际执行的命令、测试结果、样本或截图。 -->

```bash
# Python（仓库根目录）
PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests

# Java 主机测试 / 文案契约：完整 classpath 见 docs/TESTING.md
```

## 检查清单

- [ ] 只做了一件事，没有夹带无关格式化、依赖升级或生成产物。
- [ ] 修 bug 的 PR 附带了能复现问题的测试；新增输入规则、密码逻辑或诊断字段时补了对应测试。
- [ ] Python 测试通过；修改 Java 逻辑、教程/FAQ 文案或布局契约时，`tools/` 下对应主机测试通过。
- [ ] 改到界面时附了截图、真机反馈或说明了修改的布局文件。
- [ ] 修改 Python 引擎时，根目录 `pdg2pdf/` 与 `pdg2pdf-android/app/src/main/python/pdg2pdf/` 副本已同步。
- [ ] 修改教程/FAQ 时更新 `tools/build_guide.py` 并重新生成 `assets/*.html` 与 `docs/GUIDE.md`。
- [ ] 未提交书籍正文、私有样本、本机绝对路径、密码原文或密钥。
- [ ] 参考第三方代码时保留了来源、版权和许可声明。

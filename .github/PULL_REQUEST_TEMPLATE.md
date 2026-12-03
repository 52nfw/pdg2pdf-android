## 这个 PR 做了什么

<!-- 一句话说清。修 bug 请附 issue 链接 -->

## 复现 / 验证

<!-- 你是怎么确认它有效的？贴命令与输出 -->

```bash
# 例：cd pdg2pdf && PYTHONPATH=. python3 -m pytest -q tests
```

## 检查清单

- [ ] 只做了一件事，没有夹带无关改动
- [ ] 修 bug 的 PR 附带了能复现的测试（没有测试的修复不算修复）
- [ ] `pytest` 全绿；改到 Java 纯逻辑时 `tools/` 下的 host 测试也跑了
- [ ] 改到界面时附了截图或说明了改动的布局文件
- [ ] 没有修改 `pdg2pdf-android/app/src/main/python/`（那是同步副本，改 `pdg2pdf/` 才是真源）
- [ ] 提交内容不含受版权保护的书籍正文

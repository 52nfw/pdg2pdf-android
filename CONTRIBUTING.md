# 参与贡献

谢谢你想帮这个项目变得更好。下面几条不是形式主义，是这个项目实际踩过坑之后定下的规矩。

## 提 Issue 之前

1. 先搜一遍现有 issue，避免重复。
2. 转换失败类问题，请附上：**包名（可打码后几位）**、页数、报错原文、App 版本（关于页里有）、手机型号与系统版本。
3. 如果方便，附一个**脱敏样本**：只保留能复现的那几页 `.pdg`，重新打个 zip。没有样本的"转不出来"基本没法查。

## 提 PR 之前

- 一次 PR 只做一件事。混着格式化 + 功能 + 依赖升级的 PR 会被要求拆。
- **没有测试的修复不算修复。** 修 bug 请先写一条能红的用例，再让它变绿。Python 侧放 `pdg2pdf/tests/`，Java 纯逻辑放 `pdg2pdf-android/tools/`（host JVM 可直接跑，不需要设备）。
- 涉及界面的改动，附一张截图或说明改了哪个布局文件。
- 提交信息用「动词 + 对象」，例如 `fix: 递归扫描在四段 SAF URI 下退化为单层`。

## 代码地图

| 想改什么 | 去哪 |
|---|---|
| 解码算法 / 页类型 | `native/pdg57f10/`（C），改完要重新交叉编译 `.so` |
| 解包、密码、PDF 组装 | `pdg2pdf/pdg2pdf/`（Python） |
| 界面、菜单、扫描逻辑 | `pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/` |
| 布局与图标 | `pdg2pdf-android/app/src/main/res/` |

注意：`pdg2pdf-android/app/src/main/python/` 是构建时从 `pdg2pdf/` 同步过来的副本，**不要直接改那里**——下次构建会被覆盖。

## 本地验证

提交前请至少跑通：

```bash
# Python
cd pdg2pdf && PYTHONPATH=. python3 -m pytest -q tests

# Java 纯逻辑
javac -d /tmp/t pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/{NameRules,ScanGuard,DocumentIds}.java pdg2pdf-android/tools/*.java
java -cp /tmp/t DocumentIdsTest
```

## 许可

你提交的代码默认以本项目的 MIT 许可发布。请勿提交从闭源组件（例如某个 `PdgView.dll`）反编译得来的代码，也不要提交受版权保护的书籍内容作为测试样本。

## 行为准则

见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。简单说：对事不对人，别在技术讨论里夹带人身攻击。

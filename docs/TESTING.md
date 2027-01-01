# 测试说明

这个项目的规矩：**没有测试的修复不算修复**。三类测试各管一段，都能在普通开发机上跑，不需要真机。

## 1. Python 引擎（138 个收集用例：137 passed / 1 skipped）

以下命令从仓库根目录执行；`pdg2pdf/` 本身是 Python 包，测试按 `from pdg2pdf...` 导入：

```bash
PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests
```

可选依赖：`djvulibre-bin`。装了才会跑「内置解码器 vs DjVuLibre 逐像素比对」那条，没装自动跳过（`pytest -q` 里显示 1 skipped），其余用例不依赖它。

```bash
sudo apt-get install -y djvulibre-bin
```

覆盖重点：

| 文件 | 测什么 |
|---|---|
| `test_converter.py` | 页序、元数据、密码命中、PDF 结构 |
| `test_blank_pages.py` | `_is_blank_data()` 四种输入；整包空白时的报错文案不含 `unrecognized` |
| `test_pnm_bitonal.py` | P4 → 1bpc 直通：位语义取反、位序不镜像、行尾补白、页尺寸换算、截断/非 PBM 拒绝 |
| `test_pnm_flip.py` | 24 位彩色 DjVu 的 P5/P6 行翻转、P6 R/B 交换、16 位采样、注释与截断数据保护、非目标页型门控 |
| `test_djvunative.py` | 内置 DjVu 解码器：加载状态可解释、尺寸与容器一致、文字页给 P4、坏数据抛 `RuntimeError` 不崩、与 `ddjvu` 逐像素比对 |
| `test_intake.py` | 容器识别、非书籍 ZIP 分类、密码表编码、UTF-8/GBK/Big5 候选和数字缺页检测 |
| `test_repository_docs.py` | GitHub 文档/安全说明/贡献模板/Gradle 同步路径与 Python 双份副本一致性 |
| 其余 | AES-CTR / ZipCrypto、TIFF 回退、命名规则 |

如果要验证原生路径，把 `.so` 指过去（仓库不跟桌面 `.so`，两个都得自己编一次）：

```bash
# PDG 位平面解码（C）
gcc -O2 -shared -fPIC -o pdg2pdf/libpdg57f10.so native/pdg57f10/*.c -lm
# DjVu 解码（Rust）
(cd native/djvu-decoder && cargo build --release) && cp native/djvu-decoder/target/release/libpdg2pdf_djvu.so pdg2pdf/

# 跑全套（仍在仓库根目录）
PDG57F10_LIB=$PWD/pdg2pdf/libpdg57f10.so PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests
```

不编这两个库的话，`test_djvunative.py` 会整体 skip、AES 的 3 条会因缺 `libpdg57f10.so` 报错——那是环境没备齐，不是回归。

## 2. Java 纯逻辑与文案契约（host JVM，5 / 27 / 36 / 13 / 11 / 34 / 32）

这些测试不依赖 Android 设备；`DiagnosticLog` 使用 `org.json`，编译和运行时需要本机 Gradle 缓存里的 JSON JAR。以下命令从仓库根目录执行：

```bash
JSON_JAR=$(find "$HOME/.gradle/caches" -name 'json-20160810.jar' | head -1)
rm -rf /tmp/pdg-java-test && mkdir -p /tmp/pdg-java-test

javac -encoding UTF-8 -cp "$JSON_JAR" -d /tmp/pdg-java-test \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/NameRules.java \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/VersionTag.java \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/ScanGuard.java \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/DocumentIds.java \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/ReleaseNotes.java \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/DiagnosticLog.java \
  pdg2pdf-android/tools/*.java

for t in DocumentIdsTest NameRulesTest ReleaseNotesTest ScanGuardTest VersionTagTest DiagnosticLogTest ContentCopyTest; do
  java -cp "/tmp/pdg-java-test:$JSON_JAR" "$t"
done
```

各测试类覆盖：

- `DocumentIdsTest`：5 项，两段/四段 URI 的 id 解析。
- `NameRulesTest`：27 项，三级取名、无信息量包名、扩展名/副本序号剥离、模板变量、非法字符和空书名。
- `ReleaseNotesTest`：36 项，Release Markdown → HTML 与更新弹窗拼装。
- `ScanGuardTest`：13 项，深度 25/26、重复目录和预算边界。
- `VersionTagTest`：11 项，版本号逐段比较、前缀与脏后缀归一化。
- `DiagnosticLogTest`：34 项，JSONL 解析、筛选、报告渲染、长度截断和敏感字段兜底脱敏。
- `ContentCopyTest`：32 项，当前教程/FAQ/设置页/抽屉/首页文案与真实代码入口的契约，防止旧文案和重复日志入口回流。

`DocumentIdsTest` 里有一条**故意复现 bug** 的用例：四段 URI `content://auth/tree/<rootId>/document/<childId>`，期望拿到 `child001` 而不是 `rootId`。旧实现用 `DocumentsContract.isTreeUri()` 判断，对四段也返回 true，于是递归永远只扫第一层——这个 bug 在真机上表现为"开了递归开关却扫不出子目录"。

`NameRulesTest` 覆盖的是真实踩过的坑：下载器给的 `input.zip`、`input-3.zip`、`input (2).zip`、`新建文件夹`、`download`、`未命名`、纯数字 SS 号，以及"包名无意义 + 包内只有一个顶层目录 + 有 bookinfo 书名"的三级回落链；最后一级是**原样退回包名**，不允许自己编号。

`VersionTagTest` 只做一件事：把 `v1.2.0` 和 `v1.10.0` 比出正确结果。字符串比较会把 1.10.0 判成更旧，更新提示就永远不弹——这类错误上线后很难发现，所以放在纯 JVM 里锁死。

## 3. 手工回归清单

发版前在真机上过一遍：

- [ ] 未加密 ZIP → 转成 PDF，页数与包内一致
- [ ] AES 包（内置表可命中）→ 自动试出密码
- [ ] 文件夹 + 开递归 → 扫到子目录里的包
- [ ] 批量 3 个包 → 切后台，回来仍在跑
- [ ] 整包全 `0xFF` 的壳包 → 报错文案是"纯空白数据"，不是 `unrecognized`
- [ ] 包名叫 `input.zip` 的样本 → 输出文件名不是 `input.pdf`
- [ ] 侧边栏「使用教程」「常见问题」→ 各自打开独立页面（标题与正文都不含另一页内容），返回不白屏
- [ ] 侧边栏「日志与诊断」→ 筛选、复制报告、导出 TXT、清空确认均可用；设置页没有重复日志/导出按钮
- [ ] 首页密码卡片可选 TXT 表，长按可输入/修改手动密码；`#` 开头密码不被当注释
- [ ] 有新版时侧边栏亮红点；关掉「启动时检查更新」后不再发请求
- [ ] 点「检查更新」弹窗正文是该版 Release 正文（不是一句「有新版本」）、带发布日期，标题/列表/代码都正常，长文能滚
- [ ] 侧边栏 / 关于页的 GitHub 入口 → 都能打开仓库
- [ ] 版权行居中、点击无跳转

当前主机测试合计 **295 项通过**（Python 137 项 + Java/文案契约 158 项），另有 Python 1 项按原生库/外部工具环境跳过；徽章 `tests: 295 passing` 对应这个口径。真机 UI、SAF 和系统分享仍需按上面的手工清单验证，主机测试不能替代真机验收。

## 加测试的姿势

1. 先写一个**会红**的用例（复现问题本身，不是复现症状）
2. 改代码让它变绿
3. 确认没有把别的用例弄红

Java 侧新增测试类时，放到 `pdg2pdf-android/tools/`，带 `main()` 直接跑，不引入 JUnit —— 目的是"clone 下来就能验"，不额外拉依赖。

# 参与贡献

谢谢你想帮这个项目变得更好。下面是这个项目实际开发和发布中使用的目录、测试与提交要求。

## 提 Issue 之前

1. 先搜一遍现有 issue，避免重复。
2. 转换失败类问题，请附上：
   - App 版本（侧边栏版本行或 APK 文件名）、手机型号和 Android 版本；
   - 输入类型（ZIP/UVZ/CBZ、文件夹、单文件、图片/PDF 等）、页数、是否加密；
   - 报错原文，或从「侧边栏 → 日志与诊断」复制/导出的诊断报告。
3. 日志不会记录密码原文，但可能包含书名、文件名和路径片段；公开发 issue 前请打码。
4. 如果方便，附脱敏样本：只保留能复现问题的少量页面或构造样本，不要提交整本书正文。

## 提 PR 之前

- 一次 PR 尽量只做一件事；格式化、功能和依赖升级混在一起会增加复查成本。
- **修 bug 请附带能复现的测试。** Python 测试放在 `pdg2pdf/tests/`，Java 主机测试和文案契约放在 `pdg2pdf-android/tools/`。
- 涉及界面改动时，附截图、真机反馈或说明修改的布局/资源。
- 提交信息建议使用 `fix:`、`feat:`、`docs:`、`test:`、`build:` 等前缀。
- 不要把书籍正文、版权样本、密码表中的私有来源或本机绝对路径提交到仓库。

## 代码地图

仓库根目录与 Gradle 工程是两层同名目录：

```text
pdg2pdf-android/                 # Git 仓库根目录（克隆后的目录）
├── pdg2pdf/                     # Python 引擎真源：converter.py、intake.py、tests/ 等
├── docs/                        # GitHub 文档、测试说明、徽章
└── pdg2pdf-android/             # Android Gradle 工程
    ├── app/src/main/java/       # Java UI、SAF、日志查看器等
    ├── app/src/main/res/        # 布局、图标、字符串
    ├── app/src/main/python/     # 随 APK 打包的 Python 副本
    └── tools/                   # Java 主机测试、文案契约、教程生成器
```

| 想改什么 | 去哪 |
|---|---|
| 解包、密码、输入识别、PDF 组装 | `pdg2pdf/` |
| Android UI、SAF、服务、日志存储与展示 | `pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/` |
| 布局、图标、字符串 | `pdg2pdf-android/app/src/main/res/` |
| 教程和 FAQ 文案 | `pdg2pdf-android/tools/build_guide.py`，再生成 HTML 与 `docs/GUIDE.md` |
| 解码算法 / 原生库 | `native/pdg57f10/`、`native/djvu-decoder/`，改完需重新交叉编译 `.so` |

### Python 双份代码

`pdg2pdf-android/app/src/main/python/pdg2pdf/` 是 APK 内置副本。`syncPdg2pdfEngine` 会在构建前从仓库根的 `pdg2pdf/` 同步 `*.py` 和 `*.txt`；如果当前构建环境跳过该任务，提交前必须手动核对：

```bash
cmp -s pdg2pdf/converter.py \
  pdg2pdf-android/app/src/main/python/pdg2pdf/converter.py
cmp -s pdg2pdf/intake.py \
  pdg2pdf-android/app/src/main/python/pdg2pdf/intake.py
```

## 本地验证

以下命令从 Git 仓库根目录执行。

### Python

```bash
# 如需原生解码路径，按 docs/TESTING.md 放置本机编译的 .so；缺少时相关用例可能 skip
PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests
```

### Java 主机测试与文案契约

`DiagnosticLogTest` 需要 `org.json` JAR；完整 classpath 和逐条命令见 [`docs/TESTING.md`](docs/TESTING.md)。快速方式：

```bash
JSON_JAR=$(find "$HOME/.gradle/caches" -name 'json-20160810.jar' | head -1)
rm -rf /tmp/pdg-java-test && mkdir -p /tmp/pdg-java-test

javac -encoding UTF-8 -cp "$JSON_JAR" -d /tmp/pdg-java-test \
  pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/*.java \
  pdg2pdf-android/tools/*.java

for t in DocumentIdsTest NameRulesTest ReleaseNotesTest ScanGuardTest \
         VersionTagTest DiagnosticLogTest ContentCopyTest; do
  java -cp "/tmp/pdg-java-test:$JSON_JAR" "$t"
done
```

### Android 构建

```bash
cd pdg2pdf-android
export JAVA_HOME=/path/to/jdk-25
export ANDROID_HOME=/path/to/android-sdk
./gradlew assembleDebug
```

## 第三方参考实现与许可

项目使用的开源组件、密码表和参考实现来源记录在 `NOTICE`。移植或参考第三方代码时，应保留原作者版权、许可声明和来源链接；新增依赖前确认其许可证与分发要求。用户提供或明确授权参考的源码，也应在提交说明或 `NOTICE` 中保留可追溯来源。

## 行为准则

见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。讨论问题时对事不对人，不进行人身攻击。

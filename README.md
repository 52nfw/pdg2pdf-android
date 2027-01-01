<div align="center">

<img src="docs/banner.svg" width="100%" alt="PDG → PDF · 安卓版">

**把超星「读秀」的 PDG 扫描页，在手机上直接变成 PDF。**

转换全程本地离线；唯一会联网的是「检查更新」，可在设置里关掉 —— 单色页按 CCITT G4 原样嵌入，彩色页保留 JPEG 原样。

[![License](docs/badges/license.svg)](LICENSE)
[![Platform](docs/badges/platform.svg)](#系统要求)
[![Python](docs/badges/python.svg)](pdg2pdf/)
[![Tests](docs/badges/tests.svg)](docs/TESTING.md)
[![Release](docs/badges/release.svg)](https://github.com/52nfw/pdg2pdf-android/releases/latest)

[**⬇ 下载 APK**](https://github.com/52nfw/pdg2pdf-android/releases/latest) · [完整手册](docs/GUIDE.md) · [更新日志](CHANGELOG.md) · [快速开始](#快速开始) · [常见问题](#常见问题) · [自己编译](docs/BUILD.md)

<sub>思路由人提出，代码主要由 AI 在人的审阅与真机实测下完成 —— 若你在意这一点，请先读[这一节](#这个项目是-ai-写的但想法是人出的)。</sub>

</div>

---

## 这是什么

读秀导出的资料是 `PDG` 格式（`cov001.pdg`、`!00001.pdg`、`bok001.pdg`……），只能在特定阅读器里翻页，复制、批注、打印、传到手机上都别扭。市面上能转的工具基本都在 Windows 桌面上跑，还要挂一个闭源 DLL。

这个项目把整条链路搬到了 Android：**选包 → 试密码 → 解码 → 拼 PDF**，全部在手机本地完成，一根网线都不用插。

| 你手里是 | 它能不能吃 |
|---|---|
| `.zip` / `.uvz` / `.cbz` 压缩包（含加密包） | ✅ 自动识别超星命名族，自动试密码 |
| 一个文件夹，里面散着 `.pdg` | ✅ 可选择「包含子文件夹」，最多 25 层 |
| 单个 `.pdg` / `.jpg` / `.tif` | ✅ 单页转换 |
| 一整排书，几十个包 | ✅ 批量串行，切后台继续跑 |

## 为什么是它

- **无损优先**。单色扫描页本来就是 1-bit 位图，直接按 CCITT G4 / Flate 塞进 PDF；彩色页把原 JPEG 流原样搬进去。不二次编码 = 字不糊、体积不膨胀。
- **密码不是玄学**。内置 61,366 条读秀密码，按实际命中频率排序；ZipCrypto 与 WinZip AES-128/192/256 都支持，AES 走 PBKDF2-SHA1 校验，密码对不对一试便知。
- **转换链路不联网**。没有账号、没有上传、没有统计，断网、飞行模式一样转。1.23.0 起仅有可选的「检查更新」访问 GitHub Releases，读取版本号和 Release 说明，设置里可关；关掉后 App 不主动发起更新请求。
- **文件名不会退化成 `input.pdf`**。包名是下载器自动起的那种（`input`、`download`、`新建文件夹`、纯数字 SS 号）时，会去包里找真书名；找不到就老实退回包名，不自己编。
- **DjVu 页自己解，不指望外部程序**。有些超星包的页面其实是 DjVu（`HH` 容器里塞 `AT&TFORM…DJVU`），旧版只会去调 `ddjvu`，手机上必然 0 页。1.26.0 起随包带 `libpdg2pdf_djvu.so`（Rust，`djvu-rs`，MIT），295 页真实样本与 DjVuLibre 逐页比对 295/295 像素一致；黑白页按 1bpc 直通，体积还小了两成。
- **说人话的错误**。整包都是 0xFF 的「壳包」会直接告诉你"这个包没有正文"，而不是刷 383 行 `Skipped unrecognized file`。

> 和桌面版 [pdg2pdf-linux](https://github.com/dandelions/pdg2pdf-linux) 的关系：本项目起源于它，Python 引擎在它的骨架上改写，Android 端是全新的（Chaquopy 桥 + 原生解码器 + Java UI）。两者不是替代关系，是"同一套思路的两个壳"。

## 功能一览

| 能力 | 说明 |
|---|---|
| 输入识别 | ZIP/UVZ/本质为 ZIP 的 CBZ、文件夹、单个 PDG/图片/简单 PDF；7z/RAR/CBR/GZIP/PDZ/EPUB/Office 等会明确提示“暂不支持或需先解包”，不会伪装成可转换 |
| 密码 | 内置 61,366 条，自选 TXT 与手动密码合并去重；UTF-8/GBK/Big5 字节候选；「快速模式」只试前 1,285 条高频密码 |
| 页面类型 | 57F10、00H、02H 双色页；10H、6xH 等彩色页；TIFF 兜底（G4 零重编码、LZW/PackBits 解码）；DjVu 载荷页（JB2 文字层 + IW44 背景层，1.26.0 起内置解码器直解） |
| 元数据 | 书名 / 作者 / 出版社 / 出版日期 / ISBN / SS 号 / 中图分类，来自 `bookinfo.dat` 或 `meta.xml` |
| 书签 | 优先读 `bookcontents.dat`（十进制页码 + 层级码）；包内没有目录时按页兜底生成「第 N 页」，首末页命名封面 / 封底 |
| 排版 | 全书统一页宽，等比缩放，不裁字 |
| 批量与诊断 | 多包串行；失败清单（书名 + 原因）；最近 30 次转换保存在本机，可在「日志与诊断」中筛选、复制、导出 TXT 或清空 |
| 后台 | 前台服务 + `PARTIAL_WAKE_LOCK`（6 小时）+ 转换线程提到前台优先级；可申请忽略电池优化，但不保证所有 ROM 息屏后完全不降频 |
| 命名 | 三级取名：包名 → 包内唯一顶层目录名 → bookinfo 书名 → 包名兜底；另有自定义模板（见下表） |
| 界面 | 左边缘滑入侧边栏：设置 / 使用教程 / 常见问题 / 检查更新 / 日志与诊断 / 开源地址 / 关于；设置项即时保存（手势返回也不丢） |
| 内置文档 | 侧边栏「使用教程」「常见问题」是两个独立页面（`guide.html` / `faq.html`），由 `tools/build_guide.py` 与 `docs/GUIDE.md` 同源生成 |
| 更新 | 启动时静默问一次 GitHub Releases，有新版本在侧边栏亮红点；点开后弹窗正文就是该版 Release 里的更新日志原文（带发布日期），按钮「去下载」/「以后再说」，**不强制更新** |

命名模板可用字段：`{title}` `{author}` `{publisher}` `{pubdate}` `{isbn}` `{ssid}` `{pages}` `{clc}`（默认模板 `{title}_{author}`，不带页数尾巴）

## 工作原理

```mermaid
flowchart LR
    A[ZIP / 文件夹 / 单页] --> B{加密?}
    B -- ZipCrypto --> C[传统解密]
    B -- WinZip AES --> D[PBKDF2-SHA1 + AES-CTR]
    B -- 否 --> E[直接读]
    C --> E
    D --> E
    E --> F[读 140 字节 PDG 头<br/>判断页类型]
    F --> G{类型}
    G -- 57F10 / 00H / 02H --> H[libpdg57f10.so<br/>C 原生解码]
    G -- 10H / 6xH / TIFF --> I[Pillow / 自研 TIFF 回退]
    G -- DjVu 载荷 --> M[libpdg2pdf_djvu.so<br/>Rust djvu-rs 渲染]
    H --> J[1-bit 位流 / JPEG 流]
    I --> J
    M --> J
    J --> K[pypdf 组装<br/>书签 + 元数据 + 统一页宽]
    K --> L[PDF]
```

三层结构，各管一段：

```
pdg2pdf/                 Python 引擎（也能在桌面单独跑）
pdg2pdf-android/         Android 壳：Java UI + Chaquopy 桥
native/pdg57f10/         C 解码器源码，arm64 预编译后放进 jniLibs
native/djvu-decoder/     DjVu 解码器（Rust 薄封装 + djvu-rs），同上
```

仓库里的 `pdg2pdf/` 只跟 Python 模块（源码 + 测试），不放 README、许可文本和 `.so`；两个原生库的**预编译产物**只放在 `pdg2pdf-android/app/src/main/jniLibs/arm64-v8a/`。想在桌面上跑引擎，`libpdg57f10.so` 自己用 gcc 编一份，`libpdg2pdf_djvu.so` 用 cargo 编一份，都放到 `pdg2pdf/` 下（命令见 [native/djvu-decoder/README.md](native/djvu-decoder/README.md) 与 [docs/BUILD.md](docs/BUILD.md)）；DjVu 那一个不放也行，引擎会退回外部 `ddjvu`，两者都没有才报中文错误。

为什么解码要下沉到 C：PDG 的位平面变换在 Python 里逐块处理太慢，丢给原生库后 287 页从"能跑"变成"2 秒级"。Python 侧只负责解包、判类型、拼 PDF，失败才回退纯 Python 路径。

## 使用手册（App 内同源）

App 侧边栏有 **使用教程** 与 **常见问题** 两个入口，**各自是一个独立页面**：教程是 `assets/guide.html`（13 节，只讲"怎么用"），常见问题是 `assets/faq.html`（8 条，只答"为什么"）。两页互不包含，也不靠锚点在同一份文档里跳来跳去——点哪一项，进来就只有那一份内容。

仓库里这份 [docs/GUIDE.md](docs/GUIDE.md) 把两页合成一份完整文档，方便在 GitHub 上顺序读。三者由 `pdg2pdf-android/tools/build_guide.py` **一次生成**（HTML 两份 + Markdown 一份），改内容只改脚本，所以不会出现"App 里说一套、GitHub 上写另一套"。

教程 13 节，重点在你自己会踩的地方：

| 节 | 你会在这里找到 |
|---|---|
| 一分钟上手 | 三步走完，含“第一次安装被拦”的处理 |
| 支持的输入 | 压缩包、文件夹、单文件入口，以及超星命名族排序规则（`cov001` → `!00001` → `fow` → 正文 → `bok/leg/dir` → `bac001`） |
| 密码是怎么试出来的 | 手动/内置/自选表的合并顺序、UTF-8/GBK/Big5 编码候选、ZipCrypto 与 AES 校验方式、自选密码表格式 |
| 输出在哪、文件叫什么 | 三级取名规则、被判为"没信息量"的完整名单、8 个模板变量 |
| 书签是怎么来的 | `bookcontents.dat` 解析规则、包内无目录时的兜底、判错会怎样 |
| 批量转换与后台运行 | 为什么是串行、前台服务 + 唤醒锁 + 线程优先级三件套 |
| 设置项逐条说明 | 每个开关到底改了什么 |
| 避坑清单 | **23 条**，从"别在网盘里直接转"到"包里没书名时只能显示 SS 号" |
| 错误信息对照表 | **16 行**，左边是弹窗原文，右边是真因与处置（文案逐字从源码抄出） |
| 速度与体积 | 实测数字，以及"PDF 比包大是正常的"为什么 |
| 更新与版本 | 「检查更新」怎么工作、弹窗里显示什么、怎么彻底关掉联网 |
| 隐私 | 到底有没有联网（转换链路 100% 离线） |
| 出问题怎么反馈 | 需要带什么信息才能定位 |

常见问题覆盖 DJVU/PDF/EPUB 等输入边界、架构支持、串行队列、非扫描文档、`input.pdf` 命名、关闭更新检查、升级保留设置和更新红点；末尾附“对照错误文案 → 查看/导出诊断日志 → 提 issue”的排查路径。条目数量以 `tools/build_guide.py` 生成结果为准，避免文档数字再次漂移。

## 快速开始

1. 到 [Releases](https://github.com/52nfw/pdg2pdf-android/releases/latest) 下载 `pdg2pdf-android-vX.Y.Z-arm64-debug.apk`
2. 手机上允许「安装未知来源应用」
3. 打开后在首页选择「压缩包」「文件夹」或「单文件」，再点「开始转换」
4. 默认输出到 `下载/PDG2PDF`，可在设置里改

装不上、转不动、密码试不出来？先看 App 里侧边栏的「常见问题」，或 [docs/GUIDE.md](docs/GUIDE.md)。

## 自己编译

```bash
git clone https://github.com/52nfw/pdg2pdf-android.git
cd pdg2pdf-android/pdg2pdf-android
./gradlew assembleDebug
```

需要 JDK 25、Android SDK 36、NDK 28.2。仓库里已带两个 arm64 预编译库（`libpdg57f10.so`、`libpdg2pdf_djvu.so`），直接 `assembleDebug` 就能出包；只有改了 C / Rust 源码才需要重编（前者用 NDK clang，后者要 Rust + `aarch64-linux-android` target，命令在 [native/djvu-decoder/README.md](native/djvu-decoder/README.md)）。完整依赖、签名配置、以及三个"会让人卡半天"的坑（Chaquopy 许可、`JAVA_TOOL_OPTIONS` 信任库、引擎同步任务），写在 [docs/BUILD.md](docs/BUILD.md)。

## 测试

| 层 | 命令 | 现状 |
|---|---|---|
| Python 引擎（仓库根目录执行） | `PYTHONPATH=. python3 -m pytest -q pdg2pdf/tests` | 137 passed / 1 skipped |
| Java 纯逻辑与文案契约（host JVM） | `javac` + `java DocumentIdsTest / NameRulesTest / ReleaseNotesTest / ScanGuardTest / VersionTagTest / DiagnosticLogTest / ContentCopyTest` | 5/5 · 27/27 · 36/36 · 13/13 · 11/11 · 34/34 · 32/32 |

跑 Python 那套要先有两个桌面 `.so`：`libpdg57f10.so`（`gcc -O2 -shared -fPIC -o pdg2pdf/libpdg57f10.so native/pdg57f10/*.c -lm`）和 `libpdg2pdf_djvu.so`（`cd native/djvu-decoder && cargo build --release && cp target/release/libpdg2pdf_djvu.so ../../pdg2pdf/`）。缺了它们，AES 与 DjVu 两组用例会 skip，不是失败。

`DocumentIdsTest` 里有一条专门复现"`DocumentsContract.isTreeUri()` 对四段 URI 误判导致递归失效"的 bug —— 这类问题只在真机 SAF 上出现，所以留在回归里。命名规则（`NameRulesTest`）覆盖了 `input`、`input-3`、`input (2)`、`input.zip`、`新建文件夹`、`download`、纯数字、全无信息量兜底这些你实际会遇到的包名。细节见 [docs/TESTING.md](docs/TESTING.md)。

## 系统要求

- Android 7.0（API 24）以上
- **arm64-v8a**（近几年的手机都是；x86 模拟器与老 32 位设备不支持）
- 存储权限（读取你选的目录、写入输出目录）
- 网络仅用于「检查更新」，可关

## 常见问题

<details>
<summary><b>为什么提示「包内 N 页全部是纯空白数据」？</b></summary>

这个包里的每一页解出来都是 `0xFF`（全白），说明包本身是空壳/占位，不是解码失败。整包通常只有几百 KB、每页约 500 字节，可以作为旁证。换一个包试试。
</details>

<details>
<summary><b>密码表里 6 万条都试过了还是不对？</b></summary>

可能是私有密码不在公开集合、包本身损坏，或密码复制后含不可见字符。应用会为每条文本密码生成 UTF-8、GBK、Big5 字节候选；可在首页第 2 步挂自选 TXT 表，或长按密码卡片临时输入。`#` 开头的行也按真实密码处理。
</details>

<details>
<summary><b>为什么文件名叫 <code>input.pdf</code> / <code>input-3.pdf</code>？</b></summary>

1.22.0 及更早版本直接照抄压缩包名——包本身叫 `input.zip`，结果就是一排 `input.pdf`。1.23.0 起改成三级取名：包名有意义就用包名，包名是 `input`、`download`、`新建文件夹`、纯数字这类才去包里找书名，都没有才退回包名。旧文件不会自动改名，删掉重转一次即可。
</details>

<details>
<summary><b>转出来的 PDF 比原包大很多，正常吗？</b></summary>

正常。单色页在 PDG 里是高度压缩的位平面数据，转成 PDF 的 CCITT G4 后体积会变，但**画质没有任何损失**——两者都是 1-bit，重编码只是换容器。真要压体积，只能上 JPEG 有损压缩，我们没有默认这么做。
</details>

<details>
<summary><b>会不会偷偷上传我的书？</b></summary>

不会。转换链路里没有任何网络请求：1.22.0 及更早版本连 `INTERNET` 权限都没有申请。1.23.0 起为了「检查更新」才加了这条权限，而它只访问 `api.github.com` 取版本号与该版本 Release 正文，不带任何本机信息；在设置 → 更新里关掉后，App 不会再发任何请求。断网跑一遍转换就能验证主流程与网络无关。
</details>

<details>
<summary><b>侧边栏的红点是什么意思，必须更新吗？</b></summary>

只是提醒，不强制。发现 GitHub 上有更新版本时，版本号那行变蓝、左侧亮红点；点开后弹出的是「发现新版本 vX」，正文就是**该版本在 GitHub 上写的更新日志原文**（标题、列表、代码都保留，带发布日期），日志长就在弹窗里滚动，看完再决定装不装。转换功能与版本无关，不装照样用。
</details>

<details>
<summary><b>为什么不做 x86 / 32 位 / iOS？</b></summary>

解码器是 arm64 汇编级优化的 C 代码，多架构意味着多份 `.so` + 多套测试。目前优先级是「把 arm64 做扎实」。需要别的架构可以提 issue。
</details>

<details>
<summary><b>能转 DJVU / PDF / EPUB 吗？</b></summary>

分情况看。**PDG 包里藏着的 DjVu 页面**能转——1.26.0 起解码器随包分发，手机上直接出 PDF，295 页真实样本与 DjVuLibre 逐页比对完全一致。**独立的 `.djvu` 文件**还不支持。简单、未加密的 PDF 可作为页面素材参与组装，但复杂加密 PDF、表单和重排版不保证；EPUB、Office 等流式文档不是扫描书包，7z/RAR/CBR 等容器也需要先在电脑上解包。
</details>

## 已知限制

- 页面顺序按超星命名族固定（`cov001` 封面 → `!0000x` → `bok/leg/fow/dir` → `bac` 封底），命名不规范的自制包可能乱序
- 包里既没有顶层目录名、也没有 `bookinfo.dat` / `meta.xml` 的（例如只有一层 `12048959/` 的包），文件名只能显示 SS 号
- 密码只在本地表里找，不联网、不爆破
- 批量是串行设计（一本一本），没有并发——为了内存与稳定性
- 更新检查走 `api.github.com`，国内网络可能超时；超时静默失败，不影响转换，也不影响你手动去看 Release
- 只发 debug 签名包；正式签名需要你自己的 keystore

## 路线图

- [x] App 内置使用教程与常见问题（1.22.0）
- [x] 文件名兜底规则 + 检查更新（1.23.0）
- [x] 更新弹窗里直接显示该版 Release 原文（1.25.1）
- [x] 内置 DjVu 解码器，整本 DjVu 载荷的书在手机上也能转（1.26.0）
- [x] 应用内诊断日志查看、筛选、复制/导出与清空（1.27.0）
- [ ] 真机截图与动图（欢迎 PR 贡献）
- [ ] 转换队列的暂停/继续
- [ ] 输出目录自定义 + SAF 持久授权
- [ ] 更完整的 PDG 页类型覆盖（10H 彩色页的边界样本）
- [ ] x86_64 / armeabi-v7a 的支持评估
- [ ] 英文界面

有想做的，去 [Issues](https://github.com/52nfw/pdg2pdf-android/issues) 提，别憋着。

## 这个项目是 AI 写的，但想法是人出的

先把话说在前面，省得你读到一半才发现不合口味。

**想法是人出的。** 要解决什么问题、读秀的包到底长什么样、无损优先还是省体积优先、密码该怎么找、界面上该有几颗按钮、哪句报错值得说人话——这些判断来自一个天天用这工具的人，是在几十本真书、几百次失败里磨出来的，不是让模型自由发挥。

**代码主要是 AI 写的。** 具体到每一行 Python、Java、XML，大部分由 AI 在人的指令下产出；人负责定方向、挑毛病、拿真机验、打回来重写。当前主机测试为 Python 137 项通过、1 项按环境跳过，Java/文案契约 158 项通过；这些自动化用例能锁住已复现的问题，但不能替代真机 SAF、系统分享和厂商后台策略验收。

**所以：** 如果你的组织、项目或个人原则不接受 AI 参与创作，这个工具就不适合你。不用勉强，桌面端的 [pdg2pdf-linux](https://github.com/dandelions/pdg2pdf-linux) 很好用，自己重写一个也很好。我们不会为了讨好谁而谎称"纯手工打磨"。

如果你只关心它能不能把你的书稳稳当当转成 PDF，那就够了。

## 参与贡献

欢迎 issue、PR、样本包（脱敏后的失败样本最有价值）。请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。提交代码请附带能复现问题的测试——这个项目的规矩是"没测试的修复不算修复"。

## English

<details>
<summary><b>PDG → PDF for Android — what it does</b></summary>

Chaoxing / Duxiu ("读秀") exports scanned books as `PDG` page files, readable only in their proprietary viewer. This app converts those packages to plain PDF **on the phone**, offline.

- Input: `.zip` / `.uvz` / `.cbz` (encrypted or not), a folder of `.pdg` files (recursive up to 25 levels), or a single page
- Lossless by default: 1-bit scans are embedded as CCITT G4 / Flate, color pages keep their original JPEG stream — no re-encoding, no blurred text
- Ships with a 61,366-entry password list (ZipCrypto + WinZip AES-128/192/256), custom TXT and manual passwords, and UTF-8/GBK/Big5 byte candidates; conversion itself is local. Since 1.23.0 the app requests `INTERNET` only for an optional GitHub release update check (off switch in Settings → 更新)
- Output names never degrade to `input.pdf`: package name → single top-level folder → `bookinfo.dat` title → package name as the last resort
- Batch queue, foreground service, bookmarks from `bookcontents.dat`, metadata and filename templates
- Input sniffing gives actionable Chinese messages for unsupported 7z/RAR/CBR/GZIP/PDZ/EPUB/Office containers; an in-app diagnostic log viewer supports filtering, copy/export and clearing the last 30 conversion records
- Built-in offline manual (tutorial + FAQ), generated from `tools/build_guide.py` into the app assets and `docs/GUIDE.md`
- Some Chaoxing packages store DjVu payloads inside `.pdg` files. Since 1.26.0 a DjVu decoder ships with the APK (`libpdg2pdf_djvu.so`, Rust, `djvu-rs`, MIT — 295/295 pages pixel-identical to DjVuLibre), so those books convert offline on the phone instead of failing with `No pages could be converted`
- Architecture: Java UI → Chaquopy (CPython 3.12) → Python engine → native decoders (`libpdg57f10.so` for PDG bit planes, `libpdg2pdf_djvu.so` for DjVu payloads, both arm64)

Build: JDK 25 + Android SDK 36 + NDK 28.2, `./gradlew assembleDebug` inside `pdg2pdf-android/`. Details in [docs/BUILD.md](docs/BUILD.md).

License: MIT for original code. Upstream notices in [NOTICE](NOTICE). This project converts files you already have; it does not distribute or provide any book content.

One thing worth saying up front: **the ideas are human, most of the code was written by AI** under human direction, review and real-device testing. If AI involvement disqualifies a project for you, that is a fair position — just don't force yourself to use it.

</details>

## 许可与致谢

自研部分以 **MIT** 许可发布，版权归 **小小随风**。改编来源、第三方组件与密码表出处见 [NOTICE](NOTICE)。

特别感谢：[pdg2pdf-linux](https://github.com/dandelions/pdg2pdf-linux)（dandelions）、[pdg_decoder](https://github.com/100apps/pdg_decoder)（100apps）、Chaquopy、pypdf、Pillow、CPython。

## 免责声明

本项目只提供格式转换能力，**不提供、不分发任何书籍内容**，也不提供任何绕过付费阅读的手段。请只转换你有权使用的文件，遵守当地法律与平台条款。因使用本工具产生的任何版权纠纷，由使用者自行承担。

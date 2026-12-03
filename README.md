# PDG → PDF（安卓版）

把超星「读秀」导出的 PDG 扫描页转成 PDF 的安卓应用。ZIP / UVZ / CBZ 压缩包、含 `.pdg` 的文件夹、单个 PDG 都能转；单色页按 CCITT G4 / 1-bit Flate **原样嵌入**，彩色页保留 JPEG 原样，不做二次重编码，所以文件小、字迹不糊。

- 纯本地运行，不联网、不上传任何内容
- 内置 61,366 条读秀密码表，加密包自动试密码（支持 ZipCrypto 与 WinZip AES-128/192/256）
- 文件夹批量：可递归子文件夹（限 25 层、5 万条目预算），一本一本串行转
- 前台服务 + 唤醒锁，切到后台也继续全速跑
- 书签（`bookcontents.dat` / `meta.xml`）、书名/作者/出版社元数据、全书统一页宽
- v1.18 起：文件名规则（压缩包名 / 书名_SS号 / 自定义模板）、失败清单、转换日志导出、左边缘滑入的侧边栏
- v1.19.6：侧边栏与「关于与开源许可」页各有一个跳回本仓库的入口（同一套图标与行样式）

## 目录结构

```
pdg2pdf/            Python 转换引擎（本仓库主体，可单独在桌面用）
  pdg2pdf/*.py
  pdg2pdf/builtin_passwords.txt   内置密码表（按命中频率排序）
  tests/                          pytest 用例
pdg2pdf-android/    Android 工程（Chaquopy + Java UI）
  app/src/main/java/com/pdg2pdf/android/
  app/src/main/python/            构建时由 ../pdg2pdf/pdg2pdf 同步进来的副本
  app/src/main/jniLibs/arm64-v8a/libpdg57f10.so
native/pdg57f10/    C 解码器源码（PDG 57F10 / 00H / 02H，AES-CTR）
```

## 构建

依赖：JDK 25、Android SDK 36（build-tools 36.0.0）、NDK 28.2、Python 3.12（测试用）。

```bash
export JAVA_HOME=/path/to/jdk25
export ANDROID_HOME=/path/to/android-sdk
cd pdg2pdf-android
./gradlew assembleDebug
# 产物：app/build/outputs/apk/debug/app-debug.apk
```

构建时 `syncPdg2pdfEngine` 任务会把 `../pdg2pdf/pdg2pdf/*.py` 同步进 `app/src/main/python/pdg2pdf/`，再打进 APK——这么做是为了避免「改了引擎却没进包」这类事故。

自行编译 C 解码器（arm64）：

```bash
$ANDROID_HOME/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang \
  -O2 -shared -fPIC -o pdg2pdf-android/app/src/main/jniLibs/arm64-v8a/libpdg57f10.so \
  native/pdg57f10/pdg57f10.c native/pdg57f10/aes_ctr.c -lm
```

## 测试

```bash
# Python 引擎（需要 djvulibre：apt install djvulibre-bin）
cd pdg2pdf && PYTHONPATH=. python3 -m pytest -q tests
# 当前 48 passed

# Java 侧纯逻辑（host JVM，无需安卓）
javac -d /tmp/t pdg2pdf-android/app/src/main/java/com/pdg2pdf/android/{NameRules,ScanGuard,DocumentIds}.java \
      pdg2pdf-android/tools/*.java
java -cp /tmp/t NameRulesTest && java -cp /tmp/t ScanGuardTest && java -cp /tmp/t DocumentIdsTest
```

## 已知边界

- 只做 arm64-v8a（现代手机够用；模拟器与旧 32 位设备不支持）
- 加密包密码只能从密码表或用户自选表里找，不联网、不爆破
- 整包都是空白数据（每页 0xFF）的「壳包」会直接报错：那是包的问题，不是解码器的问题
- 页面顺序按超星命名族固定（cov001 封面、!0000x、bok/leg/fow/dir、bac 封底）

## 许可与致谢

自研部分以 MIT 许可发布，版权归 **小小随风**。

上游与第三方：

- [pdg2pdf-linux](https://github.com/dandelions/pdg2pdf-linux)（dandelions，MIT）：桌面端转换骨架与 PDF 组装思路，本项目在其基础上改写；
- [pdg_decoder](https://github.com/100apps/pdg_decoder)（100apps，MIT）：PDG 解密算法的参考实现；
- Chaquopy（MIT，开源版）：在 Android 里跑 CPython 3.12；
- pypdf（BSD-3-Clause）、Pillow（HPND）、zlib（zlib License）、Python 3.12（PSF）；
- 内置密码表参考 ShadowLibrary（SophIA）公开整理的读秀密码表与「按 GBK 编码试密码」的做法，仅使用公开密码数据，未引入其代码，也未使用其依赖的 Windows 闭源 `PdgView.dll`。

完整清单见 `NOTICE` 与 `pdg2pdf-android/app/src/main/assets/licenses/`。

## 免责

本项目仅做格式转换，不提供、不分发任何书籍内容。请只转换你有权使用的文件，遵守当地法律与平台条款。

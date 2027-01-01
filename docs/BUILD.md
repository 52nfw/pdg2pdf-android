# 构建指南

## 环境

| 组件 | 版本 | 说明 |
|---|---|---|
| JDK | 25 | AGP 9.x 要求 17+，本项目在 25 上验证 |
| Android SDK | 36（build-tools 36.0.0） | `compileSdk = 36`、`targetSdk = 36` |
| NDK | 28.2.13676358 | 只有重新编译 C 解码器时才需要 |
| Gradle | 9.5.0（wrapper 内置） | 不用自己装 |
| Python | 3.12 | Chaquopy 内置；桌面跑引擎测试时需要本机 Python 3.12 |

Chaquopy 用的是**开源版**（`com.chaquo.python`，MIT），免费但有构建次数/体积上的限制说明，商用请先读它的许可。

## 构建 APK

```bash
export JAVA_HOME=/path/to/jdk-25
export ANDROID_HOME=/path/to/android-sdk
export ANDROID_SDK_ROOT=$ANDROID_HOME

cd pdg2pdf-android
./gradlew assembleDebug
# 产物：app/build/outputs/apk/debug/app-debug.apk
```

首次构建会做三件慢事：下载 Gradle 发行包、下载 AGP/Chaquopy 依赖、让 Chaquopy 拉 `pillow` 与 `pypdf` 的 wheel。国内网络建议先配好镜像。

### 校验产物

```bash
$ANDROID_HOME/build-tools/36.0.0/aapt2 dump badging app/build/outputs/apk/debug/app-debug.apk | head -2
# package: name='com.pdg2pdf.android' versionCode='48' versionName='1.27.0' ...
```

版本号只在 `app/build.gradle.kts` 的 `versionCode` / `versionName` 两处。改版本时顺手更新 `docs/badges/release.svg` 与 `docs/badges/tests.svg`——它们是仓库里的静态 SVG（不走 shields.io，因为国内访问不稳），不跟 Release 自动同步。

## 三个会让你卡半天的坑

**1. `JAVA_TOOL_OPTIONS` 与 TLS 信任库**

在没有系统 CA 的环境（容器、精简 Linux）里，Gradle 会报 `PKIX path building failed`。指定一份信任库即可：

```bash
export JAVA_TOOL_OPTIONS="-Djavax.net.ssl.trustStore=/path/trust.p12 \
  -Djavax.net.ssl.trustStorePassword=changeit \
  -Djavax.net.ssl.trustStoreType=PKCS12"
```

**2. 代理变量会毒化 Gradle 守护进程**

`HTTP_PROXY` 之类如果指向一个不通的地址，构建会挂在下载阶段。企业网络下宁可显式在 `gradle.properties` 里配 `systemProp.https.proxyHost`，也不要留着环境变量污染子进程：

```bash
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy ALL_PROXY all_proxy
```

**3. 引擎源码同步（`syncPdg2pdfEngine`）**

`app/src/main/python/pdg2pdf/` 是**构建时从仓库根目录 `pdg2pdf/` 同步进来的副本**。Gradle 工程根目录是 `pdg2pdf-android/`，因此相对路径为 `../pdg2pdf`：

```kotlin
val upstreamPython = rootProject.file("../pdg2pdf")
val syncPdg2pdfEngine = tasks.register<Sync>("syncPdg2pdfEngine") { ... }
```

- 仓库结构必须保持为 Git 根目录下 `pdg2pdf/` 与 `pdg2pdf-android/` 两个平级目录；路径不存在时同步任务会按 `onlyIf` 跳过，可能把旧 Python 副本打进 APK。
- 日常修改应改根目录 `pdg2pdf/`；若构建环境跳过同步或需要立即核对，手动比较/复制 `*.py` 与 `*.txt` 到 `app/src/main/python/pdg2pdf/`。
- 这个任务的由来是一次真实事故：改了引擎却没进包，测了半天以为是解码问题。发布前仍应解压 APK 内 `assets/chaquopy/app.imy`，确认新增模块和符号已编译进包。

## 重新编译 C 解码器

```bash
NDK=$ANDROID_HOME/ndk/28.2.13676358
$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang \
  -O2 -shared -fPIC \
  -o pdg2pdf-android/app/src/main/jniLibs/arm64-v8a/libpdg57f10.so \
  native/pdg57f10/pdg57f10.c native/pdg57f10/aes_ctr.c -lm
```

Windows 上把 `linux-x86_64` 换成 `windows-x86_64`，`clang` 换成 `clang.cmd`。

## 重新编译 DjVu 解码器（Rust）

`libpdg2pdf_djvu.so` 是 `native/djvu-decoder/`（Rust 薄封装 + `djvu-rs`，MIT）交叉编译出来的。仓库已带 arm64 产物，只有改了那份 Rust 源码才需要重编：

```bash
rustup target add aarch64-linux-android

NDK=$ANDROID_HOME/ndk/28.2.13676358
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER=$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang

cd native/djvu-decoder
cargo build --release --target aarch64-linux-android
$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip --strip-debug \
  target/aarch64-linux-android/release/libpdg2pdf_djvu.so
cp target/aarch64-linux-android/release/libpdg2pdf_djvu.so \
   ../../pdg2pdf-android/app/src/main/jniLibs/arm64-v8a/
```

桌面侧跑引擎测试也想用内置解码器，就别加 `--target`，直接 `cargo build --release`，把 `target/release/libpdg2pdf_djvu.so` 拷到 `pdg2pdf/` 下即可（ctypes 会自己找到）。导出符号、PNM 格式约定与校验数据见 [native/djvu-decoder/README.md](../native/djvu-decoder/README.md)。

**注意**：`pdg2pdf-android` 的 gradle 同步任务只拷 `*.py`，不拷 `.so`。换了引擎目录里的 Python 文件不影响 jniLibs；反之改了 `converter.py` 的 DjVu 分支要确认库还在 `jniLibs/arm64-v8a/`。

## Release 签名

仓库里不带任何 keystore（`.gitignore` 里挡了 `*.jks/*.keystore/*.p12`）。自己发版：

```kotlin
// app/build.gradle.kts
android {
    signingConfigs {
        create("release") {
            storeFile = file(System.getenv("KEYSTORE_PATH") ?: "release.jks")
            storePassword = System.getenv("KEYSTORE_PASS")
            keyAlias = System.getenv("KEY_ALIAS")
            keyPassword = System.getenv("KEY_PASS")
        }
    }
}
```

不要用 debug 签名发正式包：debug key 到期（约 30 年）与升级覆盖都会出问题。

## 常见构建报错

| 报错 | 原因 |
|---|---|
| `could not find symbol R.id.xxx` | 布局 id 拼错或没写 `@+id/` |
| `Chaquopy: pip install failed` | 网络或缺少 wheel；看 `build/python` 下的日志 |
| `libpdg57f10.so not found` | `jniLibs/arm64-v8a/` 里没有 `.so`，或 ABI 过滤把 arm64 排除了 |
| 装到手机后转整本 DjVu 的书报「没有可用的 DjVu 解码器」 | `jniLibs/arm64-v8a/libpdg2pdf_djvu.so` 缺失，或 `abiFilters` 没带 arm64-v8a；重编见上一节 |
| APK 装到手机后闪退（无 Python） | 设备不是 arm64，或 Chaquopy 的 `abiFilters` 与设备不匹配 |

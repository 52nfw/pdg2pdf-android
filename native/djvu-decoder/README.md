# libpdg2pdf_djvu.so —— 内置 DjVu 解码器

把「超星 PDG 里塞的 DjVu 载荷」渲染成 PNM（P4/P5/P6），给 Python 引擎用 ctypes 调。
桌面版和安卓版共用同一份 Rust 源码。

- 底座：[`djvu-rs`](https://crates.io/crates/djvu-rs)（MIT，按 DjVu v3 规范重写）
- 导出符号：`pdg_djvu_to_pnm` / `pdg_djvu_free_pnm` / `pdg_djvu_last_error`
- 产物约 1.0 MB，只依赖 libc / libm / libdl

## 构建（桌面 Linux）

```bash
cargo build --release          # target/release/libpdg2pdf_djvu.so
cp target/release/libpdg2pdf_djvu.so ../../pdg2pdf/     # 仓库里 pdg2pdf/ 是扁平布局
```

## 构建（Android arm64）

```bash
NDK=$ANDROID_SDK_ROOT/ndk/28.2.13676358/toolchains/llvm/prebuilt/linux-x86_64
rustup target add aarch64-linux-android
CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER=$NDK/bin/aarch64-linux-android24-clang \
  cargo build --release --target aarch64-linux-android
$NDK/bin/llvm-strip --strip-debug target/aarch64-linux-android/release/libpdg2pdf_djvu.so
cp target/aarch64-linux-android/release/libpdg2pdf_djvu.so ../../pdg2pdf-android/app/src/main/jniLibs/arm64-v8a/
```

## 输出约定

按内容自动选格式，语义与 `ddjvu -format=pnm` 一致：

| 页面内容 | 输出 | 引擎侧处理 |
|---|---|---|
| 纯黑白（`Sjbz`，无背景） | `P4` | 1bpc + Flate 直通，不展开成 8 位 |
| 灰度（`BG44`） | `P5` | 按 8 位灰度嵌入 |
| 彩色 | `P6` | 按 RGB 嵌入 |

## 正确性

295 页真实样本与 DjVuLibre 逐页比对：`295/295` 像素完全一致
（`pdg2pdf/tests/test_djvunative.py`，本机装了 `ddjvu` 时才会跑）。

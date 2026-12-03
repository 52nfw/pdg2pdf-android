# Third-party notices

本项目（PDG 转 PDF，作者：小小随风）在下列开源项目基础上构建或参考实现。
本文档随 APK 一同分发，路径 `assets/licenses/THIRD_PARTY_NOTICES.md`；上游 MIT 许可原文见同目录 `LICENSE-pdg2pdf.txt`。

## PDG decoding implementation

The pure Python PDG decoding routines in `pdg2pdf/decoder.py` were adapted from the MIT-licensed project [`100apps/pdg_decoder`](https://github.com/100apps/pdg_decoder).

The Linux conversion, PDF assembly, GTK interface, CLI, tests, and embedded table packaging in this repository are separate project code. The upstream project license is retained here for attribution.


## Chaquopy

Android 上的 CPython 3.12 运行时与 Java↔Python 桥接，MIT 许可（开源版）。
<https://chaquo.com/chaquopy/>

## Python 3.12

解释器本体，PSF License。
<https://docs.python.org/3/license.html>

## zlib

Deflate 解压，zlib License。
<https://zlib.net/zlib_license.html>

## pypdf

PDF 页树、书签、元数据写入，BSD-3-Clause，Copyright (c) 2006-2008 Mathieu Fenniak 等。
<https://github.com/py-pdf/pypdf>

## Pillow

图片读取与尺寸探测（HPND License）。
<https://python-pillow.org/>

## 读秀密码表

密码数据整理参考 ShadowLibrary（SophIA）公开项目，仅使用公开的密码条目与「按 GBK 编码试密码」的做法，
未引入其源代码，也未使用其依赖的 Windows 闭源 PdgView.dll。

## 本项目

自研部分（C 解码器 `libpdg57f10.so`、WinZip AES-CTR、TIFF G4/LZW 回退、批量与后台服务）版权归 小小随风 所有，
以 MIT 许可发布。

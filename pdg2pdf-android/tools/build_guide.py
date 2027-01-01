#!/usr/bin/env python3
"""生成用户手册：一份内容源，三个出口。

    python3 tools/build_guide.py
        -> app/src/main/assets/guide.html   （App 内「使用教程」页，WebView 读取）
        -> app/src/main/assets/faq.html     （App 内「常见问题」页，独立页面，不与教程共用）
        -> ../docs/GUIDE.md                 （GitHub 上的完整文档 = 教程 + 常见问题）

1.24.0 起 App 里是两个页面：侧边栏「使用教程」加载 guide.html，「常见问题」加载 faq.html。
两份 HTML 各自有标题与目录，互不包含；内容仍然只写在这一个脚本里，改一处三处同步。
"""

from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML_OUT = ROOT / "app/src/main/assets/guide.html"
FAQ_OUT = ROOT / "app/src/main/assets/faq.html"
MD_OUT = ROOT.parent / "docs/GUIDE.md"

# ---------------------------------------------------------------- 内容

CONTENT = [
    ("h2", "一分钟上手"),
    ("p", "装好之后只有三步：**选书 → 等它转 → 打开 PDF**。没有账号，没有登录，没有上传。"),
    ("ol", [
        "在首页选择「压缩包」「文件夹」或「单文件」，通过系统文件选择器授权要转换的内容；",
        "开始转换后查看进度和当前页提示，批量任务会逐本串行处理；",
        "完成后可在弹窗里打开 PDF，或去 `下载/PDG2PDF` 中查找；自选输出目录时去你授权的目录查看。",
    ]),
    ("p", "实际耗时随页数、图像编码、DPI、加密强度、存储速度和手机调度差异很大；DjVu、AES 试密和大量高分辨率彩色页通常更慢。第一次安装测试包时，系统可能提示允许安装未知来源应用。息屏批量转换可在设置里申请忽略电池优化，但任何机型都无法保证后台频率与亮屏前台完全一致。"),

    ("h2", "支持的输入"),
    ("table", [
        ["你手里的东西", "怎么给它", "说明"],
        ["`.zip` / `.uvz` / 本质为 ZIP 的 `.cbz` 包", "点「压缩包」", "加密包也认，会自动试密码；7z/RAR/CBR 需先在电脑上解包"],
        ["一个文件夹，里面散着 `.pdg` 或图片", "点「文件夹」", "可以打开「包含子文件夹」扫更深层；含多个压缩包时按批量队列处理"],
        ["单个 `.pdg` / `.jpg` / `.png` / `.bmp` / `.tif` / `.gif` / 简单 PDF", "点「单文件」", "只转这一个素材；复杂 PDF、表单和加密 PDF 不保证可组装"],
        ["一整个书架目录", "选文件夹 + 开递归", "逐个包串行转，失败的不影响后面"],
    ]),
    ("p", "压缩包里的页面按超星命名族排序：`cov001`（封面）→ `!00001`～`!00003`（扉页）→ `fow001`～（前言）→ `000001`～（正文）→ `bok/leg/dir`→ `bac001`（封底）。命名不规范的自制包可能顺序乱，这是包的问题，不是转换错。"),

    ("h2", "DjVu 页面是怎么解的"),
    ("p", "有一类超星书包，页面扩展名还是 `.pdg`，但里面装的不是 JPEG 而是 **DjVu**（超星把单页 DjVu 塞进了 `HH` 容器）。判断方法：解出来能看到 `AT&TFORM` 开头的 `DJVU` 块，正文页绝大多数是 `INFO + Sjbz`（JB2 单色文字层），少数带 `BG44`（IW44 背景层）。"),
    ("p", "这类页必须走 DjVu 解码，普通图片解码器读不了。1.26.0 起解码器随 App 一起装："),
    ("ul", [
        "**谁在解**：`lib/arm64-v8a/libpdg2pdf_djvu.so`，Rust 实现，用 `djvu-rs`（MIT 授权，按 DjVu v3 公开规范重写），与 GPL 的 DjVuLibre 没有任何代码关系，仓库授权口径保持 MIT；",
        "**为什么不用 DjVuLibre**：它是 GPLv2，编进 APK 会让整个安装包的分发条款变成 GPL；",
        "**准不准**：295 页真实样本与 DjVuLibre 逐页比对，295/295 像素完全一致；",
        "**黑白页怎么存**：渲染出来是纯黑白就按 1bpc + Flate 直通塞进 PDF（`P4` 直通），不展开成 8 位灰度，体积更小、字边更利；",
        "**旧版本会怎样**：1.25.x 及更早只认外部 `ddjvu`，手机上必定逐页跳过，最后报 `No pages could be converted`。",
    ]),

    ("h2", "密码是怎么试出来的"),
    ("p", "读秀的包几乎都是加密的，密码不是你自己设的，而是当年下载时用的那串。软件内置 **61,366 条**公开整理的读秀密码，按真实命中频率排序（前 1,285 条覆盖了绝大多数书）。"),
    ("p", "实际尝试顺序："),
    ("ol", [
        "长按首页密码卡片设置的手动密码（如果有），始终排在最前；",
        "内置密码表与自选 TXT 表合并去重，内置表在前、自选表在后；开启「只试高频密码」时只保留前 1,285 条；",
        "每条文本密码会生成 UTF-8、GBK、Big5 字节候选，以兼容老中文压缩工具和不同密码表编码。",
    ]),
    ("p", "当前版本不会额外生成大小写变体，也不会用书名或 SS 号自动派生密码；如果密码存在大小写差异，请直接写进自选密码表。ZipCrypto 靠校验字节/CRC 判断，WinZip AES-128/192/256 靠 PBKDF2-SHA1 派生校验值判断。"),
    ("details", ("我有自己的密码表，怎么挂上去？", [
        ("p", "在首页第 2 步「密码表（可选）」点「密码表」选择 TXT 文件。格式为**一行一条密码，空行忽略，行首尾空白去除，行内空格保留**；读取时兼容 UTF-8 BOM、UTF-16、GB18030 和 Big5。"),
        ("code", "20NiMeiSHIbaHT19\nBRBR#\nJ建设美丽中国！2035实现民族复兴y"),
        ("p", "`#` 开头的行也会按真实密码处理，不能当注释。自选表合并在内置表之后，不会覆盖内置表；命中的密码只在本机解包流程中使用，诊断日志只记录候选数量和来源，不记录密码原文。"),
    ])),
    ("details", ("密码明明是对的，为什么说不对？", [
        ("ul", [
            "密码含中文或全角符号：软件会生成 UTF-8、GBK、Big5 字节候选；如果你是从网页复制的，注意别把首尾空格带进去；",
            "密码里有不可见字符（零宽空格、BOM）：把密码表用纯文本编辑器重新存一遍；",
            "包本身是坏的：先确认能正常下载完、大小和网盘上一致。",
        ]),
    ])),

    ("h2", "输出在哪、文件叫什么"),
    ("p", "默认输出到 `下载/PDG2PDF`（Android 10 以上通过 MediaStore 写入，不需要你去申请存储权限）。也可以在设置里选一个自定义目录，但 Android 的目录授权在重启后可能失效，需要重新选一次。"),
    ("p", "命名规则只有两种："),
    ("table", [
        ["模式", "结果", "什么时候用"],
        ["沿用压缩包名", "`黎族文化适应的心理学研究_15385371.pdf`", "默认，最省心"],
        ["自定义模板", "`书名_作者.pdf` 之类", "想按自己的规则归档时"],
    ]),
    ("p", "「沿用压缩包名」不是无脑照抄，按三级顺序取名字：**包名 → 包内唯一的顶层目录名 → bookinfo/meta 里的书名 → 包名**。"),
    ("ul", [
        "**包名本身有信息量**（`黎族文化适应的心理学研究_15385371`）：直接用包名，你自己起的名字不会被覆盖；",
        "**包名是纯数字 / `input` / `新建文件夹` / `download(2)` 这类**：说明是下载器或网盘自动生成的，这时去包里找真名字——先看包内唯一的顶层目录（`大迷宫 奇境历险系列 神奇幻境_13580000`），再看 `bookinfo.dat` / `meta.xml` 的书名；",
        "**包里也找不到像样的名字**：**就地退回包名**。宁可名字难看，也不自己编——否则一个文件夹里会出现一堆认不出来源的 PDF。",
    ]),
    ("p", "被判为「没有信息量」的名字（判定时会先去掉扩展名、去掉下载器加的 `-3`、`(2)`、`_2` 这类副本序号，再忽略大小写与空格）："),
    ("p", "`input` `output` `download` `new` `newfolder` `folder` `file` `document` `book` `ebook` `pdf` `zip` `archive` `temp` `test` `untitled` `unnamed` `copy` `新建文件夹` `新建压缩包` `未命名` `无标题` `下载` `下载文件` `百度网盘` `网盘下载` `电子书` `书籍` `文档` `资料` `副本`，以及**任何纯数字**（SS 号、时间戳、页码）。"),
    ("p", "纯数字的**目录名**同样不采信，避免从 `12048959.zip` 换成 `12048959/` 又变回一串数字。"),
    ("p", "自定义模板可用变量：`{title}` 书名、`{author}` 作者、`{publisher}` 出版社、`{pubdate}` 出版日期、`{isbn}` ISBN、`{ssid}` SS 号、`{clc}` 分类号，另外 `{pages}` 是页数。默认模板是 `{title}_{author}`，**不带页数后缀**——想要 `书名_198.pdf` 就自己写 `{title}_{pages}`。"),
    ("details", ("变量是空的会怎样？", [
        ("p", "会塌陷：`{title}_{author}` 在作者为空时输出 `书名`，不会出现 `书名_` 或 `书名__` 这种尾巴；连续的分隔符会被合并成一个，首尾的分隔符会被去掉。"),
    ])),

    ("h2", "书签是怎么来的"),
    ("p", "两种情况，优先级从高到低："),
    ("ol", [
        "**包内有目录**：读 `BookContents.dat`，解出来是 `标题|层级码|页码|?|6|` 这样的行。层级 = 层级码长度 ÷ 2 − 1（`00` 是顶层，`0000` 是子层），页码是**十进制**的，等于页面文件名的数字（`000003.pdg` ↔ 第 3 页）。",
        "**包内没有目录**：按阅读顺序兜底生成，默认**每页一个**「第 N 页」，第一张 `cov*` 命名「封面」，最后一张命名「封底」。设置里可以关掉这个兜底。",
    ]),
    ("p", "书签指向的是真实入册的那一页：如果某一页损坏被跳过，指向它的书签会顺延到下一张成功入册的页，不会指丢。"),
    ("details", ("为什么我的阅读器看不到书签？", [
        ("p", "PDF 的大纲（Outline）默认是折叠的。Chrome / 系统 PDF 查看器 / WPS 都需要手动点一下侧边的「目录」或「大纲」按钮。可以用桌面上的 `pdfinfo`、手机上的 WPS 或 Moon+ Reader 验证：打开后从左侧滑出目录。"),
        ("p", "如果你的阅读器确实不读 Outline，那书签对它就是不可见的，但 PDF 文件里确实写了——这不是转换的问题。"),
    ])),
    ("details", ("封面怎么变成「封底」了？", [
        ("p", "超星有时把封底也命名成 `cov002`。所以现在按位置判定：第一张 `cov*` 是封面，最后一张不管叫 `cov*` 还是 `bac*` 都叫封底。"),
    ])),

    ("h2", "批量转换与后台运行"),
    ("p", "选一个文件夹并打开「包含子文件夹」，软件会把里面所有压缩包排成队列逐个转。**是串行设计，不是并发**——一本转完再下一本。原因很实际：并行解压要多个 Zip 句柄，实测反而更慢，而且内存翻倍容易把低端机搞崩。"),
    ("p", "切后台 / 息屏之后还能继续，是因为三件事一起做："),
    ("ul", [
        "前台服务：通知栏常驻一条「正在转换」，系统不会随手杀；",
        "唤醒锁 `PARTIAL_WAKE_LOCK`：锁屏时 CPU 不休眠，最长 6 小时；",
        "线程优先级提到 `THREAD_PRIORITY_FOREGROUND`：不被调度器压到小核排队。",
    ]),
    ("p", "如果某些厂商 ROM（小米、OPPO、vivo、华为等）仍然限速，去设置页把「后台全速」打开，它会把 App 加进系统的电池优化白名单。加不进去时，手动路径一般是：设置 → 电池 → 应用耗电管理 → 找到本应用 → 选「无限制 / 允许后台活动」。"),
    ("details", ("为什么后台比前台慢一点？", [
        ("p", "前台时屏幕亮着，CPU 在大核高频；息屏后即便有唤醒锁，调度器也会更保守地升频。已经做的优化（线程优先级 + 唤醒锁 + 白名单）能把差距压到很小，但不可能完全等于前台。"),
    ])),

    ("h2", "设置项逐条说明"),
    ("table", [
        ["设置项", "默认", "它到底做什么"],
        ["包含子文件夹里的压缩包", "关", "打开后递归扫描，最多 25 层、5 万条，超了会提示"],
        ["转换完删掉原压缩包", "关", "只删单个文件，不动文件夹；转换失败的书不删"],
        ["沿用压缩包名", "选中", "文件名 = 包名；包名是数字/input/新建文件夹这类，换成包内目录名或书名，都没有才退回包名"],
        ["自定义模板", "—", "按 `{title}_{author}` 之类规则生成文件名"],
        ["只试高频密码（前 1285 条）", "关", "批量时省时间；开了之后表里靠后的密码不再试"],
        ["首页「密码表」", "空", "选择自选 TXT 密码表；长按密码卡片可临时输入手动密码"],
        ["后台全速（忽略电池优化）", "关", "申请加入电池优化白名单，减少息屏后被系统限速或冻结的概率；不保证所有 ROM 完全不降频"],
        ["自动书签（包内没有目录时，每页一个）", "开", "没有 `BookContents.dat` 时按页打「第 N 页」"],
        ["失败清单写到导出目录", "开", "批量结束后把失败的书名与原因写成 txt"],
        ["记录转换诊断日志（最近 30 次）", "开", "JSONL 明细保存在本机；不在设置页放重复导出按钮，统一从侧边栏「日志与诊断」进入，可筛选、复制、导出 TXT 或清空。报告含输入/可处理/空白页数、图像宽度、DPI、线程数、缺页区间、跳过页、分阶段耗时、源文件与 PDF 大小、Java 准备/转换/落盘耗时、批量位置、设置项、引擎和异常栈；密码只记录候选数量与来源，不记录原文。书名和文件名仍会保留，外发前请自行确认"],
        ["启动时检查更新", "开", "启动时问一次 GitHub Releases，有新版本就在侧边栏点亮红点；关掉后 App 不发任何网络请求"],
    ]),

    ("h2", "避坑清单"),
    ("p", "下面每一条都是真机踩出来的，按发生频率排序。"),
    ("ol", [
        "**选文件夹要选到「里面就是 .pdg」的那一层**。选到上一级、又没开递归，会提示「文件夹里没有找到可用的页面文件」。提示里会带「扫描 N 个目录 / M 条，命中 0 个压缩包」，看到这个就说明层级选错了。",
        "**递归开关只对文件夹生效**。直接选一个 `.zip` 时它不起作用，别以为是开关坏了。",
        "**网盘 / 云盘里的文件会先复制到本地缓存**。状态会显示「该网盘不支持直接读取，正在复制…」，这一步慢是网盘的锅，不是转换慢。",
        "**AES 加密的包比 ZipCrypto 慢很多**。AES 要用 PBKDF2 派生密钥，一本 200 页的书光试密码就可能几十秒；我们已经把每个成员的派生结果缓存起来，但第一本仍然慢。",
        "**「只试高频密码」开了之后，冷门密码就真的不试了**。批量大批包时开它很划算；遇到提示密码不对、又确信密码在表里，就把它关掉再来一次。",
        "**包内每一页都是 `0xFF` 的壳包，转不出来是正常的**。软件会直接说「包内 N 页全部是纯空白数据」，不会再刷几百行跳过日志。这种包通常只有几百 KB。",
        "**文件夹里有非 PDG 文件没关系**，会按后缀过滤；但 `.pdg` 文件本身如果被截断（下载不完整），那一页会被跳过并记进「失败清单」。",
        "**自制包页序可能乱**。排序依据是超星命名族，不是文件时间。想要正确顺序，把文件名改成 `000001.pdg` 起的连续编号。",
        "**转出来的 PDF 比原包大是正常的**。单色页在 PDG 里是高度压缩的位平面数据，转成 CCITT G4 后容器变了，但两者都是 1-bit，**画质零损失**。想压体积只能上有损 JPEG，我们没有默认这么做。",
        "**书签不是每个包都有**。包内没有 `BookContents.dat` 时只能靠兜底，那只是「第 N 页」，不是真目录。",
        "**部分阅读器默认折叠大纲**，看起来像没书签，手动展开一次就知道。",
        "**「智能取名」已经删掉了**。老版本设置过的话会自动回落成「沿用压缩包名」，不用管。",
        "**纯数字包名会被换成包内目录名**，前提是包里只有一个顶层目录。平铺的包（`.pdg` 直接躺在根上）没有目录名可用，仍然用包名。",
        "**删原包是不可撤销的**。默认关闭；打开后只删转换成功的那一个文件，不会删整个文件夹。",
        "**自定义输出目录的授权可能在重启后失效**，表现为写入失败或又回到默认目录，重新选一次即可。",
        "**后台转换有 6 小时唤醒锁上限**。超过 6 小时的超大合集，锁会释放，但前台服务还在，系统可能开始限速；这种量级建议插着电、保持屏幕常亮分批转。",
        "**debug 签名不能覆盖正式签名安装**。换签名版本时先卸载（会丢设置），或用 `adb install -r` 且签名一致。",
        "**同一本书重复转换不会自动去重**，会生成 `书名 (1).pdf` 之类的文件，自己清理一下。",
        "**文件名可能被换成包内书名**：包名是纯数字、`input`、`新建文件夹` 这类时，软件会去包里找真名字。如果你偏要保留包名，把包名改得有意义（比如加一个书名）即可。",
        "**包里本来就没书名时，只能显示 SS 号**：这类包（只有 `12048959/` 一层目录、没有 `bookinfo.dat`）没有可用的书名来源，退回包名是刻意的设计，不是 bug。",
        "**红点亮着不代表必须更新**：弹窗里点「以后再说」就先不装，转换照常，下次启动再查一次。",
        "**别在转换过程中强行停止应用**。中断会产生不完整的临时文件，虽然下次会重建，但当前这本要重来。",
        "**内存小的机器别一次选几千个包**。队列是串行的，内存占用不高，但扫描 5 万条目录本身要时间，看起来像卡住。",
    ]),

    ("h2", "错误信息对照表"),
    ("p", "下面按「你看到的原文 → 真正的原因 → 怎么办」列。原文可以在完成弹窗、失败清单或转换日志里找到。"),
    ("table", [
        ["你看到的", "真正的原因", "怎么办"],
        ["「压缩包已加密，密码表里没有可用密码」", "ZipCrypto 包，内置密码表和你的自选/手动密码都试过，校验仍不通过", "确认密码来源；挂自己的密码表；关掉「只试高频密码」重试"],
        ["「压缩包使用 AES 加密（Zip AES-128/192/256），密码表里 N 条密码都试过，都不对」", "AES 包的 PBKDF2 验证值对不上", "同上；AES 包对密码大小写和不可见字符更敏感"],
        ["「包内 N 页全部是纯空白数据（每页都是 0xFF）」", "包本身是空壳/占位，没有正文", "换一个包源，这个包没有可用内容"],
        ["「No pages could be converted. Skipped page …」", "所有页都解码失败，后面跟着每一页的具体原因", "看后面那半句；常见是包损坏或页面类型不支持"],
        ["「这本书的页面是 DjVu 编码，但当前环境没有可用的 DjVu 解码器」", "页面载荷是 DjVu，而当前运行环境里既没有内置解码器也没找到 `ddjvu`", "升级到 1.26.0 及以上（内置解码器随包分发）；或先在电脑上用桌面版转"],
        ["「Skipped page xxx: Unsupported or encrypted PDG variant (type 0xNN)」", "这一页的 PDG 头类型不在支持列表里", "记下 0xNN，连同样本包提 issue；其余页仍会正常出 PDF"],
        ["「Skipped page xxx: decoded page is not a valid image」", "解码出来的位流不是合法图像，通常是这一页数据被截断", "重新下载这个包；单页损坏不影响整本"],
        ["「Input archive is not a valid ZIP/UVZ file: xxx」", "文件不是 ZIP，或者下载不完整（常见于改了后缀的 RAR）", "确认原始格式；用解压软件试打开一次"],
        ["「Archive contains an unsafe path」", "包里有 `../` 这类越界路径，被主动拦下", "这个包不要用，或者自己解压后转文件夹"],
        ["「No supported image or PDG pages were found」", "选中的目录里没有任何 `.pdg` / 图片文件", "选到里面就是页面的那一层，或打开递归"],
        ["「文件夹里没有找到可用的页面文件 / 扫描 N 个目录 / M 条，命中 0 个压缩包」", "层级选错，或递归没开", "选深一层；或打开「包含子文件夹」"],
        ["「该网盘不支持直接读取，正在复制…」", "不是错误，是提示", "等它复制完；大文件会久一点"],
        ["「无法创建缓存目录」", "缓存目录被清理工具锁住或存储空间不足", "清出空间，重进 App 再试"],
        ["「转换失败 / 空指针 / 无消息的崩溃」", "引擎抛了没有文案的异常", "侧边栏「日志与诊断」，筛选失败后复制或导出最后几条"],
        ["完成弹窗里「失败清单」有书名和原因", "批量里的个别书失败", "逐个按原因处理，其余书已经转好了"],
        ["`decoder libtiff not available`（旧版日志）", "Pillow 在 Android 上没有 libtiff", "v1.19 起自带 TIFF 兜底，升级即可"],
        ["`只支持传统 ZipCrypto`（旧版日志）", "老版本不支持 WinZip AES", "v1.19 起支持 AES-128/192/256，升级即可"],
    ]),

    ("h2", "日志与诊断"),
    ("p", "入口统一放在左上角侧边栏的「日志与诊断」，设置页只保留是否记录的开关，避免重复按钮。日志页保留最近 30 次转换，可切换全部、失败、警告/缺页和成功筛选。"),
    ("ul", [
        "**复制当前报告**：把当前筛选结果整理成文本复制到剪贴板；",
        "**导出 TXT**：通过系统保存面板写到你选择的位置，便于发给维护者；",
        "**清空日志**：二次确认后只删除本机诊断记录，不影响已生成的 PDF。",
    ]),
    ("p", "诊断字段包括页面统计、缺页/跳过原因、密码候选数量与来源、引擎、DPI、图像宽度、耗时、输出大小、批量位置、设置项和异常栈。密码原文不会写入报告；但书名、源文件名和输出路径片段可能保留，外发前请再检查一次。"),

    ("h2", "速度与体积"),
    ("p", "同一台 Linux 机器上用真实样本测的（`pytest` 之外单独计时，取 3 次最好值）："),
    ("table", [
        ["样本", "页数", "优化前", "优化后"],
        ["黎族文化适应的心理学研究（无密码，277 页 JPEG）", "287", "1.57 s", "0.79 s"],
        ["最后一个舅舅（AES 加密）", "198", "2.70 s", "1.11 s"],
        ["最弱受约束电子理论（AES 加密）", "241", "4.64 s", "1.97 s"],
        ["10894602（整本 DjVu 载荷，JB2 文字层）", "295", "22.3 s / 10.4 MB", "7.4 s / 7.9 MB"],
    ]),
    ("p", "做了四件事：JPEG 页只扫 SOF 头取尺寸后原样直通嵌入（不再整页解码再编码）；PNG 的 IDAT 直接按 `/FlateDecode + /Predictor 15` 嵌入；AES 按成员缓存 PBKDF2 派生密钥、探测只读文件头；宽度探测改成 2 KB → 64 KB → 整页三档回退。这组数字只来自上述 Linux 测试环境和所列样本，不代表所有 Android 机型的绝对耗时，也不保证不同页面编码下提升比例相同。"),
    ("p", "体积：单色页走 CCITT G4 / 1-bit Flate，和原 PDG 的位平面数据是同一量级，通常 PDF 会比压缩包大一些（容器开销 + 页对象），属于正常。彩色页保留原始 JPEG 字节，体积基本不涨。"),

    ("h2", "更新与版本"),
    ("p", "侧边栏 →「检查更新」：有新版本时会弹一个窗，标题写版本号，正文就是**这一版在 GitHub 上写的更新日志原文**——标题、列表、粗体、代码都保留，顶上还有发布日期；下面两个按钮：「去下载」和「以后再说」。日志长的话在弹窗里滚动，不用跳网页。"),
    ("p", "启动时会静默查一次（可在设置 → 更新里关掉）。有新版本时：侧边栏版本号那行变蓝，末尾写「有新版本 vX，点这里看日志」，「检查更新」右侧亮一个红点；点哪一处都会弹出上面那个日志弹窗。**装不装随你**，不装也能继续用当前版本。"),
    ("ul", [
        "检查走 GitHub 官方接口 `https://api.github.com/repos/52nfw/pdg2pdf-android/releases/latest`，只读版本号与更新说明，**不发送任何本机信息**（连机型都不带，UA 固定成 `pdg2pdf-android-update-check`）；",
        "连不上、被限流、返回 4xx：启动自动检查时静默失败，不弹窗、不影响转换；手动点侧边栏「检查更新」时会显示失败原因；",
        "版本号按段比数字（`1.10.0` 比 `1.9.0` 新），不是按字符串比。",
    ]),
    ("details", ("怎么验证它真的只连了 GitHub？", [
        ("p", "两个办法：一，把设置 → 更新 →「启动时检查更新」关掉，然后用抓包工具（PC 上开热点 + `mitmproxy`，或手机装 NetGuard）观察，App 不会有任何出站连接；二，开飞行模式跑一遍转换，功能一切正常——转换链路本来就不依赖网络。"),
    ])),

    ("h2", "隐私"),
    ("ul", [
        "**转换链路 100% 本地、100% 离线**：解包、试密码、解码、拼 PDF 全在手机上，断网、飞行模式一样用；",
        "**唯一会联网的是「检查更新」**：启动时问一次 GitHub Releases（可在设置里关掉），只取版本号与该版本 Release 正文，不上传任何东西；早于 1.23.0 的版本没有申请 `INTERNET` 权限，1.23.0 起才有，也只用于这一件事；",
        "不看你的相册、不读通讯录，只访问你在选择器里点的那一个文件/目录；",
        "转换诊断日志只写在本机 `getFilesDir()`，可在「日志与诊断」中复制、导出或清空；日志不记录密码原文，但书名和文件名仍会保留，外发前请自行确认；",
        "密码只在本机解包流程中使用，不主动上传。",
    ]),

    ("h2", "出问题怎么反馈"),
    ("ol", [
        "侧边栏 →「日志与诊断」，筛选失败或警告/缺页记录；",
        "复制报告或导出 TXT，连同问题现象一起发出；报告包含页面统计、缺页/跳过原因、耗时、设置项和异常栈，密码原文不会写入，但发送前仍建议检查书名、文件名和目录；",
        "如果能给样本包最好：脱敏后的小包（哪怕只有几页）比截图更有帮助；",
        "附上手机型号、Android 版本、App 版本（侧边栏版本行）。",
    ]),
    ("p", "提交地址：https://github.com/52nfw/pdg2pdf-android/issues"),
]


# App 里「常见问题」是独立的一页（assets/faq.html），内容只写在这里：
FAQ_CONTENT = [
    ("h2", "常见问题"),
    ("p", "按被问到的次数排序。这些都是「不是 bug，但第一次会当成 bug」的问题；如果你遇到的报错弹窗里有原文，先去「使用教程 → 错误信息对照表」逐字对一遍。"),

    ("details", ("能转 DJVU / PDF / EPUB 吗？", [
        ("p", "EPUB、DOCX、XLSX 等流式文档不是扫描书包，当前不会重排转换；如果误选了这类 ZIP 结构文件，App 会提示文件类型不匹配。未加密、页面结构简单的 PDF 可作为页面素材参与组装，但复杂加密 PDF、表单和重排版不在主要支持范围内。DJVU 要分两种：**包里藏着 DjVu 页面的 PDG 书包**（1.26.0 起内置解码器，手机上直接转）；**独立的 `.djvu` 文件**（还不支持，先用桌面端工具转成 PDF 再拼）。"),
    ])),
    ("details", ("为什么不支持 x86、32 位、iOS？", [
        ("p", "解码器是 arm64 汇编级优化的 C 代码，多一个架构就多一份 `.so` 和一套测试。现在优先级是「把 arm64 做扎实」。"),
    ])),
    ("details", ("为什么批量任务按串行处理？", [
        ("p", "串行队列更容易控制内存峰值、存储抖动、加密试密 CPU 占用和失败隔离；一本失败后可以继续后面的书。后续是否加入受控并发，需要以当前引擎和 arm64 真机基准重新验证，不能直接沿用桌面端旧数据。"),
    ])),
    ("details", ("能转扫描版以外的书吗？", [
        ("p", "主要面向 PDG 和扫描图片页。简单、未加密且不需要重排的 PDF 可以作为页面素材参与组装；EPUB、Office 等流式文档不会转换成 PDF，复杂加密 PDF、表单和重排版也不保证支持。"),
    ])),
    ("details", ("为什么以前会转出 `input.pdf`、`input-3.pdf`？", [
        ("p", "老版本照抄压缩包名——包本身叫 `input.zip`，结果就是一排 `input.pdf`、`input-3.pdf`，一星期后完全认不出哪本是哪本。1.23.0 起改成三级取名：包名 → 包内目录名 → bookinfo 书名，全都没有才退回包名。"),
        ("p", "已经被转成 `input.pdf` 的旧文件不会自动改名，需要你手动改，或者删掉重转一遍。"),
    ])),
    ("details", ("不想要任何联网，怎么彻底关掉？", [
        ("p", "设置 → 更新 → 把「启动时检查更新」关掉。关掉之后 App 一次网络请求都不发；也可以再在系统里禁掉本应用的移动数据 / Wi-Fi 权限，双保险。"),
    ])),
    ("details", ("升级会丢设置吗？", [
        ("p", "同签名覆盖安装不会。换签名（比如以后转正式签名）需要卸载重装，设置会重置，建议先把书签密度、命名模板这些记一下。"),
    ])),
    ("details", ("侧边栏的红点是什么意思，必须更新吗？", [
        ("p", "只是提醒。弹出窗的正文就是那一版改了什么（GitHub 上的原文），可以先看完再决定；不装也能继续用当前版本，转换功能与版本无关。"),
    ])),

    ("h2", "还得不到答案？"),
    ("p", "按这个顺序走，一般两分钟能定位："),
    ("ol", [
        "先对文案：把弹窗或失败清单里的原句，拿去「使用教程 → 错误信息对照表」逐字比对，那里每条都写了真因与处置；",
        "再看日志：侧边栏 →「日志与诊断」，可直接筛选失败、警告/缺页记录，也能复制或导出 TXT；里面有书名、输入/输出页数、跳过页、空白页、缺页区间、文件大小、准备/转换/落盘耗时、设置项、引擎和异常栈；密码只记录候选数量与来源，不记录原文；发送前仍建议检查书名和目录名；",
        "最后提 issue：附日志 + 手机型号 + Android 版本 + App 版本（侧边栏底部），能给脱敏样本包最好。",
    ]),
    ("p", "提交地址：https://github.com/52nfw/pdg2pdf-android/issues"),
]


# ---------------------------------------------------------------- 渲染

def inline(text: str) -> str:
    """处理 **粗体**、`代码`、[文字](链接)。"""
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+?)`", r"<code>\1</code>", text)
    text = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<a href="\2">\1</a>',
        text,
    )
    return text


# 侧边栏的「常见问题」等入口要跳到固定位置，所以给关键章节钉死锚点；
# 其余章节按顺序编号，加一节也不会把 #faq 挤歪
SLUGS = {
    "常见问题": "faq",
    "避坑清单": "pitfalls",
    "错误信息对照表": "errors",
    "日志与诊断": "logs",
    "密码是怎么试出来的": "password",
    "更新与版本": "update",
}


def render_html(sections, doc_title: str, page_title: str, show_toc: bool = True) -> str:
    """把一段内容渲染成一张独立页面。

    sections 是 (kind, payload) 序列；doc_title 进 <title>，page_title 是页头大标题。
    每个 h2 连同它下面的内容包成一张白卡片，跟 App 设置页的卡片语言保持一致。
    """
    out: list[str] = []
    toc: list[tuple[str, str]] = []
    for kind, payload in sections:
        if kind == "h2":
            anchor = SLUGS.get(payload, "s%d" % len(toc))
            toc.append((anchor, payload))
            if out:
                out.append("</section>")
            out.append(f'<section class="card"><h2 id="{anchor}">{html.escape(payload)}</h2>')
        elif kind == "p":
            out.append(f"<p>{inline(payload)}</p>")
        elif kind == "ul":
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in payload) + "</ul>")
        elif kind == "ol":
            out.append("<ol>" + "".join(f"<li>{inline(i)}</li>" for i in payload) + "</ol>")
        elif kind == "table":
            head, *rows = payload
            th = "".join(f"<th>{inline(c)}</th>" for c in head)
            body = "".join(
                "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows
            )
            out.append(f"<div class='tw'><table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>")
        elif kind == "code":
            out.append(f"<pre><code>{html.escape(payload)}</code></pre>")
        elif kind == "details":
            summary, blocks = payload
            inner: list[str] = []
            for bkind, bpayload in blocks:
                if bkind == "p":
                    inner.append(f"<p>{inline(bpayload)}</p>")
                elif bkind == "ul":
                    inner.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in bpayload) + "</ul>")
                elif bkind == "code":
                    inner.append(f"<pre><code>{html.escape(bpayload)}</code></pre>")
            out.append(
                f"<details><summary>{inline(summary)}</summary><div class='dbody'>{''.join(inner)}</div></details>"
            )

    if out:
        out.append("</section>")
    if show_toc and len(toc) > 1:
        links = "".join(f'<a class="toc" href="#{a}">{html.escape(t)}</a>' for a, t in toc)
        out.insert(0, f'<section class="card toc-card"><div class="toc-title">目录</div>{links}</section>')
    body = "\n".join(out)
    toc_css = "" if (show_toc and len(toc) > 1) else "  .toc-card,.toc-title,a.toc{display:none}\n"
    page_head = f'<h1 class="ph">{html.escape(page_title)}</h1>'
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{html.escape(doc_title)}</title>
<style>
  :root {{ --ink:#0F172A; --body:#33415A; --muted:#7A879D; --accent:#2E63DC; --line:#E8EDF8; }}
  * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
  body {{
    margin:0; padding:16px 16px 40px;
    background:#F7F9FE; color:var(--body);
    font: 15px/1.75 -apple-system, "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    -webkit-text-size-adjust: 100%;
  }}
  h1.ph {{
    margin: 2px 0 14px; padding: 0 4px; font-size: 13px; font-weight: 600;
    color: var(--muted); letter-spacing: .06em;
  }}
  .card {{
    background:#FFFFFF; border:1px solid var(--line); border-radius:20px;
    padding: 14px 16px 18px; margin: 0 0 12px;
  }}
  h2 {{
    margin: 4px 0 10px; font-size: 16.5px; line-height:1.5; color: var(--ink);
    padding-left: 10px; border-left: 3px solid var(--accent); font-weight: 700;
  }}
  p {{ margin: 10px 0; }}
  ul, ol {{ margin: 10px 0; padding-left: 22px; }}
  li {{ margin: 6px 0; }}
  b {{ color: var(--ink); }}
  code {{
    background:#EEF2FB; color:#1F3A6E; border-radius:5px;
    padding:1px 5px; font-size:13px;
    font-family: "JetBrains Mono", Menlo, Consolas, monospace;
  }}
  pre {{
    background:#0F172A; color:#DCE6FA; border-radius:12px;
    padding:12px 14px; overflow-x:auto; font-size:12.5px; line-height:1.6;
  }}
  pre code {{ background:none; color:inherit; padding:0; }}
  .tw {{ overflow-x:auto; margin:12px 0; -webkit-overflow-scrolling:touch; }}
  table {{ border-collapse: collapse; width:100%; min-width:520px; background:#fff;
           border-radius:12px; overflow:hidden; font-size:13.5px; }}
  th, td {{ text-align:left; vertical-align:top; padding:9px 12px; border-bottom:1px solid var(--line); }}
  th {{ background:#F1F5FF; color:var(--ink); font-weight:600; white-space:nowrap; }}
  tr:last-child td {{ border-bottom:none; }}
  details {{
    background:#fff; border:1px solid var(--line); border-radius:14px;
    padding: 12px 14px; margin: 10px 0;
  }}
  summary {{ cursor:pointer; color:var(--ink); font-weight:600; line-height:1.5; list-style:none; }}
  summary::-webkit-details-marker {{ display:none; }}
  summary:before {{ content:"▸"; color:var(--accent); margin-right:8px; }}
  details[open] summary:before {{ content:"▾"; }}
  .dbody {{ padding-top: 4px; }}
  a {{ color: var(--accent); text-decoration: none; }}
  .toc-card {{ padding: 12px 12px 10px; }}
  .toc-title {{ color:var(--muted); font-size:12.5px; margin:2px 4px 8px; letter-spacing:.04em; }}
  a.toc {{
    display:inline-block; margin:0 6px 8px 0; padding:7px 12px;
    background:#F1F5FF; border-radius:999px; font-size:13px; color:#24406F;
  }}
{toc_css}</style>
</head>
<body>
{page_head}
{body}
</body>
</html>
"""


def render_md() -> str:
    out: list[str] = [
        "# 使用教程 · 常见问题",
        "",
        "> App 里这是两个页面（侧边栏「使用教程」/「常见问题」），这里合成一份完整文档，方便在 GitHub 上顺序读。"
        "内容由 `pdg2pdf-android/tools/build_guide.py` 一次生成（`assets/guide.html`、`assets/faq.html`、本文件），改内容请改脚本再跑一次。",
        "",
    ]
    out += _md_sections(CONTENT)
    out += ["---", ""]
    out += _md_sections(FAQ_CONTENT)
    return "\n".join(out)


def _md_sections(sections) -> list[str]:
    out: list[str] = []
    for kind, payload in sections:
        if kind == "h2":
            out += ["", f"## {payload}", ""]
        elif kind == "p":
            out += [payload, ""]
        elif kind == "ul":
            out += [f"- {i}" for i in payload] + [""]
        elif kind == "ol":
            out += [f"{n}. {i}" for n, i in enumerate(payload, 1)] + [""]
        elif kind == "table":
            head, *rows = payload
            out.append("| " + " | ".join(head) + " |")
            out.append("|" + "|".join([" --- "] * len(head)) + "|")
            for r in rows:
                out.append("| " + " | ".join(c.replace("|", "\\|") for c in r) + " |")
            out.append("")
        elif kind == "code":
            out += ["```", payload, "```", ""]
        elif kind == "details":
            summary, blocks = payload
            out += [f"<details><summary>{summary}</summary>", ""]
            for bkind, bpayload in blocks:
                if bkind == "p":
                    out += [bpayload, ""]
                elif bkind == "ul":
                    out += [f"- {i}" for i in bpayload] + [""]
                elif bkind == "code":
                    out += ["```", bpayload, "```", ""]
            out += ["</details>", ""]
    return out


def main() -> None:
    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)

    guide = render_html(CONTENT, "使用教程 · PDG → PDF", "从选包到出 PDF，一共三步", show_toc=True)
    faq = render_html(FAQ_CONTENT, "常见问题 · PDG → PDF", "先看这里，八成问题已有答案", show_toc=False)
    HTML_OUT.write_text(guide, encoding="utf-8")
    FAQ_OUT.write_text(faq, encoding="utf-8")

    md = render_md()
    MD_OUT.parent.mkdir(parents=True, exist_ok=True)
    MD_OUT.write_text(md, encoding="utf-8")

    print("html", HTML_OUT, len(guide), "chars")
    print("faq ", FAQ_OUT, len(faq), "chars")
    print("md  ", MD_OUT, len(md), "chars")


if __name__ == "__main__":
    main()

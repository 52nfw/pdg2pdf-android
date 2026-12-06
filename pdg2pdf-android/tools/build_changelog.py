#!/usr/bin/env python3
"""把仓库根目录的 CHANGELOG.md 渲染成 App 内的「新版本日志」页面。

    python3 tools/build_changelog.py
        CHANGELOG.md  ->  app/src/main/assets/changelog.html

1.25.0 起，侧边栏原来的「检查更新」变成「新版本日志」：点进去先看到每个版本改了什么
（离线，随 App 一起发布），页面顶部再由 Java 侧按需插入「有新版本 vX」的卡片。
内容仍然只有一处源——仓库根的 CHANGELOG.md，脚本只做渲染，不改写文字。
"""

from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT.parent / "CHANGELOG.md"
OUT = ROOT / "app/src/main/assets/changelog.html"

VER_RE = re.compile(r"^##\s*\[(\d+\.\d+\.\d+)\]\s*[—–-]?\s*(\d{4}-\d{2}-\d{2})?")
SEC_RE = re.compile(r"^###\s+(.+?)\s*$")
BULLET_RE = re.compile(r"^[-*]\s+(.*)$")


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+?)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def parse(md: str):
    """返回 [(version, date, [(section, [bullets])])]，按文件顺序（通常是最新在前）。"""
    versions = []
    cur = None
    sec = None
    bullet = None
    for raw in md.splitlines():
        line = raw.rstrip()
        m = VER_RE.match(line)
        if m:
            cur = {"ver": m.group(1), "date": m.group(2) or "", "sections": []}
            versions.append(cur)
            sec = None
            bullet = None
            continue
        if line.startswith("## "):
            # 其他二级标题（Unreleased 之类）结束当前版本
            cur = None
            sec = None
            continue
        if cur is None:
            continue
        m = SEC_RE.match(line)
        if m:
            sec = (m.group(1), [])
            cur["sections"].append(sec)
            bullet = None
            continue
        m = BULLET_RE.match(line)
        if m and sec is not None:
            bullet = m.group(1).strip()
            sec[1].append(bullet)
            continue
        if line.startswith("  ") and bullet is not None and sec is not None:
            # 续行并进上一条
            sec[1][-1] = bullet + " " + line.strip()
            bullet = sec[1][-1]
            continue
        if not line.strip():
            bullet = None
    return versions


def render(versions) -> str:
    cards = []
    for v in versions:
        blocks = []
        for name, bullets in v["sections"]:
            if not bullets:
                continue
            lis = "".join(f"<li>{inline(b)}</li>" for b in bullets)
            blocks.append(f"<h3>{html.escape(name)}</h3><ul>{lis}</ul>")
        date = f'<span class="vdate">{html.escape(v["date"])}</span>' if v["date"] else ""
        cards.append(
            f'<section class="card ver" data-ver="{html.escape(v["ver"])}">'
            f'<div class="vhead"><span class="vtag">v{html.escape(v["ver"])}</span>{date}</div>'
            + "".join(blocks)
            + "</section>"
        )
    body = "\n".join(cards)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>新版本日志 · PDG → PDF</title>
<style>
  :root {{ --ink:#0F172A; --body:#33415A; --muted:#7A879D; --accent:#2E63DC; --line:#E8EDF8; }}
  * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
  body {{
    margin:0; padding:16px 16px 40px; background:#F7F9FE; color:var(--body);
    font: 15px/1.75 -apple-system, "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif;
    -webkit-text-size-adjust: 100%;
  }}
  .ph {{ margin: 2px 0 14px; padding: 0 4px; font-size: 13px; font-weight: 600;
         color: var(--muted); letter-spacing: .04em; }}
  .card {{ background:#FFFFFF; border:1px solid var(--line); border-radius:20px;
           padding: 14px 16px 16px; margin: 0 0 12px; }}
  .ver[data-cur="1"] {{ border-color:#2E63DC; box-shadow: 0 0 0 1px rgba(46,99,220,.18); }}
  .ver[data-cur="1"] .vtag::after {{ content:" · 当前版本"; color:var(--accent); font-size:12px; font-weight:600; }}
  .vhead {{ display:flex; align-items:baseline; gap:10px; margin: 0 0 6px; }}
  .vtag {{ font-size:17px; font-weight:700; color:var(--ink); }}
  .vdate {{ font-size:12.5px; color:var(--muted); }}
  h3 {{ margin:14px 0 4px; font-size:13px; letter-spacing:.04em; color:var(--accent); font-weight:700; }}
  ul {{ margin:6px 0; padding-left:20px; }}
  li {{ margin:6px 0; }}
  b {{ color:var(--ink); }}
  code {{ background:#EEF2FB; color:#1F3A6E; border-radius:5px; padding:1px 5px; font-size:13px;
          font-family:"JetBrains Mono", Menlo, Consolas, monospace; }}
  a {{ color:var(--accent); text-decoration:none; }}
  .newer {{ border-color:#2E63DC; background:#F4F7FF; }}
  .newer .vtag {{ color:var(--accent); }}
  .newer .tagline {{ margin:4px 0 8px; color:var(--muted); font-size:13px; }}
  .dl {{ display:inline-block; margin-top:10px; padding:9px 16px; border-radius:999px;
         background:var(--accent); color:#fff; font-weight:600; font-size:14px; }}
  /* 「有新版本」卡片里塞的是 GitHub Release 原文（ReleaseNotes.java 转成 HTML） */
  .notes {{ margin-top:6px; }}
  .notes h3 {{ margin:12px 0 4px; font-size:14px; color:var(--ink); letter-spacing:0; }}
  .notes h4 {{ margin:10px 0 3px; font-size:13.5px; color:var(--ink); }}
  .notes p {{ margin:8px 0; }}
  .notes ol {{ margin:6px 0; padding-left:20px; }}
  .notes blockquote {{ margin:8px 0; padding:6px 10px; border-left:3px solid var(--accent);
                       background:#fff; border-radius:0 10px 10px 0; color:var(--body); }}
  .notes pre {{ background:#0F172A; color:#DCE6FA; border-radius:10px; padding:10px 12px;
                overflow-x:auto; font-size:12.5px; }}
  .notes pre code {{ background:none; color:inherit; padding:0; }}
  .notes hr {{ display:none; }}
</style>
</head>
<body>
<p class="ph">按版本倒序 · 与仓库 CHANGELOG.md 同源</p>
{body}
</body>
</html>
"""


def main() -> None:
    md = SRC.read_text(encoding="utf-8")
    versions = parse(md)
    if not versions:
        raise SystemExit("CHANGELOG.md 里没解析到任何版本号")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(versions), encoding="utf-8")
    print("versions", [v["ver"] for v in versions])
    print("html", OUT, len(OUT.read_text(encoding="utf-8")), "chars")


if __name__ == "__main__":
    main()

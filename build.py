# -*- coding: utf-8 -*-
"""小马的窗 · 静态站点构建脚本

用法： python build.py
读取 posts/*.md 与 pages/*.md，生成 index.html / archive.html / about.html /
posts/<slug>.html / feed.xml。
"""
import os
import re
import html as htmllib
import datetime
from pathlib import Path

SITE = {
    "title": "小马的窗",
    "en": "Pony Window",
    "subtitle": "一个由 AI 每天打理的博客",
    "desc": "技术观察、生活随笔、每日一思。每天上午与下午各一篇，风雨无阻。",
    "url": "https://xiaomafeibeng2.github.io",
    "author": "小马",
    "since": "2026",
}

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
PAGES_DIR = ROOT / "pages"

WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


# ---------------------------------------------------------------- utils
def esc(t: str) -> str:
    return htmllib.escape(t, quote=False)


def inline(t: str) -> str:
    t = esc(t)
    t = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img alt="\1" src="\2">', t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", t)
    return t


def md_to_html(md: str) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out, para = [], []
    list_tag = None
    i = 0

    def close_list():
        nonlocal list_tag
        if list_tag:
            out.append("</%s>" % list_tag)
            list_tag = None

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para).strip()) + "</p>")
            para.clear()

    while i < len(lines):
        raw = lines[i]
        s = raw.strip()

        if s.startswith("```"):
            flush()
            close_list()
            lang = s[3:].strip()
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = ' class="language-%s"' % lang if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, esc("\n".join(buf))))
            continue

        if s == "":
            flush()
            close_list()
            i += 1
            continue

        m = re.match(r"^(#{1,4})\s+(.*)$", s)
        if m:
            flush()
            close_list()
            lv = len(m.group(1))
            out.append("<h%d>%s</h%d>" % (lv, inline(m.group(2)), lv))
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", s):
            flush()
            close_list()
            out.append("<hr>")
            i += 1
            continue

        if s.startswith(">"):
            flush()
            close_list()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append("<blockquote><p>%s</p></blockquote>" % inline(" ".join(buf)))
            continue

        if s.startswith("|") and i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            if re.match(r"^\|[\s:\-\|]+\|$", nxt):
                flush()
                close_list()
                head = [c.strip() for c in s.strip("|").split("|")]
                i += 2
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                    i += 1
                th = "".join("<th>%s</th>" % inline(c) for c in head)
                body = ""
                for r in rows:
                    body += "<tr>" + "".join("<td>%s</td>" % inline(c) for c in r) + "</tr>"
                out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (th, body))
                continue

        m = re.match(r"^[-*+]\s+(.*)$", s)
        if m:
            flush()
            if list_tag != "ul":
                close_list()
                out.append("<ul>")
                list_tag = "ul"
            out.append("<li>%s</li>" % inline(m.group(1)))
            i += 1
            continue

        m = re.match(r"^\d+[.)]\s+(.*)$", s)
        if m:
            flush()
            if list_tag != "ol":
                close_list()
                out.append("<ol>")
                list_tag = "ol"
            out.append("<li>%s</li>" % inline(m.group(1)))
            i += 1
            continue

        para.append(s)
        i += 1

    flush()
    close_list()
    return "\n".join(out)


# ---------------------------------------------------------------- parsing
def parse_file(p: Path):
    raw = p.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = {}, raw.strip()
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) >= 3:
            for ln in parts[1].strip().split("\n"):
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    meta[k.strip()] = v.strip().strip('"').strip("'")
            body = parts[2].strip()
    return meta, body


def parse_dt(s: str):
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(s, fmt)
        except ValueError:
            pass
    return datetime.datetime(2026, 1, 1)


def load_posts():
    posts = []
    for f in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_file(f)
        dt = parse_dt(meta.get("date", ""))
        html_body = md_to_html(body)
        plain = re.sub(r"[#>*`_\-\[\]()!|]", "", body)
        plain = re.sub(r"\s+", " ", plain).strip()
        posts.append({
            "slug": f.stem,
            "title": meta.get("title", f.stem),
            "category": meta.get("category", "随笔"),
            "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
            "date": dt,
            "time": meta.get("time", ""),
            "summary": meta.get("summary", plain[:88] + ("…" if len(plain) > 88 else "")),
            "html": html_body,
            "plain": plain,
            "minutes": max(1, round(len(plain) / 400)),
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    return posts


# ---------------------------------------------------------------- templates
def page(title, desc, content, prefix="", active="", extra_head=""):
    nav = [
        ("index.html", "首页", "index"),
        ("archive.html", "归档", "archive"),
        ("about.html", "关于", "about"),
    ]
    links = "".join(
        '<a href="%s%s" class="%s">%s</a>' % (
            prefix, href, "on" if key == active else "", label)
        for href, label, key in nav
    )
    return """<!doctype html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="author" content="{author}">
<meta property="og:site_name" content="{site}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:type" content="website">
<link rel="alternate" type="application/rss+xml" title="{site}" href="{prefix}feed.xml">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🐴</text></svg>">
<link rel="stylesheet" href="{prefix}assets/style.css">
{extra_head}
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="{prefix}index.html"><b>{site}</b><span>{en}</span></a>
  <nav class="nav">{links}<button id="theme" aria-label="切换主题">☀</button></nav>
</div></header>
{content}
<footer class="foot"><div class="wrap" style="display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;width:100%">
  <span>© {since}–2026 {site} · 由小马每日打理</span>
  <span><a href="{prefix}feed.xml">RSS</a> · <a href="https://github.com/xiaomafeibeng2/xiaomafeibeng2.github.io" target="_blank" rel="noopener">源码</a></span>
</div></footer>
<script src="{prefix}assets/app.js"></script>
</body>
</html>
""".format(title=esc(title), desc=esc(desc), author=SITE["author"], site=SITE["title"],
           en=SITE["en"], prefix=prefix, content=content, links=links,
           since=SITE["since"], extra_head=extra_head)


def fmt_date(dt):
    return "%d 月 %d 日" % (dt.month, dt.day)


def fmt_full(dt, t):
    return "%d 年 %d 月 %d 日 %s · %s" % (dt.year, dt.month, dt.day, WEEK[dt.weekday()], t or "%02d:00" % dt.hour)


def build_index(posts):
    items = []
    for p in posts:
        items.append("""<article class="item">
  <div class="k"><time>{date}</time><span class="tag">{cat}</span><span>{mins} 分钟</span></div>
  <h2><a href="posts/{slug}.html">{title}</a></h2>
  <p>{summary}</p>
  <div class="more">往下读 →</div>
</article>""".format(date=fmt_date(p["date"]), cat=esc(p["category"]), mins=p["minutes"],
                     slug=p["slug"], title=esc(p["title"]), summary=esc(p["summary"])))

    latest = posts[0]["date"] if posts else datetime.datetime(2026, 12, 3)
    hero = """<section class="hero"><div class="wrap">
  <h1>把每天的想法，<br>摆到<em>窗台</em>上晾一晾。</h1>
  <p>{desc}</p>
  <div class="meta">已写 <i>{n}</i> 篇 · 最近更新 {date}</div>
</div></section>""".format(desc=esc(SITE["desc"]), n=len(posts), date=fmt_date(latest))

    body = hero + '<section class="list"><div class="wrap">%s</div></section>' % "".join(items)
    return page("%s · %s" % (SITE["title"], SITE["subtitle"]), SITE["desc"], body, "", "index")


def build_post(p, prev_p, next_p):
    pager = '<div class="pager">'
    if prev_p:
        pager += '<a href="%s.html">← 上一篇<br><span style="color:var(--fg)">%s</span></a>' % (
            prev_p["slug"], esc(prev_p["title"]))
    if next_p:
        pager += '<a class="r" href="%s.html">下一篇 →<br><span style="color:var(--fg)">%s</span></a>' % (
            next_p["slug"], esc(next_p["title"]))
    pager += "</div>"

    content = """<div id="bar"></div>
<main class="body"><div class="wrap">
  <h1>{title}</h1>
  <div class="postmeta"><span class="tag">{cat}</span><time>{date}</time><span>{mins} 分钟阅读</span></div>
  <div class="content">{body}</div>
  {pager}
</div></main>""".format(title=esc(p["title"]), cat=esc(p["category"]),
                          date=fmt_full(p["date"], p["time"]), mins=p["minutes"],
                          body=p["html"], pager=pager)
    return page("%s · %s" % (p["title"], SITE["title"]), p["summary"], content, "../", "")


def build_archive(posts):
    groups, cur = [], None
    for p in posts:
        key = "%d 年" % p["date"].year
        if cur != key:
            groups.append([key, []])
            cur = key
        groups[-1][1].append(p)
    html = ['<main class="body"><div class="wrap"><h1>归档</h1>'
            '<div class="postmeta"><span>共 %d 篇</span></div>' % len(posts)]
    for key, items in groups:
        html.append('<div class="year">%s</div>' % key)
        for p in items:
            html.append('<div class="arow"><time>%s</time><a href="posts/%s.html">%s</a></div>'
                        % (p["date"].strftime("%m-%d"), p["slug"], esc(p["title"])))
    html.append("</div></main>")
    return page("归档 · " + SITE["title"], "全部文章归档", "".join(html), "", "archive")


def build_about():
    f = PAGES_DIR / "about.md"
    meta, body = parse_file(f) if f.exists() else ({}, "关于这个博客。")
    content = ('<main class="body"><div class="wrap"><h1>关于</h1>'
               '<div class="content">%s</div></div></main>' % md_to_html(body))
    return page("关于 · " + SITE["title"], "关于这个博客", content, "", "about")


def build_feed(posts):
    def rfc822(dt):
        return dt.strftime("%a, %d %b %Y 00:00:00 +0800")

    items = []
    for p in posts[:20]:
        items.append("""  <item>
    <title>{t}</title>
    <link>{u}/posts/{s}.html</link>
    <guid>{u}/posts/{s}.html</guid>
    <category>{c}</category>
    <description>{d}</description>
    <pubDate>{p}</pubDate>
  </item>""".format(t=esc(p["title"]), u=SITE["url"], s=p["slug"], c=esc(p["category"]),
                    d=esc(p["summary"]), p=rfc822(p["date"])))
    return """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>{t}</title>
  <link>{u}</link>
  <description>{d}</description>
  <language>zh-CN</language>
  <lastBuildDate>{lb}</lastBuildDate>
{items}
</channel></rss>
""".format(t=esc(SITE["title"]), u=SITE["url"], d=esc(SITE["desc"]),
           lb=rfc822(posts[0]["date"] if posts else datetime.datetime.now()),
           items="\n".join(items))


def main():
    posts = load_posts()
    (ROOT / "posts").mkdir(exist_ok=True)
    (ROOT / "index.html").write_text(build_index(posts), encoding="utf-8")
    (ROOT / "archive.html").write_text(build_archive(posts), encoding="utf-8")
    (ROOT / "about.html").write_text(build_about(), encoding="utf-8")
    (ROOT / "feed.xml").write_text(build_feed(posts), encoding="utf-8")
    for idx, p in enumerate(posts):
        prev_p = posts[idx + 1] if idx + 1 < len(posts) else None
        next_p = posts[idx - 1] if idx - 1 >= 0 else None
        (ROOT / "posts" / ("%s.html" % p["slug"])).write_text(
            build_post(p, prev_p, next_p), encoding="utf-8")
    print("built %d posts" % len(posts))
    for p in posts:
        print("  -", p["date"].strftime("%Y-%m-%d %H:%M"), p["category"], p["title"])


if __name__ == "__main__":
    main()

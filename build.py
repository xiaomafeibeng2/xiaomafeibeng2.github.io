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
COVERS_DIR = ROOT / "assets" / "covers"

DEFAULT_COVER = "default.jpg"
COVER_EXTS = (".jpg", ".jpeg", ".png", ".webp")

# 栏目 -> 配色键：技术观察偏冷青绿，生活随笔偏暖橙，每日一思偏靛蓝
CATEGORY_KEY = {"技术观察": "tech", "生活随笔": "life", "每日一思": "idea"}
COVER_COLORS = {
    "tech": ("#1f9d7f", "#4fd0ae"),
    "life": ("#d97b32", "#f0b562"),
    "idea": ("#3f51b5", "#7c8ce8"),
    "other": ("#6b7280", "#a3aab6"),
}

WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

# 封面照片来源（全部来自 Unsplash，遵循 Unsplash License：可免费商用、无需授权）
CREDITS = [
    ("2026-12-03-0900-no-git-deploy", "Roger Burkhard", "https://unsplash.com/photos/rlX9J28Pd9g", "冰川与静水倒影"),
    ("2026-12-04-0904-powershell-utf8-bom", "Dominik Lange", "https://unsplash.com/photos/ZUvF7qEIcVI", "云雾中的群山"),
    ("2026-12-03-1328-first-fix-then-close", "Leigh Kendell", "https://unsplash.com/photos/-So60UAgCtU", "橙色郁金香"),
    ("2026-12-04-1230-no-battery-in-this-machine", "Kenneth Thewissen", "https://unsplash.com/photos/D76DklsG-5U", "日落时分的草原"),
    ("2026-12-03-1500-ai-daily-writing", "Breno Machado", "https://unsplash.com/photos/GBO4_7WymqY", "晚霞与飞鸟"),
    ("2026-12-03-1505-rebuild-instead-of-remember", "Alex Wigan", "https://unsplash.com/photos/5qlegaTwZpM", "夜色下的湖面"),
    ("2026-12-04-1500-retry-pushes-failure-later", "Joshua Hibbert", "https://unsplash.com/photos/Pn6iimgM-wo", "夜空中的灯塔"),
    ("default", "Nitish Meena", "https://unsplash.com/photos/RbbdzZBKRDY", "云海与霞光（默认分享图）"),
]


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


def category_key(cat: str) -> str:
    return CATEGORY_KEY.get(cat, "other")


def find_cover(slug: str):
    """按 slug 探测 assets/covers 下的封面文件，返回文件名或 None。"""
    for ext in COVER_EXTS:
        f = COVERS_DIR / (slug + ext)
        if f.exists():
            return f.name
    return None


def procedural_cover_uri(key: str, slug: str) -> str:
    """没有封面文件时，用 slug 哈希生成一张 SVG 兜底封面（data URI）。"""
    from urllib.parse import quote

    c1, c2 = COVER_COLORS.get(key, COVER_COLORS["other"])
    h = 0
    for ch in slug:
        h = (h * 131 + ord(ch)) % 1000003
    ang = h % 360
    r = 120 + h % 130
    cx = 120 + h % 700
    cy = 120 + (h // 7) % 380
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 675">'
        '<defs><linearGradient id="g" gradientTransform="rotate(%d .5 .5)">'
        '<stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient></defs>'
        '<rect width="1200" height="675" fill="url(#g)"/>'
        '<circle cx="%d" cy="%d" r="%d" fill="#ffffff" fill-opacity="0.13"/>'
        '<circle cx="%d" cy="%d" r="%d" fill="#ffffff" fill-opacity="0.09"/>'
        '</svg>' % (ang, c1, c2, cx, cy, r, 1200 - cx // 2, 675 - cy // 2, r // 2)
    )
    return "data:image/svg+xml;charset=utf-8," + quote(svg)


def load_posts():
    posts = []
    for f in sorted(POSTS_DIR.glob("*.md")):
        meta, body = parse_file(f)
        dt = parse_dt(meta.get("date", ""))
        html_body = md_to_html(body)
        plain = re.sub(r"[#>*`_\-\[\]()!|]", "", body)
        plain = re.sub(r"\s+", " ", plain).strip()
        cat = meta.get("category", "随笔")
        key = category_key(cat)
        cover = find_cover(f.stem)
        posts.append({
            "slug": f.stem,
            "title": meta.get("title", f.stem),
            "category": cat,
            "key": key,
            "cover": cover,
            "cover_uri": None if cover else procedural_cover_uri(key, f.stem),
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
<link rel="icon" type="image/svg+xml" href="{prefix}favicon.svg">
<link rel="apple-touch-icon" href="{prefix}favicon.svg">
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
  <span><a href="{prefix}feed.xml">RSS</a> · <a href="{prefix}credit.html">封面图源</a> · <a href="https://github.com/xiaomafeibeng2/xiaomafeibeng2.github.io" target="_blank" rel="noopener">源码</a></span>
  <span class="credit">封面照片来自 <a href="https://unsplash.com" target="_blank" rel="noopener">Unsplash</a>，遵循 Unsplash License（免费商用、无需授权）</span>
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


def og_meta(url):
    """社交分享用的封面元数据（og:image / twitter:image）。"""
    return (
        '<meta property="og:image" content="%s">\n'
        '<meta property="og:image:width" content="1920">\n'
        '<meta property="og:image:height" content="1080">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
        '<meta name="twitter:image" content="%s">' % (url, url)
    )


def cover_src(p, prefix=""):
    """首页/文章页用的封面地址：优先真实照片，其次程序化 SVG。"""
    if p.get("cover"):
        return "%sassets/covers/%s" % (prefix, p["cover"])
    return p["cover_uri"]


def build_index(posts):
    items = []
    for p in posts:
        c1, c2 = COVER_COLORS.get(p["key"], COVER_COLORS["other"])
        items.append("""<article class="item k-{key}" style="--c1:{c1};--c2:{c2}">
  <a class="thumb" href="posts/{slug}.html" tabindex="-1" aria-hidden="true"><img src="{img}" alt="" loading="lazy" decoding="async"></a>
  <div class="item-main">
    <div class="k"><time>{date}</time><span class="tag">{cat}</span><span>{mins} 分钟</span></div>
    <h2><a href="posts/{slug}.html">{title}</a></h2>
    <p>{summary}</p>
    <div class="more">往下读 →</div>
  </div>
</article>""".format(date=fmt_date(p["date"]), cat=esc(p["category"]), mins=p["minutes"],
                     slug=p["slug"], title=esc(p["title"]), summary=esc(p["summary"]),
                     key=p["key"], c1=c1, c2=c2, img=esc(cover_src(p))))

    latest = posts[0]["date"] if posts else datetime.datetime(2026, 12, 3)
    hero = """<section class="hero"><div class="wrap">
  <h1>把每天的想法，<br>摆到<em>窗台</em>上晾一晾。</h1>
  <p>{desc}</p>
  <div class="meta">已写 <i>{n}</i> 篇 · 最近更新 {date}</div>
</div></section>""".format(desc=esc(SITE["desc"]), n=len(posts), date=fmt_date(latest))

    body = hero + '<section class="list"><div class="wrap">%s</div></section>' % "".join(items)
    lead_cover = posts[0]["cover"] if posts and posts[0]["cover"] else DEFAULT_COVER
    extra = og_meta("%s/assets/covers/%s" % (SITE["url"], lead_cover))
    return page("%s · %s" % (SITE["title"], SITE["subtitle"]), SITE["desc"], body, "", "index",
                extra_head=extra)


def build_post(p, prev_p, next_p):
    pager = '<div class="pager">'
    if prev_p:
        pager += '<a href="%s.html">← 上一篇<br><span style="color:var(--fg)">%s</span></a>' % (
            prev_p["slug"], esc(prev_p["title"]))
    if next_p:
        pager += '<a class="r" href="%s.html">下一篇 →<br><span style="color:var(--fg)">%s</span></a>' % (
            next_p["slug"], esc(next_p["title"]))
    pager += "</div>"

    bg_url = "../assets/covers/%s" % p["cover"] if p.get("cover") else p["cover_uri"]
    content = """<div id="bar"></div>
<header class="cover k-{key}">
  <div class="cover-bg" style="background-image:url('{bg}')"></div>
  <div class="cover-veil"></div>
  <div class="wrap cover-inner">
    <h1>{title}</h1>
    <div class="postmeta"><span class="tag">{cat}</span><time>{date}</time><span>{mins} 分钟阅读</span></div>
  </div>
</header>
<main class="body"><div class="wrap">
  <div class="content">{body}</div>
  {pager}
</div></main>""".format(title=esc(p["title"]), cat=esc(p["category"]), key=p["key"], bg=bg_url,
                          date=fmt_full(p["date"], p["time"]), mins=p["minutes"],
                          body=p["html"], pager=pager)
    share = p["cover"] or DEFAULT_COVER
    extra = og_meta("%s/assets/covers/%s" % (SITE["url"], share))
    return page("%s · %s" % (p["title"], SITE["title"]), p["summary"], content, "../", "",
                extra_head=extra)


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


def build_credits(posts):
    by_slug = {p["slug"]: p for p in posts}
    rows = []
    for slug, author, url, subject in CREDITS:
        p = by_slug.get(slug)
        if p:
            usage = '<a href="posts/%s.html">%s</a>' % (p["slug"], esc(p["title"]))
            cat = esc(p["category"])
        else:
            usage = "默认分享图（首页与兜底 og:image）"
            cat = "—"
        rows.append(
            '<tr><td><img class="cthumb" src="assets/covers/%s.jpg" alt="" loading="lazy"></td>'
            '<td>%s</td><td>%s</td><td>%s</td>'
            '<td><a href="%s" target="_blank" rel="noopener">%s</a></td></tr>'
            % (slug, usage, cat, esc(subject), url, esc(author))
        )
    content = """<main class="body"><div class="wrap">
  <h1>封面图片来源</h1>
  <div class="postmeta"><span>共 {n} 张 · 全部免费可商用</span></div>
  <div class="content">
    <p>本站文章封面使用真实风景照片，全部来自 <a href="https://unsplash.com" target="_blank" rel="noopener">Unsplash</a>，
    遵循 <a href="https://unsplash.com/license" target="_blank" rel="noopener">Unsplash License</a>：
    可免费用于个人与商业用途，无需付费或额外授权，也不要求署名；本站出于尊重保留摄影者信息。
    所有照片统一裁切为 1920×1080、压缩到 200KB 以内后使用。</p>
    <table>
      <thead><tr><th>预览</th><th>用于</th><th>栏目</th><th>画面</th><th>摄影者 / 原始页面</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>
</div></main>""".format(n=len(CREDITS), rows="\n      ".join(rows))
    return page("封面图片来源 · " + SITE["title"], "本站封面照片的来源与授权说明", content, "", "")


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
    (ROOT / "credit.html").write_text(build_credits(posts), encoding="utf-8")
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

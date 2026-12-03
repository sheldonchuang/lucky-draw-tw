#!/usr/bin/env python3
"""
LuckyGo 靜態網站生成器 (SSG)
讀取 events.json 與 site.config.json：
1. 為每檔活動預先生成 SEO 靜態頁面 event/<id>.html（含 Open Graph 與 JSON-LD 結構化資料）
2. 自動更新 sitemap.xml，收錄核心頁面與所有進行中活動靜態頁
"""

import html
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "site.config.json"
EVENTS_PATH = ROOT / "events.json"
EVENT_DIR = ROOT / "event"
SITEMAP_PATH = ROOT / "sitemap.xml"

TW_TZ = timezone(timedelta(hours=8))


def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {
        "siteName": "LuckyGo 台灣生活抽獎誌",
        "siteUrl": "https://luckygo-b74.pages.dev",
    }


def is_event_expired(ev, today_str):
    if ev.get("is_expired"):
        return True
    deadline = (ev.get("deadline") or "").strip()
    if len(deadline) == 10 and deadline < today_str:
        return True
    return False


def build_event_html(ev, site_url, site_name, today_str, related_events):
    eid = str(ev["id"])
    title = ev.get("title") or "生活好康活動"
    brand = ev.get("brand") or "精選品牌"
    deadline = ev.get("deadline") or "依官方公告"
    qualification = ev.get("qualification") or "請前往官方活動頁查看完整參加辦法。"
    prizes = ev.get("prizes") or []
    tags = ev.get("tags") or []
    entry_types = ev.get("entry_types") or []
    img_url = ev.get("imageUrl") or "https://images.unsplash.com/photo-1513151233558-d860c5398176?auto=format&fit=crop&w=1200&q=80"
    official_url = ev.get("activityUrl") or ev.get("officialUrl") or f"{site_url}/"
    expired = is_event_expired(ev, today_str)

    canonical_url = f"{site_url}/event/{eid}.html"
    interactive_url = f"{site_url}/?event={quote(eid)}"
    brand_page_url = f"{site_url}/brand.html?b={quote(brand)}"

    prize_summary = "、".join(str(p) for p in prizes[:3]) if prizes else "依官方公佈為準"
    meta_desc = f"【{brand}】{title}｜獎項：{prize_summary}｜截止日期：{deadline}｜參加方式：{qualification}"[:155]
    page_title = f"{brand}｜{title} — {site_name}"

    robots_meta = "noindex, follow" if expired else "index, follow"

    # JSON-LD Event + BreadcrumbList
    json_ld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Event",
                "name": f"{brand} - {title}",
                "description": meta_desc,
                "image": [img_url],
                "url": canonical_url,
                "eventStatus": "https://schema.org/EventCancelled" if expired else "https://schema.org/EventScheduled",
                "eventAttendanceMode": "https://schema.org/OnlineEventAttendanceMode",
                "organizer": {"@type": "Organization", "name": brand},
                **({"endDate": deadline} if len(deadline) == 10 else {}),
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "首頁", "item": f"{site_url}/"},
                    {"@type": "ListItem", "position": 2, "name": brand, "item": brand_page_url},
                    {"@type": "ListItem", "position": 3, "name": title, "item": canonical_url},
                ],
            },
        ],
    }

    prizes_li = "".join(f"<li>🎁 {html.escape(str(p))}</li>" for p in prizes) or "<li>🎁 依官方公告為準</li>"
    tags_html = "".join(f'<span class="tag-pill">{html.escape(str(t))}</span>' for t in (tags + entry_types)[:6])

    related_html = ""
    if related_events:
        items = "".join(
            f'<a href="./{html.escape(str(r["id"]))}.html" class="rel-card">'
            f'<div class="rel-brand">{html.escape(r.get("brand") or "")}</div>'
            f'<div class="rel-title">{html.escape(r.get("title") or "")}</div>'
            f'<div class="rel-deadline">截止：{html.escape(r.get("deadline") or "依官方公告")}</div>'
            f"</a>"
            for r in related_events[:4]
        )
        related_html = f"""
        <section class="related-section">
          <h2>🔥 更多相關進行中好康</h2>
          <div class="rel-grid">{items}</div>
        </section>"""

    status_badge = (
        '<span class="status-badge expired">活動已截止（存檔頁面）</span>'
        if expired
        else f'<span class="status-badge active">進行中｜截止日期：{html.escape(deadline)}</span>'
    )

    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html.escape(page_title)}</title>
<meta name="description" content="{html.escape(meta_desc)}">
<meta name="robots" content="{robots_meta}">
<link rel="canonical" href="{html.escape(canonical_url)}">
<meta property="og:type" content="article">
<meta property="og:title" content="{html.escape(page_title)}">
<meta property="og:description" content="{html.escape(meta_desc)}">
<meta property="og:image" content="{html.escape(img_url)}">
<meta property="og:url" content="{html.escape(canonical_url)}">
<meta property="og:site_name" content="{html.escape(site_name)}">
<meta property="og:locale" content="zh_TW">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(page_title)}">
<meta name="twitter:description" content="{html.escape(meta_desc)}">
<meta name="twitter:image" content="{html.escape(img_url)}">
<script type="application/ld+json">{json.dumps(json_ld, ensure_ascii=False)}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+TC:wght@600;700&family=Noto+Sans+TC:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root {{
  --primary: #2D4B3E; --accent: #B8834F; --bg: #FAF6EE; --surface: #FFFFFF;
  --text: #272B28; --muted: #736F68; --border: #E5E0D8;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: 'Noto Sans TC', sans-serif; background: var(--bg); color: var(--text); line-height: 1.65; }}
.topbar {{ background: var(--surface); border-bottom: 1px solid var(--border); padding: 14px 20px; }}
.topbar-inner {{ max-width: 860px; margin: 0 auto; display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }}
.topbar a {{ color: var(--primary); text-decoration: none; font-weight: 600; font-size: 14px; }}
.container {{ max-width: 860px; margin: 24px auto 48px; padding: 0 16px; }}
.breadcrumb {{ font-size: 13px; color: var(--muted); margin-bottom: 14px; }}
.breadcrumb a {{ color: var(--accent); text-decoration: none; }}
.card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; overflow: hidden; box-shadow: 0 4px 18px rgba(45,75,62,.07); }}
.hero-img {{ width: 100%; max-height: 360px; object-fit: cover; display: block; background: #EFECE6; }}
.body {{ padding: 24px; }}
.status-badge {{ display: inline-block; font-size: 13px; font-weight: 700; padding: 4px 12px; border-radius: 999px; margin-bottom: 12px; }}
.status-badge.active {{ background: #EBF1ED; color: var(--primary); }}
.status-badge.expired {{ background: #E2E8F0; color: #64748B; }}
h1 {{ font-family: 'Noto Serif TC', serif; font-size: 24px; line-height: 1.38; color: var(--text); margin-bottom: 12px; }}
.tags {{ display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 16px; }}
.tag-pill {{ font-size: 12px; padding: 3px 10px; border-radius: 999px; background: #F1EFEA; color: var(--primary); font-weight: 600; }}
.info-box {{ background: #FAF8F5; border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin-bottom: 16px; }}
.info-box h2 {{ font-size: 15px; color: var(--primary); margin-bottom: 8px; }}
.info-box ul {{ padding-left: 18px; }}
.info-box li {{ margin-bottom: 4px; font-size: 14px; }}
.cta-row {{ display: flex; gap: 10px; flex-wrap: wrap; margin-top: 20px; }}
.btn {{ display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 12px 20px; border-radius: 10px; font-weight: 700; font-size: 15px; text-decoration: none; transition: all .18s; }}
.btn-primary {{ background: var(--primary); color: #fff; flex: 1; min-width: 200px; }}
.btn-primary:hover {{ background: #21382E; }}
.btn-secondary {{ background: #F9F3EC; color: #8A5A2B; border: 1px solid #E8D5C4; }}
.btn-secondary:hover {{ background: #B8834F; color: #fff; }}
.related-section {{ margin-top: 28px; }}
.related-section h2 {{ font-family: 'Noto Serif TC', serif; font-size: 18px; color: var(--primary); margin-bottom: 12px; }}
.rel-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; }}
.rel-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; text-decoration: none; color: var(--text); display: block; }}
.rel-card:hover {{ border-color: var(--accent); }}
.rel-brand {{ font-size: 12px; color: var(--accent); font-weight: 700; margin-bottom: 4px; }}
.rel-title {{ font-size: 14px; font-weight: 600; line-height: 1.4; margin-bottom: 6px; }}
.rel-deadline {{ font-size: 12px; color: var(--muted); }}
footer {{ text-align: center; padding: 24px 16px; font-size: 13px; color: var(--muted); }}
</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-inner">
    <a href="../index.html">🍀 {html.escape(site_name)}</a>
    <a href="{html.escape(interactive_url)}">返回首頁探索更多好康 →</a>
  </div>
</header>
<main class="container">
  <nav class="breadcrumb">
    <a href="../index.html">首頁</a> / <a href="../brand.html?b={quote(brand)}">{html.escape(brand)}</a> / <span>活動詳情</span>
  </nav>
  <article class="card">
    <img src="{html.escape(img_url)}" alt="{html.escape(title)}" class="hero-img" onerror="this.style.display='none'">
    <div class="body">
      {status_badge}
      <h1>{html.escape(title)}</h1>
      <div class="tags">{tags_html}</div>
      <div class="info-box">
        <h2>🏆 活動獎項與好康內容</h2>
        <ul>{prizes_li}</ul>
      </div>
      <div class="info-box">
        <h2>📋 參加資格與辦法</h2>
        <p style="font-size:14px;">{html.escape(qualification)}</p>
      </div>
      <div class="cta-row">
        <a href="{html.escape(official_url)}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">前往官方活動頁參加 ↗</a>
        <a href="{html.escape(interactive_url)}" class="btn btn-secondary">在 LuckyGo 標記參加／收藏</a>
        <a href="../brand.html?b={quote(brand)}" class="btn btn-secondary">看更多「{html.escape(brand)}」</a>
      </div>
    </div>
  </article>
  {related_html}
</main>
<footer>
  © 2024-2026 {html.escape(site_name)} ・ 本站彙整公開活動資訊，實際內容以官方公告為準
</footer>
<script src="../assets/tracker.js" defer></script>
</body>
</html>
"""


def build_sitemap(site_url, active_events, today_str):
    static_pages = [
        ("", "daily", "1.0"),
        ("calendar.html", "daily", "0.9"),
        ("nearby-deals.html", "daily", "0.9"),
        ("invoice-deals.html", "daily", "0.9"),
        ("bogo-monthly.html", "daily", "0.9"),
        ("birthday-monthly.html", "daily", "0.9"),
        ("payment-deals.html", "daily", "0.9"),
        ("coupons.html", "daily", "0.9"),
        ("brand.html", "daily", "0.9"),
        ("community.html", "daily", "0.8"),
        ("about.html", "weekly", "0.7"),
        ("guide.html", "monthly", "0.7"),
        ("contact.html", "monthly", "0.5"),
        ("privacy.html", "yearly", "0.3"),
    ]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, freq, prio in static_pages:
        loc = f"{site_url}/{path}" if path else f"{site_url}/"
        lines.extend([
            "  <url>",
            f"    <loc>{html.escape(loc)}</loc>",
            f"    <lastmod>{today_str}</lastmod>",
            f"    <changefreq>{freq}</changefreq>",
            f"    <priority>{prio}</priority>",
            "  </url>",
        ])
    for ev in active_events:
        eid = str(ev["id"])
        lines.extend([
            "  <url>",
            f"    <loc>{html.escape(f'{site_url}/event/{eid}.html')}</loc>",
            f"    <lastmod>{today_str}</lastmod>",
            "    <changefreq>daily</changefreq>",
            "    <priority>0.8</priority>",
            "  </url>",
        ])
    lines.append("</urlset>")
    SITEMAP_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    cfg = load_config()
    site_url = os.environ.get("SITE_URL", cfg.get("siteUrl", "https://luckygo-b74.pages.dev")).rstrip("/")
    site_name = cfg.get("siteName", "LuckyGo 台灣生活抽獎誌")
    today_str = datetime.now(TW_TZ).strftime("%Y-%m-%d")

    events = json.loads(EVENTS_PATH.read_text(encoding="utf-8"))
    EVENT_DIR.mkdir(parents=True, exist_ok=True)

    active_events = [e for e in events if not is_event_expired(e, today_str)]

    # 依品牌分組以建立相關活動內鏈
    by_brand = {}
    for e in active_events:
        b = (e.get("brand") or "").strip()
        if b:
            by_brand.setdefault(b, []).append(e)

    generated = 0
    for ev in events:
        eid = str(ev.get("id") or "").strip()
        if not eid:
            continue
        brand = (ev.get("brand") or "").strip()
        same_brand = [r for r in by_brand.get(brand, []) if str(r.get("id")) != eid]
        related = same_brand[:4]
        if len(related) < 4:
            for r in active_events:
                if str(r.get("id")) != eid and r not in related:
                    related.append(r)
                if len(related) >= 4:
                    break
        out_file = EVENT_DIR / f"{eid}.html"
        out_file.write_text(build_event_html(ev, site_url, site_name, today_str, related), encoding="utf-8")
        generated += 1

    build_sitemap(site_url, active_events, today_str)
    print(f"SSG completed: {generated} event pages generated ({len(active_events)} active in sitemap.xml) for {site_url}")


if __name__ == "__main__":
    main()

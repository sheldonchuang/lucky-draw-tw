#!/usr/bin/env python3
"""LuckyGo 每日 Threads 海巡精選＋2～3行回文產生器（安全半自動版）。

每天台灣時間 13:30 執行：
  1. 針對 5 大主題（訂飲料、咖啡、速食優惠、連鎖餐廳優惠、遊戲限時免費）各挑選 1 則當日最新有效優惠。
  2. 為每個主題生成 2～3 行自然口吻、不硬廣的推廣回文（嚴格 1 主題 1 則）。
  3. 產生 Threads 最新串文搜尋直達連結，並輸出到 assets/threads_patrol.json 供後台（share.html）一鍵複製使用。
  4. 若設定 BREVO_API_KEY，同步寄送「今日海巡清單」到站長信箱（luckygotwoneandonly@gmail.com）。
"""

import argparse
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TW_TZ = timezone(timedelta(hours=8))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS_PATH = os.path.join(REPO_DIR, "events.json")
SITE_CONFIG_PATH = os.path.join(REPO_DIR, "site.config.json")
PATROL_JSON_PATH = os.path.join(REPO_DIR, "assets", "threads_patrol.json")

THEMES = [
    {
        "key": "drinks",
        "label": "訂飲料",
        "emoji": "🧋",
        "queries": ["手搖飲 買一送一", "飲料 優惠", "訂飲料 優惠"],
        "keywords": ["手搖", "飲料", "飲品", "迷客夏", "清心", "50嵐", "CoCo", "麻古", "龜記", "可不可", "大苑子", "珍煮丹", "茶湯會", "鶴茶樓", "五桐號", "萬波", "功夫茶", "先喝道"],
        "path": "/bogo-monthly.html",
        "hooks": [
            "剛好看到今天「{title}」有優惠，喝飲料前可以先看一下～",
            "分享給今天想訂飲料的脆友，這檔「{title}」還蠻划算的：",
            "最近手搖控可以順手領這波「{title}」（活動到 {deadline}）：",
        ],
    },
    {
        "key": "coffee",
        "label": "咖啡",
        "emoji": "☕",
        "queries": ["星巴克 買一送一", "超商 咖啡 買一送一", "路易莎 優惠"],
        "keywords": ["星巴克", "咖啡", "路易莎", "cama", "伯朗", "CITY CAFE", "Let's Café", "拿鐵", "美式"],
        "path": "/bogo-monthly.html",
        "hooks": [
            "今天需要咖啡續命的話，這波「{title}」剛好有活動：",
            "路過提醒一下，「{title}」目前還有（到 {deadline}），買之前可以先確認～",
            "咖啡族可以順便看這檔「{title}」，每天幫大家把買一送一集中整理好了：",
        ],
    },
    {
        "key": "fastfood",
        "label": "速食優惠",
        "emoji": "🍔",
        "queries": ["麥當勞 優惠碼", "肯德基 優惠", "必勝客 優惠"],
        "keywords": ["麥當勞", "肯德基", "摩斯", "漢堡王", "必勝客", "達美樂", "拿坡里", "21風味館", "頂呱呱", "繼光香香雞", "速食", "優惠碼"],
        "path": "/coupons.html",
        "hooks": [
            "點餐前可以先對一下！這波「{title}」優惠還有效（到 {deadline}）：",
            "吃速食別直接原價點～今天整理到「{title}」，折扣碼都幫放好在這：",
            "剛好有看到「{title}」這檔優惠，順手分享給有需要的脆友：",
        ],
    },
    {
        "key": "restaurant",
        "label": "連鎖餐廳優惠",
        "emoji": "🍽️",
        "queries": ["壽司郎 優惠", "火鍋 買一送一", "餐廳 優惠"],
        "keywords": ["壽司", "藏壽司", "爭鮮", "王品", "海底撈", "築間", "錢都", "肉多多", "燒肉", "牛排", "餐廳", "火鍋"],
        "require_deal_word": True,
        "path": "/bogo-monthly.html",
        "hooks": [
            "最近聚餐可以參考這波「{title}」，活動到 {deadline} 止：",
            "剛好整理到連鎖餐廳的「{title}」優惠，訂位前可以先看這頁懶人包：",
            "分享這檔餐飲優惠「{title}」，我把今天全台連鎖餐廳折扣都彙整在這了：",
        ],
    },
    {
        "key": "games",
        "label": "遊戲限時免費",
        "emoji": "🎮",
        "queries": ["Steam 限免", "Epic 免費遊戲", "遊戲 限時免費"],
        "keywords": ["Steam", "Epic", "限免遊戲", "限時免費", "GOG", "Ubisoft"],
        "tag": "限免遊戲",
        "path": "/?tag=%E9%99%90%E5%85%8D%E9%81%8A%E6%88%B2",
        "hooks": [
            "還沒領的記得去入庫！這波「{title}」期限只到 {deadline}：",
            "今天限免清單剛好有「{title}」，怕漏掉的話這邊有隨時更新整理：",
            "順手提醒一下，目前「{title}」限時免費領取中，連結整理在這頁：",
        ],
    },
]


def load_site_url() -> str:
    try:
        with open(SITE_CONFIG_PATH, "r", encoding="utf-8") as f:
            url = (json.load(f).get("siteUrl") or "").rstrip("/")
            if url:
                return url
    except Exception:
        pass
    return "https://luckygo-b74.pages.dev"


def parse_remaining_days(deadline: str, now_tw: datetime) -> int:
    text = str(deadline or "").strip()
    m = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if not m:
        return 30
    try:
        dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=TW_TZ)
        return (dt.date() - now_tw.date()).days
    except ValueError:
        return 30


def load_active_events(now_tw: datetime) -> list:
    with open(EVENTS_PATH, "r", encoding="utf-8") as f:
        events = json.load(f)
    return [
        e for e in events
        if not e.get("is_expired") and parse_remaining_days(e.get("deadline"), now_tw) >= 0
    ]


def clean_title(title: str) -> str:
    t = re.sub(r"^【[^】]+】\s*", "", str(title or "")).strip()
    return t[:42] + ("…" if len(t) > 42 else "")


def with_utm(site_url: str, path: str) -> str:
    base = site_url.rstrip("/")
    p = path if path.startswith("/") else "/" + path
    sep = "&" if "?" in p else "?"
    return f"{base}{p}{sep}utm_source=threads_patrol"


def match_theme_events(events: list, theme: dict) -> list:
    tag_target = theme.get("tag")
    kws = [k.lower() for k in theme["keywords"]]
    require_deal = bool(theme.get("require_deal_word"))
    deal_words = ("優惠", "買一送一", "折扣", "免費", "特價", "折", "壽星", "加碼", "送")
    noise_words = ("影音／", "流出", "怒回", "炎上", "爆料")
    matched = []
    for e in events:
        title_str = str(e.get("title") or "")
        if any(nw in title_str for nw in noise_words):
            continue
        if tag_target:
            if tag_target in (e.get("tags") or []):
                matched.append(e)
            continue
        blob = " ".join([
            title_str,
            str(e.get("brand") or ""),
            str(e.get("prizes") or ""),
            " ".join(e.get("tags") or []),
        ]).lower()
        if any(k in blob for k in kws):
            if require_deal and not any(dw in title_str for dw in deal_words):
                continue
            matched.append(e)
    return matched


def fetch_recent_thread_links(query: str, limit: int = 2) -> list:
    """Best-effort search for public threads.com / threads.net posts via DuckDuckGo HTML."""
    q = urllib.parse.quote(f"site:threads.com {query}")
    url = f"https://html.duckduckgo.com/html/?q={q}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
        },
    )
    results = []
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        for m in re.finditer(r'href="([^"]*threads\.(?:com|net)/@[^"]+)"[^>]*>(.*?)</a>', raw, re.I | re.S):
            href = html.unescape(m.group(1))
            if "uddg=" in href:
                parsed = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                href = parsed.get("uddg", [href])[0]
            if "/post/" not in href:
                continue
            title = re.sub(r"<[^>]+>", "", html.unescape(m.group(2))).strip()
            if not any(r["url"] == href for r in results):
                results.append({"title": title[:80] or href, "url": href})
            if len(results) >= limit:
                break
    except Exception:
        pass
    return results


def build_patrol_pack(now_tw: datetime) -> dict:
    site_url = load_site_url()
    events = load_active_events(now_tw)
    day_index = now_tw.timetuple().tm_yday

    items = []
    for idx, theme in enumerate(THEMES):
        queries = theme["queries"]
        query = queries[(day_index + idx) % len(queries)]
        threads_search_url = f"https://www.threads.com/search?q={urllib.parse.quote(query)}&serp_type=recent"

        candidates = match_theme_events(events, theme)
        picked = None
        if candidates:
            # Sort by shortest positive deadline first, then rotate daily
            candidates_sorted = sorted(
                candidates,
                key=lambda x: (parse_remaining_days(x.get("deadline"), now_tw), str(x.get("id") or "")),
            )
            pool = candidates_sorted[: min(7, len(candidates_sorted))]
            picked = pool[(day_index + idx) % len(pool)]

        landing_url = with_utm(site_url, theme["path"])
        if picked:
            title_short = clean_title(picked.get("title"))
            deadline_txt = str(picked.get("deadline") or "近期").strip()
            hook_tpl = theme["hooks"][(day_index + idx) % len(theme["hooks"])]
            line1 = hook_tpl.format(title=title_short, deadline=deadline_txt)
            reply_text = f"{line1}\n👉 {landing_url}"
            picked_info = {
                "id": picked.get("id"),
                "title": picked.get("title"),
                "brand": picked.get("brand"),
                "deadline": picked.get("deadline"),
            }
        else:
            reply_text = (
                f"最近剛好有整理「{theme['label']}」的最新優惠懶人包，每天都會自動更新～\n"
                f"👉 {landing_url}"
            )
            picked_info = None

        discovered = fetch_recent_thread_links(query, limit=2)

        items.append({
            "key": theme["key"],
            "label": theme["label"],
            "emoji": theme["emoji"],
            "query": query,
            "threads_search_url": threads_search_url,
            "discovered_threads": discovered,
            "picked_event": picked_info,
            "landing_url": landing_url,
            "reply_text": reply_text,
        })

    return {
        "date": now_tw.strftime("%Y-%m-%d"),
        "updated_at": now_tw.isoformat(timespec="seconds"),
        "schedule": "每日 13:30 (台灣時間)",
        "themes": items,
    }


def render_email_html(pack: dict) -> str:
    cards = []
    for item in pack["themes"]:
        reply_html = html.escape(item["reply_text"]).replace("\n", "<br>")
        discovered_html = ""
        if item["discovered_threads"]:
            links = "".join(
                f'<li style="margin:4px 0;"><a href="{html.escape(t["url"])}" style="color:#1F362C;">{html.escape(t["title"])}</a></li>'
                for t in item["discovered_threads"]
            )
            discovered_html = f'<ul style="margin:8px 0 0 18px;padding:0;font-size:13px;">{links}</ul>'

        cards.append(
            f"""
            <div style="border:1px solid #DCE8E0;border-radius:12px;padding:14px 16px;margin-bottom:14px;background:#FFFFFF;">
              <div style="font-size:15px;font-weight:700;color:#1F362C;margin-bottom:6px;">
                {html.escape(item['emoji'])} {html.escape(item['label'])}
                <span style="font-size:12px;font-weight:500;color:#5D7067;margin-left:6px;">關鍵字：{html.escape(item['query'])}</span>
              </div>
              <div style="margin-bottom:10px;">
                <a href="{html.escape(item['threads_search_url'])}" style="display:inline-block;background:#000000;color:#FFFFFF;text-decoration:none;padding:6px 12px;border-radius:8px;font-size:13px;font-weight:600;">
                  去 Threads 搜最新串文 ↗
                </a>
                {discovered_html}
              </div>
              <div style="background:#F6FAF7;border:1px dashed #9BC4AD;border-radius:8px;padding:10px 12px;font-size:14px;line-height:1.6;color:#1D2923;">
                {reply_html}
              </div>
            </div>
            """
        )

    return f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;max-width:640px;margin:0 auto;padding:16px;background:#F4F7F5;color:#1D2923;">
      <h2 style="margin:0 0 6px 0;color:#1F362C;">🕵️ LuckyGo 今日 Threads 海巡清單（{html.escape(pack['date'])}）</h2>
      <p style="margin:0 0 16px 0;font-size:13px;color:#5D7067;">每天 5 大主題各挑 1 篇回覆最安全！點開搜尋連結選 1 篇貼文，複製下方 2～3 行回文貼上即可。</p>
      {''.join(cards)}
    </div>
    """


def send_via_brevo(to_email: str, subject: str, html_body: str, api_key: str) -> None:
    sender_email = os.environ.get("BREVO_FROM", "luckygotwoneandonly@gmail.com").strip()
    payload = json.dumps({
        "sender": {"name": "LuckyGo 海巡雷達", "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_body,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=payload,
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Brevo HTTP {exc.code}: {body[:250]}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="LuckyGo 每日 Threads 海巡清單產生器")
    parser.add_argument("--dry-run", action="store_true", help="僅產生 assets/threads_patrol.json，不寄送 Email")
    args = parser.parse_args()

    now_tw = datetime.now(TW_TZ)
    pack = build_patrol_pack(now_tw)

    os.makedirs(os.path.dirname(PATROL_JSON_PATH), exist_ok=True)
    with open(PATROL_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False, indent=2)
    print(f"已更新 {PATROL_JSON_PATH}（共 {len(pack['themes'])} 大主題）")

    for item in pack["themes"]:
        print(f"\n[{item['emoji']} {item['label']}] 關鍵字：{item['query']}")
        print(item["reply_text"])

    if args.dry_run:
        print("\n[dry-run] 略過寄信。")
        return 0

    brevo_key = os.environ.get("BREVO_API_KEY", "").strip()
    notify_to = os.environ.get("PATROL_NOTIFY_EMAIL", "luckygotwoneandonly@gmail.com").strip()
    if brevo_key and notify_to:
        subject = f"🕵️ [LuckyGo 今日海巡清單] {pack['date']} 5 大主題精選回文"
        send_via_brevo(notify_to, subject, render_email_html(pack), brevo_key)
        print(f"\n已透過 Brevo 寄出今日海巡清單至 {notify_to}")
    else:
        print("\n未設定 BREVO_API_KEY，僅更新 assets/threads_patrol.json。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

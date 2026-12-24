#!/usr/bin/env python3
"""LuckyGo 酷澎標錯價／低價雷達爬蟲。

定時掃描：
  1. PTT Lifeismoney（省錢板）最新頁次中的 酷澎 / Coupang / 標錯價 / 歷史新低 情報
  2. Google News RSS（酷澎／Coupang 標錯價、折價、破盤特價）
  3. 站內 events.json 進行中的酷澎相關活動

輸出至 assets/coupang_radar.json 供 coupang-radar.html 即時展示。
"""

import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

TW_TZ = timezone(timedelta(hours=8))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RADAR_JSON_PATH = os.path.join(REPO_DIR, "assets", "coupang_radar.json")
EVENTS_PATH = os.path.join(REPO_DIR, "events.json")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
}


def fetch_text(url: str, extra_headers=None) -> str:
    hdrs = dict(HEADERS)
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return resp.read().decode("utf-8", errors="replace")


def classify_item(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ["標錯", "bug", "神價", "手刀", "零元", "0元", "1元"]):
        return "標錯價/Bug價"
    if any(k in t for k in ["衛生紙", "洗衣", "尿布", "濕紙巾", "清潔", "牙膏", "洗髮"]):
        return "日用衛生紙"
    if any(k in t for k in ["咖啡", "飲料", "泡麵", "零食", "茶", "奶", "水", "米", "食品"]):
        return "食品飲料"
    if any(k in t for k in ["耳機", "充電", "行動電源", "螢幕", "吸塵器", "吹風機", "3c", "家電", "鍵盤", "滑鼠"]):
        return "3C家電"
    return "綜合低價"


def extract_price_badge(title: str) -> str:
    m = re.search(r"(\$\s?\d[\d,]*|\d[\d,]*\s?元|\d(?:\.\d)?\s?折|買[一1]送[一1])", title)
    return m.group(1).replace(" ", "") if m else "即時低價"


def crawl_ptt_lifeismoney(max_pages: int = 3) -> list:
    items = []
    seen = set()
    next_url = "https://www.ptt.cc/bbs/Lifeismoney/index.html"
    for _ in range(max_pages):
        try:
            raw = fetch_text(next_url, {"Cookie": "over18=1"})
        except Exception:
            break
        # Find previous page link
        prev_m = re.search(r'<a class="btn wide" href="([^"]+)">&lsaquo; 上頁</a>', raw)
        for m in re.finditer(r'<div class="title">\s*<a href="([^"]+)">(.*?)</a>', raw, re.S):
            href = "https://www.ptt.cc" + html.unescape(m.group(1))
            title = re.sub(r"\s+", " ", html.unescape(m.group(2))).strip()
            if href in seen:
                continue
            low = title.lower()
            if not any(k in low for k in ["酷澎", "coupang", "標錯", "bug價", "歷史新低"]):
                continue
            seen.add(href)
            items.append({
                "title": title,
                "url": href,
                "source": "PTT 省錢板",
                "category": classify_item(title),
                "price_badge": extract_price_badge(title),
                "published_at": datetime.now(TW_TZ).strftime("%Y-%m-%d"),
            })
        if not prev_m:
            break
        next_url = "https://www.ptt.cc" + html.unescape(prev_m.group(1))
    return items


def crawl_google_news_coupang(now_tw: datetime) -> list:
    items = []
    queries = [
        '酷澎 OR Coupang 標錯價 OR 特價 OR 下殺 OR 優惠',
        '標錯價 OR 破盤價 OR 歷史新低 衛生紙 OR 咖啡 OR 3C 台灣',
    ]
    seen = set()
    for q in queries:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
        try:
            xml_txt = fetch_text(url)
            root = ET.fromstring(xml_txt)
        except Exception:
            continue
        for node in root.findall("./channel/item")[:10]:
            raw_title = (node.findtext("title") or "").strip()
            link = (node.findtext("link") or "").strip()
            pub_raw = (node.findtext("pubDate") or "").strip()
            if not raw_title or not link or link in seen:
                continue
            try:
                pub_dt = parsedate_to_datetime(pub_raw).astimezone(TW_TZ)
                if (now_tw.date() - pub_dt.date()).days > 7:
                    continue
                pub_str = pub_dt.strftime("%Y-%m-%d")
            except Exception:
                pub_str = now_tw.strftime("%Y-%m-%d")
            title_clean = re.sub(r"\s+-\s+[^-]+$", "", raw_title).strip()
            seen.add(link)
            items.append({
                "title": title_clean,
                "url": link,
                "source": "即時省錢情報",
                "category": classify_item(title_clean),
                "price_badge": extract_price_badge(title_clean),
                "published_at": pub_str,
            })
    return items


def main() -> int:
    now_tw = datetime.now(TW_TZ)
    ptt_items = crawl_ptt_lifeismoney(max_pages=3)
    news_items = crawl_google_news_coupang(now_tw)

    merged = []
    seen_titles = set()
    for it in ptt_items + news_items:
        key = it["title"][:28]
        if key in seen_titles:
            continue
        seen_titles.add(key)
        merged.append(it)

    # Fallback curated Coupang Taiwan search shortcuts if live feeds returned very few items
    shortcuts = [
        {"label": "🚀 酷澎火箭速配今日特賣", "url": "https://www.tw.coupang.com/np/campaigns/82", "desc": "官方每日限時閃購與火箭速配低價"},
        {"label": "🧻 衛生紙／濕紙巾箱購低價", "url": "https://www.tw.coupang.com/np/search?q=%E8%A1%9B%E7%94%9F%E7%B4%99", "desc": "比價箱購衛生紙、抽取式常態破盤"},
        {"label": "☕ 咖啡／飲料箱購補貨", "url": "https://www.tw.coupang.com/np/search?q=%E5%92%96%E5%95%A1", "desc": "即溶、濾掛、瓶裝咖啡整箱折扣"},
        {"label": "⚡ PTT 省錢板「酷澎」即時搜尋", "url": "https://www.ptt.cc/bbs/Lifeismoney/search?q=%E9%85%B7%E6%BE%8E", "desc": "直達 PTT Lifeismoney 最新鄉民回報"},
    ]

    payload = {
        "updated_at": now_tw.isoformat(timespec="seconds"),
        "date": now_tw.strftime("%Y-%m-%d %H:%M"),
        "count": len(merged),
        "shortcuts": shortcuts,
        "items": merged[:40],
    }

    os.makedirs(os.path.dirname(RADAR_JSON_PATH), exist_ok=True)
    with open(RADAR_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"已更新 {RADAR_JSON_PATH}：共 {len(payload['items'])} 筆雷達情報（PTT {len(ptt_items)} 筆、新聞 {len(news_items)} 筆）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

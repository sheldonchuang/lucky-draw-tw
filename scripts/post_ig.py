#!/usr/bin/env python3
"""LuckyGo Instagram 自動截圖＋排程發文腳本（Playwright + Pillow + Instagram Graph API）。

排程與欄目對應 Threads 節奏（避開整點／半點塞車）：
  - daily（每週二、三 11:42）：輪流發佈當日主題（1～11）最新網頁截圖輪播＋當日精選文案
  - thu（每週四 20:12）：《週末五六日全聯／好市多／超商康康五》超市特價截圖＋門市地圖
  - sun（每週日 20:42）：《下週上班族咖啡／速食買一送一生存日曆》截圖
  - m28（每月 28 號 20:12）：《下個月壽星免費吃喝＋免消費大獎 Top 10》截圖

圖片流程：
  1. --capture-only：啟動本機 HTTP Server 讀取最新 events.json，以無頭瀏覽器截圖並輸出
     1080x1350（IG 4:5 最佳比例）JPG 至 assets/ig-auto/<pillar>-1.jpg & <pillar>-2.jpg。
  2. 由 GitHub Actions commit & push 圖片後，透過 raw.githubusercontent.com 公開 HTTPS
     圖片網址加上 cache-buster（?t=...）送交 Instagram Graph API 發佈輪播貼文（Carousel）。
"""

import argparse
import functools
import http.server
import json
import os
import re
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from PIL import Image

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import post_threads  # noqa: E402

TW_TZ = timezone(timedelta(hours=8))
TW_WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS_PATH = os.path.join(REPO_DIR, "events.json")
HISTORY_PATH = os.path.join(REPO_DIR, "assets", "ig_history.json")
OUTPUT_DIR = os.path.join(REPO_DIR, "assets", "ig-auto")
RAW_IMAGE_BASE = os.environ.get(
    "IG_RAW_IMAGE_BASE",
    "https://raw.githubusercontent.com/sheldonchuang/lucky-draw-tw/main/assets/ig-auto",
).rstrip("/")
GRAPH_BASE = "https://graph.facebook.com/v21.0"
TARGET_W, TARGET_H = 1080, 1350


def load_history():
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return {
                    "daily_idx": int(data.get("daily_idx") or 0),
                    "post_count": int(data.get("post_count") or 0),
                    "recent_ids": list(data.get("recent_ids") or []),
                    "runs": list(data.get("runs") or []),
                }
    except Exception:
        pass
    return {"daily_idx": 0, "post_count": 0, "recent_ids": [], "runs": []}


def save_history(history):
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    history["recent_ids"] = history["recent_ids"][-60:]
    history["runs"] = history["runs"][-30:]
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def parse_remaining_days(deadline_str, today_dt):
    if not deadline_str:
        return 999
    m = re.search(r"(20\d{2})[./-](\d{1,2})[./-](\d{1,2})", str(deadline_str))
    if not m:
        return 999
    try:
        d = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=TW_TZ).date()
        return (d - today_dt.date()).days
    except Exception:
        return 999


def load_active_events(now_tw):
    with open(EVENTS_PATH, "r", encoding="utf-8") as f:
        events = json.load(f)
    return [
        e for e in events
        if not e.get("is_expired") and parse_remaining_days(e.get("deadline"), now_tw) >= 0
    ]


def clean_title(title):
    return re.sub(r"^【[^】]+】\s*", "", str(title or "")).strip()


def fmt_ev(ev, limit=30):
    brand = (ev.get("brand") or "").strip()
    t = clean_title(ev.get("title"))
    fw = re.split(r"[\s/／(（]+", brand)[0] if brand else ""
    if brand and (t.startswith(brand) or (len(fw) >= 2 and t.startswith(fw))):
        return t[:limit]
    return f"【{brand}】{t}"[:limit] if brand else t[:limit]


def get_capture_targets(pillar, tpl_num):
    """回傳要截取的 2 個網頁畫面設定（path, wait_ms, scroll_y）"""
    if pillar == "m28":
        return [
            {"path": "/birthday-monthly.html", "wait_ms": 2200, "scroll_y": 0},
            {"path": "/index.html?q=%E5%85%8D%E6%B6%88%E8%B2%BB", "wait_ms": 2400, "scroll_y": 420},
        ]
    if pillar == "sun":
        return [
            {"path": "/bogo-monthly.html", "wait_ms": 2000, "scroll_y": 0},
            {"path": "/nearby-deals.html", "wait_ms": 2600, "scroll_y": 140},
        ]
    if pillar == "thu":
        return [
            {"path": "/index.html?promo=supermarket", "wait_ms": 2500, "scroll_y": 0},
            {"path": "/nearby-deals.html", "wait_ms": 2600, "scroll_y": 140},
        ]

    # daily (對應範本 1～11 截圖畫面)
    second_map = {
        5: {"path": "/invoice-deals.html", "wait_ms": 2000, "scroll_y": 0},
        7: {"path": "/bogo-monthly.html", "wait_ms": 2000, "scroll_y": 0},
        8: {"path": "/birthday-monthly.html", "wait_ms": 2200, "scroll_y": 0},
        10: {"path": "/bogo-monthly.html", "wait_ms": 2000, "scroll_y": 0},
        11: {"path": "/nearby-deals.html", "wait_ms": 2600, "scroll_y": 140},
    }
    slide2 = second_map.get(
        tpl_num,
        {"path": "/index.html", "wait_ms": 2400, "scroll_y": 760},
    )
    return [
        {"path": "/index.html", "wait_ms": 2400, "scroll_y": 0},
        slide2,
    ]


def start_local_server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=REPO_DIR)

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=REPO_DIR, **kwargs)

        def log_message(self, format, *args):
            pass

    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def to_ig_jpeg(png_path, jpg_path):
    """轉換為 Instagram 最佳 4:5 (1080x1350) RGB JPEG"""
    with Image.open(png_path) as im:
        rgb = im.convert("RGB")
        if rgb.size != (TARGET_W, TARGET_H):
            rgb = rgb.resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
        rgb.save(jpg_path, format="JPEG", quality=90, optimize=True)


def capture_screenshots(pillar, tpl_num, output_dir=OUTPUT_DIR):
    """使用 Playwright（或本機 Chrome headless 備援）截取 2 張 4:5 圖卡"""
    os.makedirs(output_dir, exist_ok=True)
    targets = get_capture_targets(pillar, tpl_num)
    httpd, port = start_local_server()
    base_url = f"http://127.0.0.1:{port}"
    out_files = []

    hide_overlay_css = """
      #chatBubbleBtn, .chat-bubble-btn, #packFloatingBar, #pwaInstallBar, .pwa-install-banner {
        display: none !important;
      }
    """

    try:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(
                    viewport={"width": 540, "height": 675},
                    device_scale_factor=2.0,
                    locale="zh-TW",
                )
                page = context.new_page()
                for idx, cfg in enumerate(targets, 1):
                    sep = "&" if "?" in cfg["path"] else "?"
                    url = base_url + cfg["path"] + f"{sep}ig_shot=1"
                    page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    page.add_style_tag(content=hide_overlay_css)
                    page.evaluate("try{localStorage.setItem('luckygo_pwa_dismissed_at_v1', String(Date.now()));}catch(e){}")
                    page.wait_for_timeout(cfg["wait_ms"])
                    if cfg["scroll_y"] > 0:
                        page.evaluate(f"window.scrollTo(0, {cfg['scroll_y']})")
                        page.wait_for_timeout(450)
                    tmp_png = os.path.join(output_dir, f"_tmp_{pillar}_{idx}.png")
                    out_jpg = os.path.join(output_dir, f"{pillar}-{idx}.jpg")
                    page.screenshot(path=tmp_png, full_page=False)
                    to_ig_jpeg(tmp_png, out_jpg)
                    if os.path.exists(tmp_png):
                        os.remove(tmp_png)
                    out_files.append(out_jpg)
                browser.close()
            return out_files
        except ImportError:
            chrome_bin = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
            if not os.path.exists(chrome_bin):
                raise RuntimeError("Playwright 未安裝且找不到本機 Chrome，無法截圖。")
            for idx, cfg in enumerate(targets, 1):
                sep = "&" if "?" in cfg["path"] else "?"
                url = base_url + cfg["path"] + f"{sep}ig_shot=1"
                tmp_png = os.path.join(output_dir, f"_tmp_{pillar}_{idx}.png")
                out_jpg = os.path.join(output_dir, f"{pillar}-{idx}.jpg")
                subprocess.run(
                    [
                        chrome_bin,
                        "--headless=new",
                        "--disable-gpu",
                        "--hide-scrollbars",
                        "--window-size=540,675",
                        "--force-device-scale-factor=2",
                        f"--virtual-time-budget={cfg['wait_ms']}",
                        f"--screenshot={tmp_png}",
                        url,
                    ],
                    check=True,
                    capture_output=True,
                )
                to_ig_jpeg(tmp_png, out_jpg)
                if os.path.exists(tmp_png):
                    os.remove(tmp_png)
                out_files.append(out_jpg)
            return out_files
    finally:
        httpd.shutdown()


def build_ig_caption(pillar, active, history, now_tw, force_template=None):
    tpl_num = int(force_template) if force_template else ((history.get("daily_idx", 0) % 11) + 1)
    tpl_num = max(1, min(11, tpl_num))
    today_str = f"{now_tw.month}/{now_tw.day}（週{TW_WEEKDAYS[now_tw.weekday()]}）"
    seed = now_tw.year * 10000 + now_tw.month * 100 + now_tw.day + history.get("post_count", 0)

    def has_tag(ev, kw):
        return any(kw in str(t) for t in (ev.get("tags") or []))

    def pick_phrase(opts, salt=0):
        return opts[(seed + salt) % len(opts)]

    cta_bio = (
        "👉 完整官方活動連結／一鍵複製優惠碼：\n"
        "請點擊 @luckygotw 主頁個人檔案連結（Bio）直接開！\n"
        "🔍 搜尋：luckygo-b74.pages.dev\n\n"
        "先按右邊「收藏」下次結帳不怕忘記 🙌"
    )

    if pillar == "m28":
        next_month = (now_tw.month % 12) + 1
        bday_cnt = sum(1 for e in active if has_tag(e, "壽星好康"))
        free_picks = [e for e in active if has_tag(e, "免消費") and not has_tag(e, "限免遊戲")][:5]
        lines = "\n".join(f"• {fmt_ev(e, 28)}" for e in free_picks)
        caption = (
            f"🎂✈️ {next_month} 月壽星免費吃喝＋0元免消費大獎 Top 懶人包來囉！（右滑看畫面 👆）\n\n"
            f"【{today_str} 最新整理】\n"
            f"✅ 全台 {bday_cnt} 間壽星優惠（含 0 元樂園＆免費蛋糕避坑提醒）\n"
            f"✅ 本月免發票抽大獎精選：\n{lines}\n\n"
            f"{cta_bio}\n\n"
            "#壽星優惠 #生日快樂 #免費抽獎 #免消費抽獎 #台灣省錢 #LuckyGo生活抽獎誌"
        )
        return caption, tpl_num

    if pillar == "sun":
        drinks = [e for e in active if e.get("promo_group") == "drinks"][:3]
        fast = [e for e in active if e.get("promo_group") == "fastfood"][:3]
        lines = "\n".join(f"☕ {fmt_ev(e, 30)}" for e in drinks) + "\n" + "\n".join(f"🍔 {fmt_ev(e, 30)}" for e in fast)
        caption = (
            f"💼 禮拜一要上班先存這篇！【下週上班族咖啡＆速食買一送一生存日曆】出爐 👇\n\n"
            f"{lines}\n\n"
            f"{cta_bio}\n\n"
            "#買一送一 #上班族日常 #星巴克買一送一 #速食優惠碼 #咖啡優惠 #LuckyGo生活抽獎誌"
        )
        return caption, tpl_num

    if pillar == "thu":
        sups = [e for e in active if re.search(r"全聯|好市多|Costco|康康五|家樂福", f"{e.get('brand','')} {e.get('title','')}")][:4]
        lines = "\n".join(f"🛒 {fmt_ev(e, 32)}" for e in sups)
        caption = (
            f"🧾 週末五六日採買前必存！【全聯／好市多／超商康康五 週末省錢清單】👇\n\n"
            f"{lines}\n\n"
            f"{cta_bio}\n\n"
            "#全聯買一送一 #好市多必買 #超商優惠 #全家康康五 #省錢生活 #LuckyGo生活抽獎誌"
        )
        return caption, tpl_num

    # daily 1..11
    theme_map = {
        1: ("超商族發票先別丟！本週快截止抽獎倒數 🔥", [e for e in active if not has_tag(e, "限免遊戲")][:4], "#發票抽獎 #超商優惠 #免費抽獎"),
        2: ("0元免消費！動手點就能參加的官方大獎整理 ✈️", [e for e in active if has_tag(e, "免消費") and not has_tag(e, "限免遊戲")][:4], "#免消費抽獎 #0元好康 #抽獎情報"),
        3: ("想換 iPhone 或家電看這篇！本週官方 3C 大獎盤點 📱", [e for e in active if has_tag(e, "抽iPhone") or has_tag(e, "抽家電")][:4], "#抽iPhone #家電抽獎 #台灣抽獎"),
        4: (f"每天早上雲端更新！站內 {len(active)} 檔有效省錢與抽獎一頁搞定 ✨", active[:4], "#台灣生活 #小資省錢 #優惠懶人包"),
        5: ("冷知識：雲端發票免抽獎也能直接換超商現金禮券 🎫", [e for e in active if has_tag(e, "發票換禮券") or has_tag(e, "買一送一")][:4], "#雲端發票 #發票換禮券 #買一送一"),
        6: ("限時 0 元喜加一！PC 與手機正版遊戲免費領 🎮", [e for e in active if has_tag(e, "限免遊戲")][:4], "#限時免費 #EpicGames #免費遊戲"),
        7: ("點速食前先看！肯德基／必勝客／麥當勞隱藏代碼整理 🍔", [e for e in active if e.get("promo_group") == "fastfood"][:4], "#速食優惠碼 #肯德基優惠券 #必勝客優惠碼"),
        8: (f"{now_tw.month} 月壽星快收！樂園 0 元入園＆餐廳生日禮整理 🎂", [e for e in active if has_tag(e, "壽星好康")][:4], "#壽星優惠 #生日優惠 #免費吃喝"),
        9: ("通勤 1 分鐘免費領點數！1 點折 1 元無痛加薪 🪙", [e for e in active if has_tag(e, "免費領點")][:4], "#LINEPOINTS #蝦幣 #免費賺點"),
        10: ("今天同事揪喝飲料？咖啡手搖買一送一專區整理 ☕️🧋", [e for e in active if e.get("promo_group") == "drinks"][:4], "#咖啡買一送一 #手搖飲料 #星巴克優惠"),
        11: ("逛街前先滑一下！SOGO／新光三越／誠品／京站最新會員禮 🛍️", [e for e in active if has_tag(e, "百貨公告")][:4], "#百貨週年慶 #SOGO #新光三越 #誠品生活"),
    }
    title_hook, picks, tags = theme_map.get(tpl_num, theme_map[4])
    lines = "\n".join(f"• {fmt_ev(e, 32)}" for e in picks)
    intro = pick_phrase([title_hook, f"【{today_str} 最新更新】{title_hook}"], tpl_num)
    caption = (
        f"{intro}\n（左右滑動看今日真實畫面 👉）\n\n"
        f"{lines}\n\n"
        f"{cta_bio}\n\n"
        f"{tags} #LuckyGo生活抽獎誌"
    )
    return caption, tpl_num


def graph_post(path, params):
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(f"{GRAPH_BASE}/{path.lstrip('/')}", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def graph_get(path, params):
    q = urllib.parse.urlencode(params)
    with urllib.request.urlopen(f"{GRAPH_BASE}/{path.lstrip('/')}?{q}", timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def wait_container_finished(container_id, access_token, timeout_sec=60):
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        res = graph_get(container_id, {"fields": "status_code", "access_token": access_token})
        st = res.get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"IG 媒體容器處理失敗 ({container_id}): {res}")
        time.sleep(3)
    raise RuntimeError(f"IG 媒體容器處理逾時 ({container_id})")


def publish_ig_carousel(ig_user_id, access_token, image_urls, caption):
    if len(image_urls) == 1:
        c = graph_post(f"{ig_user_id}/media", {
            "image_url": image_urls[0],
            "caption": caption,
            "access_token": access_token,
        })
        cid = c["id"]
        wait_container_finished(cid, access_token)
        pub = graph_post(f"{ig_user_id}/media_publish", {"creation_id": cid, "access_token": access_token})
        return pub["id"]

    child_ids = []
    for url in image_urls:
        res = graph_post(f"{ig_user_id}/media", {
            "image_url": url,
            "is_carousel_item": "true",
            "access_token": access_token,
        })
        cid = res["id"]
        wait_container_finished(cid, access_token)
        child_ids.append(cid)

    parent = graph_post(f"{ig_user_id}/media", {
        "media_type": "CAROUSEL",
        "children": ",".join(child_ids),
        "caption": caption,
        "access_token": access_token,
    })
    pid = parent["id"]
    wait_container_finished(pid, access_token)
    pub = graph_post(f"{ig_user_id}/media_publish", {"creation_id": pid, "access_token": access_token})
    return pub["id"]


def main():
    parser = argparse.ArgumentParser(description="LuckyGo IG 自動網頁截圖與發佈")
    parser.add_argument("--pillar", choices=["auto", "daily", "m28", "sun", "thu"], default="auto")
    parser.add_argument("--template", type=int, choices=range(1, 12), default=None)
    parser.add_argument("--capture-only", action="store_true", help="僅產生並儲存截圖，不發送 API")
    parser.add_argument("--publish-only", action="store_true", help="直接讀取既有截圖並發送 IG Graph API")
    parser.add_argument("--dedup", action="store_true", help="啟用近期防重複檢查（排程與自動補發專用）")
    parser.add_argument("--dry-run", action="store_true", help="產出截圖與文案預覽，不實際發佈到 IG")
    args = parser.parse_args()

    now_tw = datetime.now(TW_TZ)
    pillars = post_threads.resolve_pillars(args.pillar, now_tw)
    pillar_label = "+".join(pillars) if pillars else "none"
    print(f"=== LuckyGo IG Auto-Poster | 台灣時間: {now_tw.strftime('%Y-%m-%d %H:%M (%a)')} | pillar={pillar_label} ===")
    if not pillars:
        print("今日非排程發佈時段，略過執行。")
        return

    active = load_active_events(now_tw)
    history = load_history()

    if args.pillar == "auto" or args.dedup:
        pending = [p for p in pillars if not post_threads.already_posted_recently(history, p, now_tw)]
        if not pending:
            print(f"近期已完成 {pillar_label} IG 發佈，略過重複發文。")
            return
        pillars = pending

    for pillar in pillars:
        caption, tpl_num = build_ig_caption(pillar, active, history, now_tw, force_template=args.template)

        if not args.publish_only:
            files = capture_screenshots(pillar, tpl_num)
            print(f"📸 已產生 IG 4:5 截圖（{pillar}）:")
            for f in files:
                print(f"   - {f} ({os.path.getsize(f)} bytes)")

        print(f"\n--- [IG Caption | {pillar} | {len(caption)} 字] ---\n{caption}\n")
        if args.capture_only or args.dry_run:
            continue

        ig_user_id = (os.environ.get("IG_USER_ID") or "").strip()
        ig_token = (os.environ.get("IG_ACCESS_TOKEN") or "").strip()
        if not (ig_user_id and ig_token):
            if os.environ.get("GITHUB_ACTIONS") == "true":
                print("❌ GitHub Secrets 缺少 IG_USER_ID 或 IG_ACCESS_TOKEN，無法正式發文！")
                raise SystemExit(1)
            print("⚠️ 未偵測到 IG_USER_ID / IG_ACCESS_TOKEN，自動結束（僅完成截圖與文案預覽）。")
            return

        ts = int(time.time())
        image_urls = [
            f"{RAW_IMAGE_BASE}/{pillar}-1.jpg?t={ts}",
            f"{RAW_IMAGE_BASE}/{pillar}-2.jpg?t={ts}",
        ]
        try:
            media_id = publish_ig_carousel(ig_user_id, ig_token, image_urls, caption)
            print(f"✅ 已成功發佈至 Instagram！Media ID: {media_id}")
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")
            print(f"❌ Instagram API HTTP {e.code} 錯誤: {err}")
            raise SystemExit(1)

        history["post_count"] += 1
        if pillar == "daily":
            history["daily_idx"] = tpl_num % 11
        history["runs"].append({"at": now_tw.strftime("%Y-%m-%d %H:%M"), "pillar": pillar, "tpl": tpl_num, "id": media_id})
        save_history(history)
        print(f"📝 已更新 assets/ig_history.json（{pillar}）")


if __name__ == "__main__":
    main()

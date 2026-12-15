#!/usr/bin/env python3
"""LuckyGo Facebook 粉絲專頁自動網頁截圖＋排程發文腳本（Meta Pages Graph API）。

排程與文案架構完全比照 Threads（並自動轉換成 FB 粉專完整單篇貼文＋可點擊 ?utm_source=fb 連結）：
  - daily（每週二、三 11:35）：輪流發佈當日主題（1～11）最新網頁雙圖截圖＋當天更新精選
  - thu（每週四 20:05）：《週末五六日全聯／好市多／超商康康五》超市截圖＋完整必買清單
  - sun（每週日 20:35）：《下週一～週五上班族咖啡／速食買一送一生存日曆》截圖＋完整代碼
  - m28（每月 28 號 20:05）：《下個月壽星免費吃喝清單》＋《下個月免消費大獎 Top 10》截圖雙貼文
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import post_ig  # noqa: E402
import post_threads  # noqa: E402

TW_TZ = timezone(timedelta(hours=8))
REPO_DIR = os.path.dirname(SCRIPTS_DIR)
HISTORY_PATH = os.path.join(REPO_DIR, "assets", "fb_history.json")
OUTPUT_DIR = os.path.join(REPO_DIR, "assets", "fb-auto")
RAW_IMAGE_BASE = os.environ.get(
    "FB_RAW_IMAGE_BASE",
    "https://raw.githubusercontent.com/sheldonchuang/lucky-draw-tw/main/assets/fb-auto",
).rstrip("/")
GRAPH_BASE = "https://graph.facebook.com/v21.0"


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


def chunks_to_fb_message(chunks):
    """將 Threads 接力串文整合成一篇自然順暢的 FB 粉專貼文，並轉為 utm_source=fb"""
    joined = "\n\n".join(c.strip() for c in chunks if c.strip())
    # 移除 Threads 接力串文過場提示語，讓 FB 貼文從頭到尾連貫閱讀
    joined = re.sub(r"\n*（還有 6～10 名＋一鍵打包全抽連結放下面 👇）\n*👇 繼續補上 6～10 名（過期活動已全數自動過濾）：\n*", "\n\n", joined)
    joined = joined.replace("utm_source=threads", "utm_source=fb")
    return joined.strip()


def graph_post(path, params):
    data = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(f"{GRAPH_BASE}/{path.lstrip('/')}", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def publish_fb_photo_post(page_id, access_token, message, image_urls):
    """上傳 1～2 張公開截圖（published=false）並發佈為單篇 FB 粉專多圖／單圖貼文"""
    if len(image_urls) == 1:
        res = graph_post(f"{page_id}/photos", {
            "url": image_urls[0],
            "message": message,
            "access_token": access_token,
        })
        return res.get("post_id") or res.get("id")

    attached_ids = []
    for url in image_urls:
        res = graph_post(f"{page_id}/photos", {
            "url": url,
            "published": "false",
            "access_token": access_token,
        })
        if not res.get("id"):
            raise RuntimeError(f"上傳 FB 圖片失敗: {res}")
        attached_ids.append(res["id"])
        time.sleep(1)

    feed_params = {
        "message": message,
        "access_token": access_token,
    }
    for idx, fbid in enumerate(attached_ids):
        feed_params[f"attached_media[{idx}]"] = json.dumps({"media_fbid": fbid})

    res2 = graph_post(f"{page_id}/feed", feed_params)
    return res2.get("id")


def main():
    parser = argparse.ArgumentParser(description="LuckyGo FB 粉專自動截圖與排程發文")
    parser.add_argument("--pillar", choices=["auto", "daily", "m28", "sun", "thu"], default="auto")
    parser.add_argument("--template", type=int, choices=range(1, 12), default=None)
    parser.add_argument("--capture-only", action="store_true", help="僅產生並儲存截圖，不發送 API")
    parser.add_argument("--publish-only", action="store_true", help="直接讀取既有截圖並發送 FB Page Graph API")
    parser.add_argument("--dedup", action="store_true", help="啟用近期防重複檢查（排程與自動補發專用）")
    parser.add_argument("--dry-run", action="store_true", help="產出截圖與文案預覽，不實際發佈到 FB")
    args = parser.parse_args()

    now_tw = datetime.now(TW_TZ)
    pillars = post_threads.resolve_pillars(args.pillar, now_tw)
    pillar_label = "+".join(pillars) if pillars else "none"
    print(f"=== LuckyGo FB Page Auto-Poster | 台灣時間: {now_tw.strftime('%Y-%m-%d %H:%M (%a)')} | pillar={pillar_label} ===")
    if not pillars:
        print("今日非排程發佈時段，略過執行。")
        return

    site_url = post_threads.load_site_url()
    active = post_threads.load_active_events(now_tw)
    history = load_history()

    if args.pillar == "auto" or args.dedup:
        pending = [p for p in pillars if not post_threads.already_posted_recently(history, p, now_tw)]
        if not pending:
            print(f"近期已完成 {pillar_label} FB 粉專發佈，略過重複發文。")
            return
        pillars = pending

    for pillar in pillars:
        if pillar == "m28":
            threads_items, used_ids = post_threads.build_m28_posts(active, history, now_tw, site_url)
            tpl_num = 8
        elif pillar == "sun":
            threads_items, used_ids = post_threads.build_sun_post(active, history, now_tw, site_url)
            tpl_num = 10
        elif pillar == "thu":
            threads_items, used_ids = post_threads.build_thu_post(active, history, now_tw, site_url)
            tpl_num = 4
        else:
            threads_items, used_ids = post_threads.build_daily_template_post(
                active, history, now_tw, site_url, force_template=args.template
            )
            tpl_num = threads_items[0].get("template_num", 1)

        if not args.publish_only:
            files = post_ig.capture_screenshots(pillar, tpl_num, output_dir=OUTPUT_DIR)
            print(f"📸 已產生 FB 粉專網頁截圖（{pillar}）:")
            for f in files:
                print(f"   - {f} ({os.path.getsize(f)} bytes)")

        posts = [
            {"name": item["name"], "message": chunks_to_fb_message(item["chunks"])}
            for item in threads_items
        ]
        for idx, p in enumerate(posts):
            print(f"\n--- [FB 貼文 #{idx + 1}：{p['name']} | {len(p['message'])} 字] ---\n{p['message']}\n")

        if args.capture_only or args.dry_run:
            continue

        page_id = (os.environ.get("FB_PAGE_ID") or "").strip()
        page_token = (os.environ.get("FB_PAGE_ACCESS_TOKEN") or "").strip()
        if not (page_id and page_token):
            if os.environ.get("GITHUB_ACTIONS") == "true":
                print("❌ GitHub Secrets 缺少 FB_PAGE_ID 或 FB_PAGE_ACCESS_TOKEN，無法正式發文！")
                raise SystemExit(1)
            print("⚠️ 未偵測到 FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN，自動結束（僅完成截圖與文案預覽）。")
            return

        ts = int(time.time())
        all_imgs = [
            f"{RAW_IMAGE_BASE}/{pillar}-1.jpg?t={ts}",
            f"{RAW_IMAGE_BASE}/{pillar}-2.jpg?t={ts}",
        ]

        published_ids = []
        try:
            for idx, p in enumerate(posts):
                imgs = [all_imgs[idx % len(all_imgs)]] if len(posts) > 1 else all_imgs
                pid = publish_fb_photo_post(page_id, page_token, p["message"], imgs)
                published_ids.append(pid)
                print(f"✅ 已成功發佈至 FB 粉專！Post ID: {pid}")
                if idx < len(posts) - 1:
                    time.sleep(5)
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")
            print(f"❌ Facebook Graph API HTTP {e.code} 錯誤: {err}")
            raise SystemExit(1)

        history["recent_ids"].extend(used_ids)
        history["post_count"] += 1
        if pillar == "daily":
            history["daily_idx"] = tpl_num % 11
        history["runs"].append({
            "at": now_tw.strftime("%Y-%m-%d %H:%M"),
            "pillar": pillar,
            "tpl": tpl_num,
            "post_ids": published_ids,
        })
        save_history(history)
        print(f"📝 已更新 assets/fb_history.json（{pillar}）")


if __name__ == "__main__":
    main()

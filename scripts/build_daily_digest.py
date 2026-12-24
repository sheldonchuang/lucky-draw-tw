#!/usr/bin/env python3
"""LuckyGo 每日必搶日報（刊期制懶人包）產生器。

讀取 events.json，每天產出一期精選（含：今日必搶精選、優惠碼／免費領、限時快閃倒數、每日免消費抽獎），
並保留最近 30 期紀錄於 assets/daily_issues.json，讓 daily-deals.html 支援前一期／下一期翻頁回顧。
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone

TW_TZ = timezone(timedelta(hours=8))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS_PATH = os.path.join(REPO_DIR, "events.json")
ISSUES_PATH = os.path.join(REPO_DIR, "assets", "daily_issues.json")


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


def simplify_event(ev: dict, rem_days: int) -> dict:
    return {
        "id": ev.get("id"),
        "title": ev.get("title"),
        "brand": ev.get("brand") or "官方活動",
        "deadline": ev.get("deadline") or "依官網公告",
        "remaining_days": rem_days,
        "tags": ev.get("tags") or [],
        "prizes": (ev.get("prizes") or [])[:2],
        "coupon_codes": (ev.get("coupon_codes") or [])[:3],
        "url": ev.get("activityUrl") or ev.get("officialUrl") or f"./event/{ev.get('id')}.html",
        "detail_url": f"./event/{ev.get('id')}.html",
    }


def build_today_issue(now_tw: datetime) -> dict:
    with open(EVENTS_PATH, "r", encoding="utf-8") as f:
        events = json.load(f)

    active = []
    for ev in events:
        if ev.get("is_expired"):
            continue
        rem = parse_remaining_days(ev.get("deadline"), now_tw)
        if rem >= 0:
            active.append((ev, rem))

    used_ids = set()

    # 1. 優惠碼／免費領
    coupons = []
    for ev, rem in active:
        if ev.get("coupon_codes"):
            coupons.append(simplify_event(ev, rem))
            used_ids.add(ev.get("id"))
        if len(coupons) >= 6:
            break

    # 2. 限時快閃倒數（<= 4 天）
    flash = []
    for ev, rem in sorted(active, key=lambda x: x[1]):
        if ev.get("id") in used_ids:
            continue
        if rem <= 4:
            flash.append(simplify_event(ev, rem))
            used_ids.add(ev.get("id"))
        if len(flash) >= 5:
            break

    # 3. 每日免消費抽獎
    free_draws = []
    for ev, rem in active:
        if ev.get("id") in used_ids:
            continue
        tags = ev.get("tags") or []
        if "免消費即抽" in tags or "免費領點" in tags:
            free_draws.append(simplify_event(ev, rem))
            used_ids.add(ev.get("id"))
        if len(free_draws) >= 5:
            break

    # 4. 今日必搶精選（買一送一 / 外送 / 超商 / 即時情報）
    featured = []
    for ev, rem in active:
        if ev.get("id") in used_ids:
            continue
        tags = ev.get("tags") or []
        title = str(ev.get("title") or "")
        if any(k in tags for k in ["買一送一", "超商專區", "限免遊戲"]) or "即時情報" in title or "foodpanda" in title.lower() or "uber" in title.lower():
            featured.append(simplify_event(ev, rem))
            used_ids.add(ev.get("id"))
        if len(featured) >= 6:
            break

    # Load existing issues and upsert today's issue
    existing = []
    if os.path.exists(ISSUES_PATH):
        try:
            with open(ISSUES_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("issues"), list):
                    existing = data["issues"]
        except Exception:
            existing = []

    date_str = now_tw.strftime("%Y-%m-%d")
    same_day = next((x for x in existing if x.get("date") == date_str), None)
    if same_day:
        issue_no = int(same_day.get("issue_no") or len(existing))
    else:
        max_no = max([int(x.get("issue_no") or 0) for x in existing] or [0])
        issue_no = max_no + 1

    today_issue = {
        "issue_no": issue_no,
        "date": date_str,
        "weekday": ["一", "二", "三", "四", "五", "六", "日"][now_tw.weekday()],
        "generated_at": now_tw.isoformat(timespec="seconds"),
        "sections": {
            "featured": featured,
            "coupons": coupons,
            "flash": flash,
            "free_draws": free_draws,
        },
    }

    merged = [x for x in existing if x.get("date") != date_str]
    merged.insert(0, today_issue)
    merged = sorted(merged, key=lambda x: x.get("date", ""), reverse=True)[:30]

    os.makedirs(os.path.dirname(ISSUES_PATH), exist_ok=True)
    with open(ISSUES_PATH, "w", encoding="utf-8") as f:
        json.dump({"updated_at": now_tw.isoformat(timespec="seconds"), "issues": merged}, f, ensure_ascii=False, indent=2)

    total = len(featured) + len(coupons) + len(flash) + len(free_draws)
    print(f"已更新 {ISSUES_PATH}：第 {issue_no} 期（{date_str}），共收錄 {total} 則今日必搶。")
    return today_issue


if __name__ == "__main__":
    build_today_issue(datetime.now(TW_TZ))

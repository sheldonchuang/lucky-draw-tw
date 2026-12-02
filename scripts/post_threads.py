#!/usr/bin/env python3
"""LuckyGo Threads 固定儀式感欄目自動發文腳本（Meta Threads Graph API）。

支援 3 大固定欄目（對標 @dayscount 高收藏節奏）：
  - m28（每月 28 號 20:00）：《下個月壽星免費吃喝清單》＋《下個月免消費抽 iPhone／機票 Top 10》
  - sun（每週日 20:30）：《下週一～週五上班族咖啡／速食買一送一生存日曆》
  - thu（每週四 20:00）：《週末五六日全聯／好市多／超商康康五必買清單》

防重複＆每次都不同機制：
  1. 讀取每日更新後的 events.json，依 deadline、新活動、類別挑選最新資料。
  2. 多組輪替開場 Hook、節奏句型與結尾互動提問（依日期／週次／累計次數切換，不重複）。
  3. 記錄近期主打過之活動 ID 於 assets/threads_history.json，下波優先輪替其他活動。
  4. 自動依行分割成 <= 450 字（低於 Threads 500 字上限）之「主貼文＋回覆接力串」。
"""

import argparse
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TW_TZ = timezone(timedelta(hours=8))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENTS_PATH = os.path.join(REPO_DIR, "events.json")
SITE_CONFIG_PATH = os.path.join(REPO_DIR, "site.config.json")
HISTORY_PATH = os.path.join(REPO_DIR, "assets", "threads_history.json")
GRAPH_BASE = "https://graph.threads.net/v1.0"
MAX_CHUNK_CHARS = 450


def load_site_url():
    try:
        with open(SITE_CONFIG_PATH, "r", encoding="utf-8") as f:
            url = (json.load(f).get("siteUrl") or "").rstrip("/")
            if url:
                return url
    except Exception:
        pass
    return "https://luckygo-b74.pages.dev"


def load_active_events():
    with open(EVENTS_PATH, "r", encoding="utf-8") as f:
        events = json.load(f)
    return [e for e in events if not e.get("is_expired")]


def load_history():
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return {
                    "recent_ids": list(data.get("recent_ids") or []),
                    "post_count": int(data.get("post_count") or 0),
                    "runs": list(data.get("runs") or []),
                }
    except Exception:
        pass
    return {"recent_ids": [], "post_count": 0, "runs": []}


def save_history(history):
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    history["recent_ids"] = history["recent_ids"][-60:]
    history["runs"] = history["runs"][-30:]
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)


def clean_title(title):
    t = re.sub(r"^【[^】]+】\s*", "", str(title or "")).strip()
    return t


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


def pick_varied(pool, count, recent_ids, seed_num):
    """優先挑近期沒推過的主打活動，同時依 seed 做確定性輪換，確保每週推薦組合都不同"""
    if not pool:
        return []
    recent_set = set(recent_ids)
    fresh = [e for e in pool if e.get("id") not in recent_set]
    stale = [e for e in pool if e.get("id") in recent_set]

    def rot_key(ev):
        h = hashlib.md5(f"{seed_num}:{ev.get('id', '')}".encode("utf-8")).hexdigest()
        return int(h[:8], 16)

    # 先保留前幾筆高優先，再結合雜湊輪替避免次序一成不動
    fresh_sorted = sorted(fresh, key=rot_key)
    stale_sorted = sorted(stale, key=rot_key)
    combined = fresh_sorted + stale_sorted
    return combined[:count]


def pick_phrase(options, seed_num, offset=0):
    return options[(seed_num + offset) % len(options)]


def split_for_threads(text, max_chars=MAX_CHUNK_CHARS):
    """依空行／換行自然分段，保證每則貼文／回覆 <= max_chars（避開 500 字上限）"""
    text = text.strip()
    if len(text) <= max_chars:
        return [text]

    lines = text.splitlines()
    chunks = []
    cur = []
    cur_len = 0

    for ln in lines:
        add_len = len(ln) + (1 if cur else 0)
        if cur and cur_len + add_len > max_chars:
            chunks.append("\n".join(cur).strip())
            cur = [ln] if ln else []
            cur_len = len(ln)
        else:
            if not cur and not ln:
                continue
            cur.append(ln)
            cur_len += add_len

    if cur:
        chunks.append("\n".join(cur).strip())

    # 最後一層防護：若有單行超過上限則硬切
    safe_chunks = []
    for c in chunks:
        if not c:
            continue
        while len(c) > max_chars:
            safe_chunks.append(c[: max_chars - 1] + "…")
            c = "…" + c[max_chars - 1 :]
        safe_chunks.append(c)
    return safe_chunks


def build_m28_posts(active, history, now_tw, site_url):
    """每月 28 號 20:00：兩則獨立串文（①下月壽星吃喝 ②下月免消費抽 iPhone／機票 Top 10）"""
    next_month = (now_tw.month % 12) + 1
    seed = now_tw.year * 100 + now_tw.month + history["post_count"]
    recent = history["recent_ids"]
    used_ids = []

    # --- 串文 1：下個月壽星免費吃喝清單 ---
    bday_pool = [e for e in active if "壽星好康" in (e.get("tags") or [])]
    bday_count = len(bday_pool) or 67

    parks = [e for e in bday_pool if re.search(r"六福村|義大|劍湖山|麗寶|遠雄|小人國|九族|頑皮", f"{e.get('brand','')} {e.get('title','')}")]
    eats = [e for e in bday_pool if re.search(r"薄多義|凱菲屋|豐FOOD|漢來|饗食|王品|瓦城|馬辣|築間|貳樓|金色三麥|肉多多", f"{e.get('brand','')} {e.get('title','')}")]
    gifts = [e for e in bday_pool if re.search(r"IKEA|MUJI|無印|寶雅|國賓|威秀|錢櫃|好樂迪|星巴克", f"{e.get('brand','')} {e.get('title','')}")]

    pick_parks = pick_varied(parks, 3, recent, seed + 1)
    pick_eats = pick_varied(eats, 4, recent, seed + 2)
    pick_gifts = pick_varied(gifts, 4, recent, seed + 3)
    for e in pick_parks + pick_eats + pick_gifts:
        used_ids.append(e["id"])

    bday_hooks = [
        f"🎂 {next_month} 月壽星先舉手！這張【{next_month}月壽星免費吃喝＋0元入園懶人包】存起來直接省好幾千 👇",
        f"月底了，幫身邊 {next_month} 月生日的朋友存起來！全台 {bday_count} 筆壽星好康整理好了 🙌",
        f"🎁 下個月（{next_month}月）壽星別傻傻只吃一餐！今年直接照這份清單免費吃喝玩一整圈：",
        f"⏰ 提醒 {next_month} 月壽星！有幾家免費送蛋糕／折價金「要生日前先辦會員」，28 號先看這篇 👇",
    ]
    bday_ctas = [
        f"📍 22 縣市篩選＋哪個百貨商圈順路吃最多：\n👉 {site_url}/birthday-monthly\n（Tag 下個月壽星出來請客 👇）",
        f"🗺️ 一鍵排你的 {next_month} 月慶生路線＆試算省多少錢：\n👉 {site_url}/birthday-monthly\n（你最想先吃哪一間？留言告訴我！）",
    ]

    def fmt_b(e):
        b = str(e.get("brand") or "品牌").strip()
        t = clean_title(e.get("title"))
        if t.startswith(b):
            return f"• {t[:38]}"
        return f"• {b}：{t[:32]}"

    bday_main = (
        f"{pick_phrase(bday_hooks, seed)}\n\n"
        f"🎢【0 元免費進樂園】\n" + ("\n".join(fmt_b(e) for e in pick_parks) or "• 六福村／義大／劍湖山／麗寶壽星優惠") + "\n\n"
        f"🍽️【餐廳幾歲送幾隻／同行免費】\n" + ("\n".join(fmt_b(e) for e in pick_eats) or "• 凱菲屋／豐FOOD／薄多義／貳樓／金色三麥")
    )
    bday_reply = (
        f"🛍️【{next_month} 月生日前必領百元禮金＆免費電影】\n"
        + ("\n".join(fmt_b(e) for e in pick_gifts) or "• IKEA／MUJI無印良品／寶雅／國賓影城")
        + "\n\n⚠️ 避坑提醒：王品／饗賓／金色三麥多數需「生日前幾天先註冊 APP」，這幾天記得先辦起來！\n\n"
        + pick_phrase(bday_ctas, seed, 1)
    )
    thread_bday = split_for_threads(bday_main) + split_for_threads(bday_reply)

    # --- 串文 2：下個月免消費抽 iPhone／機票 Top 10 ---
    free_pool = [
        e for e in active
        if any("免消費" in str(t) for t in (e.get("tags") or []))
    ]
    high_val_rx = re.compile(r"iPhone|機票|日本|韓國|來回|Switch|PS5|Dyson|家電|汽車|機車|黃金|現金|萬元|禮券|10,000|5,000|iPad|MacBook", re.I)

    def score_free(e):
        tags_str = " ".join(e.get("tags") or [])
        text = f"{e.get('title', '')} {' '.join(e.get('prizes') or [])} {tags_str}"
        hv = 100 if (high_val_rx.search(text) or any(t in tags_str for t in ("抽iPhone", "抽機票", "抽家電", "抽汽車", "抽現金"))) else 0
        not_recent = 20 if e.get("id") not in recent else 0
        days = parse_remaining_days(e.get("deadline"), now_tw)
        urgency = max(0, 30 - min(days, 30))
        jitter = hashlib.md5(f"{seed}:{e.get('id','')}".encode("utf-8")).digest()[0] % 9
        return hv + not_recent + urgency + jitter

    ranked_free = sorted(free_pool, key=score_free, reverse=True)[:10]
    for e in ranked_free:
        used_ids.append(e["id"])

    num_emoji = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
    top_lines = []
    for i, e in enumerate(ranked_free):
        prize = (e.get("prizes") or ["官方大獎"])[0][:20]
        dl = e.get("deadline") or "官網公告"
        top_lines.append(f"{num_emoji[i]}【{e.get('brand', '官方')}】{clean_title(e.get('title'))[:26]}\n   🎁 {prize}（至 {dl}）")

    pack5_ids = ",".join(urllib.parse.quote(e["id"]) for e in ranked_free[:5])
    pack_url = f"{site_url}/?list={pack5_ids}" if pack5_ids else f"{site_url}/"

    free_hooks = [
        f"✈️ 0 元免發票！{next_month} 月【免消費抽 iPhone／機票／大獎 Top 10】幫大家排好了 👇",
        f"月底別花錢，試試不用消費就能參加的官方抽獎！{next_month} 月 Top 10 精選清單：",
        f"🍀 睡前 1 分鐘滑過抽一波！{next_month} 月完全不用花錢的 10 檔官方大獎總整理 👇",
    ]
    free_main = (
        f"{pick_phrase(free_hooks, seed, 2)}\n\n"
        + "\n".join(top_lines[:5])
        + "\n\n（還有 6～10 名＋一鍵打包全抽連結放下面 👇）"
    )
    free_reply = (
        "👇 繼續補上 6～10 名（過期活動已全數自動過濾）：\n\n"
        + ("\n".join(top_lines[5:]) if len(top_lines) > 5 else "• 全站還有更多即時更新官方免費抽獎！")
        + f"\n\n📦 懶人專用・前 5 名大獎一鍵打包清單：\n👉 {pack_url}\n🏠 全部免費抽獎總覽：{site_url}/"
    )
    thread_free = split_for_threads(free_main) + split_for_threads(free_reply)

    return [
        {"name": f"每月28號｜{next_month}月壽星免費吃喝清單", "chunks": thread_bday},
        {"name": f"每月28號｜{next_month}月免消費大獎Top10", "chunks": thread_free},
    ], used_ids


def build_sun_post(active, history, now_tw, site_url):
    """每週日 20:30：《下週一～週五上班族咖啡／速食買一送一生存日曆》"""
    dow = now_tw.weekday()  # Mon=0 .. Sun=6
    next_mon_offset = 1 if dow == 6 else (0 if dow == 0 else (7 - dow))

    def fmt_md(offset):
        d = now_tw + timedelta(days=offset)
        return f"{d.month}/{d.day}"

    mon, tue, wed, thu, fri = [fmt_md(next_mon_offset + i) for i in range(5)]
    week_num = now_tw.isocalendar().week
    seed = now_tw.year * 100 + week_num + history["post_count"]
    recent = history["recent_ids"]

    drinks_pool = [
        e for e in active
        if (e.get("promo_group") == "drinks" or re.search(r"星巴克|路易莎|7-ELEVEN|7-11|全家|CoCo|迷客夏|麻古|春水堂|咖啡", f"{e.get('brand','')} {e.get('title','')}"))
        and not re.search(r"丼飯|豬排|拉麵|火鍋|燒肉|限免遊戲", f"{e.get('brand','')} {e.get('title','')}")
    ]
    fast_pool = [
        e for e in active
        if (e.get("promo_group") == "fastfood" or re.search(r"麥當勞|肯德基|必勝客|漢堡王|摩斯|頂呱呱", f"{e.get('brand','')} {e.get('title','')}"))
        and "限免遊戲" not in (e.get("tags") or [])
    ]

    d_picks = pick_varied(drinks_pool, 3, recent, seed + 10)
    f_picks = pick_varied(fast_pool, 3, recent, seed + 20)
    used_ids = [e["id"] for e in d_picks + f_picks]

    def fmt_one(lst, idx, fallback):
        if idx < len(lst):
            e = lst[idx]
            return f"【{e.get('brand', '品牌')}】{clean_title(e.get('title'))[:34]}"
        return fallback

    sun_hooks = [
        f"☕ 明天要上班了先存這篇！【{mon}～{fri} 上班族咖啡＆速食買一送一生存日曆】💼",
        f"禮拜天晚上先備好！下週一到週五（{mon}～{fri}）進公司別再默默買原價了 👇",
        f"😵 週一症候群救星來了！下週 {mon}～{fri} 咖啡買一送一＋速食優惠碼日曆：",
        f"💼 上班族省飲料錢必存！幫你排好下週五天 {mon}～{fri} 優惠攻略 👇",
    ]
    pack_ids = ",".join(urllib.parse.quote(eid) for eid in used_ids[:5])
    pack_url = f"{site_url}/?list={pack_ids}" if pack_ids else f"{site_url}/bogo-monthly"

    main_txt = (
        f"{pick_phrase(sun_hooks, seed)}\n\n"
        f"📅 週一 {mon}（收心提神日）\n☕ {fmt_one(d_picks, 0, '星巴克／7-11／全家 咖啡寄杯買一送一')}\n\n"
        f"📅 週二 {tue}（小資午餐加菜）\n🍔 {fmt_one(f_picks, 0, '麥當勞／摩斯漢堡 APP 優惠券')}\n\n"
        f"📅 週三 {wed}（小週末下午茶）\n🧋 {fmt_one(d_picks, 1, 'CoCo都可／路易莎／迷客夏 好友日半價')}"
    )
    reply_txt = (
        f"📅 週四 {thu}（速食隱藏優惠碼）\n🍕 {fmt_one(f_picks, 1, '肯德基／必勝客／漢堡王 5 碼優惠代碼 55折起')}\n\n"
        f"📅 週五 {fri}（撐過一週慶功）\n🎉 {fmt_one(d_picks, 2, fmt_one(f_picks, 2, '超商／手搖買一送一＋週末康康五開跑'))}\n\n"
        f"📦 本週 5 檔生存優惠一鍵打包：\n👉 {pack_url}\n"
        f"🔥 買一送一＆速食代碼總整理：{site_url}/bogo-monthly\n"
        f"📍 點地圖找公司附近門市：{site_url}/nearby-deals"
    )
    return [{"name": f"每週日｜{mon}~{fri} 上班族生存日曆", "chunks": split_for_threads(main_txt) + split_for_threads(reply_txt)}], used_ids


def build_thu_post(active, history, now_tw, site_url):
    """每週四 20:00：《週末五六日全聯／好市多／超商康康五必買清單》"""
    dow = now_tw.weekday()  # Mon=0 .. Sun=6 (Thu=3)
    fri_offset = (4 - dow) if dow <= 4 else (11 - dow)

    def fmt_md(offset):
        d = now_tw + timedelta(days=offset)
        return f"{d.month}/{d.day}"

    fri, sat, sun = fmt_md(fri_offset), fmt_md(fri_offset + 1), fmt_md(fri_offset + 2)
    week_num = now_tw.isocalendar().week
    seed = now_tw.year * 100 + week_num + history["post_count"]
    recent = history["recent_ids"]

    px_pool = [
        e for e in active
        if "全聯" in f"{e.get('brand','')} {e.get('title','')}"
        and re.search(r"買一送一|特價|DM|禮券|折價|半價|會員|每週|週末", f"{e.get('title','')} {' '.join(e.get('tags') or [])}")
    ]
    costco_pool = [
        e for e in active
        if re.search(r"好市多|Costco", f"{e.get('brand','')} {e.get('title','')}", re.I)
        and re.search(r"護照|特價|折價|黑五|優惠|必買", e.get("title", ""))
    ]
    cvs_pool = [
        e for e in active
        if re.search(r"7-ELEVEN|7-11|全家|康康五|萊爾富|家樂福|愛買|寶雅|屈臣氏", f"{e.get('brand','')} {e.get('title','')}")
        and re.search(r"買一送一|特價|康康五|第二件|會員|DM|折|點|咖啡", f"{e.get('title','')} {' '.join(e.get('tags') or [])}")
    ]
    dept_pool = [e for e in active if "百貨公告" in (e.get("tags") or [])]

    p_px = pick_varied(px_pool, 2, recent, seed + 31)
    p_co = pick_varied(costco_pool, 2, recent, seed + 32)
    p_cv = pick_varied(cvs_pool, 3, recent, seed + 33)
    p_dp = pick_varied(dept_pool, 2, recent, seed + 34)
    used_ids = [e["id"] for e in p_px + p_co + p_cv + p_dp]

    def fmt_li(lst, fb):
        if not lst:
            return fb
        return "\n".join(f"• {clean_title(e.get('title'))[:40]}" for e in lst)

    thu_hooks = [
        f"🛒 明天就是週末五六日（{fri}～{sun}）！採買前先存這篇【全聯／好市多／超商康康五 必買清單】🧾",
        f"週四晚上記得先筆記！週末（{fri}～{sun}）全聯買一送一、好市多與超商五六日特價重點 👇",
        f"🥬 週末補貨不想買貴？幫你把這週末（{fri}～{sun}）超市量販＋超商康康五好康先抓好了：",
        f"🛍️ 這週末 {fri}～{sun} 出門採買前滑一下！全聯・好市多・超商・百貨優惠一次看 👇",
    ]
    main_txt = (
        f"{pick_phrase(thu_hooks, seed)}\n\n"
        f"🥬【全聯福利中心・週末特價／買一送一】\n{fmt_li(p_px, '• 生鮮日用品買一送一／第二件半價')}\n\n"
        f"📦【好市多 Costco・本週必搶折價】\n{fmt_li(p_co, '• 本週會員護照折價必買推薦')}"
    )
    reply_txt = (
        f"🏪【7-11／全家康康五／量販藥妝】\n{fmt_li(p_cv, '• 全家康康五買一送一、7-11 週末特惠')}\n\n"
        f"🏬【百貨週末滿額禮順便看】\n{fmt_li(p_dp, '• SOGO／新光三越／誠品週末卡友禮')}\n\n"
        f"💡 直接點這裡進「超市賣場特價區」看完整清單：\n👉 {site_url}/?promo=supermarket\n"
        f"📍 查離你最近的門市好康：{site_url}/nearby-deals"
    )
    return [{"name": f"每週四｜{fri}~{sun} 週末採買清單", "chunks": split_for_threads(main_txt) + split_for_threads(reply_txt)}], used_ids


def threads_api_post(user_id, access_token, text, reply_to_id=None):
    """呼叫 Meta 官方 Threads Graph API 建立並發佈貼文"""
    params = {
        "media_type": "TEXT",
        "text": text,
        "access_token": access_token,
    }
    if reply_to_id:
        params["reply_to_id"] = reply_to_id

    data = urllib.parse.urlencode(params).encode("utf-8")
    create_url = f"{GRAPH_BASE}/{urllib.parse.quote(str(user_id))}/threads"
    req = urllib.request.Request(create_url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as resp:
        creation_res = json.loads(resp.read().decode("utf-8"))
    creation_id = creation_res.get("id")
    if not creation_id:
        raise RuntimeError(f"建立 Threads 容器失敗: {creation_res}")

    # Meta 官方建議建好容器後稍等片刻再 publish
    time.sleep(5)
    pub_data = urllib.parse.urlencode({"creation_id": creation_id, "access_token": access_token}).encode("utf-8")
    pub_url = f"{GRAPH_BASE}/{urllib.parse.quote(str(user_id))}/threads_publish"
    req2 = urllib.request.Request(pub_url, data=pub_data, method="POST")
    with urllib.request.urlopen(req2, timeout=20) as resp2:
        pub_res = json.loads(resp2.read().decode("utf-8"))
    media_id = pub_res.get("id")
    if not media_id:
        raise RuntimeError(f"發佈 Threads 貼文失敗: {pub_res}")
    return media_id


def publish_thread_sequence(user_id, access_token, chunks):
    prev_id = None
    published_ids = []
    for idx, chunk in enumerate(chunks):
        mid = threads_api_post(user_id, access_token, chunk, reply_to_id=prev_id)
        published_ids.append(mid)
        prev_id = mid
        if idx < len(chunks) - 1:
            time.sleep(3)
    return published_ids


def resolve_pillar(arg_pillar, now_tw):
    if arg_pillar != "auto":
        return arg_pillar
    if now_tw.day == 28:
        return "m28"
    if now_tw.weekday() == 6:  # Sunday
        return "sun"
    if now_tw.weekday() == 3:  # Thursday
        return "thu"
    return None


def main():
    parser = argparse.ArgumentParser(description="LuckyGo Threads 固定儀式感欄目自動發文")
    parser.add_argument("--pillar", choices=["auto", "m28", "sun", "thu"], default="auto")
    parser.add_argument("--dry-run", action="store_true", help="僅產出並印出貼文，不實際發送到 Threads")
    args = parser.parse_args()

    now_tw = datetime.now(TW_TZ)
    pillar = resolve_pillar(args.pillar, now_tw)
    print(f"=== LuckyGo Threads Ritual Runner | 台灣時間: {now_tw.strftime('%Y-%m-%d %H:%M (%a)')} | pillar={pillar} ===")

    if pillar is None:
        print("今日非每月 28 號、週四或週日排程時段，略過發佈。")
        return

    site_url = load_site_url()
    active = load_active_events()
    history = load_history()

    if pillar == "m28":
        threads_to_post, used_ids = build_m28_posts(active, history, now_tw, site_url)
    elif pillar == "sun":
        threads_to_post, used_ids = build_sun_post(active, history, now_tw, site_url)
    else:
        threads_to_post, used_ids = build_thu_post(active, history, now_tw, site_url)

    user_id = (os.environ.get("THREADS_USER_ID") or "").strip()
    access_token = (os.environ.get("THREADS_ACCESS_TOKEN") or "").strip()
    is_dry = args.dry_run or not (user_id and access_token)

    if is_dry and not args.dry_run:
        print("⚠️ 未偵測到 THREADS_USER_ID / THREADS_ACCESS_TOKEN，自動切換為 --dry-run 預覽模式。")

    for thread_item in threads_to_post:
        print(f"\n--- [{thread_item['name']}] (共 {len(thread_item['chunks'])} 則串文) ---")
        for idx, c in enumerate(thread_item["chunks"]):
            print(f"[串文 #{idx + 1} | {len(c)} 字]\n{c}\n")

        if not is_dry:
            try:
                ids = publish_thread_sequence(user_id, access_token, thread_item["chunks"])
                print(f"✅ 已成功發佈至 Threads！Media IDs: {ids}")
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="replace")
                print(f"❌ Threads API HTTP {e.code} 錯誤: {err_body}")
                raise SystemExit(1)

    if not is_dry:
        history["recent_ids"].extend(used_ids)
        history["post_count"] += 1
        history["runs"].append({
            "at": now_tw.strftime("%Y-%m-%d %H:%M"),
            "pillar": pillar,
            "threads": [t["name"] for t in threads_to_post],
        })
        save_history(history)
        print("📝 已更新 assets/threads_history.json 防重複輪換紀錄。")


if __name__ == "__main__":
    main()

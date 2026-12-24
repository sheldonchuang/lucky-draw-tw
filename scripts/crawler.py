import urllib.request
import urllib.parse
import http.cookiejar
import re
import json
import time
import os
import calendar
import hashlib
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta
from html import unescape
from difflib import SequenceMatcher

def clean_text(text):
    if not text:
        return ""
    text = re.sub(r'<[^>]+>', '', text)
    text = unescape(text)
    return text.strip()

def fetch_url(url):
    # 處理 URL 中的非 ASCII 字元（中文廠商名等）
    parsed = urllib.parse.urlsplit(url)
    encoded_path = urllib.parse.quote(parsed.path, safe='/:@!$&\'()*+,;=')
    encoded_query = urllib.parse.quote(parsed.query, safe='/:@!$&\'()*+,;=?')
    safe_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, encoded_path, encoded_query, parsed.fragment))
    req = urllib.request.Request(safe_url, headers={
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    })
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            return resp.read().decode('utf-8', errors='ignore')
    except Exception as e:
        print(f"Error fetching {url}: {e}")
        return None

def parse_deadline(date_str):
    matches = re.findall(r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})', date_str)
    if matches:
        return matches[-1].replace('-', '/')
    return ""

def fetch_onelife_company_urls():
    """動態抓取 onelife.tw/company 廠商列表，產生所有廠商的分類頁 URL"""
    print("=== 動態抓取 onelife 廠商列表 ===")
    html = fetch_url('https://onelife.tw/company')
    if not html:
        print("  無法取得廠商列表，使用備用名單")
        return []
    slugs = re.findall(r'href="/c/([^"]+)"', html)
    unique_slugs = []
    seen = set()
    for s in slugs:
        if s not in seen:
            seen.add(s)
            unique_slugs.append(s)
    urls = []
    for s in unique_slugs:
        urls.append(f'https://onelife.tw/c/{s}')
    print(f"  已取得 {len(urls)} 家廠商的活動來源 URL")
    return urls

def crawl_onelife_all():
    print("=== 正在收集全網多通路最新活動清單 ===")

    # --- 基礎分類＋標籤頁（固定） ---
    base_urls = [
        'https://onelife.tw/lucky-draw',
        'https://onelife.tw/hot',
        # 抽獎類型標籤
        'https://onelife.tw/tag/抽獎',
        'https://onelife.tw/tag/抽機票',
        'https://onelife.tw/tag/抽iPhone',
        'https://onelife.tw/tag/買一送一',
        'https://onelife.tw/tag/登錄發票',
        'https://onelife.tw/tag/家電',
        # 大獎分類標籤
        'https://onelife.tw/tag/抽3C',
        'https://onelife.tw/tag/抽現金',
        'https://onelife.tw/tag/抽汽車',
        'https://onelife.tw/tag/抽家電',
        'https://onelife.tw/tag/抽機車',
        'https://onelife.tw/tag/抽旅遊',
        # 美食餐飲與手搖飲標籤
        'https://onelife.tw/tag/壽司',
        'https://onelife.tw/tag/爭鮮',
        'https://onelife.tw/tag/手搖飲',
        'https://onelife.tw/tag/飲料',
        'https://onelife.tw/tag/咖啡',
        'https://onelife.tw/tag/餐廳',
        'https://onelife.tw/tag/拉麵',
        'https://onelife.tw/tag/牛排',
        'https://onelife.tw/tag/豬排',
        # 熱門餐飲與手搖飲品牌專頁
        'https://onelife.tw/c/爭鮮',
        'https://onelife.tw/c/藏壽司',
        'https://onelife.tw/c/壽司郎',
        'https://onelife.tw/c/王品',
        'https://onelife.tw/c/築間',
        'https://onelife.tw/c/乾杯',
        'https://onelife.tw/c/牛角',
        'https://onelife.tw/c/勝博殿',
        'https://onelife.tw/c/一風堂',
        'https://onelife.tw/c/瓦城',
        'https://onelife.tw/c/漢來',
        'https://onelife.tw/c/饗賓',
        'https://onelife.tw/c/星巴克',
        'https://onelife.tw/c/路易莎',
        'https://onelife.tw/c/CoCo',
        'https://onelife.tw/c/迷客夏',
        'https://onelife.tw/c/五十嵐',
        'https://onelife.tw/c/麥當勞',
        'https://onelife.tw/c/肯德基',
        # 量販超市與民生通路專頁
        'https://onelife.tw/tag/全聯',
        'https://onelife.tw/tag/好市多',
        'https://onelife.tw/tag/家樂福',
        'https://onelife.tw/tag/超商',
        'https://onelife.tw/c/全聯',
        'https://onelife.tw/c/好市多',
        'https://onelife.tw/c/家樂福',
        'https://onelife.tw/c/7-ELEVEN',
        'https://onelife.tw/c/全家',
    ]

    # --- 動態抓取所有廠商頁面 ---
    company_urls = fetch_onelife_company_urls()

    # --- 合併所有來源（去重） ---
    category_urls = base_urls + company_urls
    seen_urls = set()
    deduped_urls = []
    for u in category_urls:
        if u not in seen_urls:
            seen_urls.add(u)
            deduped_urls.append(u)
    category_urls = deduped_urls
    print(f"  總共 {len(category_urls)} 個來源頁面待爬取")

    all_event_ids = []
    for u in category_urls:
        html = fetch_url(u)
        if html:
            ids = re.findall(r'/a/(\d+)', html)
            for i in ids:
                if i not in all_event_ids:
                    all_event_ids.append(i)
        time.sleep(0.15)

    print(f"共收集到 {len(all_event_ids)} 個多分類活動 ID，開始全量解析...")

    events = []
    for idx, eid in enumerate(all_event_ids, 1):
        url = f"https://onelife.tw/a/{eid}"
        html = fetch_url(url)
        if not html:
            continue

        title_match = re.search(r'<title>(.*?)</title>', html, re.S)
        title = title_match.group(1).replace(' - onelife', '').strip() if title_match else ''
        if not title:
            continue

        og_img = re.search(r'<meta property=\"og:image\" content=\"(.*?)\"', html)
        img_url = og_img.group(1) if og_img else ''

        brand_match = re.search(r'<a href=\"[^\"]*\" id=\"[^\"]*aShortName\"[^>]*>(.*?)</a>', html)
        brand = clean_text(brand_match.group(1)).replace('活動訊息', '').strip() if brand_match else ''
        if not brand:
            brand_m2 = re.search(r'<h2 class=\"h2\"><a[^>]*>(.*?)</a></h2>', html)
            brand = clean_text(brand_m2.group(1)) if brand_m2 else '精選品牌'

        official_match = re.search(r'<a href=\"(http[^\"]*)\" id=\"[^\"]*aOfficialUrl\"', html)
        official_url = official_match.group(1) if official_match else ''

        ext_links = re.findall(r'<a [^>]*href=[\"\'](https?://(?!onelife\.tw|www\.facebook\.com/onelife|www\.google\.com/search)[^\"\']+)[\"\'][^>]*>(.*?)</a>', html)
        
        act_url = ""
        for h, text in ext_links:
            clean_t = clean_text(text)
            if '活動網站' in clean_t or '來源連結' in clean_t or '活動辦法' in clean_t or '登錄' in clean_t:
                act_url = h
                break
        if not act_url and ext_links:
            for h, text in ext_links:
                if h != official_url:
                    act_url = h
                    break
        if not act_url:
            act_url = official_url

        time_match = re.search(r'活動時間：(.*?)</p>', html)
        raw_time = clean_text(time_match.group(1)) if time_match else ''
        deadline = parse_deadline(raw_time)

        prizes = []
        p_block = re.search(r'活動獎品：(.*?)(?:<h3|</div>|<p><strong>)', html, re.S)
        if p_block:
            p_text = clean_text(p_block.group(1))
            raw_lines = [p.strip() for p in re.split(r'[\r\n、，,]+', p_text) if p.strip()]
            for line in raw_lines:
                if len(line) > 1 and not line.startswith('http') and line not in prizes:
                    prizes.append(line)

        if not prizes:
            prizes_match = re.findall(r'<p><strong>(.*?獎.*?)</strong></p>', html)
            for p in prizes_match:
                clean_p = clean_text(p)
                if clean_p and clean_p not in prizes:
                    prizes.append(clean_p)

        if not prizes:
            prizes = ['官方大獎（詳見活動官網）']

        qual_match = re.search(r'活動辦法：(.*?)(?:<h3|</div>|<p><strong>活動獎品)', html, re.S)
        qualification = clean_text(qual_match.group(1)) if qual_match else ''

        tags = []
        # 分類標籤
        if any(b in (brand + title) for b in ['7-11', '7-ELEVEN', '全家', '萊爾富', 'OK超商', '超商', '全聯', '家樂福']):
            tags.append('超商專區')

        c_qual = (qualification + " " + title).lower()
        if any(k in c_qual for k in ['免消費', '按讚', '留言', '分享', '投票', '問卷', '填寫資料', '加入會員', '登入', '天天抽', '免費', '0元']):
            tags.append('免消費即抽')
        elif any(k in c_qual for k in ['發票', '載具', '登錄發票', '消費滿']):
            tags.append('登錄發票即抽')
        elif any(k in c_qual for k in ['瓶蓋', '序號', '貼紙', '刮刮卡', '集點']):
            tags.append('開蓋序號抽')
        elif '購買' in c_qual and '登錄發票即抽' not in tags:
            tags.append('消費登錄抽')

        if any(k in c_qual for k in ['買一送一', '半價', '第2杯半價', '加1元多1件', '買1送1', '隱藏代碼', '神券', '折價']):
            tags.append('買一送一')

        if any(k in c_qual for k in ['壽星', '生日', '慶生']):
            tags.append('壽星好康')

        if any(k in c_qual for k in ['限免', '免費領取', 'steam', 'epic', '遊戲']):
            tags.append('限免遊戲')

        if any(k in c_qual for k in ['line points', '蝦幣', '街口幣', 'momo幣', '簽到', '賺點']):
            tags.append('免費領點')

        # 獎項標籤 (大獎分類)
        lower_all = (title + " " + " ".join(prizes) + " " + qualification).lower()
        if any(k in lower_all for k in ['機票', '雙人遊', '機加酒', '旅遊金', '出國', '米蘭', '東京', '北海道', '芬蘭', '峇里島', '泰國', '日本', '歐洲', '首爾', '大阪', '環遊世界', '海外旅遊', '旅遊套票']):
            tags.append('抽機票')
        if any(k in lower_all for k in ['iphone', 'iphone16', 'iphone17', 'iphone18', '手機', '摺疊機', 'apple', '三星', 'pixel', 'ipad', 'airpods', 'apple watch']):
            tags.append('抽iPhone')
        if any(k in lower_all for k in ['電烤盤', '電視', '空氣清淨機', '音響', '電鍋', '按摩椅', 'dyson', 'panasonic', 'switch', 'bruno', '家電', '吸塵器', '烘衣機', '吹風機', '冰箱', '洗衣機', '微波爐', '掃地機器人', '氣炸鍋', '烤箱', '除濕機', '冷氣']):
            tags.append('抽家電')
        if any(k in lower_all for k in ['汽車', 'toyota', 'honda', 'mazda', 'benz', 'bmw', 'luxgen', '休旅車', 'rav4', 'altis', 'cross', 'kicks', '轎車', '小客車', 'nissan', 'kia', 'hyundai']):
            tags.append('抽汽車')
        if any(k in lower_all for k in ['機車', 'gogoro', '電動車', 'yamaha', 'kymco', 'sym', '三陽', '光陽', '山葉', 'vespa', 'ionex', '油電車', '125cc']):
            tags.append('抽機車')
        if any(k in lower_all for k in ['現金', '萬元', '10萬', '100萬', '50萬', '百萬', '千萬', '獎金', '現金大獎', '紅包', '現鈔', '購物金']):
            tags.append('抽現金')
        if any(k in lower_all for k in ['3c', '筆電', 'macbook', 'ps5', 'ps6', '耳機', '平板', '電競', '相機', 'gopro', '智慧手錶', 'switch', '遊戲機', 'quest', 'nvidia', 'keyboard', '藍牙喇叭', '行車記錄器']):
            tags.append('抽3C')

        if not tags:
            tags.append('熱門好康')

        events.append({
            'id': eid,
            'title': title,
            'brand': brand,
            'tags': list(dict.fromkeys(tags)),
            'time': raw_time,
            'deadline': deadline,
            'qualification': qualification[:300] + ('...' if len(qualification) > 300 else ''),
            'prizes': prizes[:5],
            'imageUrl': img_url,
            'activityUrl': act_url,
            'officialUrl': official_url
        })

        if idx % 15 == 0:
            print(f"已解析 {idx}/{len(all_event_ids)} 個活動...")
        time.sleep(0.1)

    return events

# 即時查詢 Epic Games Store 官方即時限免遊戲 API
def fetch_live_epic_games(today):
    print("=== 正在連線 Epic Games Store 官方 API 抓取最新即時限免遊戲 ===")
    api_url = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=zh-Hant&country=TW&allowCountries=TW"
    try:
        req = urllib.request.Request(api_url, headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode('utf-8'))
        
        elements = data.get('data', {}).get('Catalog', {}).get('searchStore', {}).get('elements', [])
        live_games = []

        for el in elements:
            title = el.get('title')
            if not title:
                continue
            promotions = el.get('promotions') or {}
            offers = promotions.get('promotionalOffers', [])
            upcoming = promotions.get('upcomingPromotionalOffers', [])
            description = el.get('description', '')

            images = el.get('keyImages', [])
            img_url = "https://images.unsplash.com/photo-1538481199705-c710c4e965fc?auto=format&fit=crop&w=600&q=80"
            for img in images:
                if img.get('type') in ['Thumbnail', 'OfferImageWide', 'DieselStoreFrontWide']:
                    img_url = img.get('url')
                    break

            # 本期正在進行中的 100% 免費遊戲
            if offers:
                for p in offers[0].get('promotionalOffers', []):
                    if p.get('discountSetting', {}).get('discountPercentage') == 0:
                        end_raw = p.get('endDate', '')
                        end_date = end_raw[:10].replace('-', '/') if len(end_raw) >= 10 else ''
                        live_games.append({
                            'id': f"epic-live-{abs(hash(title)) % 10000}",
                            'title': f"Epic Games 本週限時免費正版遊戲・《{title}》0元永久入庫收藏",
                            'brand': "Epic Games",
                            'tags': ["限免遊戲", "免消費即抽", "熱門好康"],
                            'time': f"即日起 ~ {end_date} 23:00 止",
                            'deadline': end_date,
                            'qualification': f"登入 Epic Games Store 帳號，點擊《{title}》免費取得，即可終身保留於個人收藏庫！{description[:100]}",
                            'prizes': [f"正版《{title}》PC 遊戲完整版 0 元取得", "終身永久免費遊玩"],
                            'imageUrl': img_url,
                            'activityUrl': "https://store.epicgames.com/zh-Hant/free-games",
                            'officialUrl': "https://store.epicgames.com/"
                        })

            # 下期即將接棒的 100% 免費遊戲
            if upcoming:
                for p in upcoming[0].get('promotionalOffers', []):
                    if p.get('discountSetting', {}).get('discountPercentage') == 0:
                        start_raw = p.get('startDate', '')
                        end_raw = p.get('endDate', '')
                        start_date = start_raw[:10].replace('-', '/') if len(start_raw) >= 10 else ''
                        end_date = end_raw[:10].replace('-', '/') if len(end_raw) >= 10 else ''
                        live_games.append({
                            'id': f"epic-up-{abs(hash(title)) % 10000}",
                            'title': f"Epic Games 下週預告限時免費大作・《{title}》即將登場 0元領取",
                            'brand': "Epic Games",
                            'tags': ["限免遊戲", "免消費即抽"],
                            'time': f"{start_date} ~ {end_date}",
                            'deadline': end_date,
                            'qualification': f"Epic Games 官方預告下期限免大作《{title}》，換檔當日即可 0 元永久領取入庫！{description[:100]}",
                            'prizes': [f"正版《{title}》免費取得資格", "典藏遊戲授權"],
                            'imageUrl': img_url,
                            'activityUrl': "https://store.epicgames.com/zh-Hant/free-games",
                            'officialUrl': "https://store.epicgames.com/"
                        })

        print(f"成功自 Epic Games API 取得 {len(live_games)} 檔正版限免遊戲！")
        return live_games
    except Exception as e:
        print(f"抓取 Epic Games API 失敗 (使用動態後備): {e}")
        return []

# 動態生成五大生活免費情報（自動隨每日日期換檔，永遠保持在有效期內）
def get_dynamic_free_intelligence(today):
    weekday = today.weekday() # 0 = Monday, 6 = Sunday

    # 本週日 (超商週末買一送一專屬)
    days_to_sunday = (6 - weekday) % 7
    this_sunday = today + timedelta(days=days_to_sunday)
    this_sunday_str = this_sunday.strftime('%Y/%m/%d')

    # 本週三或下週三 (CoCo 都可 / 手搖飲週三好友日)
    days_to_wednesday = (2 - weekday) % 7
    this_wednesday = today + timedelta(days=days_to_wednesday)
    this_wednesday_str = this_wednesday.strftime('%Y/%m/%d')

    # 本週四或下週四 (Epic 限免遊戲換檔日)
    days_to_thursday = (3 - weekday) % 7
    if days_to_thursday == 0:
        this_thursday = today
    else:
        this_thursday = today + timedelta(days=days_to_thursday)
    this_thursday_str = this_thursday.strftime('%Y/%m/%d')

    # 當月底 (壽星專屬、肯德基神券、月度特惠)
    _, last_day = calendar.monthrange(today.year, today.month)
    month_end = today.replace(day=last_day)
    month_end_str = month_end.strftime('%Y/%m/%d')

    # 每日免費任務 (明日換日)
    tomorrow_str = (today + timedelta(days=1)).strftime('%Y/%m/%d')

    # 次月底 (稅務局發票換禮券)
    if today.month == 12:
        next_month_end = today.replace(year=today.year + 1, month=1, day=31)
    else:
        _, next_last_day = calendar.monthrange(today.year, today.month + 1)
        next_month_end = today.replace(month=today.month + 1, day=next_last_day)
    next_month_end_str = next_month_end.strftime('%Y/%m/%d')

    year_end_str = f"{today.year}/12/31"

    return [
        # === 1. 地方稅捐處「雲端發票免費換全聯 / 7-11 禮券」專區 (免抽獎保證兌換) ===
        {
            "id": "ext-tax-101",
            "title": "臺北市稅捐稽徵處・雲端發票捐贈免費兌換 7-11 與全聯百元商品卡（不用抽保證換）",
            "brand": "臺北市稅捐處",
            "tags": ["發票換禮券", "登錄發票即抽", "超商專區"],
            "time": f"即日起 ~ {next_month_end_str}（數量有限換完為止）",
            "deadline": next_month_end_str,
            "qualification": "只要使用財政部統一發票兌獎 App 或線上捐贈雲端發票 15~25 張（消費金額 10 元以上），即可至北市稅處線上兌換專區直接免費兌換 7-11 數位商品禮券 100 元或全聯禮券，免抽獎保證入袋！",
            "prizes": ["7-11 數位商品禮券 100 元", "全聯百元商品卡", "家樂福電子提貨券"],
            "imageUrl": "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://tpctax.gov.taipei/",
            "officialUrl": "https://tpctax.gov.taipei/"
        },
        {
            "id": "ext-tax-102",
            "title": "新北市政府稅捐稽徵處・雲端發票e起來線上即時免費換全家禮券與超商咖啡券",
            "brand": "新北市稅捐處",
            "tags": ["發票換禮券", "超商專區"],
            "time": f"即日起 ~ {next_month_end_str}",
            "deadline": next_month_end_str,
            "qualification": "登入新北稅捐處活動官網，線上捐贈當期雲端發票指定張數（每張發票金額 10 元以上），即可即時兌換全家便利商店 100 元電子禮券或中杯拿鐵咖啡兌換序號。",
            "prizes": ["全家便利商店 100 元禮券", "Let's Café 拿鐵兌換序號", "OK超商商品抵用券"],
            "imageUrl": "https://images.unsplash.com/photo-1526304640581-d334cdbbf45e?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.tax.ntpc.gov.tw/",
            "officialUrl": "https://www.tax.ntpc.gov.tw/"
        },
        {
            "id": "ext-tax-103",
            "title": "臺中市政府地方稅務局・中稅愛心雲端發票換全聯百元商品卡與超商購物金",
            "brand": "臺中市稅務局",
            "tags": ["發票換禮券", "超商專區"],
            "time": f"即日起 ~ {next_month_end_str}",
            "deadline": next_month_end_str,
            "qualification": "設籍台中或全台民眾於活動平台綁定手機條碼載具，線上捐贈未開獎雲端發票 20 張，免抽籤直接換取全聯 100 元實體禮券或 7-11 虛擬商品卡！",
            "prizes": ["全聯福利中心 100 元禮券", "7-ELEVEN 100元商品卡", "多功能保溫杯"],
            "imageUrl": "https://images.unsplash.com/photo-1607344645866-009c320c5ab8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.tax.taichung.gov.tw/",
            "officialUrl": "https://www.tax.taichung.gov.tw/"
        },
        {
            "id": "ext-tax-104",
            "title": "財政部北區國稅局・e化納稅雲端發票換好禮・線上指定張數兌換超商商品卡",
            "brand": "財政部國稅局",
            "tags": ["發票換禮券", "超商專區"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "使用統一發票兌獎 App 捐贈未開獎雲端發票 15 張，即可免費兌換統一超商 100 元商品卡序號，每人每月限換 2 份，數量有限換完為止。",
            "prizes": ["7-11 統一超商 100 元商品卡", "全家 100 元禮物卡"],
            "imageUrl": "https://images.unsplash.com/photo-1559526324-4b87b5e36e44?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ntbna.gov.tw/",
            "officialUrl": "https://www.ntbna.gov.tw/"
        },
        {
            "id": "ext-tax-105",
            "title": "高雄市稅捐稽徵處・愛心雲端發票兌換超商商品卡與家樂福提貨券",
            "brand": "高雄市稅捐處",
            "tags": ["發票換禮券", "超商專區"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "於高市稅活動網頁捐贈雲端發票指定張數，免抽獎即刻線上領取 7-11/全家百元商品卡序號或家樂福電子即享券！",
            "prizes": ["7-11/全家百元商品卡", "家樂福百元提貨券"],
            "imageUrl": "https://images.unsplash.com/photo-1554224155-6726b3ff858f?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kctax.gov.tw/",
            "officialUrl": "https://www.kctax.gov.tw/"
        },

        # === 2. 超商、速食龍頭、韓式炸雞與日式丼飯連鎖「買一送一＆折價神券」 ===
        # --- 超商與咖啡茶飲 ---
        {
            "id": "ext-bogo-101",
            "title": "7-ELEVEN 超值五六日「週末特惠買一送一」・CITY CAFE 特大美式咖啡/現萃茶寄杯優惠",
            "brand": "7-ELEVEN",
            "tags": ["買一送一", "超商專區"],
            "promo_group": "drinks",
            "time": f"每週五六日限時登場 (本期至 {this_sunday_str})",
            "deadline": this_sunday_str,
            "qualification": "全台 7-11 門市限時超值五六日活動＋OPENPOINT 行動隨時取寄杯特惠！CITY CAFE 特大美式、精品美式、黑糖珍珠撞奶、現萃茶同品項買一送一或寄杯多組現省，無須優惠券直接結帳即享折扣！",
            "prizes": ["CITY CAFE 特大美式買一送一", "OPENPOINT 咖啡寄杯優惠組", "現萃茶全品項買一送一"],
            "imageUrl": "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.7-11.com.tw/",
            "officialUrl": "https://www.7-11.com.tw/"
        },
        {
            "id": "ext-bogo-102",
            "title": "全家便利商店「康康5週末特惠」・Let's Café 特大拿鐵寄杯/私品茶/霜淇淋任選買一送一",
            "brand": "全家",
            "tags": ["買一送一", "超商專區"],
            "promo_group": "drinks",
            "time": f"每週五六日限時三天 (本期至 {this_sunday_str})",
            "deadline": this_sunday_str,
            "qualification": "全家全台門市週末五六日「康康5」＆ APP 隨買跨店取咖啡寄杯專屬優惠！特大杯 Let's Café 拿鐵、Fami!ce 霜淇淋、私品茶仙女紅茶買一送一，冷熱不拘！",
            "prizes": ["Let's Café 特大拿鐵買一送一", "隨買跨店取咖啡寄杯特惠", "Fami!ce 霜淇淋買一送一"],
            "imageUrl": "https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.family.com.tw/",
            "officialUrl": "https://www.family.com.tw/"
        },
        {
            "id": "ext-bogo-104",
            "title": "星巴克 Starbucks 數位體驗線上刮刮樂・天天登入抽「全品項飲料買一送一」券",
            "brand": "星巴克",
            "tags": ["買一送一", "免消費即抽"],
            "promo_group": "drinks",
            "time": f"即日起 ~ {(today + timedelta(days=12)).strftime('%Y/%m/%d')}",
            "deadline": (today + timedelta(days=12)).strftime('%Y/%m/%d'),
            "qualification": "進入星巴克官方 LINE 帳號或數位體驗活動網頁，登入即可每天免費玩刮刮樂一次，人人有獎保證獲得『全品項買一送一券』或『第二杯半價券』！",
            "prizes": ["全品項特大杯買一送一專屬券", "指定那堤第二杯半價", "節慶限定飲品單一特價券"],
            "imageUrl": "https://images.unsplash.com/photo-1541167760496-1628856ab772?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://event.12done.com.tw/starbucks/",
            "officialUrl": "https://www.starbucks.com.tw/"
        },
        {
            "id": "ext-bogo-coffee-01",
            "title": "伯朗咖啡館 Mr. Brown・每週一卡友日「全品項飲品買一送一」・香醇義式咖啡現省一杯",
            "brand": "伯朗咖啡館",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"每週一會員專屬日 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "每週一持伯朗 Lounge 卡至全台伯朗咖啡館門市消費，全品項飲品不限品項、冰熱皆享「買一送一」（結帳以高價者計）！無論是經典美式、香草拿鐵或季節限定飲品皆享超值折扣！",
            "prizes": ["全品項飲品買一送一優惠", "伯朗 Lounge 卡消費點數雙倍送", "精選蛋糕下午茶加價折抵"],
            "imageUrl": "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mrbrown.com.tw/",
            "officialUrl": "https://www.mrbrown.com.tw/"
        },
        {
            "id": "ext-bogo-coffee-02",
            "title": "路易莎咖啡 Louisa Coffee・黑卡會員專屬月度優惠・指定精品手沖 / 拿鐵享 85 折優惠券與 11 點前早餐超值折抵",
            "brand": "路易莎咖啡",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"黑卡專屬月度優惠 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "加入『路易莎黑卡』官方會員（LINE 帳號即可免費綁定），享每月指定單品手沖咖啡 75 折/85 折、上午 11:00 前超值活力早餐搭配任一飲品天天享折扣，黑卡消費再享點數翻倍累積！",
            "prizes": ["指定精品手沖咖啡 85 折神券", "11點前活力早餐組合折價券", "黑卡會員積點翻倍折現金"],
            "imageUrl": "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.louisacoffee.co/",
            "officialUrl": "https://www.louisacoffee.co/"
        },
        {
            "id": "ext-bogo-tea-01",
            "title": "知名手搖飲聯合買一送一（CoCo都可 / 迷客夏 / 珍煮丹 / 麻古茶坊）・週三好友日與線上點餐領券特惠",
            "brand": "手搖飲聯合",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"週週好友日＆線上領券 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "每週三 CoCo 都可 LINE 官方帳號『都可訂』領券享指定飲品買一送一 / 第二杯半價；迷客夏、珍煮丹、麻古茶坊透過『你訂 Nidin』或官方 LINE 會員綁定，不定期發放買一送一與折價神券！",
            "prizes": ["CoCo 週三好友日買一送一 / 領券折價", "迷客夏／珍煮丹線上訂餐折價券", "麻古茶坊季節飲品第二杯半價"],
            "imageUrl": "https://images.unsplash.com/photo-1558857563-b371033873b8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://order.nidin.shop/",
            "officialUrl": "https://order.nidin.shop/"
        },
        {
            "id": "ext-bogo-tea-coco",
            "title": "CoCo 都可・每週三好友日「都可訂」線上領券指定飲品買一送一／第二杯 10 元",
            "brand": "CoCo都可",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"每週三好友日＆月度優惠 (本期至 {this_wednesday_str})",
            "deadline": this_wednesday_str,
            "qualification": "加入 CoCo 都可官方 LINE 帳號並點選「都可訂」線上點餐，每週三好友日準時開搶指定人氣飲品（百香雙響炮、珍珠奶茶、輕乳茶等）買一送一或第二杯 10 元優惠券，每人每週皆可領取！",
            "prizes": ["週三好友日指定飲品買一送一", "都可訂線上點餐專屬折價券", "自備環保杯再折 5 元"],
            "imageUrl": "https://images.unsplash.com/photo-1558857563-b371033873b8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.coco-tea.com/",
            "officialUrl": "https://www.coco-tea.com/"
        },
        {
            "id": "ext-bogo-tea-milksha",
            "title": "迷客夏 Milksha・迷點線上訂餐會員禮＆週三週五指定飲品優惠・點數折現金",
            "brand": "迷客夏",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入迷客夏官方 LINE 綁定「迷點」會員，享新會員入會贈券、每筆消費集點折抵現金，以及不定期發放指定牧場鮮奶茶、大正紅茶拿鐵第二杯半價或折價券！",
            "prizes": ["迷點會員入會專屬折價券", "指定飲品第二杯半價 / 滿額現折", "消費集點免費兌換飲品"],
            "imageUrl": "https://images.unsplash.com/photo-1544787219-7f47ccb76574?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.milksha.com/",
            "officialUrl": "https://www.milksha.com/"
        },
        {
            "id": "ext-bogo-tea-macu",
            "title": "麻古茶坊 / 珍煮丹 / 可不可熟成紅茶・LINE 會員領券買一送一＆你訂線上點餐折扣",
            "brand": "麻古/珍煮丹/可不可",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "麻古茶坊、珍煮丹、可不可熟成紅茶、清心福全、五十嵐等熱門手搖飲品牌，透過官方 LINE 好友領券或「你訂 Nidin」線上訂餐，不定期推出指定果茶/黑糖珍珠/熟成紅茶買一送一或滿額折價，搭配環保杯再折 5 元！",
            "prizes": ["指定人氣手搖飲買一送一券", "你訂線上點餐滿額現折券", "壽星生日月份免費飲品/折價券"],
            "imageUrl": "https://images.unsplash.com/photo-1556679343-c7306c1976bc?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://order.nidin.shop/",
            "officialUrl": "https://www.kebuke.com/"
        },

        # --- 壽司連鎖專區（爭鮮、壽司郎、藏壽司） ---
        {
            "id": "ext-sushi-01",
            "title": "爭鮮迴轉壽司 / 爭鮮gogo / 定食8・APP 會員每週優惠券＆當月壽星贈禮・集點換免費壽司",
            "brand": "爭鮮",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載註冊「爭鮮 TW」官方 APP 成為會員，即可領取旗下【爭鮮迴轉壽司、爭鮮PLUS、爭鮮gogo、定食8、MAGiC TOUCH】每週限定優惠券（指定壽司加1元多1件/買一送一、滿額現折），壽星當月再領專屬生日禮券！",
            "prizes": ["APP 每週限定加1元多1件 / 折價券", "當月壽星專屬免費贈品 / 折扣券", "消費集點兌換免費餐點與折抵金"],
            "imageUrl": "https://images.unsplash.com/photo-1579871494447-9811cf80d66c?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.sushiexpress.com.tw/",
            "officialUrl": "https://www.sushiexpress.com.tw/"
        },
        {
            "id": "ext-sushi-02",
            "title": "壽司郎 Sushiro・台灣壽司郎 APP 集點換免費甜點／折價券・每月限定祭典特惠",
            "brand": "壽司郎",
            "tags": ["免消費即抽", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載「台灣壽司郎」官方 APP 預約訂位與到店報到集點，累積點數可免費兌換限定甜點、折價券與周邊好禮；官方粉專與 APP 同步更新每月期間限定鮪魚/鮭魚祭典特惠！",
            "prizes": ["APP 集點免費兌換甜點 / 折價券", "每月限定祭典人氣壽司優惠", "聯名活動限定抽獎好禮"],
            "imageUrl": "https://images.unsplash.com/photo-1553621042-f6e147245754?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.sushiro.com.tw/",
            "officialUrl": "https://www.sushiro.com.tw/"
        },
        {
            "id": "ext-sushi-03",
            "title": "藏壽司 Kura Sushi・限定聯名扭蛋抽獎活動・消費滿額贈好禮與 IG/FB 打卡抽獎",
            "brand": "藏壽司",
            "tags": ["熱門好康", "登錄發票即抽"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "至全台藏壽司門市消費，每 5 盤即可抽聯名限定扭蛋乙次！定期推出寶可夢、三麗鷗、吉伊卡哇等人氣聯名滿額贈禮與官方粉專留言抽獎／免費餐券活動。",
            "prizes": ["人氣動漫聯名限定扭蛋＆滿額贈", "官方社群抽藏壽司 500 元餐券", "E排客 APP 預約免排隊"],
            "imageUrl": "https://images.unsplash.com/photo-1611143669185-af224c5e3252?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kurasushi.tw/",
            "officialUrl": "https://www.kurasushi.tw/"
        },

        # --- 人氣火鍋連鎖專區（王品集團火鍋、築間、肉多多、馬辣） ---
        {
            "id": "ext-hotpot-01",
            "title": "王品集團火鍋（石二鍋 / 聚日式鍋物 / 青花驕 / 和牛涮）・王品瘋美食 APP 領贈菜券與壽星 5 折",
            "brand": "王品集團火鍋",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載「王品瘋美食」APP 免費加入會員，每月不定時發放旗下【石二鍋、聚日式鍋物、尬鍋、青花驕、和牛涮、向辣】免費贈肉盤／海鮮券與買一送一券；當月壽星再享聚鍋 5 折或專屬免費招待！",
            "prizes": ["聚日式鍋物當月壽星指定套餐 5 折", "石二鍋/青花驕/和牛涮免費贈肉盤券", "王品瘋點數 1 點折 1 元無上限"],
            "imageUrl": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://wowprime.com/",
            "officialUrl": "https://wowprime.com/"
        },
        {
            "id": "ext-hotpot-02",
            "title": "築間幸福鍋物・加入官方 LINE 會員免費領「肉品／海鮮 7 選 1」電子優惠券",
            "brand": "築間幸福鍋物",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "免費加入築間餐飲集團官方 LINE 會員，立即領取新會員入會點數（可直接兌換牛五花、梅花豬、鮮蝦、蛤蜊等 7 選 1 免費加菜券），消費集點還可免費換整份套餐，當月壽星享點數雙倍送！",
            "prizes": ["免費肉品/海鮮 7 選 1 兌換券", "會員點數免費兌換整份鍋物套餐", "當月壽星生日禮與點數加倍"],
            "imageUrl": "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.jhujian.com.tw/",
            "officialUrl": "https://www.jhujian.com.tw/"
        },
        {
            "id": "ext-hotpot-03",
            "title": "肉多多火鍋 / 狂一鍋・樂多多 APP 入會禮免費送「梅花豬／無骨鮮雞腿」・壽星送生日肉蛋糕",
            "brand": "肉多多/狂一鍋",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載註冊「樂多多 APP」免費領取入會禮兌換券（至肉多多火鍋或狂一鍋內用即免費送活力梅花豬或無骨鮮雞腿乙份），當月壽星出示證件還可免費獲贈「生日肉蛋糕」乙顆！",
            "prizes": ["APP 入會免費送活力梅花豬 / 鮮雞腿", "當月壽星免費贈生日肉蛋糕", "點數跨品牌通用免費換海鮮肉盤"],
            "imageUrl": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.twrododo.com/",
            "officialUrl": "https://www.twrododo.com/"
        },
        {
            "id": "ext-hotpot-04",
            "title": "馬辣 / 新馬辣 / 問鼎火鍋・當月壽星＆身分證對對碰「九孔鮑魚／神仙牛」免費吃到飽升級",
            "brand": "馬辣集團",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "每月更新馬辣集團（馬辣、新馬辣、新馬辣Plus、問鼎、涮樂和牛）身分證對對碰與當月壽星活動：提前一天訂位並主動告知參加壽星優惠，全桌免費升級九孔鮑魚、北海道帆立貝或美國神仙牛吃到飽！",
            "prizes": ["當月壽星全桌免費升級九孔鮑魚吃到飽", "身分證對中指定數字贈北海道大帆立貝", "問鼎壽星免費贈生日肉蛋糕"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mala-1.com.tw/",
            "officialUrl": "https://www.mala-1.com.tw/"
        },

        # --- 連鎖燒烤／燒肉店專區（乾杯、原燒、燒肉Like、牛角、屋馬、碳佐麻里） ---
        {
            "id": "ext-bbq-01",
            "title": "乾杯燒肉 / 老乾杯・KANPAI GO！CLUB 會員入會禮＆當月壽星贈精緻肉品・八點乾杯免費續杯",
            "brand": "乾杯集團",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "免費加入「KANPAI GO！CLUB」LINE 官方會員，享新會員入會點數禮、每晚 8 點全場乾杯活動指定飲品免費續杯乙杯；當月壽星提前訂位並出示證件，免費招待壽星專屬精緻甜點或肉品！",
            "prizes": ["晚間 8 點乾杯免費再來一杯", "會員入會點數兌換牛舌/招牌料理", "當月壽星專屬免費招待"],
            "imageUrl": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kanpaiyakiniku.com.tw/",
            "officialUrl": "https://www.kanpai.com.tw/"
        },
        {
            "id": "ext-bbq-02",
            "title": "燒肉Like / 原燒 Oh my!原燒・會員入會免費贈肉盤＆單人燒肉加菜券・王品瘋美食壽星禮",
            "brand": "燒肉Like/原燒",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入「燒肉Like」官方 LINE 好友領取新會員免費贈牛五花/豬五花兌換券；「Oh my!原燒」透過王品瘋美食 APP 領取每月贈菜券，當月壽星享單人套餐優惠與專屬肉盤招待！",
            "prizes": ["燒肉Like LINE 入會免費送肉盤", "原燒當月壽星套餐優惠 / 贈菜券", "單人燒肉加購半價券"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.facebook.com/YAKINIKULIKETW/",
            "officialUrl": "https://www.yakiyan.com/"
        },
        {
            "id": "ext-bbq-03",
            "title": "牛角日本燒肉 / 屋馬 / 茶六 / 碳佐麻里・當月壽星專屬折扣與免費招待肉品甜點",
            "brand": "牛角/屋馬/茶六",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "牛角日本燒肉專門店會員享平日指定吃到飽折扣與生日禮；屋馬燒肉、茶六燒肉堂、碳佐麻里當月壽星出示身分證件即享整桌 9 折起優惠或免費招待壽星專屬畫盤甜點與精選肉品！",
            "prizes": ["當月壽星整桌 9 折 / 免費贈肉盤", "牛角會員平日消費折扣券", "專屬慶生特調與精緻畫盤甜點"],
            "imageUrl": "https://images.unsplash.com/photo-1529193591184-b1d58069ecdd?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.gyu-kaku.com.tw/",
            "officialUrl": "https://www.gyu-kaku.com.tw/"
        },

        # --- 連鎖拉麵店專區（一風堂、花月嵐、屯京拉麵、麵屋武藏） ---
        {
            "id": "ext-ramen-01",
            "title": "一風堂 / 花月嵐 / 屯京拉麵 / 麵屋武藏・會員免費領「叉燒／溏心蛋／免費加麵」優惠券",
            "brand": "連鎖拉麵聯盟",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入一風堂、花月嵐（晶旺餐飲）、屯京拉麵或麵屋武藏官方 LINE / APP 會員，新會員立即領取免費配料券（溏心蛋、叉燒或煎餃），屯京拉麵免費升級大碗免加價，每月拉麵日與壽星月再贈免費加麵（替玉）或買一送一券！",
            "prizes": ["免費贈招牌叉燒 / 溏心蛋 / 煎餃券", "指定拉麵免費加麵（替玉）", "每月拉麵日 / 壽星買一送一券"],
            "imageUrl": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ippudo.com.tw/",
            "officialUrl": "https://www.ippudo.com.tw/"
        },

        # --- 百貨公司連鎖餐廳＆牛舌專賣店專區 ---
        {
            "id": "ext-mall-01",
            "title": "百貨連鎖餐飲＆牛舌專賣（饗賓 iEAT / 瓦城 / 漢來美食 / 利久牛舌 / 吉村牛舌）・APP 領贈菜＆美食券",
            "brand": "百貨餐飲/牛舌",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "集結新光三越、遠東百貨、SOGO、微風廣場熱門百貨餐廳與牛舌專賣店：【饗賓 iEAT】會員享饗食天堂/開飯川食堂/饗泰多壽星 95 折與贈菜；【瓦城集團】LINE 領券免費贈摩摩喳喳/月亮蝦餅折抵；【漢來美食 APP】新會員贈 100 元折價券；【牛たん炭焼利久／吉村牛舌／乾杯牛舌】搭配百貨 APP 點數折抵與當月限定套餐加量優惠！",
            "prizes": ["饗賓 iEAT 會員壽星 95 折＆入會贈禮", "漢來美食 APP 入會免費領 100 元券", "瓦城/大心/牛舌專賣店贈菜＆百貨折抵"],
            "imageUrl": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.eatogether.com.tw/",
            "officialUrl": "https://www.thaitown.com.tw/"
        },

        # --- 連鎖炸豬排店專區（勝博殿、銀座杏子豬排、勝政豬排、福勝亭） ---
        {
            "id": "ext-tonkatsu-01",
            "title": "勝博殿 / 銀座杏子日式豬排 / 勝政豬排 / 福勝亭・會員領免費可樂餅＆當月壽星折價優惠",
            "brand": "連鎖炸豬排",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入「勝博殿」或「銀座杏子日式豬排（王座國際）」官方 LINE 會員，新會員贈免費可樂餅/唐揚雞/飲品兌換券，當月壽星再領 88 折或免費贈甜點券；「勝政日式豬排」與「福勝亭」亦提供會員專屬套餐優惠與免費加飯加高麗菜絲！",
            "prizes": ["入會免費贈可樂餅 / 唐揚雞兌換券", "當月壽星專屬 88 折或免費甜點券", "福勝亭會員限定特價套餐優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.saboten.com.tw/",
            "officialUrl": "https://www.saboten.com.tw/"
        },

        # --- 連鎖壽喜燒／壽喜鍋專區（Mo-Mo-Paradise、北澤、潮肉、一番地） ---
        {
            "id": "ext-sukiyaki-01",
            "title": "Mo-Mo-Paradise / 北澤壽喜燒 / 潮肉 / 一番地・壽喜鍋會員入會禮與當月壽星優惠",
            "brand": "連鎖壽喜燒",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載三澧企業「Humax Asia」APP 加入 Mo-Mo-Paradise 會員，享入會點數折抵與當月壽星專屬禮券；北澤壽喜燒、潮肉壽喜燒、一番地壽喜燒提供平日午餐特惠與當月壽星同行折扣／免費贈海鮮或肉品升級！",
            "prizes": ["Mo-Mo-Paradise 會員折價券＆壽星禮", "壽喜燒平日午餐超值優惠價", "當月壽星四人同行折抵 / 免費升級"],
            "imageUrl": "https://images.unsplash.com/photo-1547592166-23ac45744acd?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mo-mo.com.tw/",
            "officialUrl": "https://www.mo-mo.com.tw/"
        },

        # --- 連鎖義大利麵／義式餐廳專區（古拉爵、薄多義、貝里尼、洋城、默爾） ---
        {
            "id": "ext-pasta-01",
            "title": "古拉爵 / 薄多義 / 貝里尼 BELLINI / 洋城 / 默爾・壽星幾歲送幾隻雞翅＆會員免費贈披薩炸物",
            "brand": "連鎖義大利麵",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【薄多義 BITE 2 EAT】當日壽星提前訂位享「幾歲就送幾隻雞翅」超狂慶生；【古拉爵 Grazie】雲雀會員免費領入會飲料/點心券與壽星招待甜點；【貝里尼 BELLINI Pasta Pasta】三澧會員壽星折價；【洋城義大利餐廳／默爾 pasta pizza】LINE 會員入會免費送薯條/炸物或披薩優惠！",
            "prizes": ["薄多義壽星幾歲送幾隻雞翅（需訂位）", "古拉爵/貝里尼會員壽星免費甜點與折價券", "洋城/默爾入會免費領炸物或披薩券"],
            "imageUrl": "https://images.unsplash.com/photo-1551183053-bf91a1d81141?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.grazie.com.tw/",
            "officialUrl": "https://www.grazie.com.tw/"
        },

        # --- 一、百貨美食街常見餐飲品牌（日式麵食、丼飯咖哩、韓式、中台、港式南洋、鐵板燒鍋物、烘焙甜點冰品） ---
        {
            "id": "ext-fc-ramen-01",
            "title": "美食街日式麵食／拉麵（丸亀製麵 / 山頭火 / 樂麵屋 / 大海拉麵 / 三田製麵所）・會員領券加料＆免費加麵",
            "brand": "美食街日式麵食",
            "tags": ["買一送一", "免消費即抽", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【丸亀製麵】官方 LINE 會員定期發送買一送一／半價烏龍麵與免費炸物券；【三田製麵所／樂麵屋／山頭火／大海拉麵】提供免費加麵（替玉）或加量不加價、集點贈溏心蛋／叉燒等美食街超值好康！",
            "prizes": ["丸亀製麵 LINE 買一送一／炸物兌換券", "三田製麵所／樂麵屋免費加麵優惠", "山頭火／大海拉麵會員配料贈送"],
            "imageUrl": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.marukame.com.tw/",
            "officialUrl": "https://www.marukame.com.tw/"
        },
        {
            "id": "ext-fc-donburi-01",
            "title": "美食街丼飯／豬排／咖哩／定食（開丼 / 吉豚屋 / 松屋 / 金子半之助 / 天吉屋 / CoCo壹番屋 / 大戶屋 / 彌生軒）",
            "brand": "美食街日式丼飯咖哩",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "涵蓋美食街人氣日系品牌：【開丼／吉豚屋／松屋／富士印】會員點數折抵與新品優惠；【金子半之助／天吉屋】香繼光／三商餐飲會員領券贈炸物；【CoCo壹番屋／日乃屋咖哩／魔法咖哩】壽星與平日加菜優惠；【大戶屋／彌生軒 YAYOI】享聚卡 APP 領券、白飯高麗菜絲免費續加！",
            "prizes": ["大戶屋／彌生軒享聚卡會員贈菜券", "金子半之助／開丼／吉豚屋會員折價", "CoCo壹番屋／魔法咖哩／日乃屋壽星禮"],
            "imageUrl": "https://images.unsplash.com/photo-1553621042-f6e147245754?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ootoya.com.tw/",
            "officialUrl": "https://www.yayoi.com.tw/"
        },
        {
            "id": "ext-fc-korean-01",
            "title": "美食街韓式料理（韓姜熙的小廚房 / 雪嶽山 / 韓鶴亭 / 豆腐村 / 北村豆腐家 / 兩餐）・豆腐煲免費贈菜與壽星禮",
            "brand": "美食街韓式料理",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【北村豆腐家（豆府集團）／韓姜熙的小廚房】豆府鐵粉卡 APP 領入會禮、免費贈韓式炸雞／海鮮煎餅兌換券；【豆腐村／雪嶽山／韓鶴亭】小菜免費續加與套餐加價購優惠；【兩餐韓國年糕火鍋】壽星／學生／四人同行專屬折扣！",
            "prizes": ["北村豆腐家豆府鐵粉卡免費贈菜券", "韓姜熙／豆腐村／雪嶽山／韓鶴亭套餐優惠", "兩餐年糕火鍋壽星與多人同行折扣"],
            "imageUrl": "https://images.unsplash.com/photo-1583224964978-2257b960c3d3?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.hanoktofu.com.tw/",
            "officialUrl": "https://www.tofuvillage.com.tw/"
        },
        {
            "id": "ext-fc-twcn-01",
            "title": "美食街中式／台式／炸物（朱記 / 大師兄銷魂麵舖 / 段純貞 / 三商巧福 / 頂呱呱 / 繼光香香雞 / 六星炸雞 / 小南門 / 度小月）",
            "brand": "美食街中台麵點炸物",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【三商巧福／段純貞牛肉麵／朱記餡餅粥】三商 i美食卡 APP 定期發放牛肉麵特價與生日買一送一；【大師兄銷魂麵舖／小南門傳統豆花／度小月】百貨聯名優惠；【頂呱呱／繼光香香雞／六星炸雞】官方 LINE 會員券、每週炸雞買一送一或加價購優惠！",
            "prizes": ["三商巧福／段純貞／朱記會員特價與生日禮", "頂呱呱／繼光香香雞／六星炸雞買一送一券", "大師兄銷魂麵舖／小南門／度小月超值組"],
            "imageUrl": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.3375.com.tw/",
            "officialUrl": "https://www.jgssg.com.tw/"
        },
        {
            "id": "ext-fc-hksea-01",
            "title": "美食街港式／南洋料理（檀島 / 添好運 / 點點心 / 了凡 / 誠記越南 / 越亮 / 瓦城大心 / 慶城・瑞記海南雞飯）",
            "brand": "美食街港式南洋",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【添好運／了凡油雞飯麵】和億會員免費領港點兌換券與壽星禮；【點點心／檀島香港茶餐廳】緯豆/大成會員禮免費贈豬仔流沙包或蛋撻；【瓦城大心／誠記越南麵食館／越亮／慶城・瑞記海南雞飯】官方 LINE 領券贈飲料小菜或芝麻霜淇淋！",
            "prizes": ["添好運／了凡／點點心／檀島港點兌換券", "瓦城大心 LINE 領券免費贈霜淇淋／小菜", "誠記／越亮／海南雞飯套餐超值折抵"],
            "imageUrl": "https://images.unsplash.com/photo-1563245372-f21724e3856d?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.timhowan.com.tw/",
            "officialUrl": "https://www.dimdimsum.tw/"
        },
        {
            "id": "ext-fc-teppan-01",
            "title": "美食街鐵板燒／排餐／快煮鍋（新悅鐵板燒 / 胡椒廚房 Pepper Lunch / 鐵火牛排 / 石二鍋 / 12MINI快煮鍋 / 三顧茅廬）",
            "brand": "美食街鐵板燒鍋物",
            "tags": ["買一送一", "免消費即抽", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【石二鍋／12MINI快煮鍋】王品瘋美食 APP 會員贈菜／加肉券與集點折抵；【胡椒廚房 Pepper Lunch／新悅鐵板燒／鐵火牛排】不定期推出會員加購優惠與套餐折抵；【三顧茅廬】LINE 會員滿額贈滷味或買一送一活動！",
            "prizes": ["12MINI／石二鍋王品瘋美食贈菜券", "胡椒廚房／鐵火牛排／新悅鐵板燒會員優惠", "三顧茅廬 LINE 滿額免費加料"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.12mini.com.tw/",
            "officialUrl": "https://www.pepperlunch.com.tw/"
        },
        {
            "id": "ext-fc-dessert-01",
            "title": "百貨烘焙／甜點／冰品飲品（Mister Donut / beard papa's / DONQ / Mini One / COLD STONE / 31冰淇淋 / Häagen-Dazs / CREMIA）",
            "brand": "百貨甜點冰品烘焙",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "drinks",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【Mister Donut】統一集團常態甜甜圈買 5 送 2／買 6 送 2；【COLD STONE／31冰淇淋／Häagen-Dazs／CREMIA】每月 31 號 31% OFF、COLD STONE 桶裝/單球買一送一、LINE 好友券；【beard papa's／DONQ 東客麵包／Mini One】每月限定泡芙與可頌秤重優惠！",
            "prizes": ["Mister Donut 甜甜圈買5送2／買6送2", "COLD STONE／Häagen-Dazs／31冰淇淋買一送一與31日折扣", "beard papa's／DONQ／Mini One／CREMIA 限定優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.misterdonut.com.tw/",
            "officialUrl": "https://www.coldstone.com.tw/"
        },
        {
            "id": "ext-fc-tea-02",
            "title": "百貨人氣手搖茶館（春水堂 / 樺達奶茶 / 大茗本位製茶堂 / 日出茶太 Chatime）・會員領券與買一送一優惠",
            "brand": "春水堂/樺達/大茗/日出茶太",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "promo_group": "drinks",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【日出茶太 Chatime】六角美食通 APP 新會員贈飲料券、每月會員日買一送一與壽星專屬 8 折/買一送一；【春水堂／樺達奶茶／大茗本位製茶堂】搭配百貨 APP 美食券折抵、自備環保杯折 5 元起及不定期節慶買一送一！",
            "prizes": ["日出茶太六角美食通買一送一＆壽星禮", "春水堂／樺達奶茶／大茗百貨美食券折抵", "環保杯折5元起＆指定飲品加價購"],
            "imageUrl": "https://images.unsplash.com/photo-1558857563-b371033873b8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.chunshuitang.com.tw/",
            "officialUrl": "https://www.ichatime.com/"
        },

        # --- 二、百貨主題餐廳：各大連鎖餐飲集團 ---
        {
            "id": "ext-grp-eatogether",
            "title": "饗賓餐旅集團（饗食天堂 / 饗饗 / 旭集 / 開飯川食堂 / 饗泰多 / 真珠 / 果然匯 / 小福利 / 朵頤牛排）・iEAT 壽星 95 折＆贈禮",
            "brand": "饗賓餐旅集團",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "免費下載註冊「iEAT 饗愛吃」APP 成為會員，旗下【饗食天堂、饗饗 INPARADISE、旭集、開飯川食堂、饗泰多、真珠台灣佳味、果然匯、小福利麻辣鍋、朵頤牛排】全品牌通吃：當月壽星免費領 95 折優惠券與生日專屬贈禮，消費集點還可免費兌換餐券或折抵現金！",
            "prizes": ["iEAT 會員當月壽星 95 折優惠券", "旭集／饗饗／饗食天堂會員點數折抵", "開飯／饗泰多／真珠／果然匯／小福利免費贈菜券"],
            "imageUrl": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ieat.tw/",
            "officialUrl": "https://www.eatogether.com.tw/"
        },
        {
            "id": "ext-grp-hilai",
            "title": "漢來美食集團（漢來海港 / 島語 / 名人坊 / 上海湯包 / 溜溜酸菜魚 / 上菜片皮鴨 / 漢來蔬食）・來美食 APP 入會禮＆壽星禮",
            "brand": "漢來美食集團",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載「來美食 APP」免費註冊即領 100 元以上電子折價券！適用於【漢來海港、島語自助餐廳、漢來名人坊、漢來上海湯包、溜溜酸菜魚、上菜片皮鴨、漢來蔬食】，漢來海港當日壽星再享平日 7 折／假日 85 折超狂優惠！",
            "prizes": ["來美食 APP 新會員免費領 100 元折價券", "漢來海港當日壽星平日 7 折／假日 85 折", "島語／溜溜酸菜魚／上菜片皮鴨／上海湯包會員贈禮"],
            "imageUrl": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.hilai-foods.com/",
            "officialUrl": "https://www.hilai-foods.com/"
        },
        {
            "id": "ext-grp-thaitown",
            "title": "瓦城泰統集團（瓦城 / 非常泰 / 1010湘 / 時時香 / 大心 / YABI KITCHEN / 月月泰BBQ）・wa10 APP 壽星禮＆贈菜券",
            "brand": "瓦城泰統集團",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載「wa10」APP 或加入【瓦城泰國料理、非常泰、1010湘、時時香、大心、YABI KITCHEN、月月泰BBQ】官方 LINE 會員，新會員贈入會禮與電子贈菜券（免費換摩摩喳喳／招牌小菜），當月壽星再贈免費生日專屬甜點或招待菜！",
            "prizes": ["wa10 會員入會領免費贈菜／甜點券", "當月壽星免費贈摩摩喳喳或招牌菜", "瓦城／時時香／1010湘／YABI 消費集點折現"],
            "imageUrl": "https://images.unsplash.com/photo-1559314809-0d155014e29e?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.thaitown.com.tw/",
            "officialUrl": "https://www.thaitown.com.tw/"
        },
        {
            "id": "ext-grp-wowprime",
            "title": "王品集團全品牌（聚 / 石二鍋 / 青花驕 / 和牛涮 / 陶板屋 / 品田牧場 / 夏慕尼 / 阪前 / 就饗 / 享鴨 / 莆田 / 丰禾 / 肉次方）",
            "brand": "王品集團",
            "tags": ["買一送一", "免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載「王品瘋美食」APP 享全集團 13 大人氣品牌通用回饋：含鍋物（聚、石二鍋、青花驕、和牛涮）、日料西餐（陶板屋、品田牧場、夏慕尼、阪前、就饗鐵板燒）、中餐燒肉（享鴨、莆田、丰禾、肉次方），每月領免費贈菜／買一送一券，當月壽星享指定套餐 5 折或 88 折／免費招待！",
            "prizes": ["夏慕尼／陶板屋／品田／肉次方當月壽星優惠券", "享鴨／莆田／丰禾／阪前／就饗免費贈菜券", "聚／青花驕／和牛涮／石二鍋瘋點數 1 點折 1 元"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://wowprime.com/",
            "officialUrl": "https://wowprime.com/"
        },
        {
            "id": "ext-grp-tofu",
            "title": "豆府餐飲集團（涓豆腐 / 北村豆腐家 / 姜滿堂 / 帕泰家 / 飛機河粉 / 阿達師五星麵舖）・豆府鐵粉卡 APP 領免費餐點",
            "brand": "豆府餐飲集團",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載「豆府鐵粉卡」APP 免費加入會員，新會員立即贈送入會點數與免費兌換券！適用於【涓豆腐、北村豆腐家、姜滿堂正宗韓國直火燒肉、帕泰家、飛機河粉、阿達師五星麵舖】，當月壽星更可領取專屬壽星免費贈菜券（韓式炸雞／泰式奶茶／海鮮煎餅等）！",
            "prizes": ["豆府鐵粉卡入會免費贈料理兌換券", "當月壽星免費贈韓式炸雞／海鮮煎餅", "涓豆腐／姜滿堂／帕泰家跨品牌集點折抵"],
            "imageUrl": "https://images.unsplash.com/photo-1583224964978-2257b960c3d3?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.dubuhouse.com.tw/",
            "officialUrl": "https://www.dubuhouse.com.tw/"
        },
        {
            "id": "ext-grp-kanpai-all",
            "title": "乾杯集團全品牌（乾杯燒肉 / 老乾杯 / 黑毛屋 / 黑毛屋本家 / 麻辣45 / 高木和牛食堂）・壽星免費禮＆八點續杯",
            "brand": "乾杯集團",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入「KANPAI GO！CLUB」LINE 會員，於【乾杯燒肉居酒屋、老乾杯、黑毛屋、黑毛屋本家、麻辣45、高木和牛食堂】消費累積點數直接兌換免費肉品／鍋料，當月壽星預約即贈專屬慶生甜點／精選肉品招待！",
            "prizes": ["乾杯／老乾杯八點乾杯免費續杯活動", "黑毛屋／麻辣45／高木和牛會員贈肉券", "當月壽星專屬免費慶生招待"],
            "imageUrl": "https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kanpai.com.tw/",
            "officialUrl": "https://www.kanpai.com.tw/"
        },
        {
            "id": "ext-grp-mulino",
            "title": "慕里諾＆雲雀餐飲集團（勝政 / 勝勢豬排 / 杏桃鬆餅屋 / 鳥丈 / 泰迪農園 / 石壁家 / 古拉爵 / 涮乃葉 / 藍屋 / 武藏野森珈琲 / SKYLARK）",
            "brand": "慕里諾/雲雀集團",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【慕里諾集團】勝政日式豬排、勝勢日式豬排、杏桃鬆餅屋、鳥丈爐端燒、泰迪農園咖哩、石壁家 SPIGA 定期推出會員限定贈禮與新品優惠；【雲雀集團】加入官方會員即領古拉爵、涮乃葉、藍屋日本料理、武藏野森珈琲、SKYLARK 洋食芳鄰入會券＆壽星免費甜點券！",
            "prizes": ["雲雀會員入會領涮乃葉／古拉爵／藍屋折價券", "勝政／勝勢豬排／杏桃鬆餅屋／石壁家優惠", "當月壽星專屬免費鬆餅／甜點招待"],
            "imageUrl": "https://images.unsplash.com/photo-1551183053-bf91a1d81141?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.skylark.com.tw/",
            "officialUrl": "https://www.mulino.tw/"
        },

        # --- 百貨高人氣主題餐廳（日式/壽司/燒肉、中港泰、美義歐陸早午餐） ---
        {
            "id": "ext-theme-jp-01",
            "title": "百貨人氣日式／壽司／燒肉（合點壽司 / 美登利 / 欣葉日本料理 / 欣葉SHABU / 橘色 / 初魚 / うなぎ四代目菊川 / 雞三和 / 千房 / 胡同燒肉）",
            "brand": "百貨日料壽司燒肉",
            "tags": ["壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【欣葉集團（欣葉日本料理／欣葉 SHABU SHABU）】會員享壽星扭蛋抽獎與生日招待；【橘色涮涮屋／胡同燒肉（橘焱胡同會員）】當月壽星免費贈精緻甜品／牛五花等招待；【合點壽司／美登利壽司／初魚鉄板料亭／うなぎ四代目菊川／雞三和／千房大阪燒】搭配百貨 APP 餐飲抵用券與季節限定套餐優惠！",
            "prizes": ["欣葉日本料理／SHABU 壽星扭蛋與專屬禮", "胡同燒肉／橘色涮涮屋當月壽星免費招待", "合點壽司／美登利／四代目菊川／雞三和／千房百貨優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1579871494447-9811cf80d66c?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.shinyeh.com.tw/",
            "officialUrl": "https://www.hutong.com.tw/"
        },
        {
            "id": "ext-theme-cntw-01",
            "title": "百貨人氣中式／港式／泰式（鼎泰豐 / 點水樓 / 名人坊 / 鴨寮街 / NARA Thai / Lady nara / 飯BAR / 欣葉台菜 / 永心鳳茶）",
            "brand": "百貨中港泰主題餐廳",
            "tags": ["壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【NARA Thai Cuisine／Lady nara】加入會員免費贈泰式奶茶／飲品券，當月壽星享指定贈禮；【點水樓／名人坊／鴨寮街／飯BAR／欣葉台菜／永心鳳茶／鼎泰豐】搭配百貨公司（新光三越 skm points、遠百 APP、微風積點、SOGO）點數折現或聯名卡滿額優惠最划算！",
            "prizes": ["NARA Thai／Lady nara 會員免費贈飲品與壽星禮", "點水樓／名人坊／鴨寮街／飯BAR 百貨折扣", "鼎泰豐／欣葉台菜／永心鳳茶百貨點數折抵"],
            "imageUrl": "https://images.unsplash.com/photo-1563245372-f21724e3856d?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.narathai.com.tw/",
            "officialUrl": "https://www.dintaifung.com.tw/"
        },
        {
            "id": "ext-theme-west-01",
            "title": "美式／義式／早午餐甜點（貳樓 / 金色三麥 / 布娜飛 / TGI FRIDAYS / Texas Roadhouse / 莫凡彼 / Woosa / Sarabeth's / LADY M / FLIPPER'S）",
            "brand": "美義早午餐與名店甜點",
            "tags": ["買一送一", "免消費即抽", "壽星好康", "熱門好康"],
            "promo_group": "restaurant",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "【貳樓 Second Floor／莫凡彼 Mövenpick】會員享壽星免費甜點或飲品優惠；【金色三麥／布娜飛比利時啤酒餐廳】當日壽星送 6 吋蛋糕／精釀啤酒招待；【TGI FRIDAYS／Texas Roadhouse 德州鮮切牛排】開展餐飲會員免費領開胃菜／週五指定飲品買一送一；【Woosa洋食鬆餅屋／Sarabeth's／LADY M／FLIPPER'S】當月壽星優惠與聯名下午茶特惠！",
            "prizes": ["金色三麥當日壽星免費贈 6 吋蛋糕", "TGI FRIDAYS／Texas Roadhouse 會員免費贈菜＆週五買一送一", "貳樓／莫凡彼／Woosa／LADY M／FLIPPER'S 壽星與會員禮"],
            "imageUrl": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.secondfloorcafe.com/",
            "officialUrl": "https://www.lebledor.com/"
        },

        # --- 速食與披薩隱藏優惠碼專區（麥當勞、肯德基、必勝客、漢堡王、摩斯漢堡） ---
        {
            "id": "ext-bogo-fast-01",
            "title": "麥當勞 McDonald's・APP 天天轉盤刮刮樂抽「大薯 / 麥克鷄塊 / 冰炫風買一送一」・歡樂送專屬優惠",
            "brand": "麥當勞",
            "tags": ["買一送一", "免消費即抽", "熱門好康"],
            "promo_group": "fastfood",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "打開『麥當勞 APP』每天免費玩開運轉盤與刮刮樂，高機率現抽大薯買一送一、四塊麥克鷄塊買一送一、OREO 冰炫風買一送一券！歡樂送線上訂餐亦享專屬優惠代碼折扣！",
            "prizes": ["大薯買一送一神券", "四塊麥克鷄塊買一送一券", "OREO 冰炫風買一送一券"],
            "imageUrl": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mcdonalds.com.tw/",
            "officialUrl": "https://www.mcdonalds.com.tw/"
        },
        {
            "id": "ext-bogo-103",
            "title": "肯德基 KFC 隱藏優惠代碼專區・神券【40565 / 40451 / 40531】咔啦脆雞+原味蛋撻現省120元",
            "brand": "肯德基",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "fastfood",
            "coupon_codes": [
                {"code": "40565", "desc": "咔啦脆雞×2 + 原味蛋撻×2 + 無糖綠茶 $149"},
                {"code": "40451", "desc": "個人重量級獨享餐 半價特惠組"},
                {"code": "40531", "desc": "咔啦雞腿堡 + 原味蛋撻 + 小薯 + 飲品超值組"}
            ],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "於肯德基自助點餐機或官方線上點餐輸入隱藏優惠代碼【40565】享咔啦脆雞x2+原味蛋撻x2+飲品優惠價 149 元；輸入【40451】享個人重量級獨享餐半價特惠；輸入【40531】享漢堡蛋撻超值套餐！",
            "prizes": ["咔啦脆雞+蛋撻超殺神券特惠", "點心盒買一送一優惠碼", "原味蛋撻禮盒加價購優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1626082927389-6cd097cdc6ec?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kfcclub.com.tw/Coupon",
            "officialUrl": "https://www.kfcclub.com.tw/"
        },
        {
            "id": "ext-bogo-fast-pizzahut",
            "title": "必勝客 Pizza Hut 隱藏優惠代碼・神券【24405 / 24416 / 14338】外帶買大送大＆個人比薩超值組",
            "brand": "必勝客",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "fastfood",
            "coupon_codes": [
                {"code": "24405", "desc": "外帶 1 個小比薩 + 副食/飲品 超值特惠"},
                {"code": "24416", "desc": "個人獨享比薩 + BBQ烤雞/薯金幣 組合優惠"},
                {"code": "14338", "desc": "外帶買大送大 + 1.25L 大可樂超值聚餐組"}
            ],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "至必勝客官方訂餐網站「優惠券專區」或 PK 雙饗卡 APP 輸入 5 碼隱藏優惠代碼，即可直接套用外帶買大送大、小比薩加副食特價或個人獨享比薩超殺組合價！",
            "prizes": ["外帶比薩買大送大優惠", "個人比薩+副食超值神券", "聚餐大比薩特價優惠代碼"],
            "imageUrl": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.pizzahut.com.tw/promotions/",
            "officialUrl": "https://www.pizzahut.com.tw/"
        },
        {
            "id": "ext-bogo-fast-02",
            "title": "摩斯漢堡 MOS Burger・MOS Order APP 專屬折價券・摩斯冰紅茶買一送一與元氣早餐第2套半價",
            "brand": "摩斯漢堡",
            "tags": ["買一送一", "熱門好康"],
            "promo_group": "fastfood",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載『MOS Order』APP 免費會員，每週點擊『安心取溫馨送/專屬優惠券』專區，即可臨櫃或手機點餐兌換大杯摩斯冰紅茶買一送一、摩斯蒟蒻禮盒買一送一、元氣早餐第 2 套半價！",
            "prizes": ["摩斯招牌大杯冰紅茶買一送一", "蒟蒻禮盒買一送一優惠券", "人氣漢堡個人獨享餐現折券"],
            "imageUrl": "https://images.unsplash.com/photo-1586190848861-99aa4a171e90?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mos.com.tw/",
            "officialUrl": "https://www.mos.com.tw/"
        },
        {
            "id": "ext-bogo-105",
            "title": "漢堡王 Burger King 官網優惠券專區・小華堡/經典脆雞堡/大薯買一送一",
            "brand": "漢堡王",
            "tags": ["買一送一"],
            "promo_group": "fastfood",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "全台漢堡王門市臨櫃出示手機優惠券畫面，或官網外帶預約「優惠券專區」點選/輸入優惠碼，即享小華堡買一送一、經典脆雞堡買一送一、大份薯條與洋蔥圈買一送一！",
            "prizes": ["小華堡買一送一", "黃金脆雞堡買一送一", "大份美式薯條買一送一"],
            "imageUrl": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.burgerking.com.tw/category/4",
            "officialUrl": "https://www.burgerking.com.tw/"
        },

        # --- 全聯 / 好市多 / 量販超市每週特價專區 ---
        {
            "id": "ext-supermarket-pxmart",
            "title": f"全聯福利中心 {today.month}月每週五六日限定・生鮮蔬果/日用品買一送一＆全支付回饋",
            "brand": "全聯福利中心",
            "tags": ["買一送一", "每週特價", "熱門好康"],
            "promo_group": "supermarket",
            "time": f"即日起 ~ {month_end_str} (每週五六日更新)",
            "deadline": month_end_str,
            "qualification": "全聯福利中心每週定期推出『買一送一』日用品、衛生紙、洗衣精與生鮮蔬果特價（每週五六日推出週末加碼）；使用 PX Pay 或全支付綁定指定銀行信用卡單筆滿額再享最高 8%～10% 福利點回饋！",
            "prizes": ["全聯指定商品買一送一", "週末生鮮/日用品限時下殺", "全支付/PX Pay 滿額福利點回饋"],
            "imageUrl": "https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.pxmart.com.tw/#/activity-list",
            "officialUrl": "https://www.pxmart.com.tw/"
        },
        {
            "id": "ext-supermarket-costco",
            "title": f"好市多 Costco {today.month}月會員護照＆線上購物特價・黑鑽卡回饋與限時折價清單",
            "brand": "好市多 Costco",
            "tags": ["每週特價", "熱門好康"],
            "promo_group": "supermarket",
            "time": f"即日起 ~ {month_end_str} (每週一/雙週更新)",
            "deadline": month_end_str,
            "qualification": "好市多 Costco 每週更新賣場特價與線上購物獨家折扣（含鮮乳、牛肉、冷凍食品、保健品與家電現折數百至數千元）；持富邦 Costco 聯名卡與黑鑽卡消費最高享 3% 回饋！",
            "prizes": ["賣場當期會員護照特價商品", "Costco 線上購物現折優惠", "黑鑽卡+聯名卡最高 3% 回饋"],
            "imageUrl": "https://images.unsplash.com/photo-1604719312566-8912e9227c6a?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.costco.com.tw/c/Special-Offers",
            "officialUrl": "https://www.costco.com.tw/"
        },
        {
            "id": "ext-supermarket-carrefour",
            "title": f"家樂福 / 大潤發 / 愛買 {today.month}月量販DM特價・會員日滿額9折＆日用品買一送一",
            "brand": "家樂福 / 大潤發",
            "tags": ["買一送一", "每週特價", "熱門好康"],
            "promo_group": "supermarket",
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "家樂福每週線上DM特價、週末量販店會員滿額享9折現金折價券；大潤發與愛買每週推出生鮮、清潔用品與泡麵零食買一送一，家樂福線上購物輸入首購/滿額折扣碼再省一筆！",
            "prizes": ["量販週末滿額 9 折現金券", "人氣日用品/零食買一送一", "家樂福線上購物專屬折扣"],
            "imageUrl": "https://images.unsplash.com/photo-1578916171728-46686eac8d58?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.carrefour.com.tw/",
            "officialUrl": "https://www.carrefour.com.tw/"
        },
        {
            "id": "ext-supermarket-cvs",
            "title": f"7-11 康康五 / 全家康康五 / 萊爾富・每週五六日超商冰品飲料零食買一送一",
            "brand": "7-11 / 全家",
            "tags": ["買一送一", "每週特價", "熱門好康"],
            "promo_group": "supermarket",
            "time": f"即日起 ~ {month_end_str} (每週五六日)",
            "deadline": month_end_str,
            "qualification": "7-ELEVEN『超值五六日』與全家便利商店『康康五』每週五至週日準時開跑！包含霜淇淋、思樂冰、咖啡拿鐵、瓶裝飲料、泡麵與雪糕等人氣商品同品項買一送一或第二件半價！",
            "prizes": ["全家霜淇淋/Let's Café 買一送一", "7-11 指定飲品/冰品買一送一", "超商週末門市限定 5 折特價"],
            "imageUrl": "https://images.unsplash.com/photo-1556742049-0cfed4f6a45d?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.family.com.tw/Marketing/Integration/",
            "officialUrl": "https://www.7-11.com.tw/"
        },

        # --- 實體特賣會 / 廠拍 / 百貨 Outlet 清倉專區 ---
        {
            "id": "ext-outlet-mitsui",
            "title": f"MITSUI OUTLET PARK 三井 Outlet（林口/台中港/台南）{today.month}月品牌清倉＆檔期特賣",
            "brand": "三井 Outlet",
            "tags": ["特賣會/廠拍", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "三井 MITSUI OUTLET PARK 全台三館集結運動休閒、日系服飾、精品家電常態 3 折起，當月限定品牌快閃特賣與聯名卡滿額贈禮券請見官方活動行事曆。",
            "prizes": ["國際運動/精品品牌 3 折起", "指定專櫃滿額現抵優惠", "三井聯名卡免費停車與點數回饋"],
            "imageUrl": "https://images.unsplash.com/photo-1483985988635-767283728c4e?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mitsui-shopping-park.com.tw/mop/linkou/tw/index.html",
            "officialUrl": "https://www.mitsui-shopping-park.com.tw/"
        },
        {
            "id": "ext-outlet-gloria",
            "title": f"華泰名品城 GLORIA OUTLETS {today.month}月國際精品/運動鞋服清倉特賣 2 折起",
            "brand": "華泰名品城",
            "tags": ["特賣會/廠拍", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "桃園青埔高鐵站旁華泰名品城，全區 285+ 國際品牌天天 Outlet 折扣價 2 折起，每月不定期推出限時換季出清與品牌聯合廠拍。",
            "prizes": ["歐美日精品/鞋包 2 折起", "運動品牌零碼出清特惠", "會員專屬折上折優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1441986300917-64674bd600d8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.gloriaoutlets.com/chi/news/",
            "officialUrl": "https://www.gloriaoutlets.com/"
        },
        {
            "id": "ext-outlet-skm",
            "title": f"新光三越百貨 {today.month}月全館檔期活動＆品牌特賣會・線上 DM 優惠情報",
            "brand": "新光三越",
            "tags": ["特賣會/廠拍", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "新光三越全台分店每月舉辦專櫃服飾、家電、美妝與運動用品特賣會及文化館展售會，綁定 skm pay / 貴賓卡可同步參加點數抽獎與滿額折抵。",
            "prizes": ["各分店專櫃換季出清特賣", "家電/寢具聯合廠拍折扣", "skm points 扣點抽獎與兌換"],
            "imageUrl": "https://images.unsplash.com/photo-1555529669-e69e7aa0ba9a?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.skm.com.tw/Event/List",
            "officialUrl": "https://www.skm.com.tw/"
        },
        {
            "id": "ext-outlet-sogo",
            "title": f"遠東 SOGO 百貨 {today.month}月線上 DM ＆ 換季清倉特賣會／會員來店禮",
            "brand": "遠東 SOGO",
            "tags": ["特賣會/廠拍", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "遠東 SOGO 忠孝/復興/敦化/天母/中壢/新竹/高雄各館定期舉行男裝、女裝、童裝、運動與家電特賣會，HAPPY GO 會員消費享卡友來店禮與滿額贈券。",
            "prizes": ["百貨各館會館特賣出清", "運動鞋服/家電福利品特價", "HAPPY GO 卡友專屬來店禮"],
            "imageUrl": "https://images.unsplash.com/photo-1519567241046-7f570eee3ce6?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.sogo.com.tw/",
            "officialUrl": "https://www.sogo.com.tw/"
        },

        # --- 人氣韓式炸雞連鎖專區（bb.q CHICKEN、起家雞） ---
        {
            "id": "ext-bogo-korean-01",
            "title": "bb.q CHICKEN 韓式炸雞・官方專屬優惠券・外帶全雞免費送「炸年糕與韓式醃蘿蔔」、指定韓式副食買一送一",
            "brand": "bb.q CHICKEN",
            "tags": ["買一送一", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "出示官方優惠券畫面或加入『享聚卡』會員，外帶點購經典去骨/半半炸雞，免費加碼贈送人氣炸年糕乙份，韓式醃蘿蔔無限量免費續加，指定韓式氣泡飲同品項買一送一！",
            "prizes": ["外帶經典炸雞免費送香酥炸年糕", "韓式氣泡飲買一送一券", "會員專屬現折 50 元優惠券"],
            "imageUrl": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://bbqchicken.com.tw/",
            "officialUrl": "https://bbqchicken.com.tw/"
        },
        {
            "id": "ext-bogo-korean-02",
            "title": "起家雞 Cheogajip 韓式炸雞・品牌好康優惠券・外帶招牌去骨炸雞送經典配料，每月 7 號吃起家雞享專屬折價神券",
            "brand": "起家雞",
            "tags": ["買一送一", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入起家雞官方 LINE 會員領取當月折價神券，門市外帶全雞或去骨炸雞，免費贈送招牌地瓜條或炸年糕乙份，每月 7 號吃起家雞再享整筆訂單滿額折抵優惠！",
            "prizes": ["招牌炸年糕/地瓜條免費贈送券", "起家雞全單滿額折價券", "韓式特調飲品買一送一"],
            "imageUrl": "https://images.unsplash.com/photo-1626082927389-6cd097cdc6ec?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.cheogajip.com.tw/",
            "officialUrl": "https://www.cheogajip.com.tw/"
        },

        # --- 知名日式丼飯連鎖專區（吉野家、松屋、すき家） ---
        {
            "id": "ext-bogo-donburi-01",
            "title": "台灣吉野家 Yoshinoya・月度數位優惠神券・牛丼雙寶套餐現折 35 元、茶碗蒸與招牌檸檬紅茶買一送一",
            "brand": "吉野家",
            "tags": ["買一送一", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "結帳時出示台灣吉野家官方數位優惠券，即享招牌中碗牛丼套餐現省 35 元；點購指定定食享單點茶碗蒸、檸檬紅茶同品項買一送一特惠！",
            "prizes": ["招牌牛丼套餐現折神券", "茶碗蒸買一送一優惠券", "檸檬紅茶同品項買一送一"],
            "imageUrl": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.yoshinoya.com.tw/",
            "officialUrl": "https://www.yoshinoya.com.tw/"
        },
        {
            "id": "ext-bogo-donburi-02",
            "title": "台灣松屋 Matsuya・人氣牛肉飯專屬折價券・點購主餐免費升級大盛碗、蔥香半熟蛋定食現折 20 元",
            "brand": "台灣松屋",
            "tags": ["買一送一", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "加入台灣松屋官方 LINE 好友，每月自動推播專屬折價神券！至全台松屋門市點購牛肉飯或燒肉定食，出示手機畫面即可免費升級大碗（大盛）或贈送半熟蛋/蔥花配料券！",
            "prizes": ["主餐免費升級大盛碗優惠券", "特製燒肉定食現折 20 元券", "半熟蛋配料免費兌換券"],
            "imageUrl": "https://images.unsplash.com/photo-1607301405390-d831c242f59b?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.matsuya-foods.com.tw/",
            "officialUrl": "https://www.matsuya-foods.com.tw/"
        },
        {
            "id": "ext-bogo-donburi-03",
            "title": "すき家 SUKIYA 台灣・官方限定優惠專區・牛丼中碗青菜可樂餅超值特惠套餐、外帶線上點餐現折優惠券",
            "brand": "すき家",
            "tags": ["買一送一", "熱門好康"],
            "time": f"即日起 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "於全台 SUKIYA 門市點餐出示官方優惠或使用線上外帶系統，享人氣牛丼搭配青菜可樂餅超殺組合價，期間限定鰻牛丼或咖哩新品現折 20 元專屬優惠碼！",
            "prizes": ["牛丼青菜套餐組合超殺優惠", "新品定食現折優惠券", "外帶滿額折抵券"],
            "imageUrl": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.sukiya-jp.com.tw/",
            "officialUrl": "https://www.sukiya-jp.com.tw/"
        },

        # === 3. 當月「壽星免費好康指南」（各大遊樂園門票免費/半價與連鎖餐飲慶生盛宴） ===
        # --- 連鎖餐飲龍頭 ---
        {
            "id": "ext-bday-101",
            "title": f"王品集團當月壽星專屬禮遇・下載王品瘋美食 App 領四大品牌同行五折與免費生日主餐甜點",
            "brand": "王品集團",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "免費下載『王品瘋美食』App 註冊會員，於生日當月即可獲得全品牌生日禮券包（包含王品牛排贈私房法式甜點/私房菜、西堤牛排當月單客單人套餐66折、聚日式鍋物富士肉肉山免費升級、原燒海鮮招待等）。",
            "prizes": ["王品牛排私房菜生日招待", "西堤套餐單客半價折價券", "夏慕尼主廚招待精緻生日甜點"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.wowprime.com/",
            "officialUrl": "https://www.wowprime.com/"
        },
        {
            "id": "ext-bday-102",
            "title": f"饗賓集團饗食天堂 / 饗饗・當月壽星會員享精緻生乳捲生日蛋糕免費送與 95 折抵用券",
            "brand": "饗食天堂",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "加入『iEAT饗愛吃』App 免費會員，生日當月即可領取專屬生日禮券（饗食天堂、小福利、開飯川食堂），用餐出示會員再獲官方特製當季生乳蛋糕整份免費送！",
            "prizes": ["特製整份精緻生日蛋糕免費送", "饗食天堂 95 折消費折抵券", "iEAT 愛吃點數雙倍累積"],
            "imageUrl": "https://images.unsplash.com/photo-1535141192574-5d4897c13136?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.eatogether.com.tw/",
            "officialUrl": "https://www.feastogether.com.tw/"
        },
        {
            "id": "ext-bday-dine-01",
            "title": f"漢來美食（漢來海港自助餐廳）・壽星專屬平日 7 折 / 假日 85 折大口爽嗑頂級生蠔海鮮吃到飽",
            "brand": "漢來海港",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "下載『來美食 APP』並完成會員註冊，生日當月自動發放漢來海港壽星生日折扣券（平日享 7 折、假日享 85 折優惠，同行親友享全台最受歡迎海鮮Buffet）！",
            "prizes": ["漢來海港平日 7 折吃到飽優惠券", "假日 85 折優惠券", "來美食全品牌生日折抵金"],
            "imageUrl": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.hilai-foods.com/",
            "officialUrl": "https://www.hilai-foods.com/"
        },
        {
            "id": "ext-bday-dine-02",
            "title": f"金色三麥 SUNMAI・當日壽星提前預訂免費招待「6吋精緻生日蛋糕」整顆帶回家！",
            "brand": "金色三麥",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "加入金色三麥官方會員，於生日當天或當月預約到店慶生（需提前 3 天預訂並告知有壽星），金色三麥直接免費贈送主廚特製「6吋精緻生日蛋糕」乙整顆！",
            "prizes": ["6吋精緻生日蛋糕整顆免費送", "壽星專屬慶生互動舉牌活動", "會員生日禮抵用金"],
            "imageUrl": "https://images.unsplash.com/photo-1530103862676-de8c9debad1d?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.lebledor.com/",
            "officialUrl": "https://www.lebledor.com/"
        },
        {
            "id": "ext-bday-dine-03",
            "title": f"薄多義 Bite 2 Eat・傳奇「幾歲生日送幾隻炸雞翅」壽星派對狂歡狂嗑炸雞翅山",
            "brand": "薄多義",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "加入薄多義會員，於慶生日前完成官方預約（需至少4人同行），當日壽星幾歲就免費送幾隻香酥炸雞翅（炸雞翅山無上限）！",
            "prizes": ["幾歲生日免費送幾隻炸雞翅（無上限）", "壽星專屬慶生立牌拍照服務", "義式餐點折價券"],
            "imageUrl": "https://images.unsplash.com/photo-1567620832903-9fc6debc209f?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.bite2eatpizza.com/",
            "officialUrl": "https://www.bite2eatpizza.com/"
        },
        {
            "id": "ext-bday-dine-04",
            "title": f"千葉火鍋 / 享千葉・VIP 壽星狂享 5 折半價吃到飽！一般壽星憑身分證享 75 折超值特惠",
            "brand": "千葉火鍋",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "持享味卡會員當月壽星本人享 5 折（半價吃到飽！）；非會員出示身分證亦享當月 75 折~85 折專屬慶生特惠，無限量享用豐富火鍋料、現切肉品與甜點Buffet。",
            "prizes": ["VIP 壽星 5 折半價吃到飽", "一般壽星 75 折優惠", "壽星專屬哈根達斯冰淇淋加碼"],
            "imageUrl": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.chien-yen.com.tw/",
            "officialUrl": "https://www.chien-yen.com.tw/"
        },
        {
            "id": "ext-bday-dine-05",
            "title": f"乾杯集團（乾杯燒肉居酒屋 / 老乾杯）・壽星免費招待超人氣「燒肉蛋糕」或頂級澳洲和牛",
            "brand": "乾杯燒肉",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "加入『KANPAI GO CLUB』官方會員，生日當月至全台乾杯燒肉居酒屋或老乾杯用餐，出示 APP 會員即免費獲贈超人氣「特製燒肉蛋糕」乙份或壽星專屬頂級和牛料理招待！",
            "prizes": ["特製燒肉蛋糕乙份免費招待", "頂級澳洲和牛生日兌換券", "會員點數加倍送"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kanpai.com.tw/",
            "officialUrl": "https://www.kanpai.com.tw/"
        },
        {
            "id": "ext-bday-dine-06",
            "title": f"海底撈火鍋・會員當月壽星專屬生日禮券折抵、生日限定果盤與慶生燈牌驚喜嗨唱",
            "brand": "海底撈火鍋",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "註冊海底撈會員，生日當月登入海底撈 APP 即送專屬生日折價抵用券；用餐時告知店員，現場免費贈送精緻水果拼盤、慶生燈牌與川劇變臉慶祝服務！",
            "prizes": ["海底撈專屬生日抵用金", "主廚特製壽星水果拼盤免費贈", "全場慶生嗨歌與慶生紀念小禮物"],
            "imageUrl": "https://images.unsplash.com/photo-1563245372-f21724e3856d?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.haidilao.com/",
            "officialUrl": "https://www.haidilao.com/"
        },

        # --- 全台各大主題遊樂園 ---
        {
            "id": "ext-bday-103",
            "title": "六福村主題遊樂園・當日壽星本人免費入園！當月壽星享半價 599 元暢玩整天",
            "brand": "六福村",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "生日當天憑身分證或健保卡臨櫃購票，壽星本人享門票 0 元完全免費入園！同行親友享特惠 750 元；若為當月壽星本人亦享半價 599 元超值優惠。",
            "prizes": ["當日壽星 0 元全日入園免費門票", "當月壽星半價 599 元入園特惠", "園區餐飲抵用券"],
            "imageUrl": "https://images.unsplash.com/photo-1513889961551-628c1e5e2ee9?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.leofoovillage.com.tw/",
            "officialUrl": "https://www.leofoovillage.com.tw/"
        },
        {
            "id": "ext-bday-park-01",
            "title": "義大遊樂世界・「當日壽星免費入園！」全台唯一希臘情境主題樂園 0 元暢玩，當月壽星再享超殺優惠價",
            "brand": "義大遊樂世界",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "憑身分證或健保卡臨櫃購票，當日壽星本人 0 元免費入園（需搭配 1 名購全票者），當月壽星本人亦享超低門票特惠與義大摩天輪免費搭乘！",
            "prizes": ["當日壽星 0 元免費入園", "當月壽星超值門票折抵", "摩天輪免費搭乘"],
            "imageUrl": "https://images.unsplash.com/photo-1508873696983-2df5293cb325?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.edathemepark.com.tw/",
            "officialUrl": "https://www.edathemepark.com.tw/"
        },
        {
            "id": "ext-bday-park-02",
            "title": "劍湖山世界・當月壽星超殺專屬優惠 399 元（原價 999 現省 600 元）暢玩摩天樂園與驚險設施",
            "brand": "劍湖山世界",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "憑中華民國身分證臨櫃購票，當月壽星門票享破盤價 399 元（原價 999 元，現省 600 元！），當日壽星更享驚喜破盤特惠！",
            "prizes": ["當月壽星門票 399 元特惠（現省600元）", "園區餐飲優惠折價券", "園區設施快速通關禮遇"],
            "imageUrl": "https://images.unsplash.com/photo-1576085898323-218337e3e43c?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.janfusun.com.tw/",
            "officialUrl": "https://www.janfusun.com.tw/"
        },
        {
            "id": "ext-bday-park-03",
            "title": "麗寶樂園渡假區・探索世界 / 馬拉灣當月壽星 450 元超值入園，再送專屬慶生摩天輪體驗",
            "brand": "麗寶樂園",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "憑身分證臨櫃購票，當月壽星暢玩探索世界或馬拉灣水樂園只要 450 元（原價 899 元），天空之夢摩天輪亦享壽星特惠價！",
            "prizes": ["探索世界/馬拉灣當月壽星 450 元入園", "天空之夢摩天輪 150 元特惠搭乘", "壽星專屬慶生貼紙與禮物"],
            "imageUrl": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.lihpaoresort.com/",
            "officialUrl": "https://www.lihpaoresort.com/"
        },
        {
            "id": "ext-bday-park-04",
            "title": "遠雄海洋公園・當月壽星花蓮太平洋遊樂狂歡！壽星專屬優惠入園再贈海洋慶生大禮包",
            "brand": "遠雄海洋公園",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "出示身分證件，當月壽星享門票特惠 590 元（原價 990 元），入園服務台加碼贈送壽星專屬海洋徽章與餐飲商品抵用券。",
            "prizes": ["當月壽星門票現折 400 元", "壽星海洋專屬紀念徽章", "園區餐飲商品抵用券"],
            "imageUrl": "https://images.unsplash.com/photo-1544551763-46a013bb70d5?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.farglory-oceanpark.com.tw/",
            "officialUrl": "https://www.farglory-oceanpark.com.tw/"
        },
        {
            "id": "ext-bday-104",
            "title": "國賓影城金鑽會員・當月壽星享「免費電影票乙張」與壽星爆米花可樂組免費兌換",
            "brand": "國賓影城",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "國賓影城會員於生日當月可至全台國賓影城臨櫃或官網會員專區領取『生日專屬免費電影票 1 張』，並可同步領取中份爆米花與可樂免費兌換券。",
            "prizes": ["當月免費電影票 1 張", "免費爆米花與中杯可樂兌換券", "生日月份電影票續購 200 元優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ambassador.com.tw/",
            "officialUrl": "https://www.ambassador.com.tw/"
        },
        # --- 擴充官方查證壽星優惠：飯店Buffet、連鎖餐飲、咖啡甜點、美妝生活、KTV娛樂與樂園 ---
        {
            "id": "ext-bday-buffet-01",
            "title": "台北君悅酒店・凱菲屋／彩日本料理・當月壽星「4人同行壽星本人免費」",
            "brand": "台北君悅凱菲屋",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "生日當月預訂台北君悅酒店凱菲屋或彩日本料理（午/晚/下午茶），每桌 4 位成人同行，壽星本人即享免餐費招待（僅需負擔原價 10% 服務費，需出示有效身分證件，特殊節日除外）。",
            "prizes": ["4人同行當月壽星本人免費", "飯店五星頂級 Buffet 慶生"],
            "imageUrl": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.hyatt.com/",
            "officialUrl": "https://www.hyatt.com/"
        },
        {
            "id": "ext-bday-buffet-02",
            "title": "豐FOOD 海陸百匯（大直典華）・4人同行壽星「平日1人免費／假日1人半價」",
            "brand": "豐FOOD海陸百匯",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "提前加入典華會員系統（Ocard）領取生日優惠券，當月壽星揪滿 4 人同行，平日享 1 人免費、假日享 1 人半價（皆以價低者計，需加原價 10% 服務費）。",
            "prizes": ["4人同行平日1人免費", "4人同行假日1人半價"],
            "imageUrl": "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ffood.tw/",
            "officialUrl": "https://www.ffood.tw/"
        },
        {
            "id": "ext-bday-buffet-03",
            "title": "欣葉日本料理・當月壽星內用出示證件贈「日本進口扭蛋生日禮」乙份",
            "brand": "欣葉日本料理",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "當月壽星至全台欣葉日本料理各分店內用消費，出示附照片之有效身分證件，即可免費獲得日本進口扭蛋生日禮乙份。",
            "prizes": ["當月壽星贈日本進口扭蛋生日禮"],
            "imageUrl": "https://images.unsplash.com/photo-1553621042-f6e147245754?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.shinyeh.com.tw/",
            "officialUrl": "https://www.shinyeh.com.tw/"
        },
        {
            "id": "ext-bday-dine-07",
            "title": "貳樓餐廳 Second Floor・免費註冊會員內用贈生日蛋糕！鬥陣/換帖享全桌 85 折～8 折",
            "brand": "貳樓餐廳",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "加入貳樓官方會員，生日當月內用出示會員券與證件即免費贈送精緻生日蛋糕（附小蠟燭與盤飾）；鬥陣會員另享全桌 85 折、換帖會員享全桌 8 折！",
            "prizes": ["壽星免費招待生日蛋糕乙份", "鬥陣/換帖會員全桌 85折～8折"],
            "imageUrl": "https://images.unsplash.com/photo-1551183053-bf91a1d81141?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.secondfloorcafe.com/",
            "officialUrl": "https://www.secondfloorcafe.com/"
        },
        {
            "id": "ext-bday-dine-08",
            "title": "TGI FRIDAYS 星期五美式餐廳・提前訂位免費招待慶生甜點＋LINE 會員滿額贈雙拼",
            "brand": "TGI FRIDAYS",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "當月壽星提前訂位並註明慶生，現場出示證件免費招待特製慶生甜點；加入開展餐飲集團 LINE 官方會員，生日前兩週另發送滿額贈餐點生日禮券！",
            "prizes": ["現場免費招待特製慶生甜點", "LINE會員生日滿額贈雙拼券"],
            "imageUrl": "https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.tgifridays.com.tw/",
            "officialUrl": "https://www.tgifridays.com.tw/"
        },
        {
            "id": "ext-bday-dine-09",
            "title": "21世紀風味館 21PLUS・當月壽星憑證享「生日烤雞／炸烤分享餐」約 7 折超值優惠",
            "brand": "21世紀風味館",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "當月壽星於點餐時主動出示附出生月份之有效身分證件，即可以約 7 折特惠價購買壽星專屬香草烤雞／炸烤分享餐（含烤雞、炸雞、紫玉Q藷與飲品，依當期門市公告為主）。",
            "prizes": ["當月壽星烤雞分享餐特惠約7折"],
            "imageUrl": "https://images.unsplash.com/photo-1562967914-608f82629710?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.pec21c.com.tw/",
            "officialUrl": "https://www.pec21c.com.tw/"
        },
        {
            "id": "ext-bday-dine-10",
            "title": "必勝客／肯德基 PK雙饗卡 APP・生日前夕自動發放 100 元生日禮金（滿 79 元即可折）",
            "brand": "必勝客/肯德基",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "提前免費註冊「PK雙饗卡 APP」會員並填寫生日資料，生日前夕自動發送 100 元生日禮金（必勝客 50 元＋肯德基 50 元各乙張，單筆消費滿 79 元即可現折！）。",
            "prizes": ["必勝客 50 元生日折抵金", "肯德基 50 元生日折抵金"],
            "imageUrl": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.pizzahut.com.tw/",
            "officialUrl": "https://www.pkcard.com.tw/"
        },
        {
            "id": "ext-bday-dine-11",
            "title": "摩斯漢堡 MOS Burger・MOS Order 二代卡會員領生日大杯紅茶買一送一＆套餐禮券",
            "brand": "摩斯漢堡",
            "tags": ["買一送一", "壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "下載 MOS Order APP 並註冊成為 MOS CARD 二代卡會員，生日當天起算 60 天內可用系統自動派送的經典大杯冰紅茶買一送一及早餐套餐優惠券！",
            "prizes": ["大杯冰紅茶買一送一生日券", "指定早餐套餐優惠券（60天效期）"],
            "imageUrl": "https://images.unsplash.com/photo-1550547660-d9450f859349?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mos.com.tw/",
            "officialUrl": "https://www.mos.com.tw/"
        },
        {
            "id": "ext-bday-cafe-01",
            "title": "星巴克 Starbucks 星禮程・綠/金星級會員當月消費贈切片蛋糕乙片＋指定商品 85 折",
            "brand": "星巴克",
            "tags": ["買一送一", "壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "提前成為星巴克星禮程「綠星級」或「金星級」會員，生日當月至門市消費中杯以上飲料即免費獲贈切片蛋糕乙片，另享指定商品 85 折乙次及行動預點好友分享買一送一回饋！",
            "prizes": ["生日當月免費獲贈切片蛋糕乙片", "指定商品 85 折優惠乙次", "APP 行動預點買一送一回饋"],
            "imageUrl": "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.starbucks.com.tw/",
            "officialUrl": "https://www.starbucks.com.tw/"
        },
        {
            "id": "ext-bday-cafe-02",
            "title": "莫凡彼 Mövenpick Café・APP 會員當月 1 號自動發送「壽星限定生日點心盤」",
            "brand": "莫凡彼",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "生日前下載莫凡彼餐飲集團 APP 並完成會員資料填寫，生日當月 1 號系統自動推播壽星限定生日點心盤／冰淇淋盤餐兌換券（依 APP 券面使用門檻為主）。",
            "prizes": ["壽星限定生日點心盤／冰淇淋甜點"],
            "imageUrl": "https://images.unsplash.com/photo-1563805042-7684c019e1cb?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.mvp-icecream.com.tw/",
            "officialUrl": "https://www.mvp-icecream.com.tw/"
        },
        {
            "id": "ext-bday-cafe-03",
            "title": "亞尼克 Yannick・免費官網會員每月 25 日發送次月壽星「全館 9 折生日優惠券」",
            "brand": "亞尼克",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "免費加入亞尼克官網會員並填妥生日，官方固定於每月 25 日派發次月壽星專屬「9 折優惠券」，可於生日當月官網選購生乳捲或生日蛋糕結帳折抵！",
            "prizes": ["亞尼克官網壽星會員 9 折券"],
            "imageUrl": "https://images.unsplash.com/photo-1535141192574-5d4897c13136?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.yannick.com.tw/",
            "officialUrl": "https://www.yannick.com.tw/"
        },
        {
            "id": "ext-bday-cafe-04",
            "title": "天仁茗茶 / 喫茶趣 ToGo / CHAFFEE・APP 會員當月贈「同品項茶飲買一送一券」",
            "brand": "天仁茗茶",
            "tags": ["買一送一", "壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "下載天仁茗茶官方 APP 免費註冊綁定會員，生日當月帳戶內自動派發相同茶飲買一送一券（適用於喫茶趣 ToGo 或 CHAFFEE 門市），金綠卡會員另享茶具好禮兌換！",
            "prizes": ["相同茶飲買一送一壽星券", "金綠卡會員專屬品茗好禮"],
            "imageUrl": "https://images.unsplash.com/photo-1558857563-b371033873b8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.tenren.com.tw/",
            "officialUrl": "https://www.tenren.com.tw/"
        },
        {
            "id": "ext-bday-life-01",
            "title": "IKEA 宜家家居・宜家卡友當月瑞典餐廳「主餐第二道半價」＋滿 200 折 100 商品抵用券",
            "brand": "IKEA",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "免費加入 IKEA Family 宜家卡友（透過 LINE 官方帳號或 IKEA 台灣 App 綁定手機），生日當月即可領取瑞典餐廳「主餐第二道半價」券及「消費滿 200 現折 100 元」商品抵用券！",
            "prizes": ["瑞典餐廳主餐第二道半價", "商品消費滿 200 折 100 元券"],
            "imageUrl": "https://images.unsplash.com/photo-1555041469-a586c61ea9bc?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ikea.com.tw/",
            "officialUrl": "https://www.ikea.com.tw/"
        },
        {
            "id": "ext-bday-life-02",
            "title": "MUJI 無印良品・MUJI passport APP 會員當月直接送「150 元生日抵用券」",
            "brand": "MUJI無印良品",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "提前下載並免費註冊「MUJI passport」APP，於會員資料填寫正確生日，生日當月即可收到 150 元生日抵用券，可於全台無印良品門市或官網購物折抵！",
            "prizes": ["150 元無印良品生日抵用券"],
            "imageUrl": "https://images.unsplash.com/photo-1441986300917-64674bd600d8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.muji.com/tw/",
            "officialUrl": "https://www.muji.com/tw/"
        },
        {
            "id": "ext-bday-life-03",
            "title": "POYA 寶雅・POYA APP 數位會員當月享「250 元生日禮金／專屬抵用券」",
            "brand": "寶雅POYA",
            "tags": ["免消費即抽", "壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "免費註冊 POYA 寶雅 APP 數位會員並完成生日綁定，當月壽星最高可領 250 元生日禮金／電子抵用券，直接匯入 APP 票券匣折抵美妝日用品消費！",
            "prizes": ["250 元寶雅 APP 生日禮金／折價券"],
            "imageUrl": "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.poya.com.tw/",
            "officialUrl": "https://www.poya.com.tw/"
        },
        {
            "id": "ext-bday-life-04",
            "title": "康是美 COSMED・uniopen 會員「生日當月 5 號」門市／網購點數最高 30 倍狂飆送",
            "brand": "康是美",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "綁定康是美／uniopen 會員生日資料，當月壽星於「生日當月 5 號」在康是美門市或 eShop 網購消費，最高可享 OPENPOINT 點數 30 倍送（基本1倍＋加贈29倍，消費上限1萬元）！",
            "prizes": ["生日當月5號 OPENPOINT 30倍送"],
            "imageUrl": "https://images.unsplash.com/photo-1556228720-195a672e8a03?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.cosmed.com.tw/",
            "officialUrl": "https://www.cosmed.com.tw/"
        },
        {
            "id": "ext-bday-life-05",
            "title": "屈臣氏 Watsons・寵i會員 APP 當月消費享生日點數加碼倍數送＋品牌禮券",
            "brand": "屈臣氏",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "綁定屈臣氏寵i會員 APP，壽星於生日當月消費即可享有專屬高額點數加碼回饋（依會員等級與當月檔期享最高 20～36 倍不等點數加碼），APP 電子錢包亦會派送品牌生日券。",
            "prizes": ["寵i點數高額倍數加碼回饋", "APP 專屬品牌生日折價券"],
            "imageUrl": "https://images.unsplash.com/photo-1512496015851-a90fb38ba796?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.watsons.com.tw/",
            "officialUrl": "https://www.watsons.com.tw/"
        },
        {
            "id": "ext-bday-life-06",
            "title": "誠品 Eslite・誠品人會員當月領書店滿額折百券、專櫃 85 折券與金卡專屬餐飲禮遇",
            "brand": "誠品",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "免費加入誠品人會員並登入誠品 APP，生日當月自動發送誠品書店滿額折價券及商場專櫃指定 85 折電子券；金卡以上會員另享誠品行旅或合作餐飲品牌壽星專屬招待。",
            "prizes": ["誠品書店滿額折抵券", "誠品生活指定專櫃 85 折券"],
            "imageUrl": "https://images.unsplash.com/photo-1507842217343-583bb7270b66?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://meet.eslite.com/",
            "officialUrl": "https://meet.eslite.com/"
        },
        {
            "id": "ext-bday-ktv-01",
            "title": "錢櫃 KTV・提前預約 Super 壽星日：PARTY 卡免費送美式炸點＋500 元 E 禮券",
            "brand": "錢櫃KTV",
            "tags": ["壽星好康", "熱門好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "當月壽星提前 2 小時預約錢櫃「Super 壽星日」包廂專案，持 PARTY 卡免費招待美式炸點乙份、消費後贈 500 元 E 禮券，滿 12 人以上更享免費包廂升等！",
            "prizes": ["PARTY卡免費贈美式炸點乙份", "消費贈 500 元 E 禮券", "滿12人免費包廂升等"],
            "imageUrl": "https://images.unsplash.com/photo-1516450360452-9312f5e86fc7?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.cashboxparty.com/",
            "officialUrl": "https://www.cashboxparty.com/"
        },
        {
            "id": "ext-bday-ktv-02",
            "title": "好樂迪 KTV・當月壽星／威力卡友提前預約享包廂折扣、歡唱券＆揪團包廂免費升等",
            "brand": "好樂迪KTV",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "當月壽星或威力卡會員提前預約好樂迪歡唱，搭配官方 APP 領取生日好康／歡唱折扣券，符合人數揪團條件（如滿10人）還可享免費包廂升等禮遇！",
            "prizes": ["好樂迪 APP 壽星歡唱／餐飲優惠券", "揪團符合人數免費升等大包廂"],
            "imageUrl": "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.holiday.com.tw/",
            "officialUrl": "https://www.holiday.com.tw/"
        },
        {
            "id": "ext-bday-cinema-02",
            "title": "威秀影城 MUVIE CINEMAS MUCROWN・當月壽星購單人套票贈「專屬甜點＋拍立得生日卡」",
            "brand": "威秀影城",
            "tags": ["壽星好康"],
            "time": f"當月壽星專屬 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "當月壽星至台北松仁威秀 MUVIE CINEMAS MUCROWN 頂級影廳購買單人套票觀影並用餐，出示證件即可加碼獲得壽星專屬甜點＋紀念拍立得生日卡乙份！",
            "prizes": ["MUCROWN 壽星專屬甜點", "紀念拍立得生日卡乙張"],
            "imageUrl": "https://images.unsplash.com/photo-1517604931442-7e0c8ed2963c?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.vscinemas.com.tw/",
            "officialUrl": "https://www.vscinemas.com.tw/"
        },
        {
            "id": "ext-bday-park-05",
            "title": "小人國主題樂園（桃園龍潭）・當月壽星憑證送 100 元餐飲券＋DIY 好禮，當日加送合影券",
            "brand": "小人國",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "當月壽星憑本人有效身分證件正本至小人國現場購票入園，即可領取 100 元餐飲商品券與龍龍 DIY 置物盒好禮；若為生日當日入園更加碼贈送專屬合影券！",
            "prizes": ["100 元餐飲商品券免費送", "龍龍 DIY 專屬生日小禮", "當日壽星加送合影券"],
            "imageUrl": "https://images.unsplash.com/photo-1513889961551-628c1e5e2ee9?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.wow.com.tw/",
            "officialUrl": "https://www.wow.com.tw/"
        },
        {
            "id": "ext-bday-park-06",
            "title": "九族文化村（南投魚池）・當日壽星門票 500 元／當月 780 元，贈慶生禮＆套餐送可樂",
            "brand": "九族文化村",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "生日當天憑身分證件至九族文化村購票享 500 元壽星特惠（當月壽星享 780 元），入園再贈生日小禮、可參加頭目級慶生會，點購套餐加碼買套餐送可樂（最多4人同行適用）！",
            "prizes": ["當日壽星門票 500 元／當月 780 元", "專屬慶生小禮＋同行套餐送可樂"],
            "imageUrl": "https://images.unsplash.com/photo-1508873696983-2df5293cb325?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.nine.com.tw/",
            "officialUrl": "https://www.nine.com.tw/"
        },
        {
            "id": "ext-bday-park-07",
            "title": "頑皮世界野生動物園（台南學甲）・當月壽星本人＋同行 1 位親友同享門票 350 元優惠",
            "brand": "頑皮世界",
            "tags": ["壽星好康"],
            "time": f"即日起 ~ {year_end_str}",
            "deadline": year_end_str,
            "qualification": "年滿 6 歲（含）以上之當月壽星本人出示身分證或健保卡正本現場購票，享壽星特惠價 350 元，且同行 1 位親友亦可同享 350 元優惠價（農曆春節等特殊連假除外）。",
            "prizes": ["當月壽星門票 350 元特惠", "同行 1 位親友同享 350 元優惠"],
            "imageUrl": "https://images.unsplash.com/photo-1534567153574-2b12153a87f0?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.wanpiworldzoo.com.tw/",
            "officialUrl": "https://www.wanpiworldzoo.com.tw/"
        },

        # === 4. 正版限免遊戲（Steam、GOG、Epic Games、iOS 蘋果手遊、Android 安卓手遊） ===
        # --- PC 電腦平台（Steam、GOG、Epic Games） ---
        {
            "id": "ext-game-101",
            "title": "Epic Games Store 每週限時免費正版 PC 遊戲・本週精選大作 0 元永久入庫領取",
            "brand": "Epic Games",
            "tags": ["限免遊戲", "免消費即抽", "熱門好康"],
            "time": f"每週四晚上 23:00 換檔更新 (本期至 {this_thursday_str})",
            "deadline": this_thursday_str,
            "qualification": "登入 Epic Games 官方網站或客戶端，進入本週免費遊戲專區，點擊『獲取』即可 0 元永久購買並納入個人遊戲收藏庫，永久免費下載遊玩！",
            "prizes": ["熱門正版 PC 遊戲大作 0 元永久領", "典藏版 DLC 擴充包免費加贈"],
            "imageUrl": "https://images.unsplash.com/photo-1538481199705-c710c4e965fc?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://store.epicgames.com/zh-Hant/free-games",
            "officialUrl": "https://store.epicgames.com/"
        },
        {
            "id": "ext-game-steam-01",
            "title": "Steam 平台限時免費「喜加一」・正版熱門名作 0 元永久領取入庫終身遊玩",
            "brand": "Steam",
            "tags": ["限免遊戲", "免消費即抽", "熱門好康"],
            "time": f"限時免費領取 (本期至 {(this_sunday + timedelta(days=1)).strftime('%Y/%m/%d')})",
            "deadline": (this_sunday + timedelta(days=1)).strftime('%Y/%m/%d'),
            "qualification": "活動期限內登入 Steam 官方帳號，進入特惠專區點擊『新增至帳戶』，即可 0 元完全免費獲得正版遊戲授權，終身保留於 Steam 收藏庫，並可獲得社群徽章與集換式卡片！",
            "prizes": ["正版 Steam 遊戲永久入庫", "官方集換式卡片掉落資格", "成就系統解鎖"],
            "imageUrl": "https://images.unsplash.com/photo-1612287232230-058b8efd8eb8?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://store.steampowered.com/genre/Free%20to%20Play/",
            "officialUrl": "https://store.steampowered.com/"
        },
        {
            "id": "ext-game-gog-01",
            "title": "GOG.com 經典正版 PC 遊戲無 DRM 限時免費大放送・免防拷一鍵入庫終身珍藏",
            "brand": "GOG.com",
            "tags": ["限免遊戲", "免消費即抽"],
            "time": f"即日起 ~ {(this_thursday + timedelta(days=7)).strftime('%Y/%m/%d')}",
            "deadline": (this_thursday + timedelta(days=7)).strftime('%Y/%m/%d'),
            "qualification": "知名無 DRM 數位平台 GOG 推出限免福利，登入帳號點擊領取，即可永久收藏無加密的正版遊戲完整離線安裝包、原聲帶與高畫質美術集！",
            "prizes": ["無 DRM 正版 PC 遊戲完整版", "數位版官方原聲帶與高畫質美術集", "免聯網離線安裝檔"],
            "imageUrl": "https://images.unsplash.com/photo-1550745165-9bc0b252726f?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.gog.com/#giveaway",
            "officialUrl": "https://www.gog.com/"
        },

        # --- 手機雙平台（Apple iOS、Android Google Play）限免專區 ---
        {
            "id": "ext-game-ios-01",
            "title": "蘋果 iOS App Store・本週特選付費手遊限時免費・原價 60~150 元正版 0 元永久下載",
            "brand": "Apple App Store",
            "tags": ["限免遊戲", "免消費即抽", "熱門好康"],
            "time": f"限時免費下載 (本期至 {(today + timedelta(days=6)).strftime('%Y/%m/%d')})",
            "deadline": (today + timedelta(days=6)).strftime('%Y/%m/%d'),
            "qualification": "使用 iPhone 或 iPad 打開 App Store，進入遊戲專區點擊『取得』，即可 0 元將原價付費的正版遊戲綁定至個人 Apple ID，即使換機也能終身永久免費重新下載！",
            "prizes": ["原價百元正版 iOS 手遊 0 元永久領", "無廣告乾淨完整版遊戲授權", "支援 iPhone/iPad 雲端存檔"],
            "imageUrl": "https://images.unsplash.com/photo-1550745165-9bc0b252726f?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.apple.com/tw/app-store/",
            "officialUrl": "https://www.apple.com/tw/app-store/"
        },
        {
            "id": "ext-game-android-01",
            "title": "Google Play 商店・本週特選付費 Android 手遊 0 元限免・原價 70~210 元正版手遊免破解直接入庫",
            "brand": "Google Play",
            "tags": ["限免遊戲", "免消費即抽", "熱門好康"],
            "time": f"限時免費下載 (本期至 {(today + timedelta(days=6)).strftime('%Y/%m/%d')})",
            "deadline": (today + timedelta(days=6)).strftime('%Y/%m/%d'),
            "qualification": "打開 Android 手機或平板上的 Google Play 商店，進入特惠專區點擊『安裝』，即可將原價付費的熱門 Android 遊戲 0 元永久繫結至個人的 Google 帳號，官方正版安全無毒！",
            "prizes": ["原價付費 Android 正版手遊 0 元永久入庫", "官方正版免破解安全授權", "支援 Google Play 遊戲成就"],
            "imageUrl": "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://play.google.com/store/apps/category/GAME",
            "officialUrl": "https://play.google.com/"
        },
        {
            "id": "ext-game-android-02",
            "title": "Google Play Points 會員福利・週週免費摸彩領手遊代金券與專屬熱門虛寶",
            "brand": "Google Play",
            "tags": ["限免遊戲", "免費領點"],
            "time": f"每週福利更新 (本期至 {month_end_str})",
            "deadline": month_end_str,
            "qualification": "Android 用戶免費加入 Google Play Points 會員，每週至『福利』專區點擊簽到，即可免費抽 Play 點數或兌換熱門手遊免費專屬禮包、無門檻現金折抵金！",
            "prizes": ["Play Points 免費點數天天領", "熱門手遊專屬免費虛寶禮包", "Play 商店無門檻現金折抵券"],
            "imageUrl": "https://images.unsplash.com/photo-1512436991641-6745cdb1723f?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://play.google.com/store/points",
            "officialUrl": "https://play.google.com/"
        },

        # === 5. LINE Points / 蝦幣 / 街口幣「每日免費賺點任務」 ===
        {
            "id": "ext-pts-101",
            "title": "LINE 官方「LINE POINTS 免費賺點任務」・每日免消費看短片/加好友即領免費點數（1點抵1元）",
            "brand": "LINE 台灣",
            "tags": ["免費領點", "免消費即抽"],
            "time": f"每日任務即時更新 (今日至 {tomorrow_str})",
            "deadline": tomorrow_str,
            "qualification": "打開手機 LINE App 點選『錢包』進入『LINE POINTS 賺點』專區，完成指定看短片、加入品牌官方帳號或瀏覽指定網頁任務，即可免消費直接入帳 1~5 點 LINE POINTS（1 點等同現金 1 元，超商結帳皆可折抵）！",
            "prizes": ["LINE POINTS 免費點數（1點折1元）", "超商折價條碼", "貼圖兌換金"],
            "imageUrl": "https://images.unsplash.com/photo-1563986768609-322da13575f3?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://points.line.me/",
            "officialUrl": "https://line.me/tw/"
        },
        {
            "id": "ext-pts-102",
            "title": "蝦皮購物 Shopee「每日免費簽到領蝦幣」・天天簽到與蝦皮果園免消費天天領折抵金",
            "brand": "蝦皮購物",
            "tags": ["免費領點", "免消費即抽"],
            "time": f"每日 00:00 換日更新 (本期至 {tomorrow_str})",
            "deadline": tomorrow_str,
            "qualification": "登入蝦皮購物 App 進入『蝦幣獎勵』天天打卡簽到，連續簽到獎勵加倍！搭配蝦皮消消樂與蝦皮果園種樹浇水，免花一毛錢就能天天累積蝦幣折抵全站購物！",
            "prizes": ["全站通用蝦幣現折金", "免運優惠券（不限金額）", "指定店家 85 折優惠券"],
            "imageUrl": "https://images.unsplash.com/photo-1556742049-0a67e5572293?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://shopee.tw/shopee-coins",
            "officialUrl": "https://shopee.tw/"
        },
        {
            "id": "ext-pts-103",
            "title": "街口支付「每日簽到免費領街口幣」・免消費天天領幣折抵水電瓦斯與超商消費",
            "brand": "街口支付",
            "tags": ["免費領點", "超商專區"],
            "time": f"每日簽到更新 (今日至 {tomorrow_str})",
            "deadline": tomorrow_str,
            "qualification": "打開街口支付 App 於首頁進入『每日簽到』專區，點擊簽到即可領取隨機街口幣，可用於繳納水電瓦斯公用事業費或於 7-11、全家超商消費直接 1:1 折抵現金！",
            "prizes": ["街口幣無門檻現金折抵", "超商專屬消費加碼券", "外送平台現折券"],
            "imageUrl": "https://images.unsplash.com/photo-1559526324-593bc073d938?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.jkopay.com/",
            "officialUrl": "https://www.jkopay.com/"
        },
        {
            "id": "ext-pts-104",
            "title": "MOMO 購物網「天天簽到免費抽萬點 momo幣」・登入即抽無門檻現金折抵幣",
            "brand": "MOMO購物網",
            "tags": ["免費領點", "免消費即抽"],
            "time": f"每日即時更新 (本期至 {tomorrow_str})",
            "deadline": tomorrow_str,
            "qualification": "會員每日登入 momo 購物網 App 或網頁版，進入簽到賺好康活動頁，每日免費摸彩一次，保證獲得 1~100 momo幣或折價券，1 momo幣等同 1 元新台幣！",
            "prizes": ["最高 10,000 momo幣大獎", "每日保證 1~5 momo幣", "全站免門檻現折券"],
            "imageUrl": "https://images.unsplash.com/photo-1512436991641-6745cdb1723f?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.momoshop.com.tw/",
            "officialUrl": "https://www.momoshop.com.tw/"
        }
    ]

# === 外送平台優惠碼專區：foodpanda / Uber Eats 每日更新 ===
def get_delivery_coupon_events():
    today = datetime.now()
    today_date = today.date()
    cur_month = today.month
    cur_year = today.year
    next_month_last = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    month_end_str = next_month_last.strftime("%Y/%m/%d")

    events = []

    # 12 月 foodpanda PRO 連續三波免費領優惠碼（依今日日期自動保留有效波段）
    dec_waves = [
        {"brand": "拉亞漢堡", "code": "拉亞請你吃", "start": "12/3", "end": "12/16", "end_date": datetime(2026, 12, 16).date()},
        {"brand": "NU PASTA", "code": "義起請你吃", "start": "12/8", "end": "12/22", "end_date": datetime(2026, 12, 22).date()},
        {"brand": "吉野家", "code": "吉野家請你吃", "start": "12/16", "end": "12/31", "end_date": datetime(2026, 12, 31).date()},
    ]
    if today_date <= datetime(2026, 12, 31).date():
        active_waves = [w for w in dec_waves if today_date <= w["end_date"]]
        wave_codes = [
            {
                "code": w["code"],
                "desc": f"foodpanda PRO 免費領｜{w['brand']}（{w['start']}～{w['end']}）"
            }
            for w in active_waves
        ]
        events.append({
            "id": "delivery-foodpanda-pro-dec2026",
            "title": "foodpanda PRO 12月連續三波免費領・輸入優惠碼享拉亞漢堡／NU PASTA／吉野家免費吃",
            "brand": "foodpanda",
            "promo_group": "delivery",
            "tags": ["買一送一", "熱門好康"],
            "time": "2026/12/03 ~ 2026/12/31（三波接力）",
            "deadline": "2026/12/31",
            "qualification": "foodpanda PRO 會員於指定期間開啟 foodpanda APP 輸入優惠碼直接免費領：1️⃣ 拉亞漢堡【拉亞請你吃】（12/3～12/16）、2️⃣ NU PASTA【義起請你吃】（12/8～12/22）、3️⃣ 吉野家【吉野家請你吃】（12/16～12/31），數量有限兌完為止！",
            "prizes": ["拉亞漢堡：拉亞請你吃 (12/3-12/16)", "NU PASTA：義起請你吃 (12/8-12/22)", "吉野家：吉野家請你吃 (12/16-12/31)"],
            "coupon_codes": wave_codes,
            "imageUrl": "https://images.unsplash.com/photo-1526367790999-0150786686a2?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.foodpanda.com.tw/",
            "officialUrl": "https://www.foodpanda.com.tw/"
        })

    events.extend([
        {
            "id": "delivery-foodpanda-monthly",
            "title": f"foodpanda {cur_month}月外送優惠碼＆pandamart 熊貓超市折價券・每日限量領",
            "brand": "foodpanda",
            "promo_group": "delivery",
            "tags": ["買一送一", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}（每日追蹤）",
            "deadline": month_end_str,
            "qualification": "foodpanda 與 pandapro 會員每月美食外送、生鮮雜貨、熊貓超市與外帶自取優惠碼集中整理，於 APP「優惠券」輸入代碼即可現折或享免運。",
            "prizes": ["美食外送滿額現折", "生鮮雜貨 / 熊貓超市折扣", "pandapro 專屬優惠碼"],
            "imageUrl": "https://images.unsplash.com/photo-1526367790999-0150786686a2?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.foodpanda.com.tw/",
            "officialUrl": "https://www.foodpanda.com.tw/"
        },
        {
            "id": "delivery-ubereats-monthly",
            "title": f"Uber Eats {cur_month}月優惠碼＆Uber One 會員買一送一・每日外送省錢專區",
            "brand": "Uber Eats",
            "promo_group": "delivery",
            "tags": ["買一送一", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}（每日追蹤）",
            "deadline": month_end_str,
            "qualification": "打開 Uber Eats APP 進入「帳戶 → 優惠」輸入當月新舊戶優惠序號，享指定餐廳買一送一、生鮮雜貨滿額折抵與 Uber One 會員 0 元外送費優惠！",
            "prizes": ["指定餐廳買一送一", "Uber One 會員免運＋專屬折抵", "生鮮雜貨／優市優惠券"],
            "imageUrl": "https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.ubereats.com/tw",
            "officialUrl": "https://www.ubereats.com/tw"
        }
    ])
    return events

# === 行動支付回饋專區：常態性行動支付優惠 ===
def get_mobile_payment_events():
    today = datetime.now()
    cur_month = today.month
    cur_year = today.year
    next_month_last = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    month_end_str = next_month_last.strftime("%Y/%m/%d")
    return [
        {
            "id": "pay-linepay-001",
            "title": f"LINE Pay {cur_month}月行動支付回饋・指定通路享 LINE POINTS 最高 12% 回饋",
            "brand": "LINE Pay",
            "tags": ["行動支付", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "使用 LINE Pay 於指定合作通路付款（包含超商、超市、百貨、交通運輸等），綁定指定聯名卡可享最高 12% LINE POINTS 回饋。便利商店與量販店為每週六日特別加碼日，部分活動需預先登錄！",
            "prizes": ["LINE POINTS 最高 12% 回饋", "指定通路滿額贈點", "新戶首刷禮 200 點"],
            "activityUrl": "https://pay.line.me/tw/",
            "officialUrl": "https://pay.line.me/tw/"
        },
        {
            "id": "pay-line-shopping-coffee-9",
            "title": "LINE 逛逛不定時驚喜券・領 $21 優惠券「最低 $9 喝 7-11 咖啡」",
            "brand": "LINE 逛逛 / 7-ELEVEN",
            "promo_group": "drinks",
            "tags": ["超商專區", "行動支付", "買一送一", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}（不定時限量領取）",
            "deadline": month_end_str,
            "qualification": "開啟 LINE App → 點選「逛逛」→ 尋找「$9喝咖啡與精選優惠券」專區，不定時釋出 7-ELEVEN $21 優惠券（可折抵茶飲或咖啡，折抵後最低 $9 喝咖啡），限量領完為止，建議每天巡一下！",
            "prizes": ["7-11 $21 飲品折價券（最低 $9 喝咖啡）", "LINE 逛逛不定時精選折價券"],
            "imageUrl": "https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://shopping.line.me/",
            "officialUrl": "https://shopping.line.me/"
        },
        {
            "id": "pay-allpay-001",
            "title": f"全支付 {cur_month}月全聯/超商/量販回饋・消費最高享 10% 全支付點數回饋",
            "brand": "全支付",
            "tags": ["行動支付", "超商專區", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "全支付 APP 綁定銀行帳戶或信用卡，於全聯福利中心、美聯社、小時達等通路消費，每筆回饋最高 10% 全支付點數（1 點折 1 元），每月額度依活動而定。首次綁卡消費再享新戶禮！",
            "prizes": ["全支付點數最高 10% 回饋", "全聯專屬加碼點數", "新戶首筆滿額贈 50 點"],
            "activityUrl": "https://www.allpay.tw/",
            "officialUrl": "https://www.allpay.tw/"
        },
        {
            "id": "pay-easycard-001",
            "title": f"悠遊付 {cur_month}月生活繳費回饋・水電瓦斯/停車費/稅單繳費享回饋",
            "brand": "悠遊付",
            "tags": ["行動支付", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "下載悠遊付 APP 連結悠遊卡或綁定銀行帳戶，繳納水電瓦斯、停車費、學雜費與各類稅單，消費享最高 5% 現金回饋。搭乘雙北捷運/公車以悠遊付感應扣款再享交通月票折扣！",
            "prizes": ["生活繳費最高 5% 回饋", "交通月票加碼優惠", "新戶首筆回饋 30 元"],
            "activityUrl": "https://easywallet.easycard.com.tw/",
            "officialUrl": "https://easywallet.easycard.com.tw/"
        },
        {
            "id": "pay-taiwanpay-001",
            "title": f"台灣 Pay {cur_month}月全國繳費回饋・消費滿額抽獎＆轉帳免手續費",
            "brand": "台灣 Pay",
            "tags": ["行動支付", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "使用台灣 Pay APP 綁定金融卡或帳戶，於合作通路（全台超商、夜市攤商、賣場、醫療院所等）掃碼付款或繳稅繳費，消費滿額即可參加月月抽 iPhone、家電等大獎，帳戶轉帳免手續費！",
            "prizes": ["消費滿額抽 iPhone / iPad", "指定通路回饋金", "帳戶轉帳 0 手續費"],
            "activityUrl": "https://www.taiwanpay.com.tw/",
            "officialUrl": "https://www.taiwanpay.com.tw/"
        },
        {
            "id": "pay-icash-001",
            "title": f"icash Pay {cur_month}月統一超商/星巴克消費回饋・OPEN POINT 加碼贈點",
            "brand": "icash Pay",
            "tags": ["行動支付", "超商專區", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "icash Pay 電子支付（統一集團）於 7-ELEVEN、星巴克、康是美、聖娜多堡、速邁樂加油站等統一集團通路消費，享 OPEN POINT 加碼回饋最高 5%，搭配 OPEN POINT 會員日再加碼！",
            "prizes": ["OPEN POINT 最高 5% 加碼贈點", "星巴克滿額折價", "每月會員日雙倍點數"],
            "activityUrl": "https://www.icashpay.com.tw/",
            "officialUrl": "https://www.icashpay.com.tw/"
        },
        {
            "id": "pay-pi-001",
            "title": f"Pi 拍錢包 {cur_month}月全通路 P 幣回饋・綁定玉山信用卡最高 5.5%",
            "brand": "Pi 拍錢包",
            "tags": ["行動支付", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "Pi 拍錢包綁定玉山 Pi 拍錢包信用卡消費，全通路享最高 5.5% P 幣回饋（1 P 幣 = 1 元新台幣），超商/百貨/網購/餐飲皆適用。P 幣可於 PChome 購物、全台超商等通路折抵消費！",
            "prizes": ["全通路最高 5.5% P 幣", "PChome 購物 P 幣折抵", "新戶首刷禮 500 P 幣"],
            "activityUrl": "https://www.piapp.com.tw/",
            "officialUrl": "https://www.piapp.com.tw/"
        },
        {
            "id": "pay-apple-001",
            "title": f"Apple Pay {cur_month}月各銀行信用卡加碼回饋・綁定消費最高享額外 5%",
            "brand": "Apple Pay",
            "tags": ["行動支付", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "各發卡銀行（國泰世華、中信、玉山、富邦、台新等）針對 Apple Pay 行動支付消費推出加碼回饋活動，綁定信用卡於實體門市或 App 內透過 Apple Pay 付款，可疊加銀行原有優惠！",
            "prizes": ["綁定消費加碼最高 5%", "銀行指定通路回饋疊加", "Apple Store 首購折扣"],
            "activityUrl": "https://www.apple.com/tw/apple-pay/",
            "officialUrl": "https://www.apple.com/tw/apple-pay/"
        },
        {
            "id": "pay-gpay-001",
            "title": f"Google Pay / Google 錢包 {cur_month}月消費回饋・各銀行加碼與交通卡優惠",
            "brand": "Google Pay",
            "tags": ["行動支付", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "Android 用戶透過 Google 錢包綁定信用卡/簽帳金融卡，於實體門市感應或線上結帳使用 Google Pay，可享各發卡銀行推出的專屬加碼回饋，部分銀行更支援悠遊卡/一卡通數位交通卡功能！",
            "prizes": ["銀行指定通路加碼回饋", "交通卡自動加值優惠", "Google Play 購物金"],
            "activityUrl": "https://pay.google.com/about/",
            "officialUrl": "https://pay.google.com/about/"
        },
        {
            "id": "pay-samsung-001",
            "title": f"Samsung Pay 悠遊卡 {cur_month}月自動加值回饋・享通勤族交通費現折優惠",
            "brand": "Samsung Pay",
            "tags": ["行動支付"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "Samsung Galaxy 手機用戶透過 Samsung Pay 整合悠遊卡自動加值功能，搭乘公車捷運享自動扣款便利，搭配各銀行信用卡加碼回饋最高 3%，部分銀行另享通勤族自動加值回饋！",
            "prizes": ["悠遊卡自動加值回饋", "通勤族交通費最高 3%", "Samsung 商城折價券"],
            "activityUrl": "https://www.samsung.com/tw/samsung-pay/",
            "officialUrl": "https://www.samsung.com/tw/samsung-pay/"
        },
        {
            "id": "pay-opay-001",
            "title": f"歐付寶 OPay {cur_month}月電子支付回饋・代繳信用卡費/學費免手續費",
            "brand": "歐付寶 OPay",
            "tags": ["行動支付"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "歐付寶 APP 支援代繳水電瓦斯、信用卡費、學雜費等帳單，部分項目免手續費。消費享歐付寶回饋金累積，搭配綠界科技電子發票自動對獎功能更方便！",
            "prizes": ["帳單代繳免手續費", "消費回饋金累積", "電子發票自動對獎"],
            "activityUrl": "https://www.opay.tw/",
            "officialUrl": "https://www.opay.tw/"
        },
        {
            "id": "pay-pluspay-001",
            "title": f"全盈+PAY {cur_month}月全家便利商店消費最高 8% 回饋・綁卡加碼",
            "brand": "全盈+PAY",
            "tags": ["行動支付", "超商專區", "熱門好康"],
            "time": f"{cur_year}/{cur_month:02d}/01 ~ {month_end_str}",
            "deadline": month_end_str,
            "qualification": "全盈+PAY 為全家便利商店旗下電子支付品牌，於全家門市消費使用全盈+PAY 付款可享最高 8% 點數回饋，搭配全家 APP 會員集點與咖啡寄杯優惠，回饋更加倍！",
            "prizes": ["全家消費最高 8% 點數", "咖啡寄杯專屬折扣", "新戶首筆滿額贈 30 元"],
            "activityUrl": "https://www.pluspay.com.tw/",
            "officialUrl": "https://www.pluspay.com.tw/"
        }
    ]

# 更多額外台灣官方抽獎好康活動
def get_additional_verified_events():
    return [
        {
            "id": "ext-101",
            "title": "2026臺南購物節・消費發票登錄週週抽機票、百萬名車與百萬現金",
            "brand": "臺南市政府",
            "tags": ["登錄發票即抽", "抽機票", "熱門好康"],
            "time": "即日起 ~ 2027/02/28",
            "deadline": "2027/02/28",
            "qualification": "於臺南市轄內各合法設立之店家消費，單筆發票滿 50 元以上，至官方網站或台南購物節 App 登錄發票，即可享有抽獎資格，特約店家享序號加碼雙倍送！",
            "prizes": ["百萬進口油電車", "日本雙人來回機票", "百萬現金", "最新智慧型手機"],
            "imageUrl": "https://images.unsplash.com/photo-1540555700478-4be289fbecef?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://tainanshopping.tw/",
            "officialUrl": "https://www.tainan.gov.tw/"
        },
        {
            "id": "ext-102",
            "title": "桃園購物節消費滿額發票登錄抽百萬休旅車、日本商務艙機票",
            "brand": "桃園市政府",
            "tags": ["登錄發票即抽", "抽機票", "抽家電"],
            "time": "即日起 ~ 2027/03/15",
            "deadline": "2027/03/15",
            "qualification": "在桃園市合法立案店家單筆消費發票滿 500 元，至活動網站登錄發票，可參加月月抽汽車與週週抽機票，雲端發票載具可自動匯入綁定。",
            "prizes": ["百萬休旅車", "東京商務艙來回機票", "Dyson旗艦吸塵器", "iPhone18 Pro"],
            "imageUrl": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://edb.tycg.gov.tw/",
            "officialUrl": "https://www.tycg.gov.tw/"
        },
        {
            "id": "ext-103",
            "title": "彰化GO購・消費發票登錄大獎抽百萬休旅車與萬元黃金",
            "brand": "彰化縣政府",
            "tags": ["登錄發票即抽", "熱門好康"],
            "time": "即日起 ~ 2027/01/15",
            "deadline": "2027/01/15",
            "qualification": "於彰化縣稅籍登記店家消費單筆滿 500 元，登錄發票即可獲得一組抽獎序號，特約商店消費序號雙倍送！",
            "prizes": ["百萬休旅車", "萬元實金黃金條塊", "Gogoro智慧電動機車"],
            "imageUrl": "https://images.unsplash.com/photo-1568605117036-5fe5e7bab0b7?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://chcg.gov.tw/",
            "officialUrl": "https://www.chcg.gov.tw/"
        },
        {
            "id": "ext-104",
            "title": "聯華食品卡廸那・全系列發票登錄週週抽萬元現金與最新iPhone",
            "brand": "聯華食品",
            "tags": ["登錄發票即抽", "抽iPhone"],
            "time": "即日起 ~ 2027/01/31",
            "deadline": "2027/01/31",
            "qualification": "凡購買卡廸那全系列商品任一包裝，至聯華食品 LINE 官方帳號登錄發票，即可享有週週抽最新 iPhone 與萬元現金大獎！",
            "prizes": ["iPhone18 256GB", "現金 10,000 元", "卡廸那整箱零食補給包"],
            "imageUrl": "https://images.unsplash.com/photo-1527864550417-7fd91fc51a46?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.lianhwa.com.tw/",
            "officialUrl": "https://www.lianhwa.com.tw/"
        },
        {
            "id": "ext-105",
            "title": "愛之味健康美味賞・購買指定茶飲發票登錄月月抽東京機加酒",
            "brand": "愛之味",
            "tags": ["登錄發票即抽", "抽機票"],
            "time": "即日起 ~ 2027/02/10",
            "deadline": "2027/02/10",
            "qualification": "購買愛之味麥仔茶、分解茶等指定飲品滿額 99 元，登錄購買發票即可參加月月抽東京雙人自由行機加酒！",
            "prizes": ["東京雙人機加酒五日遊", "iPad 10代", "愛之味飲品半年份"],
            "imageUrl": "https://images.unsplash.com/photo-1510519138171-cbe656418844?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.agv.com.tw/",
            "officialUrl": "https://www.agv.com.tw/"
        },
        {
            "id": "ext-106",
            "title": "金車伯朗咖啡40週年慶・登錄發票抽歐洲奢華雙人遊與精品家電",
            "brand": "金車伯朗",
            "tags": ["登錄發票即抽", "抽機票", "抽家電"],
            "time": "即日起 ~ 2027/03/31",
            "deadline": "2027/03/31",
            "qualification": "購買金車伯朗咖啡全系列商品單筆滿 88 元，至活動網站登錄發票即可參加大獎抽獎！",
            "prizes": ["歐洲雙人浪漫奢華遊", "Dyson 空氣清淨機", "伯朗膠囊咖啡機特仕版"],
            "imageUrl": "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.kingcar.com.tw/",
            "officialUrl": "https://www.kingcar.com.tw/"
        },
        {
            "id": "ext-107",
            "title": "7-ELEVEN OPENPOINT 會員免消費每日登入搖一搖・免費抽萬點點數與機票折抵金",
            "brand": "7-ELEVEN",
            "tags": ["超商專區", "免消費即抽", "抽機票"],
            "time": "即日起 ~ 2026/12/31",
            "deadline": "2026/12/31",
            "qualification": "下載 OPENPOINT App 並登入會員，每日享免費一次『每日搖一搖』好康轉盤，無需任何消費即可免費抽獎！",
            "prizes": ["星宇航空機票 10,000 元折抵券", "OPENPOINT 10,000 點", "超商商品免費兌換券"],
            "imageUrl": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://group.openpoint.com.tw/",
            "officialUrl": "https://www.7-11.com.tw/"
        },
        {
            "id": "ext-108",
            "title": "全家便利商店 FamilyMart App 每日簽到免消費免費抽百杯特濃拿鐵與點數大獎",
            "brand": "全家",
            "tags": ["超商專區", "免消費即抽"],
            "time": "即日起 ~ 2026/12/31",
            "deadline": "2026/12/31",
            "qualification": "全家 App 會員每日打開手機 App 進入活動頁簽到，即可免費參加抽獎轉盤，完全免消費！",
            "prizes": ["Let's Café 100杯特濃拿鐵", "全家 Fa點 100,000 點", "私品茶商品兌換券"],
            "imageUrl": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.family.com.tw/",
            "officialUrl": "https://www.family.com.tw/"
        },
        {
            "id": "ext-109",
            "title": "星宇航空官方社群互動留言・免消費免費抽日本航線來回機票",
            "brand": "星宇航空",
            "tags": ["免消費即抽", "抽機票"],
            "time": "即日起 ~ 2027/01/20",
            "deadline": "2027/01/20",
            "qualification": "追蹤星宇航空官方粉絲專頁，於指定貼文按讚並標記兩位好友分享想去的日本城市，即可免費參加機票大獎抽獎！",
            "prizes": ["星宇航空台北-東京經濟艙雙人來回機票", "星宇精裝航空飛行模型"],
            "imageUrl": "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.starlux-airlines.com/",
            "officialUrl": "https://www.starlux-airlines.com/"
        },
        {
            "id": "ext-110",
            "title": "屈臣氏 Watsons 年末大感謝祭・會員消費滿額抽 iPhone 18 與 Dyson 旗艦美髮組",
            "brand": "屈臣氏",
            "tags": ["登錄發票即抽", "抽iPhone", "抽家電"],
            "time": "即日起 ~ 2027/01/25",
            "deadline": "2027/01/25",
            "qualification": "屈臣氏寵i會員單筆消費滿 688 元，登錄發票即可獲得一次抽獎機會，點金會員享雙倍抽獎序號！",
            "prizes": ["最新 iPhone 18 Pro", "Dyson Supersonic 吹風機特仕組", "屈臣氏萬用電子禮券"],
            "imageUrl": "https://images.unsplash.com/photo-1522335789203-aabd1fc54bc9?auto=format&fit=crop&w=600&q=80",
            "activityUrl": "https://www.watsons.com.tw/",
            "officialUrl": "https://www.watsons.com.tw/"
        }
    ]

def get_remaining_days(deadline_str, base_date):
    if not deadline_str:
        return -99999  # 無明確截止日期的舊活動，一律歸類為已截止！
    parts = [int(p) for p in re.findall(r'\d+', deadline_str)[:3]]
    if len(parts) == 3:
        try:
            target = datetime(parts[0], parts[1], parts[2]).date()
            return (target - base_date).days
        except Exception:
            return -99999
    return -99999

def detect_entry_types(event):
    """依活動標題、資格與標籤自動辨識參加門檻（學獎一下：填問卷/分享打卡/追蹤/邀請/註冊/消費登錄/小遊戲/免消費）"""
    title = event.get('title') or ''
    qual = event.get('qualification') or ''
    tags = event.get('tags') or []
    txt = f"{title} {qual} {' '.join(tags)}"

    entries = []
    if any(k in txt for k in ['問卷', '填表', '填寫資料', '意見調查', '民調', '表單']):
        entries.append('填問卷')
    if any(k in txt for k in ['分享', '打卡', '留言', '標記好友', 'tag', 'Tag', '按讚', '轉發', '公開貼文', '限動']):
        entries.append('分享打卡')
    if any(k in txt for k in ['追蹤', '粉絲團', '粉專', 'IG', 'Instagram', '加入好友', '加好友', '訂閱', 'LINE官方']):
        entries.append('追蹤帳號')
    if any(k in txt for k in ['邀請', '推薦碼', '推薦好友', '揪友', '分享連結給好友']):
        entries.append('邀請好友')
    if any(k in txt for k in ['註冊', '加入會員', '會員專屬', '綁定', '新戶', '首次登入', '下載APP', '下載 App']):
        entries.append('註冊會員')
    if any(k in txt for k in ['遊戲', '輪盤', '轉盤', '簽到', '答題', '猜謎', '闖關', '刮刮樂', '扭蛋', '抽獎機', '天天抽']):
        entries.append('小遊戲')

    is_purchase = (
        '登錄發票即抽' in tags
        or '開蓋序號抽' in tags
        or '消費登錄抽' in tags
        or '發票換禮券' in tags
        or any(k in txt for k in ['發票', '消費滿', '單筆滿', '購買', '憑證', '載具', '開蓋', '序號', '收據', '結帳', '門市消費'])
    )
    if is_purchase:
        entries.append('消費登錄')

    if '免消費即抽' in tags or (not is_purchase and any(k in txt for k in ['免消費', '免費參加', '0元', '免費領', '買一送一', '壽星', '限免'])):
        entries.append('免消費')

    if not entries:
        entries.append('免消費')

    return entries


def extract_coupon_codes(event):
    """從標題與資格說明中自動擷取明確標註的優惠代碼／折扣碼（不覆蓋已有 coupon_codes）"""
    if event.get('coupon_codes'):
        return event['coupon_codes']
    title = event.get('title') or ''
    qual = event.get('qualification') or ''
    txt = f"{title} {qual}"
    if not any(k in txt for k in ['優惠碼', '折扣碼', '優惠代碼', '神券', 'promo code', '輸入【']):
        return None
    # 僅擷取緊接在關鍵字後或括號內的 4~12 碼英數字或中文優惠碼（排除純年份 2024~2029）
    patterns = [
        r'(?:優惠碼|折扣碼|優惠代碼|輸入)[：:\s【「\[]+([A-Z0-9\u4e00-\u9fff]{3,12})(?:[】」\]\s，,。.]|$)',
        r'神券[【\[]([A-Z0-9\s/]{4,25})[】\]]'
    ]
    found = []
    seen = set()
    for pat in patterns:
        for m in re.findall(pat, txt, re.I):
            for part in re.split(r'[\s/、,]+', m):
                code = part.strip().upper()
                if len(code) < 4 or len(code) > 12:
                    continue
                if re.fullmatch(r'202[4-9]', code):
                    continue
                if code not in seen:
                    seen.add(code)
                    found.append({"code": code, "desc": title[:60]})
    return found if found else None

def crawl_brand_official_and_news(today):
    """每日即時抓取台灣各大品牌官網最新消息＋即時優惠新聞情報"""
    print("=== 正在即時抓取各大品牌官網與每日優惠情報 ===")
    events = []
    seen_keys = set()

    # 1. 直接爬取：藏壽司官網最新活動
    try:
        html = fetch_url('https://www.kurasushi.tw/activities')
        if html:
            matches = re.findall(r'href=[\"\'](/activities/\d+)[\"\'][^>]*>(.*?)</a>', html, re.S)
            count = 0
            for path, raw in matches:
                text = re.sub(r'\s+', ' ', clean_text(raw)).strip()
                if not text or '中獎名單' in text:
                    continue
                dm = re.search(r'(20\d{2})\.(\d{2})\.(\d{2})', text)
                if not dm:
                    continue
                pub_date = datetime(int(dm.group(1)), int(dm.group(2)), int(dm.group(3))).date()
                if (today - pub_date).days > 30:
                    continue
                title_clean = re.sub(r'20\d{2}\.\d{2}\.\d{2}', '', text).strip()
                dl = (pub_date + timedelta(days=21)).strftime('%Y/%m/%d')
                events.append({
                    'id': f"live-kura-{path.split('/')[-1]}",
                    'title': f"【藏壽司官網】{title_clean}",
                    'brand': '藏壽司',
                    'tags': ['買一送一' if '買一送一' in title_clean or '折' in title_clean else '熱門好康'],
                    'time': f"官網公告 ({pub_date.strftime('%Y/%m/%d')} ~ {dl})",
                    'deadline': dl,
                    'qualification': f"來源：藏壽司台灣官方網站即時活動公告（{pub_date.strftime('%Y/%m/%d')} 發布）。點擊前往官網查看活動詳情與門市適用規定。",
                    'prizes': ['藏壽司官方限定活動／優惠'],
                    'imageUrl': 'https://images.unsplash.com/photo-1611143669185-af224c5e3252?auto=format&fit=crop&w=600&q=80',
                    'activityUrl': f"https://www.kurasushi.tw{path}",
                    'officialUrl': 'https://www.kurasushi.tw/activities'
                })
                count += 1
                if count >= 3:
                    break
            print(f"  藏壽司官網取得 {count} 檔最新活動")
    except Exception as ex:
        print(f"  爬取藏壽司官網失敗: {ex}")

    # 2. 直接爬取：迷客夏官網優惠活動
    try:
        html = fetch_url('https://www.milksha.com/news.php?cID=1')
        if html:
            matches = re.findall(r'href=[\"\'](news_detail\.php\?Key=(\d+)[^\"\']*)[\"\'][^>]*>(.*?)</a>', html, re.S)
            count = 0
            for rel_url, key_id, raw in matches:
                text = re.sub(r'\s+', ' ', clean_text(raw)).strip()
                if not text:
                    continue
                dm = re.search(r'([A-Za-z]{3}\s+\d{1,2}\s+20\d{2})', text)
                if not dm:
                    continue
                try:
                    pub_date = datetime.strptime(dm.group(1), '%b %d %Y').date()
                except Exception:
                    continue
                if (today - pub_date).days > 30:
                    continue
                title_clean = text.replace(dm.group(1), '').strip()
                dl = (pub_date + timedelta(days=21)).strftime('%Y/%m/%d')
                events.append({
                    'id': f"live-milksha-{key_id}",
                    'title': f"【迷客夏官網】{title_clean}",
                    'brand': '迷客夏',
                    'tags': ['買一送一' if '買一送一' in title_clean or '免費' in title_clean or '折' in title_clean else '熱門好康'],
                    'promo_group': 'drinks',
                    'time': f"官網優惠 ({pub_date.strftime('%Y/%m/%d')} ~ {dl})",
                    'deadline': dl,
                    'qualification': f"來源：迷客夏官方網站即時優惠活動（{pub_date.strftime('%Y/%m/%d')} 發布）。點擊前往官網查看門市與迷點優惠詳情。",
                    'prizes': ['迷客夏官方門市／線上優惠'],
                    'imageUrl': 'https://images.unsplash.com/photo-1544787219-7f47ccb76574?auto=format&fit=crop&w=600&q=80',
                    'activityUrl': f"https://www.milksha.com/{rel_url.replace('&amp;', '&')}",
                    'officialUrl': 'https://www.milksha.com/news.php?cID=1'
                })
                count += 1
                if count >= 3:
                    break
            print(f"  迷客夏官網取得 {count} 檔最新優惠")
    except Exception as ex:
        print(f"  爬取迷客夏官網失敗: {ex}")

    # 3. 即時爬取各大品牌每日優惠情報 RSS (僅保留近 5 日內最新新聞)
    brand_keywords = [
        '星巴克', '路易莎', '7-11', '7-ELEVEN', '全家', 'CoCo', '迷客夏', '麻古', '可不可', '珍煮丹', '50嵐', '清心',
        '春水堂', '樺達奶茶', '大茗', '日出茶太', 'Mister Donut', 'COLD STONE', '31冰淇淋', 'Häagen-Dazs', 'CREMIA', "beard papa's",
        '肯德基', '必勝客', '麥當勞', '漢堡王', '摩斯', '頂呱呱', '繼光香香雞',
        '爭鮮', '壽司郎', '藏壽司', '合點壽司', '美登利',
        '王品', '石二鍋', '12MINI', '聚日式', '青花驕', '和牛涮', '陶板屋', '品田牧場', '夏慕尼', '享鴨', '肉次方', '築間', '肉多多', '馬辣', '海底撈', '涮乃葉',
        '乾杯', '原燒', '屋馬', '牛角', '胡同燒肉', '姜滿堂', '黑毛屋', '麻辣45',
        '一風堂', '丸亀製麵', '屯京', '花月嵐', '山頭火', '樂麵屋', '三田製麵所', '勝博殿', '杏子豬排', '勝政', '勝勢', '吉豚屋', '大戶屋', '彌生軒', '開丼', '金子半之助',
        'Mo-Mo', '古拉爵', '薄多義', 'BELLINI', '貳樓', '金色三麥', 'TGI FRIDAYS', 'Texas Roadhouse', '莫凡彼', 'Woosa', 'LADY M',
        '瓦城', '時時香', '大心', '饗食天堂', '饗饗', '旭集', '開飯川食堂', '饗泰多', '漢來海港', '島語', '添好運', '點點心', '檀島', '鼎泰豐', '涓豆腐', '北村豆腐家', '段純貞', '三商巧福',
        '全聯', '好市多', 'Costco', '家樂福', '大潤發', '愛買', '萊爾富', 'OK超商', '寶雅', '屈臣氏', '康是美',
        'foodpanda', 'Uber Eats', 'UberEats', '拉亞漢堡', 'NU PASTA', '吉野家',
        '新光三越', 'SOGO', '遠東百貨', '微風', '誠品', '台北101', '漢神', '夢時代', '華泰名品城', '三井', 'MITSUI OUTLET', '無印良品', 'UNIQLO', '特賣會', '廠拍'
    ]
    rss_feeds = [
        {
            'name': '外送平台 foodpanda / Uber Eats 優惠碼',
            'query': '優惠碼 OR 折扣碼 OR 免費領 OR 買一送一 foodpanda OR "Uber Eats" OR UberEats',
            'promo_group': 'delivery',
            'default_tags': ['買一送一'],
            'img': 'https://images.unsplash.com/photo-1526367790999-0150786686a2?auto=format&fit=crop&w=600&q=80',
            'limit': 6
        },
        {
            'name': '咖啡手搖甜點冰品',
            'query': '買一送一 OR 寄杯 OR 優惠 星巴克 OR 路易莎 OR CoCo OR 迷客夏 OR 春水堂 OR "Mister Donut" OR "COLD STONE" OR 31冰淇淋',
            'promo_group': 'drinks',
            'img': 'https://images.unsplash.com/photo-1509042239860-f550ce710b93?auto=format&fit=crop&w=600&q=80',
            'limit': 5
        },
        {
            'name': '速食披薩炸雞優惠',
            'query': '優惠碼 OR 買一送一 肯德基 OR 必勝客 OR 麥當勞 OR 漢堡王 OR 摩斯漢堡 OR 頂呱呱 OR 繼光香香雞',
            'promo_group': 'fastfood',
            'img': 'https://images.unsplash.com/photo-1513104890138-7c749659a591?auto=format&fit=crop&w=600&q=80',
            'limit': 5
        },
        {
            'name': '壽司火鍋燒肉拉麵豬排',
            'query': '優惠 OR 免費 OR 買一送一 爭鮮 OR 壽司郎 OR 藏壽司 OR 王品 OR 築間 OR 乾杯 OR 一風堂 OR 丸亀製麵 OR 勝博殿 OR 涓豆腐',
            'promo_group': 'restaurant',
            'img': 'https://images.unsplash.com/photo-1555939594-58d7cb561ad1?auto=format&fit=crop&w=600&q=80',
            'limit': 6
        },
        {
            'name': '百貨主題餐廳與美食街',
            'query': '優惠 OR 買一送一 OR 壽星 饗食天堂 OR 漢來海港 OR 瓦城 OR 添好運 OR 點點心 OR 貳樓 OR 金色三麥 OR "TGI FRIDAYS" OR 薄多義 OR 三商巧福',
            'promo_group': 'restaurant',
            'img': 'https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=600&q=80',
            'limit': 6
        },
        {
            'name': '全聯每週買一送一與特價',
            'query': '買一送一 OR 特價 OR 優惠 OR 必買 OR DM 全聯',
            'promo_group': 'supermarket',
            'default_tags': ['每週特價'],
            'img': 'https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=600&q=80',
            'limit': 6
        },
        {
            'name': '好市多 Costco 每週特價與必買',
            'query': '特價 OR 優惠 OR 折價 OR 必買 OR 黑五 好市多 OR Costco',
            'promo_group': 'supermarket',
            'default_tags': ['每週特價'],
            'img': 'https://images.unsplash.com/photo-1604719312566-8912e9227c6a?auto=format&fit=crop&w=600&q=80',
            'limit': 6
        },
        {
            'name': '量販超市每週特價',
            'query': '買一送一 OR 特價 OR 優惠 OR 下殺 家樂福 OR 大潤發 OR 愛買',
            'promo_group': 'supermarket',
            'default_tags': ['每週特價'],
            'img': 'https://images.unsplash.com/photo-1578916171728-46686eac8d58?auto=format&fit=crop&w=600&q=80',
            'limit': 5
        },
        {
            'name': '超商藥妝週末特價',
            'query': '買一送一 OR 康康五 OR 第二件半價 OR 特價 "7-11" OR 全家 OR 萊爾富 OR 寶雅 OR 屈臣氏 OR 康是美',
            'promo_group': 'supermarket',
            'default_tags': ['每週特價'],
            'img': 'https://images.unsplash.com/photo-1556742049-0cfed4f6a45d?auto=format&fit=crop&w=600&q=80',
            'limit': 6
        },
        {
            'name': '實體特賣會廠拍清倉',
            'query': '(特賣會 OR 廠拍 OR 出清 OR 清倉 OR 福利品) (百貨 OR 家電 OR 運動品牌 OR 服飾 OR 三井 OR 華泰 OR 新光三越 OR SOGO)',
            'promo_group': None,
            'default_tags': ['特賣會/廠拍'],
            'img': 'https://images.unsplash.com/photo-1483985988635-767283728c4e?auto=format&fit=crop&w=600&q=80',
            'limit': 8
        }
    ]

    for feed in rss_feeds:
        try:
            q = urllib.parse.quote(feed['query'])
            url = f"https://news.google.com/rss/search?q={q}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            xml_data = urllib.request.urlopen(req, timeout=8).read()
            root = ET.fromstring(xml_data)
            added = 0
            for item in root.findall('.//item'):
                raw_title = (item.findtext('title') or '').strip()
                link = (item.findtext('link') or '').strip()
                pub_str = (item.findtext('pubDate') or '').strip()
                if not raw_title or not link or not pub_str:
                    continue
                try:
                    pub_dt = parsedate_to_datetime(pub_str).date()
                except Exception:
                    continue
                age_days = (today - pub_dt).days
                if age_days < 0 or age_days > 3:
                    continue
                title_clean = re.sub(r'\s+-\s+[^-]+$', '', raw_title).strip()
                # 排除純財經、地產商辦新聞（無實質消費者優惠）
                if re.search(r'億元|商辦|掃整棟|股價|財報|法說會|董事會|營收', title_clean) and not re.search(r'優惠|特價|買一送一|買1送1|折扣|折價|禮券|抽獎|免費', title_clean):
                    continue
                # 排除已過期的單日快閃新聞（例如昨日新聞標題寫「今天／今日買一送一」）
                if age_days >= 1 and any(w in title_clean for w in ['今天', '今日', '今推', '今開搶', '僅此一天']):
                    continue
                # 若標題內含明確 M/D 日期（例如 11/23），且所有日期皆已早於今日，視為已截止
                md_matches = re.findall(r'(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)', title_clean)
                if md_matches:
                    parsed_md = []
                    for mm, dd in md_matches:
                        try:
                            parsed_md.append(datetime(today.year, int(mm), int(dd)).date())
                        except Exception:
                            pass
                    if parsed_md and max(parsed_md) < today:
                        continue
                matched_brand = next((b for b in brand_keywords if b.lower() in title_clean.lower()), feed['name'])
                dedup_key = f"{matched_brand}:{title_clean[:10]}"
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                tags = ['熱門好康']
                for dt in (feed.get('default_tags') or []):
                    if dt not in tags:
                        tags.insert(0, dt)
                if any(k in title_clean for k in ['買一送一', '買1送1', '半價', '折', '優惠碼', '代碼', '神券']):
                    tags.insert(0, '買一送一')
                if any(k in title_clean for k in ['壽星', '生日']):
                    tags.append('壽星好康')
                if any(k in title_clean for k in ['特賣會', '廠拍', '清倉', '出清', '福利品', 'Outlet', 'OUTLET']):
                    if '特賣會/廠拍' not in tags:
                        tags.insert(0, '特賣會/廠拍')

                dl = (today + timedelta(days=3)).strftime('%Y/%m/%d')
                ev = {
                    'id': f"news-{hashlib.md5(dedup_key.encode('utf-8')).hexdigest()[:8]}",
                    'title': f"【即時情報】{title_clean}",
                    'brand': matched_brand,
                    'tags': list(dict.fromkeys(tags)),
                    'time': f"即時追蹤 ({pub_dt.strftime('%m/%d')} 發布，追蹤至 {dl})",
                    'deadline': dl,
                    'qualification': f"每日即時情報追蹤（{pub_dt.strftime('%Y/%m/%d')} 最新報導）：點擊前往查看完整優惠代碼、活動期間與適用門市。",
                    'prizes': ['每日即時優惠情報'],
                    'imageUrl': feed['img'],
                    'activityUrl': link,
                    'officialUrl': link
                }
                if feed['promo_group']:
                    ev['promo_group'] = feed['promo_group']
                events.append(ev)
                added += 1
                if added >= feed['limit']:
                    break
            print(f"  即時情報 [{feed['name']}] 取得 {added} 則近 5 日最新優惠")
        except Exception as ex:
            print(f"  爬取即時情報 [{feed['name']}] 失敗: {ex}")

    return smart_deduplicate_news(events)


def smart_deduplicate_news(events):
    """智慧去重：合併同品牌、同檔期或高語意重疊的即時新聞（保留官方官網活動不變）"""
    def norm_title(t):
        t = re.sub(r'^【即時情報】', '', t or '')
        t = re.sub(r'202[4-9]|\d{1,2}/\d{1,2}|Day\s*\d+', ' ', t, flags=re.I)
        for noise in ['持續更新', '不斷更新', '一次看', '懶人包', '生活新聞', '生活', '頭條', '攻略', '開跑', '登場', '搶客']:
            t = t.replace(noise, ' ')
        return re.sub(r'[^\w\u4e00-\u9fff]+', '', t).lower()

    def bigrams(s):
        return {s[i:i + 2] for i in range(max(1, len(s) - 1))}

    topics = ['黑五', '火鍋季', '投票日', '感恩節', '好友分享', '買一送一', '康康五', '雙11', '雙12', '週年慶']

    def get_topics(t):
        t_norm = (t or '').replace('買1送1', '買一送一').replace('康康5', '康康五')
        return {tp for tp in topics if tp in t_norm}

    non_news = [e for e in events if not str(e.get('id', '')).startswith('news-')]
    news_items = [e for e in events if str(e.get('id', '')).startswith('news-')]

    kept = []
    merged_total = 0
    for ev in news_items:
        nt = norm_title(ev.get('title', ''))
        bg = bigrams(nt)
        ev_topics = get_topics(ev.get('title', ''))
        ev_brand = (ev.get('brand') or '').lower()

        matched = None
        for k in kept:
            k_brand = (k.get('brand') or '').lower()
            if ev_brand == k_brand and (ev_topics & k['_topics']):
                matched = k
                break
            if '投票日' in ev_topics and '投票日' in k['_topics'] and '咖啡' in nt and '咖啡' in k['_nt']:
                matched = k
                break
            overlap = len(bg & k['_bg']) / max(1, min(len(bg), len(k['_bg'])))
            if overlap >= 0.45 or SequenceMatcher(None, nt, k['_nt']).ratio() >= 0.55:
                matched = k
                break

        if matched:
            merged_total += 1
            matched['_merged_count'] += 1
            for tag in (ev.get('tags') or []):
                if tag not in matched['tags']:
                    matched['tags'].append(tag)
        else:
            ev_copy = dict(ev)
            ev_copy['_nt'] = nt
            ev_copy['_bg'] = bg
            ev_copy['_topics'] = ev_topics
            ev_copy['_merged_count'] = 0
            kept.append(ev_copy)

    for k in kept:
        mc = k.pop('_merged_count', 0)
        k.pop('_nt', None)
        k.pop('_bg', None)
        k.pop('_topics', None)
        if mc > 0:
            k['qualification'] = f"{k.get('qualification', '')}（已智慧整併 {mc + 1} 篇同檔期媒體報導，避免重複洗版）"

    if merged_total > 0:
        print(f"  [智慧去重] 成功合併 {merged_total} 則同品牌/同檔期重疊新聞，保留 {len(kept)} 則精選情報")

    return non_news + kept

def _clean_block_html(raw_html):
    """保留區塊換行並移除內聯標籤，避免「滿 <span>3,500</span> 元」被拆斷"""
    if not raw_html:
        return []
    txt = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', raw_html, flags=re.S | re.I)
    txt = re.sub(r'</?(?:br|p|div|li|tr|td|th|h[1-6]|section|article)[^>]*>', '\n', txt, flags=re.I)
    txt = re.sub(r'<[^>]+>', '', txt)
    lines = []
    for ln in txt.splitlines():
        clean_ln = re.sub(r'\s+', ' ', unescape(ln)).strip()
        if clean_ln:
            lines.append(clean_ln)
    return lines


def _extract_promo_highlights(lines, fallback_title=''):
    """從百貨公告內文抽取「消費門檻／會員券／兌換地點／贈品」等可分享重點"""
    skip_rx = re.compile(
        r'二、三聯|手寫發票|發票遺失|本公司保留|遠東Garden City|Copyright|隱私權|注意事項|'
        r'無法累積快樂購|蓋章後恕不|禮換單|修改室|儲值之發票|已兌畢|最新活動內容\|'
    )
    hit_rx = re.compile(
        r'憑券|會員|卡友|來店禮|滿\s*[\d,，]+\s*元|單筆|累計|累積|免費|買一送一|買1送1|'
        r'現抵|折抵|贈|送|兌換|點數|飲品|餐飲|APP|限量|加碼|抽'
    )
    picked = []
    for ln in lines:
        if len(ln) < 6 or len(ln) > 220:
            continue
        if skip_rx.search(ln):
            continue
        if ln == fallback_title or ln.endswith('遠東SOGO百貨'):
            continue
        if hit_rx.search(ln):
            if ln not in picked:
                picked.append(ln)
            if len(picked) >= 3:
                break
    summary = '｜'.join(picked) if picked else fallback_title
    # 嘗試抽出具體贈品或折扣詞作為 prizes（避開「兌換地點／時間／方式／完畢」）
    prize_m = re.search(r'(?:即可兌換|可兌換|兌換(?!(?:地點|時間|方式|諮詢|處|櫃|完畢|後|過))|免費送|免費領|即贈|加贈|可獲贈|贈送|現抵|抽)\s*[「『]?([^「」『』。\n｜]{3,28})[」』]?', summary)
    if not prize_m:
        prize_m = re.search(r'(?:滿[\d,，]+元[^。｜]{0,12}(?:送|贈|折|抵|換)[^。｜]{2,22})', summary)
    prize = prize_m.group(0).strip() if prize_m else '百貨會員／滿額好康優惠'
    return summary[:240], prize[:45]


def _parse_date_range(text, default_year):
    """解析公告中的起迄日期，回傳 (start_str, end_str)"""
    if not text:
        return None, None
    # 完整年月日範圍：2026/12/3 ~ 2026/12/27 或 2026.11.18~2026.12.14
    m = re.search(r'(20\d{2})[./-](\d{1,2})[./-](\d{1,2})\s*[~～\-－至]\s*(?:(20\d{2})[./-])?(\d{1,2})[./-](\d{1,2})', text)
    if m:
        y1, m1, d1 = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y2 = int(m.group(4)) if m.group(4) else y1
        m2, d2 = int(m.group(5)), int(m.group(6))
        if not m.group(4) and m2 < m1:
            y2 += 1
        return f"{y1:04d}/{m1:02d}/{d1:02d}", f"{y2:04d}/{m2:02d}/{d2:02d}"
    # 月/日範圍：12/3(四)~12/27(日) 或 12/1-12/31
    m = re.search(r'(?<!\d)(\d{1,2})[./](\d{1,2})(?:\([^)]+\))?\s*[~～\-－至]\s*(\d{1,2})[./](\d{1,2})', text)
    if m:
        m1, d1, m2, d2 = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        y1 = default_year
        y2 = default_year + (1 if m2 < m1 else 0)
        return f"{y1:04d}/{m1:02d}/{d1:02d}", f"{y2:04d}/{m2:02d}/{d2:02d}"
    # 單一完整日期：2026/12/3
    m = re.search(r'(20\d{2})[./-](\d{1,2})[./-](\d{1,2})', text)
    if m:
        dt = f"{int(m.group(1)):04d}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"
        return dt, dt
    return None, None


def _build_dept_tags(text, default_dining=False):
    tags = ['百貨公告', '熱門好康']
    if any(k in text for k in ['買一送一', '買1送1', '半價', '折', '現抵', '抵用券', '優惠券', '滿額', '滿千']):
        tags.insert(0, '買一送一')
    if any(k in text for k in ['壽星', '生日']):
        tags.append('壽星好康')
    if any(k in text for k in ['抽', '好禮', '機票']):
        tags.append('大獎抽獎')
    if default_dining or any(k in text for k in ['餐飲', '美食', '餐廳', '飲品', '咖啡', '茶', '火鍋', '燒肉', '珍奶', 'YABI', '瓦城']):
        promo_group = 'restaurant'
    else:
        promo_group = 'retail'
    return list(dict.fromkeys(tags)), promo_group


def crawl_department_stores_live(today):
    """即時自動爬取台灣各大百貨（SOGO／新光三越／誠品生活／京站）最新官方公告與餐飲券優惠"""
    print("=== 正在即時爬取百貨公司（SOGO／新光三越／誠品／京站）最新公告 ===")
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [
        ('User-Agent', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'),
        ('Accept', 'text/html,application/xhtml+xml,application/json,*/*;q=0.9'),
        ('Accept-Language', 'zh-TW,zh;q=0.9'),
    ]
    dept_events = []

    # 1. 遠東 SOGO 百貨官網直爬（全台＋忠孝／復興／天母／中壢／新竹／高雄）
    sogo_branches = [
        ('tp1', 'SOGO 台北忠孝館'),
        ('tp2', 'SOGO 台北復興館'),
        ('tm', 'SOGO 台北天母館'),
        ('zl', 'SOGO 中壢店'),
        ('hcbc', 'SOGO 新竹店'),
        ('ks', 'SOGO 高雄店'),
        ('home', '遠東 SOGO 全台'),
    ]
    sogo_skip_rx = re.compile(r'招募中|APP新版功能|得獎名單|中獎名單|已兌畢|公休|營業時間調整')
    sogo_seen = set()
    sogo_added = 0
    for code, branch_name in sogo_branches:
        candidates = []
        for sub_path in ('newslist', 'newsdate'):
            try:
                html = opener.open(f'https://info.sogo.com.tw/{code}/{sub_path}', timeout=10).read().decode('utf-8', errors='replace')
                for href, inner in re.findall(r'<a[^>]+href=["\'](/' + code + r'/news/\d+)["\'][^>]*>(.*?)</a>', html, re.S):
                    txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', unescape(inner))).strip()
                    if txt and not sogo_skip_rx.search(txt):
                        candidates.append((href, txt))
            except Exception:
                pass
        # 優先保留較新的活動（ID 前綴 26/27）
        unique_links = []
        seen_href = set()
        for href, txt in candidates:
            if href not in seen_href:
                seen_href.add(href)
                unique_links.append((href, txt))
        branch_picked = 0
        for href, raw_txt in unique_links:
            if branch_picked >= 3:
                break
            news_id = href.rsplit('/', 1)[-1]
            # 檢查清單卡片日期是否已明顯過期
            sd, ed = _parse_date_range(raw_txt, today.year)
            if ed:
                try:
                    if datetime.strptime(ed, '%Y/%m/%d').date() < today:
                        continue
                except Exception:
                    pass
            elif news_id[:2].isdigit() and int(news_id[:2]) < (today.year % 100):
                continue

            full_url = f'https://info.sogo.com.tw{href}'
            try:
                dhtml = opener.open(full_url, timeout=10).read().decode('utf-8', errors='replace')
            except Exception:
                continue
            desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']', dhtml, re.I)
            title_clean = unescape(desc_m.group(1)).strip() if desc_m else raw_txt
            if not title_clean or sogo_skip_rx.search(title_clean):
                continue
            dedup_title_key = f"{title_clean[:18]}"
            # 若全館同題目已收錄，僅略過重複全館文；各分館若日期或門檻不同則保留分館標示
            if code == 'home' and dedup_title_key in sogo_seen:
                continue

            body = dhtml.split('<body', 1)[-1]
            lines = _clean_block_html(body)
            summary, prize = _extract_promo_highlights(lines, title_clean)
            if not sd or not ed:
                sd2, ed2 = _parse_date_range(' '.join(lines[:15]), today.year)
                sd = sd or sd2
                ed = ed or ed2
            if ed:
                try:
                    if datetime.strptime(ed, '%Y/%m/%d').date() < today:
                        continue
                except Exception:
                    pass
            dl = ed or (today + timedelta(days=14)).strftime('%Y/%m/%d')
            og_img_m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', dhtml, re.I)
            img_url = og_img_m.group(1) if og_img_m else 'https://images.unsplash.com/photo-1555529669-e69e7aa0ba9a?auto=format&fit=crop&w=600&q=80'

            tags, promo_group = _build_dept_tags(f"{title_clean} {summary}")
            sogo_seen.add(dedup_title_key)
            branch_picked += 1
            sogo_added += 1
            dept_events.append({
                'id': f'dept-sogo-{code}-{news_id}',
                'title': f'【{branch_name}】{title_clean}',
                'brand': '遠東 SOGO',
                'dept_branch': branch_name,
                'tags': tags,
                'promo_group': promo_group,
                'time': f"{sd or today.strftime('%Y/%m/%d')} ~ {dl}",
                'deadline': dl,
                'qualification': f'[{branch_name}] {summary}',
                'prizes': [prize],
                'imageUrl': img_url,
                'activityUrl': full_url,
                'officialUrl': f'https://info.sogo.com.tw/{code}/newslist'
            })
    print(f"  [百貨直爬] 遠東 SOGO 各館取得 {sogo_added} 檔即時官方公告")

    # 2. 新光三越官網 JSON ASR API 直爬（首頁焦點＋全台 13 個分店）
    skm_added = 0
    try:
        opener.open('https://www.skm.com.tw/', timeout=10).read()
        req_tok = urllib.request.Request(
            'https://www.skm.com.tw/asr/token',
            data=b'{}',
            headers={'Content-Type': 'application/json; charset=UTF-8', 'X-Requested-With': 'ASR', 'Referer': 'https://www.skm.com.tw/', 'Origin': 'https://www.skm.com.tw'}
        )
        tok = json.loads(opener.open(req_tok, timeout=10).read().decode('utf-8')).get('token')
        if tok:
            def _call_skm(method, params):
                payload = json.dumps({'batchId': 1, 'page': '/', 'calls': [{'id': 0, 'worker': 'CustomWorker_V4', 'method': method, 'params': params}]}).encode('utf-8')
                req = urllib.request.Request(
                    f'https://www.skm.com.tw/asr/call/CustomWorker_V4.{method}.asr',
                    data=payload,
                    headers={'Content-Type': 'application/json; charset=UTF-8', 'X-Requested-With': 'ASR', 'X-ASR-Token': tok, 'Referer': 'https://www.skm.com.tw/', 'Origin': 'https://www.skm.com.tw'}
                )
                return json.loads(opener.open(req, timeout=12).read().decode('utf-8'))['replies'][0]['data']

            skm_raw_items = []
            try:
                idx_data = _call_skm('Get_V4_Index_Content_V2', [])
                for blk in (idx_data or []):
                    if blk.get('type') == 'IndexBanner':
                        skm_raw_items.append(('新光三越 全台', blk))
                    elif blk.get('type') == 'MediaList':
                        for sub in (blk.get('list') or []):
                            skm_raw_items.append(('新光三越 全台', sub))
            except Exception:
                pass

            skm_branches = [
                ('1', '新光三越 台北信義新天地'), ('2', '新光三越 台北站前店'), ('3', '新光三越 台北南西店'),
                ('4', '新光三越 台北天母店'), ('6', '新光三越 桃園站前店'), ('7', '新光三越 台中中港店'),
                ('8', '新光三越 嘉義垂楊店'), ('9', '新光三越 SKM Park'), ('10', '新光三越 台南新天地'),
                ('11', '新光三越 高雄三多店'), ('12', '新光三越 高雄左營店'), ('13', '新光三越 Diamond Towers'),
                ('15', '新光三越 台南小北門店')
            ]
            for bid, bname in skm_branches:
                try:
                    bdata = _call_skm('Get_V4_StoreBranch_Index_Content', [bid])
                    if isinstance(bdata, dict):
                        real_bname = f"新光三越 {bdata.get('branchName') or bname.replace('新光三越 ', '')}"
                        for lst_key in ('list_banner', 'list_new'):
                            for item in (bdata.get(lst_key) or []):
                                skm_raw_items.append((real_bname, item))
                except Exception:
                    pass

            promo_rx = re.compile(r'卡友|贈獎|美食|優惠|點數|滿額|週年慶|來店禮|買一送一|買1送1|折|贈|送|抽|券|餐廳|免費|9\s*折|聯名卡|LINE Pay')
            skm_skip_rx = re.compile(r'紙袋減量|Gold Lounge|戰陀螺|男裝時尚|服務資訊')
            by_key = {}
            for bname, item in skm_raw_items:
                title = clean_text(item.get('title') or '')
                short_desc = clean_text(item.get('short_desc') or '')
                sort_t = clean_text(item.get('sort_title') or '')
                href = (item.get('href_url') or item.get('redirect_url') or '').strip()
                if not title or not href or skm_skip_rx.search(title):
                    continue
                if not promo_rx.search(f"{sort_t} {title} {short_desc}"):
                    continue
                pstime = (item.get('pstime') or '').strip()[:10]
                petime = (item.get('petime') or '').strip()[:10]
                if petime:
                    try:
                        ed_dt = datetime.strptime(petime, '%Y/%m/%d').date()
                        if ed_dt < today:
                            continue
                    except Exception:
                        pass
                key = href.split('#')[0]
                if key not in by_key:
                    by_key[key] = {'branches': [bname], 'item': item, 'title': title, 'short_desc': short_desc, 'sort_t': sort_t, 'pstime': pstime, 'petime': petime, 'href': href}
                elif bname not in by_key[key]['branches']:
                    by_key[key]['branches'].append(bname)

            # 平衡各地區分店＋全台焦點，避免同一分館洗版
            ranked = list(by_key.values())
            ranked.sort(key=lambda x: (0 if (x['petime'] and int(x['petime'][:4]) <= today.year + 1) else 1, len(x['branches'])))
            branch_quota = {}
            picked_skm = []
            for rec in ranked:
                b0 = '全台' if ('新光三越 全台' in rec['branches'] or len(rec['branches']) >= 4) else rec['branches'][0]
                cap = 6 if b0 == '全台' else 3
                if branch_quota.get(b0, 0) >= cap:
                    continue
                branch_quota[b0] = branch_quota.get(b0, 0) + 1
                picked_skm.append(rec)
                if len(picked_skm) >= 18:
                    break
            for rec in picked_skm:
                branches_lbl = '新光三越 全台' if ('新光三越 全台' in rec['branches'] or len(rec['branches']) >= 4) else '、'.join(rec['branches'][:2])
                ed_raw = rec['petime']
                try:
                    ed_dt = datetime.strptime(ed_raw, '%Y/%m/%d').date() if ed_raw else today + timedelta(days=21)
                    if ed_dt.year > today.year + 1:
                        ed_dt = today + timedelta(days=30)
                except Exception:
                    ed_dt = today + timedelta(days=21)
                dl = ed_dt.strftime('%Y/%m/%d')
                sd = rec['pstime'] or today.strftime('%Y/%m/%d')
                desc_txt = rec['short_desc'] or rec['title']
                tags, promo_group = _build_dept_tags(f"{rec['sort_t']} {rec['title']} {desc_txt}", default_dining=(rec['sort_t'] == '美食'))
                prize_m = re.search(r'(?:最高|可抵|送|贈|折|抽|拿)\s*([^，。；!\n]{3,28})', f"{rec['title']} {desc_txt}")
                prize = prize_m.group(0).strip() if prize_m else f"新光三越 {rec['sort_t'] or '會員'}優惠"
                hid = hashlib.md5(rec['href'].encode('utf-8')).hexdigest()[:8]
                skm_added += 1
                dept_events.append({
                    'id': f'dept-skm-{hid}',
                    'title': f"【{branches_lbl}】{rec['title']}",
                    'brand': '新光三越',
                    'dept_branch': branches_lbl,
                    'tags': tags,
                    'promo_group': promo_group,
                    'time': f"{sd} ~ {dl}",
                    'deadline': dl,
                    'qualification': f"[{branches_lbl}] {desc_txt[:220]}",
                    'prizes': [prize[:45]],
                    'imageUrl': rec['item'].get('img') or 'https://images.unsplash.com/photo-1555529669-e69e7aa0ba9a?auto=format&fit=crop&w=600&q=80',
                    'activityUrl': rec['href'],
                    'officialUrl': 'https://www.skm.com.tw/eventz'
                })
    except Exception as ex:
        print(f"  [百貨直爬] 新光三越 ASR 失敗: {ex}")
    print(f"  [百貨直爬] 新光三越取得 {skm_added} 檔即時官方公告")

    # 3. 京站時尚廣場官網直爬（https://www.qsquare.com.tw/event-list.php?lv01_type=ALL）
    qs_added = 0
    try:
        qhtml = opener.open('https://www.qsquare.com.tw/event-list.php?lv01_type=ALL', timeout=10).read().decode('utf-8', errors='replace')
        qlinks = re.findall(r'href=["\'](event-detail\.php\?[^"\']+)["\'][^>]*>(.*?)</a>', qhtml, re.S)
        qseen = set()
        for rel, inner in qlinks:
            if qs_added >= 6:
                break
            if rel in qseen:
                continue
            qseen.add(rel)
            txt = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', unescape(inner))).strip()
            if not txt or '已兌畢' in txt:
                continue
            sd, ed = _parse_date_range(txt, today.year)
            if ed:
                try:
                    if datetime.strptime(ed, '%Y/%m/%d').date() < today:
                        continue
                except Exception:
                    pass
            detail_url = f"https://www.qsquare.com.tw/{rel.replace('&amp;', '&')}"
            q_img = 'https://images.unsplash.com/photo-1555529669-e69e7aa0ba9a?auto=format&fit=crop&w=600&q=80'
            try:
                dhtml = opener.open(detail_url, timeout=8).read().decode('utf-8', errors='replace')
                og_im = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', dhtml, re.I)
                if og_im:
                    q_img = og_im.group(1)
                q_body = dhtml.split('<div class="event-info">', 1)[-1].split('<footer', 1)[0]
                lines = _clean_block_html(q_body)
                summary, prize = _extract_promo_highlights(lines, txt)
            except Exception:
                summary, prize = txt, '京站 Q 卡／來店贈禮'
            title_clean = re.sub(r'20\d{2}\.\d{1,2}\.\d{1,2}\s*[~～-]\s*(?:20\d{2}\.)?\d{1,2}\.\d{1,2}', '', txt).strip()
            dl = ed or (today + timedelta(days=14)).strftime('%Y/%m/%d')
            tags, promo_group = _build_dept_tags(f"{title_clean} {summary}")
            hid = hashlib.md5(rel.encode('utf-8')).hexdigest()[:8]
            qs_added += 1
            dept_events.append({
                'id': f'dept-qsquare-{hid}',
                'title': f'【京站時尚廣場】{title_clean[:68]}',
                'brand': '京站',
                'dept_branch': '京站時尚廣場（台北車站）',
                'tags': tags,
                'promo_group': promo_group,
                'time': f"{sd or today.strftime('%Y/%m/%d')} ~ {dl}",
                'deadline': dl,
                'qualification': f"[京站時尚廣場] {summary}",
                'prizes': [prize],
                'imageUrl': q_img,
                'activityUrl': detail_url,
                'officialUrl': 'https://www.qsquare.com.tw/event-list.php?lv01_type=ALL'
            })
    except Exception as ex:
        print(f"  [百貨直爬] 京站官網失敗: {ex}")
    print(f"  [百貨直爬] 京站時尚廣場取得 {qs_added} 檔即時官方公告")

    # 4. 誠品生活（迷誠品 meet.eslite.com 官方報導）＆百貨會員／餐飲聯名快報（Google News RSS）
    eslite_queries = [
        ('誠品生活', 'site:meet.eslite.com (優惠 OR 會員 OR 買一送一 OR 滿千送百 OR 滿額 OR 送 OR 贈 OR 憑券 OR 抽)'),
        ('誠品南西/餐飲', '("誠品南西" OR "誠品松菸" OR "誠品新店" OR "誠品生活480" OR "誠品生活新板") (優惠 OR 會員 OR 買一送一 OR 憑券 OR 送 OR 滿額 OR 免費)'),
        ('百貨餐飲聯名', '("SOGO" OR "新光三越" OR "誠品" OR "微風" OR "遠百") ("買一送一" OR "會員卡" OR "憑券" OR "免費送" OR "滿額贈" OR "來店禮")'),
    ]
    rss_seen = set()
    rss_added = 0
    eslite_branches = ['誠品南西', '誠品生活南西', '誠品松菸', '誠品新店', '誠品生活新板', '誠品生活480', '誠品西門', '誠品線上', 'R79']
    for q_label, query in eslite_queries:
        try:
            u = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
            xml_data = opener.open(u, timeout=10).read()
            root = ET.fromstring(xml_data)
            per_feed = 0
            for item in root.findall('.//item'):
                raw_title = (item.findtext('title') or '').strip()
                link = (item.findtext('link') or '').strip()
                pub_str = (item.findtext('pubDate') or '').strip()
                if not raw_title or not link or not pub_str:
                    continue
                try:
                    pub_dt = parsedate_to_datetime(pub_str).date()
                except Exception:
                    continue
                age_days = (today - pub_dt).days
                if age_days < 0 or age_days > 25:
                    continue
                title_clean = re.sub(r'\s+-\s+[^-]+$', '', raw_title).strip()
                if re.search(r'得獎名單|中獎名單|服務資訊|對談|座談會|營收|億元|董事會|股價', title_clean):
                    continue
                if not re.search(r'優惠|會員|買一送一|買1送1|贈|送|滿千|滿額|折|抽|憑券|來店禮|免費|加購', title_clean):
                    continue
                # 檢查標題內日期若已截止則略過
                sd, ed = _parse_date_range(title_clean, today.year)
                if ed:
                    try:
                        if datetime.strptime(ed, '%Y/%m/%d').date() < today:
                            continue
                    except Exception:
                        pass
                elif age_days > 14:
                    continue

                if '誠品' in title_clean or '迷誠品' in raw_title:
                    brand_name = '誠品生活'
                elif 'SOGO' in title_clean.upper():
                    brand_name = '遠東 SOGO'
                elif '新光三越' in title_clean:
                    brand_name = '新光三越'
                elif '微風' in title_clean:
                    brand_name = '微風廣場'
                elif '遠百' in title_clean or '遠東百貨' in title_clean:
                    brand_name = '遠東百貨'
                else:
                    brand_name = '百貨生活'

                branch_hit = next((b for b in eslite_branches if b in title_clean), brand_name)
                dedup_k = re.sub(r'[^\w\u4e00-\u9fff]+', '', title_clean)[:14]
                if dedup_k in rss_seen:
                    continue
                rss_seen.add(dedup_k)

                dl = ed or (pub_dt + timedelta(days=14)).strftime('%Y/%m/%d')
                tags, promo_group = _build_dept_tags(title_clean)
                prize_m = re.search(r'(?:送|贈|抽|加購|抵|換)\s*([^，。｜!\n]{3,28})', title_clean)
                prize = prize_m.group(0).strip() if prize_m else '百貨會員／消費滿額禮'
                hid = hashlib.md5(dedup_k.encode('utf-8')).hexdigest()[:8]
                per_feed += 1
                rss_added += 1
                dept_events.append({
                    'id': f'dept-rss-{hid}',
                    'title': f'【{branch_hit}】{title_clean}',
                    'brand': brand_name,
                    'dept_branch': branch_hit,
                    'tags': tags,
                    'promo_group': promo_group,
                    'time': f"{sd or pub_dt.strftime('%Y/%m/%d')} ~ {dl}",
                    'deadline': dl,
                    'qualification': f"[{branch_hit}] {title_clean}（發布日 {pub_dt.strftime('%Y/%m/%d')}，點擊連結查看完整憑券／會員／門市適用細則）",
                    'prizes': [prize[:45]],
                    'imageUrl': 'https://images.unsplash.com/photo-1555529669-e69e7aa0ba9a?auto=format&fit=crop&w=600&q=80',
                    'activityUrl': link,
                    'officialUrl': link
                })
                if per_feed >= 6:
                    break
        except Exception as ex:
            print(f"  [百貨快報] {q_label} 失敗: {ex}")
    print(f"  [百貨快報] 誠品生活＆百貨餐飲聯名取得 {rss_added} 則")

    return dept_events


if __name__ == '__main__':
    today = datetime.now().date()
    print(f"=== 開始執行每日自動更新流程，當前基準日期: {today} ===")

    # 1. 抓取 onelife 全站活動
    onelife_events = []
    try:
        onelife_events = crawl_onelife_all()
    except Exception as ex:
        print(f"爬取 onelife 時發生例外: {ex}")

    # 若網路異常或爬取為空，回退讀取現有 events.json 內的既有活動
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_dir = os.path.dirname(script_dir)
    events_json_path = os.path.join(repo_dir, 'events.json')
    data_js_path = os.path.join(repo_dir, 'data.js')

    if not onelife_events:
        try:
            with open(events_json_path, 'r', encoding='utf-8') as f:
                old_events = json.load(f)
                onelife_events = [e for e in old_events if not e.get('id', '').startswith('ext-')]
                print(f"已從備份中載入 {len(onelife_events)} 檔原有活動")
        except Exception as e:
            print(f"載入現有 events.json 失敗: {e}")
            onelife_events = []

    # 2. 自動連線抓取 Epic Games Store 官方即時正版限免遊戲 API
    live_epic_events = fetch_live_epic_games(today)

    # 2.5 即時爬取各大品牌官網與每日優惠情報
    live_brand_events = crawl_brand_official_and_news(today)

    # 2.6 即時爬取台灣百貨公司（SOGO／新光三越／誠品生活／京站）公告與餐飲券優惠
    live_dept_events = crawl_department_stores_live(today)

    # 3. 動態生成當日最新生活情報（買一送一、壽星好康、每日賺點、稅捐處發票換禮券）
    dynamic_intelligence_events = get_dynamic_free_intelligence(today)

    # 4. 取得長期驗證的官方精選大獎活動
    additional_events = get_additional_verified_events()

    # 4.5 外送平台與行動支付回饋專區
    delivery_coupon_events = get_delivery_coupon_events()
    mobile_payment_events = get_mobile_payment_events()

    # 5. 合併所有活動並去重
    seen_ids = set()
    combined_events = []
    
    # 優先加入即時限免遊戲、品牌官網即時活動、百貨即時公告與動態情報
    for e in live_epic_events + live_brand_events + live_dept_events + dynamic_intelligence_events + additional_events + delivery_coupon_events + mobile_payment_events:
        if e['id'] not in seen_ids:
            seen_ids.add(e['id'])
            combined_events.append(e)

    for e in onelife_events:
        if e['id'] not in seen_ids:
            seen_ids.add(e['id'])
            combined_events.append(e)

    # 5. 【核心邏輯】：嚴格區隔「進行中活動」與「截止活動」
    # 已經截止的活動絕不混入進行中分類，全數放入「截止活動」專屬分頁中
    active_events = []
    expired_events = []

    for e in combined_events:
        e['entry_types'] = detect_entry_types(e)
        extracted_codes = extract_coupon_codes(e)
        if extracted_codes:
            e['coupon_codes'] = extracted_codes
        days = get_remaining_days(e.get('deadline'), today)
        if days >= 0:
            e['is_expired'] = False
            active_events.append(e)
        else:
            e['is_expired'] = True
            expired_events.append(e)

    print(f"合併總數: {len(combined_events)} 檔，進行中有效好康: {len(active_events)} 檔，截止歷史存檔: {len(expired_events)} 檔")

    # 6. 【智慧排序】：
    # 進行中活動：越快到期的排在越前面
    active_events.sort(key=lambda e: get_remaining_days(e.get('deadline'), today))
    # 截止活動：最近剛截止的排在前面
    expired_events.sort(key=lambda e: get_remaining_days(e.get('deadline'), today), reverse=True)

    # 7. 合併寫入 events.json 與 data.js (進行中在前，截止存檔在後)
    all_events_to_save = active_events + expired_events

    with open(events_json_path, 'w', encoding='utf-8') as f:
        json.dump(all_events_to_save, f, ensure_ascii=False, indent=2)

    js_content = 'window.INITIAL_EVENTS = ' + json.dumps(all_events_to_save, ensure_ascii=False) + ';'
    with open(data_js_path, 'w', encoding='utf-8') as f:
        f.write(js_content)

    # 8. 自動更新 HTML 頁面的快取版本標記，保證訪客手機即時讀取最新資料
    v_str = today.strftime('%Y%m%d%H%M')
    for html_file in ['index.html', 'share.html', 'calendar.html', 'nearby-deals.html', 'invoice-deals.html', 'bogo-monthly.html', 'birthday-monthly.html', 'payment-deals.html', 'coupons.html', 'brand.html', 'about.html']:
        h_path = os.path.join(repo_dir, html_file)
        if os.path.exists(h_path):
            try:
                with open(h_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                new_content = re.sub(r'data\.js\?v=[a-zA-Z0-9_]+', f'data.js?v={v_str}', content)
                with open(h_path, 'w', encoding='utf-8') as f:
                    f.write(new_content)
            except Exception as ex:
                print(f"更新 {html_file} 快取標記失敗: {ex}")

    # 9. 自動更新 sitemap.xml 的 lastmod 為今日日期
    sitemap_path = os.path.join(repo_dir, 'sitemap.xml')
    if os.path.exists(sitemap_path):
        try:
            today_iso = today.strftime('%Y-%m-%d')
            with open(sitemap_path, 'r', encoding='utf-8') as f:
                sm_content = f.read()
            sm_new = re.sub(r'<lastmod>\d{4}-\d{2}-\d{2}</lastmod>', f'<lastmod>{today_iso}</lastmod>', sm_content)
            with open(sitemap_path, 'w', encoding='utf-8') as f:
                f.write(sm_new)
        except Exception as ex:
            print(f"更新 sitemap.xml lastmod 失敗: {ex}")

    # 10. 自動生成 RSS 2.0 訂閱源 (feed.xml)，供 RSS / 週報工具訂閱最新 30 筆好康
    try:
        from xml.sax.saxutils import escape as xml_escape
        feed_path = os.path.join(repo_dir, 'feed.xml')
        rfc_date = today.strftime('%a, %d %b %Y %H:%M:%S +0800')
        items_xml = []
        for ev in active_events[:30]:
            ev_title = xml_escape(ev.get('title', ''))
            ev_link = xml_escape(ev.get('activityUrl') or ev.get('officialUrl') or 'https://luckygo-b74.pages.dev/')
            ev_desc = xml_escape(f"[{ev.get('brand', '官方')}] {ev.get('qualification', '')} | 截止：{ev.get('deadline') or '請見官網'}")
            ev_guid = xml_escape(f"https://luckygo-b74.pages.dev/#{ev.get('id', '')}")
            items_xml.append(
                f"    <item>\n"
                f"      <title>{ev_title}</title>\n"
                f"      <link>{ev_link}</link>\n"
                f"      <guid isPermaLink=\"false\">{ev_guid}</guid>\n"
                f"      <pubDate>{rfc_date}</pubDate>\n"
                f"      <description>{ev_desc}</description>\n"
                f"    </item>"
            )
        rss_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
            '  <channel>\n'
            '    <title>LuckyGo 台灣生活抽獎誌｜每日精選好康</title>\n'
            '    <link>https://luckygo-b74.pages.dev/</link>\n'
            '    <description>每日自動更新台灣官方抽獎、買一送一、折扣碼、壽星優惠與行動支付回饋。</description>\n'
            '    <language>zh-tw</language>\n'
            f'    <lastBuildDate>{rfc_date}</lastBuildDate>\n'
            '    <atom:link href="https://luckygo-b74.pages.dev/feed.xml" rel="self" type="application/rss+xml" />\n'
            + '\n'.join(items_xml) + '\n'
            '  </channel>\n'
            '</rss>\n'
        )
        with open(feed_path, 'w', encoding='utf-8') as f:
            f.write(rss_xml)
    except Exception as ex:
        print(f"生成 feed.xml 失敗: {ex}")

    print(f"=== 成功更新！共 {len(active_events)} 檔有效活動，已依截止日期由近至遠排序！===")

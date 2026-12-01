#!/usr/bin/env python3
"""
建置全台連鎖品牌實體門市靜態資料庫 (assets/stores-tw.json)。
資料來源（純公開開源資料，絕不爬取任何第三方優惠網站）：
1. GitHub 開源超商資料集（7-ELEVEN / 全家 / 萊爾富 / OK超商）
2. Geofabrik Taiwan OpenStreetMap (若提供 --geojsonl 參數，萃取全台灣餐飲/咖啡/速食/超市/影城/美妝)
3. 站內公開樂園／大型場館固定座標
"""

import argparse
import json
import os
import re
import time
import urllib.parse
import urllib.request

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(REPO_DIR, "assets", "stores-tw.json")

# [brandKey, storeName, lat, lon, cat]
KNOWN_LANDMARKS = [
    ["六福村", "六福村主題遊樂園", 24.8203, 121.1815, "fun"],
    ["義大遊樂世界", "義大遊樂世界", 22.7305, 120.4088, "fun"],
    ["劍湖山世界", "劍湖山世界", 23.6195, 120.5778, "fun"],
    ["麗寶樂園", "麗寶樂園渡假區", 24.3247, 120.6997, "fun"],
    ["遠雄海洋公園", "遠雄海洋公園", 23.9001, 121.6033, "fun"],
    ["小人國", "小人國主題樂園", 24.8351, 121.1873, "fun"],
    ["九族文化村", "九族文化村", 23.8686, 120.9482, "fun"],
    ["頑皮世界", "頑皮世界野生動物園", 23.2662, 120.2145, "fun"],
    ["台北君悅凱菲屋", "台北君悅酒店 凱菲屋", 25.0352, 121.5629, "restaurant"],
    ["豐FOOD海陸百匯", "大直典華 豐FOOD海陸百匯", 25.0837, 121.5553, "restaurant"],
    ["威秀影城", "台北松仁威秀 MUVIE CINEMAS", 25.0358, 121.5681, "fun"],
]

# (brand_key, cat, regex)
OSM_BRAND_PATTERNS = [
    ("7-ELEVEN", "fastfood", re.compile(r"7-?eleven|7-11|統一超商", re.I)),
    ("全家", "fastfood", re.compile(r"全家|family\s?mart", re.I)),
    ("萊爾富", "fastfood", re.compile(r"萊爾富|hi-?life", re.I)),
    ("OK超商", "fastfood", re.compile(r"^ok超商|ok\s?mart", re.I)),
    ("全聯", "fastfood", re.compile(r"全聯|px\s?mart", re.I)),
    ("家樂福", "fastfood", re.compile(r"家樂福|carrefour", re.I)),
    ("愛買", "fastfood", re.compile(r"愛買|a\.mart", re.I)),
    ("好市多", "fastfood", re.compile(r"好市多|costco", re.I)),
    ("麥當勞", "fastfood", re.compile(r"麥當勞|mcdonald", re.I)),
    ("肯德基", "fastfood", re.compile(r"肯德基|\bkfc\b", re.I)),
    ("摩斯漢堡", "fastfood", re.compile(r"摩斯|mos\s?burger", re.I)),
    ("必勝客", "fastfood", re.compile(r"必勝客|pizza\s?hut", re.I)),
    ("漢堡王", "fastfood", re.compile(r"漢堡王|burger\s?king", re.I)),
    ("21世紀風味館", "fastfood", re.compile(r"21世紀|21\s?plus", re.I)),
    ("頂呱呱", "fastfood", re.compile(r"頂呱呱|\btkk\b", re.I)),
    ("繼光香香雞", "fastfood", re.compile(r"繼光香香雞", re.I)),
    ("三商巧福", "fastfood", re.compile(r"三商巧福", re.I)),
    ("拿坡里", "fastfood", re.compile(r"拿坡里", re.I)),

    ("星巴克", "drinks", re.compile(r"星巴克|starbucks", re.I)),
    ("路易莎", "drinks", re.compile(r"路易莎|louisa", re.I)),
    ("伯朗咖啡", "drinks", re.compile(r"伯朗|mr\.?\s*brown", re.I)),
    ("cama", "drinks", re.compile(r"\bcama\b", re.I)),
    ("85度C", "drinks", re.compile(r"85度c|85°c", re.I)),
    ("CoCo都可", "drinks", re.compile(r"coco都可|都可茶飲|\bcoco\b", re.I)),
    ("迷客夏", "drinks", re.compile(r"迷客夏|milksha", re.I)),
    ("麻古茶坊", "drinks", re.compile(r"麻古|macu", re.I)),
    ("珍煮丹", "drinks", re.compile(r"珍煮丹", re.I)),
    ("春水堂", "drinks", re.compile(r"春水堂", re.I)),
    ("天仁茗茶", "drinks", re.compile(r"天仁茗茶|喫茶趣|chaffee", re.I)),
    ("日出茶太", "drinks", re.compile(r"日出茶太|chatime", re.I)),
    ("Mister Donut", "drinks", re.compile(r"mister\s*donut", re.I)),
    ("COLD STONE", "drinks", re.compile(r"cold\s*stone|酷聖石", re.I)),
    ("亞尼克", "drinks", re.compile(r"亞尼克", re.I)),
    ("莫凡彼", "drinks", re.compile(r"莫凡彼|mövenpick|movenpick", re.I)),

    ("王品/石二鍋", "restaurant", re.compile(r"石二鍋|王品牛排|西堤|陶板屋|聚日式|和牛涮|青花驕|夏慕尼|品田牧場|原燒|享鴨|肉次方|12mini", re.I)),
    ("築間", "restaurant", re.compile(r"築間", re.I)),
    ("肉多多", "restaurant", re.compile(r"肉多多|狂一鍋", re.I)),
    ("馬辣", "restaurant", re.compile(r"馬辣|問鼎", re.I)),
    ("海底撈", "restaurant", re.compile(r"海底撈", re.I)),
    ("千葉火鍋", "restaurant", re.compile(r"千葉火鍋|享千葉", re.I)),
    ("乾杯", "restaurant", re.compile(r"乾杯燒肉|老乾杯|黑毛屋", re.I)),
    ("燒肉Like", "restaurant", re.compile(r"燒肉like|yakiniku\s*like", re.I)),
    ("牛角", "restaurant", re.compile(r"牛角.*燒肉|牛角日本燒肉", re.I)),
    ("屋馬", "restaurant", re.compile(r"屋馬", re.I)),
    ("茶六", "restaurant", re.compile(r"茶六", re.I)),
    ("碳佐麻里", "restaurant", re.compile(r"碳佐麻里", re.I)),
    ("爭鮮", "restaurant", re.compile(r"爭鮮|定食8|magic\s*touch", re.I)),
    ("壽司郎", "restaurant", re.compile(r"壽司郎|sushiro", re.I)),
    ("藏壽司", "restaurant", re.compile(r"藏壽司|kura\s?sushi", re.I)),
    ("丸亀製麵", "restaurant", re.compile(r"丸[亀龜]製麵|marugame", re.I)),
    ("一風堂", "restaurant", re.compile(r"一風堂|ippudo", re.I)),
    ("花月嵐", "restaurant", re.compile(r"花月嵐", re.I)),
    ("大戶屋", "restaurant", re.compile(r"大戶屋|ootoya", re.I)),
    ("彌生軒", "restaurant", re.compile(r"彌生軒|yayoi", re.I)),
    ("開丼", "restaurant", re.compile(r"開丼", re.I)),
    ("吉豚屋", "restaurant", re.compile(r"吉豚屋", re.I)),
    ("松屋", "restaurant", re.compile(r"松屋|matsuya", re.I)),
    ("饗食天堂", "restaurant", re.compile(r"饗食天堂|饗饗|旭集|開飯川食堂|饗泰多|果然匯", re.I)),
    ("漢來海港", "restaurant", re.compile(r"漢來海港|漢來|島語", re.I)),
    ("欣葉", "restaurant", re.compile(r"欣葉", re.I)),
    ("瓦城", "restaurant", re.compile(r"瓦城|非常泰|時時香|1010湘|大心", re.I)),
    ("涓豆腐/北村", "restaurant", re.compile(r"涓豆腐|北村豆腐家|姜滿堂", re.I)),
    ("勝博殿", "restaurant", re.compile(r"勝博殿|杏子日式豬排|勝政|福勝亭", re.I)),
    ("添好運/點點心", "restaurant", re.compile(r"添好運|點點心|檀島", re.I)),
    ("薄多義/古拉爵", "restaurant", re.compile(r"薄多義|古拉爵|mo-mo-paradise", re.I)),
    ("金色三麥", "restaurant", re.compile(r"金色三麥", re.I)),
    ("貳樓", "restaurant", re.compile(r"貳樓|second\s*floor", re.I)),
    ("TGI FRIDAYS", "restaurant", re.compile(r"tgi\s*fridays|星期五餐廳", re.I)),

    ("國賓影城", "fun", re.compile(r"國賓影城|國賓大戲院", re.I)),
    ("威秀影城", "fun", re.compile(r"威秀|vieshow|muvie", re.I)),
    ("秀泰影城", "fun", re.compile(r"秀泰影城|秀泰生活", re.I)),
    ("錢櫃KTV", "fun", re.compile(r"錢櫃|cashbox", re.I)),
    ("好樂迪KTV", "fun", re.compile(r"好樂迪|holiday\s*ktv", re.I)),

    ("IKEA", "retail", re.compile(r"\bikea\b|宜家家居", re.I)),
    ("MUJI無印良品", "retail", re.compile(r"無印良品|\bmuji\b", re.I)),
    ("寶雅", "retail", re.compile(r"寶雅|\bpoya\b", re.I)),
    ("康是美", "retail", re.compile(r"康是美|cosmed", re.I)),
    ("屈臣氏", "retail", re.compile(r"屈臣氏|watsons", re.I)),
    ("誠品", "retail", re.compile(r"誠品|eslite", re.I)),
]


def fetch_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "LuckyGo-StoreBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def add_store(seen, stores, bkey, name, lat, lon, cat):
    try:
        lat_f = round(float(lat), 4)
        lon_f = round(float(lon), 4)
    except (TypeError, ValueError):
        return
    if not (21.5 <= lat_f <= 26.5 and 118.0 <= lon_f <= 122.5):
        return
    dedup = (bkey, lat_f, lon_f)
    if dedup not in seen:
        seen.add(dedup)
        stores.append([bkey, name.strip(), lat_f, lon_f, cat])


def load_cvs_github(seen, stores):
    # 1. Minato1123/taiwan-cvs-map: 7-11 & FamilyMart
    try:
        s_data = fetch_json("https://raw.githubusercontent.com/Minato1123/taiwan-cvs-map/main/src/assets/json/s_data.json")
        for row in s_data:
            nm = row.get("name") or "7-ELEVEN"
            if not nm.startswith("7-"):
                nm = "7-ELEVEN " + nm
            add_store(seen, stores, "7-ELEVEN", nm, row.get("lat"), row.get("lng"), "fastfood")
        print(f"Loaded 7-ELEVEN from Minato1123: {len(s_data)} raw")
    except Exception as ex:
        print("7-ELEVEN load warning:", ex)

    try:
        f_data = fetch_json("https://raw.githubusercontent.com/Minato1123/taiwan-cvs-map/main/src/assets/json/f_data.json")
        for row in f_data:
            nm = row.get("name") or "全家"
            add_store(seen, stores, "全家", nm, row.get("lat"), row.get("lng"), "fastfood")
        print(f"Loaded FamilyMart from Minato1123: {len(f_data)} raw")
    except Exception as ex:
        print("FamilyMart load warning:", ex)

    # 2. ctiml/convenience-store-data: Hi-Life & OK Mart (direct raw.githubusercontent.com by county, avoids API 403)
    tw_counties = [
        "台北市", "新北市", "基隆市", "桃園市", "新竹市", "新竹縣", "苗栗縣",
        "台中市", "彰化縣", "南投縣", "雲林縣", "嘉義市", "嘉義縣",
        "台南市", "高雄市", "屏東縣", "宜蘭縣", "花蓮縣", "台東縣", "澎湖縣", "金門縣"
    ]
    for folder, bkey in [("hilife", "萊爾富"), ("okmart", "OK超商")]:
        cnt = 0
        for county in tw_counties:
            dl = f"https://raw.githubusercontent.com/ctiml/convenience-store-data/master/{folder}/{urllib.parse.quote(county)}.json"
            try:
                payload = fetch_json(dl, timeout=8)
                rows = payload.get("stores", []) if isinstance(payload, dict) else payload
                for row in rows:
                    lat = row.get("lat") or row.get("y") or row.get("latitude")
                    lon = row.get("lng") or row.get("lon") or row.get("x") or row.get("longitude")
                    nm = row.get("name") or row.get("store_name") or bkey
                    if bkey not in nm:
                        nm = f"{bkey} {nm}"
                    add_store(seen, stores, bkey, nm, lat, lon, "fastfood")
                    cnt += 1
            except Exception:
                pass
        print(f"Loaded {bkey} from ctiml: {cnt} raw")


def load_osm_geojsonl(path, seen, stores):
    matched = 0
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            try:
                feat = json.loads(line)
            except Exception:
                continue
            props = feat.get("properties") or {}
            name = (props.get("name:zh") or props.get("name") or props.get("brand") or "").strip()
            if not name:
                continue
            geom = feat.get("geometry") or {}
            gtype = geom.get("type")
            coords = geom.get("coordinates")
            if not coords:
                continue
            if gtype == "Point":
                lon, lat = coords[0], coords[1]
            elif gtype == "Polygon" and coords[0]:
                ring = coords[0]
                lon = sum(p[0] for p in ring) / len(ring)
                lat = sum(p[1] for p in ring) / len(ring)
            elif gtype == "MultiPolygon" and coords[0] and coords[0][0]:
                ring = coords[0][0]
                lon = sum(p[0] for p in ring) / len(ring)
                lat = sum(p[1] for p in ring) / len(ring)
            else:
                continue

            brand_str = f"{name} {props.get('brand', '')}"
            for bkey, cat, rx in OSM_BRAND_PATTERNS:
                if rx.search(brand_str):
                    add_store(seen, stores, bkey, name, lat, lon, cat)
                    matched += 1
                    break
    print(f"Matched {matched} POIs from OSM GeoJSONSeq")


def load_overpass_taiwan(seen, stores, notes):
    """在 GitHub Actions 環境直接透過 Overpass QL 分批查詢台灣連鎖品牌門市（用台灣 bbox 避免 area 查詢失敗）"""
    tw_bbox_ov = "21.8,119.2,25.4,122.1"
    batches = [
        ("超市量販", r"全聯|家樂福|愛買|好市多|Costco"),
        ("速食連鎖", r"麥當勞|肯德基|摩斯|必勝客|漢堡王|21世紀|頂呱呱|繼光香香雞|三商巧福|拿坡里"),
        ("咖啡茶飲", r"星巴克|Starbucks|路易莎|Louisa|伯朗|cama|85度C|CoCo|迷客夏|麻古|珍煮丹|春水堂|天仁|日出茶太|Mister Donut|COLD STONE|亞尼克|莫凡彼"),
        ("火鍋燒肉", r"王品|石二鍋|西堤|陶板屋|聚日式|和牛涮|青花驕|夏慕尼|品田|原燒|築間|肉多多|狂一鍋|馬辣|問鼎|海底撈|千葉|乾杯|燒肉Like|牛角|屋馬|茶六|碳佐麻里"),
        ("日料美食街", r"爭鮮|定食8|壽司郎|藏壽司|丸亀|丸龜|一風堂|花月嵐|大戶屋|彌生軒|開丼|吉豚屋|松屋|饗食天堂|饗饗|旭集|開飯|饗泰多|漢來|欣葉"),
        ("主題餐廳", r"瓦城|時時香|大心|涓豆腐|北村豆腐家|勝博殿|杏子|福勝亭|添好運|點點心|檀島|薄多義|古拉爵|金色三麥|貳樓|FRIDAYS"),
        ("影城KTV生活", r"國賓影城|威秀|秀泰|錢櫃|好樂迪|IKEA|宜家|無印良品|MUJI|寶雅|康是美|屈臣氏|誠品"),
    ]
    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://lz4.overpass-api.de/api/interpreter",
        "https://z.overpass-api.de/api/interpreter",
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    ]
    total_matched = 0
    for label, pat in batches:
        ql = f'[out:json][timeout:45];(nwr["name"~"{pat}",i]({tw_bbox_ov});nwr["brand"~"{pat}",i]({tw_bbox_ov}););out center;'
        els = None
        for ep in endpoints:
            try:
                req = urllib.request.Request(
                    ep,
                    data=("data=" + urllib.parse.quote(ql)).encode("utf-8"),
                    headers={"User-Agent": "LuckyGo-StoreBuilder/1.0"},
                )
                with urllib.request.urlopen(req, timeout=55) as r:
                    res_json = json.loads(r.read().decode("utf-8"))
                    els = res_json.get("elements", [])
                    notes.append(f"Overpass[{label}]@{ep.split('/')[2]}={len(els)}")
                    break
            except Exception as ex:
                notes.append(f"Overpass[{label}]@{ep.split('/')[2]} ERR:{str(ex)[:60]}")
        if not els:
            continue
        for el in els:
            tags = el.get("tags") or {}
            name = (tags.get("name:zh") or tags.get("name") or tags.get("brand") or "").strip()
            if not name:
                continue
            lat = el.get("lat") or (el.get("center") or {}).get("lat")
            lon = el.get("lon") or (el.get("center") or {}).get("lon")
            if lat is None or lon is None:
                continue
            brand_str = f"{name} {tags.get('brand', '')}"
            for bkey, cat, rx in OSM_BRAND_PATTERNS:
                if rx.search(brand_str):
                    add_store(seen, stores, bkey, name, lat, lon, cat)
                    total_matched += 1
                    break
        time.sleep(1.5)
    print(f"Total Overpass matched stores: {total_matched}")
    return total_matched


def load_photon_gentle(seen, stores, notes):
    """若 Overpass 無法使用，以低併發溫和節流呼叫 Photon API 補齊主要門市"""
    hubs = [("台北", 25.0478, 121.5170), ("台中", 24.1477, 120.6736), ("高雄", 22.6273, 120.3014)]
    terms = [
        "全聯", "家樂福", "好市多", "麥當勞", "肯德基", "摩斯漢堡", "必勝客", "漢堡王",
        "星巴克", "路易莎", "85度C", "CoCo都可", "迷客夏", "春水堂",
        "石二鍋", "王品", "築間", "肉多多", "馬辣", "海底撈", "千葉火鍋", "乾杯", "屋馬", "茶六",
        "爭鮮", "壽司郎", "藏壽司", "丸亀製麵", "饗食天堂", "漢來海港", "瓦城", "金色三麥", "貳樓",
        "國賓影城", "威秀影城", "錢櫃", "好樂迪", "IKEA", "無印良品", "寶雅", "康是美", "屈臣氏", "誠品",
    ]
    added = 0
    for term in terms:
        for _, lat, lon in hubs:
            params = urllib.parse.urlencode({
                "q": term, "lat": lat, "lon": lon,
                "location_bias_scale": 0.6, "bbox": "119.2,21.8,122.1,25.4", "limit": 50
            })
            try:
                data = fetch_json(f"https://photon.komoot.io/api/?{params}", timeout=10)
                for f in data.get("features", []):
                    props = f.get("properties") or {}
                    if props.get("countrycode") != "TW":
                        continue
                    if (props.get("osm_key") or "") not in ("amenity", "shop", "tourism", "leisure", "building"):
                        continue
                    name = (props.get("name") or "").strip()
                    coords = (f.get("geometry") or {}).get("coordinates") or []
                    if not name or len(coords) < 2:
                        continue
                    for bkey, cat, rx in OSM_BRAND_PATTERNS:
                        if rx.search(name):
                            add_store(seen, stores, bkey, name, coords[1], coords[0], cat)
                            added += 1
                            break
            except Exception as ex:
                notes.append(f"Photon[{term}] ERR:{str(ex)[:40]}")
                break
            time.sleep(0.22)
    notes.append(f"Photon_added={added}")
    print(f"Photon gentle added: {added}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--geojsonl", default="", help="Optional OSM GeoJSONSeq exported from taiwan-latest.osm.pbf")
    parser.add_argument("--overpass", action="store_true", help="Query Overpass API in batched Taiwan queries")
    args = parser.parse_args()

    seen = set()
    stores = []
    notes = []

    for lm in KNOWN_LANDMARKS:
        add_store(seen, stores, lm[0], lm[1], lm[2], lm[3], lm[4])

    load_cvs_github(seen, stores)

    if args.overpass:
        ov_cnt = load_overpass_taiwan(seen, stores, notes)
        if ov_cnt < 300:
            load_photon_gentle(seen, stores, notes)

    if args.geojsonl and os.path.exists(args.geojsonl):
        load_osm_geojsonl(args.geojsonl, seen, stores)

    # 若既有的靜態圖資存在且本次 Overpass 因限流抓較少，合併既有門市以避免品牌與店數流失
    if os.path.exists(OUT_PATH):
        try:
            with open(OUT_PATH, "r", encoding="utf-8") as f:
                prev_stores = json.load(f).get("stores") or []
            if prev_stores:
                prev_brands = {s[0] for s in prev_stores if len(s) >= 5}
                new_brands = {s[0] for s in stores}
                if len(stores) < int(len(prev_stores) * 0.95) or len(new_brands) < len(prev_brands):
                    merged_from_prev = 0
                    for ps in prev_stores:
                        if len(ps) >= 5 and add_store(seen, stores, ps[0], ps[1], ps[2], ps[3], ps[4]):
                            merged_from_prev += 1
                    notes.append(f"Merged {merged_from_prev} existing stores to guard against partial Overpass limits")
        except Exception as ex:
            notes.append(f"Prev stores merge skipped: {ex}")

    stores.sort(key=lambda x: (x[0], x[2], x[3]))
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    by_cat = {}
    for s in stores:
        by_cat[s[4]] = by_cat.get(s[4], 0) + 1
    payload = {
        "updated": time.strftime("%Y-%m-%d"),
        "count": len(stores),
        "by_cat": by_cat,
        "notes": notes[:30],
        "stores": stores,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    by_cat = {}
    for s in stores:
        by_cat[s[4]] = by_cat.get(s[4], 0) + 1
    print(f"Saved {len(stores)} stores to {OUT_PATH} ({os.path.getsize(OUT_PATH)//1024} KB) | by_cat={by_cat}")


if __name__ == "__main__":
    main()

# LuckyGo 台灣生活抽獎誌 — 完整技術與營運交接文件 (Handover)

> **最後更新**：2026-12-02
> **正式上線網址**：https://luckygo-b74.pages.dev/
> **GitHub 倉庫**：`sheldonchuang/lucky-draw-tw`（分支 `main`，自動部署至 Cloudflare Pages 與 GitHub Pages）
> **商務／贊助聯繫信箱**：`luckygotwoneandonly@gmail.com`

---

## 一、目前線上核心數據快照（2026-12-01 實測）

| 項目 | 目前規模 | 資料檔案 |
| :--- | :--- | :--- |
| 站內收錄活動總數 | **705 檔**（進行中 **261 檔**、歷史存檔 **444 檔**） | [events.json](./events.json) / [data.js](./data.js) |
| 百貨公司即時公告 | **57 檔**（SOGO 21 + 新光三越 18 + 京站 6 + 誠品/聯名 12） | `dept-*` 前綴活動 |
| 壽星專區優惠 | **67 檔** | [birthday-monthly.html](./birthday-monthly.html) |
| 全台連鎖門市靜態圖資 | **30,399 間**實體門市、涵蓋 **89 個**連鎖品牌 | [stores-tw.json](./assets/stores-tw.json) |
| SSG 靜態活動單頁 | **705 頁**（活躍 261 頁納入 `sitemap.xml`） | `event/<id>.html` / [sitemap.xml](./sitemap.xml) |

---

## 二、全站頁面與功能模組架構

### 前台主要頁面
1. **[index.html](./index.html)（主站首頁）**：
   - **頂部輪播橫幅**：展示卡片標示 **「免費友情曝光」**（4 組輪播）；Email 聯繫與合作按鈕維持 **「贊助商申請」**（`mailto:luckygotwoneandonly@gmail.com?subject=LuckyGo%20贊助商申請`）。
   - **「☕ 請站長喝咖啡」小額贊助入口與彈窗（桌面＆手機雙適配）**：
     - 入口包含桌機頁首按鈕（`.btn-coffee-header`）、手機導覽列右上固定膠囊鈕（`.btn-coffee-mobile`）、第一屏輕量提示條（`.coffee-strip`）、頁尾按鈕，以及 `nearby-deals.html`／`birthday-monthly.html` 導覽列連回 `index.html?coffee=1`。
     - 點擊開啟 `#coffeeSupportModal`（`openCoffeeModal()`），含完整說明文案與「下次再說」（`closeCoffeeModal()` 退回主畫面）／「Portaly 請喝咖啡 ↗」（`https://portaly.cc/luckygo/support`）兩按鈕，並追蹤 GA4 事件 `open_coffee_modal`、`click_portaly_coffee`。
   - **快捷專區與星期智慧置頂**：速食優惠碼、咖啡手搖卷、連鎖餐廳、超市賣場（全聯／好市多／超商康康五），搭配週一～週日當日重點切換。
   - **分享防外流修正**：`getLuckyGoEventUrl()` 與 `getActiveShareUrl()` 統一導回 **`https://luckygo-b74.pages.dev/?event=xxx`**；分享圖卡（Canvas PNG）底部浮水印亦印出 `?event=xxx`，並內建 LINE / Facebook / Threads 一鍵分享。
   - **免資料庫「打包清單分享（`?list=id1,id2,id3`）」**：
     - 每張卡片與詳情 Modal 皆有 **「📦 打包」**（存於 `localStorage` `luckygo_pack_list_v1`）。
     - 底部懸浮 `#packFloatingBar` 一鍵產生 `https://luckygo-b74.pages.dev/?list=...` 網址與 Threads 推坑文案。
     - 他人點擊 `?list=` 進入時頂端自動展開 `#sharedListBanner`（「好友精選打包好康清單」），可逐一查看詳情、前往官網、一鍵全部收藏或套用再編輯。
   - **支援 URL 參數**：`?event=<id>`（開啟詳情 Modal）、`?list=<id1,id2,...>`（開啟打包清單）、`?promo=supermarket|drinks|fastfood|restaurant`（直接展開對應專區彈窗）、`?coffee=1`（開啟請站長喝咖啡彈窗）、`?q=<關鍵字>`（自動搜尋）。
2. **[nearby-deals.html](./nearby-deals.html)（📍 附近找好康互動地圖）**：
   - 使用預建靜態圖資 [stores-tw.json](./assets/stores-tw.json)（秒載 30,399 間門市）＋固定百貨地標（SOGO 忠孝/復興/天母/中壢/新竹/高雄、新光三越 信義/南西/站前/天母/台中中港/台南新天地/高雄左營、京站、樂園/Buffet）。
   - Leaflet Canvas 繪圖 + `fitBounds(radiusCircle.getBounds())` + 公制比例尺 + 北緣「半徑 X 公里範圍」標籤；點地圖任意位置保留目前縮放倍率平移並背景反查路名。
   - `pickDistributedPois` 依「6 同心圓環 × 12 方位扇區＋品牌多樣性」均勻抽樣（`1km -> 160`、`2km -> 210`、`3km -> 250`、`5km -> 310`、`10km -> 380`、`30km -> 460` 標記），避免市中心超商擠滿額度。
3. **[birthday-monthly.html](./birthday-monthly.html)（🎂 當月壽星攻略與排行程地圖）**：
   - 支援 22 縣市／門檻篩選（一人可用／免會員／免預約）、註冊死線提醒、附近地圖（一樣使用靜態 `stores-tw.json` 與 `fitBounds` + 保留縮放）、商圈一趟用最多家推薦、多點排行程與 Google Maps 路線匯出、省錢試算；單筆分享同樣導回 `/?event=xxx`。
4. **其他功能子頁**：
   - [bogo-monthly.html](./bogo-monthly.html)（買一送一／速食優惠碼）
   - [coupons.html](./coupons.html)（折扣碼庫）
   - [invoice-deals.html](./invoice-deals.html)（發票換禮券）
   - [payment-deals.html](./payment-deals.html)（行動支付回饋）
   - [brand.html](./brand.html)（品牌專頁）
   - [calendar.html](./calendar.html)（截止日行事曆）
   - [community.html](./community.html)（社群贈券與開獎回報）
   - [contact.html](./contact.html)、[about.html](./about.html)、[guide.html](./guide.html)、[privacy.html](./privacy.html)

---

## 三、站長推廣後台（[share.html](./share.html)）

網址：`https://luckygo-b74.pages.dev/share`

1. **Threads 固定儀式感欄目（對標 @dayscount 節奏・支援雲端自動發文與一鍵換文案）**：
   - **每月 28 號 20:00**：`《下個月壽星免費吃喝清單》`（導流 `/birthday-monthly`）＋`《下個月免消費抽 iPhone／機票 Top 10》`（導流首頁 `/` 與 `?list=` 一鍵打包清單），支援切換「下個月預告版／本月份整理版」。
   - **每週日 20:30**：`《下週一～週五上班族咖啡／速食買一送一生存日曆》`（自動算下週一～五精準日期，導流 `?list=`、`/bogo-monthly` 與 `/nearby-deals`）。
   - **每週四 20:00**：`《週末五六日全聯／好市多／超商康康五必買清單》`（自動算五六日精準日期，導流 `/?promo=supermarket` 與 `/nearby-deals`）。
   - 後台內建 **「🎲 換個口吻＆活動」** 按鈕與 **GitHub Actions 自動發文狀態條**（附快速跳轉 `threads-ritual.yml` 與 GitHub Secrets 設定連結）。
2. **Threads 每日自動輪換範本 1～11**：含發票共鳴、免消費、iPhone家電、壽星、咖啡早鳥與 **範本十一「🏬 百貨最新公告速報」**。
3. **FB／Dcard 社團一鍵發文中心（文案 1～10）**：含防刪文禁外連留言 `+1` 版、壽星攻略 FB／Dcard 版，以及 **FB 文案 10「百貨精華產生器」**（支援一鍵切換 全部／遠東 SOGO／新光三越／誠品生活／京站）。
4. **站務數據與週報／截圖工具**：全站流量追蹤已由 [assets/tracker.js](./assets/tracker.js) 透過單次 Supabase RPC（`record_site_visit`、`record_click_stat`）統一收錄首頁、全部子頁與 670 頁 `event/*.html` 靜態單頁，看板以 1 次查詢讀取 `daily_traffic`／`event_click_stats`（附 GA4 即時後台快速連結）；另含 Supabase 會員分享統計、週報文案複製、手機宣傳截圖一鍵複製。

---

## 四、自動化爬蟲與 GitHub Actions 排程

| 工作流檔案 | 觸發時間（台灣時間） | 腳本與功能 |
| :--- | :--- | :--- |
| [daily-update.yml](./.github/workflows/daily-update.yml) | 每日 `00:00` 及 `08:00`（支援手動觸發） | 執行 `scripts/crawler.py` 與 `scripts/build_ssg.py`，產出 `events.json`、`data.js`、`sitemap.xml`、`feed.xml`、`event/*.html` 並自動 commit/push |
| [threads-ritual.yml](./.github/workflows/threads-ritual.yml) | 每週二、三 `11:30`、每月 28 號 `20:00`、每週日 `20:30`、每週四 `20:00`（支援手動觸發與 `dry_run`） | 執行 `scripts/post_threads.py` 呼叫 Meta Threads Graph API 自動發佈：**週二三 11:30** 依序輪流發佈當日最新資料 Threads 範本 1～11（每次嚴格 1 篇）；**週四／週日／28 號** 發佈固定儀式感串文，全部連結自動附加 `?utm_source=threads` 並寫入 `assets/threads_history.json`（完成後自動 `[skip ci]` commit） |
| [fb-ritual.yml](./.github/workflows/fb-ritual.yml) | 每週二、三 `11:35`、每月 28 號 `20:05`、每週日 `20:35`、每週四 `20:05`（支援手動觸發與 `dry_run`） | 執行 `scripts/post_fb.py`（復用 Threads 內容與 Playwright 網頁截圖，轉為可點擊 `?utm_source=fb` 粉專完整貼文並上傳 `assets/fb-auto/` 圖片，透過 Meta Pages Graph API 發佈至 `Luckygotw` 粉專，記錄 `assets/fb_history.json`） |
| [ig-ritual.yml](./.github/workflows/ig-ritual.yml) | 每週二、三 `11:42`、每月 28 號 `20:12`、每週日 `20:42`、每週四 `20:12`（支援手動觸發與 `dry_run`） | 執行 `scripts/post_ig.py`（Playwright + Pillow 截取最新 `1080×1350` 4:5 網頁雙圖輪播存至 `assets/ig-auto/` 並透過 Instagram Graph API 自動發佈 Carousel，記錄 `assets/ig_history.json`） |
| [build-stores.yml](./.github/workflows/build-stores.yml) | 每月 1 號 `11:00` 及程式異動時 | 執行 `scripts/build_stores.py --overpass` 更新 `assets/stores-tw.json`（內建合併保護：若 Overpass 遇限流未達完整筆數，自動保留既有門市避免掉店數） |
| [weekly-digest.yml](./.github/workflows/weekly-digest.yml) | 每週一 `08:30` | 執行 `scripts/send_weekly_digest.py` 寄送週報 |
| [deploy-pages.yml](./.github/workflows/deploy-pages.yml) | 每次推送至 `main` | 同步部署至 GitHub Pages（Cloudflare Pages 亦監聽 `main` 自動部署） |

### 百貨自動爬蟲明細（[crawler.py](./scripts/crawler.py) `crawl_department_stores_live`）
- **遠東 SOGO**：直爬 `info.sogo.com.tw` 全館及忠孝／復興／天母／中壢／新竹／高雄館 `/newslist` 與 `/newsdate` 詳情頁，以區塊保留方式解析滿額門檻、APP 來店禮與兌換樓層。
- **新光三越**：透過官網 `/asr/token`＋`CustomWorker_V4` JSON API 抓取首頁焦點與全台 13 個分館有效活動。
- **京站時尚廣場**：直爬 `qsquare.com.tw/event-list.php` 與詳情頁 `.event-info`／`.event-section`。
- **誠品生活＆聯名快報**：因 `meet.eslite.com` 直接請求回傳 HTTP 403，透過公開 Google News RSS（`site:meet.eslite.com` 與誠品南西／松菸／新店／新板／480 及各大百貨餐飲關鍵字）追蹤近期有效活動，不繞過任何反爬蟲機制。

---

## 五、外部服務與環境密鑰

- **Supabase**：專案 URL `vqlsxubuluoedjcfapqr.supabase.co`（前台使用 anon key，含第 14 節 `daily_traffic` 與 `event_click_stats` 全站零限流流量統計；週報腳本於 GitHub Secrets 讀取 `SUPABASE_URL`、`SUPABASE_SERVICE_ROLE_KEY`、`RESEND_API_KEY`、`SMTP_USER`、`SMTP_PASS`）。
- **Meta Threads Graph API（定時自動發文）**：GitHub Secrets 需設定 `THREADS_USER_ID`、`THREADS_ACCESS_TOKEN`（需具備 `threads_basic` 與 `threads_content_publish` 權限；Token 為 60 天長效期或可透過 Graph API renew）。
- **Meta Facebook 粉專 Graph API（定時截圖發文）**：GitHub Secrets 需設定 `FB_PAGE_ID`、`FB_PAGE_ACCESS_TOKEN`（需具備 `pages_manage_posts`、`pages_read_engagement` 權限；由長效 User Token 換出的 Page Access Token 永不過期）。
- **Meta Instagram Graph API（定時截圖輪播發文）**：IG 須為創作者／商業帳號並綁定 Facebook 粉絲專頁；GitHub Secrets 需設定 `IG_USER_ID`、`IG_ACCESS_TOKEN`（權限需含 `instagram_basic`、`instagram_content_publish`、`pages_show_list`）。
- **Google Analytics 4**：`G-2ZKHDTYL1Z`
- **PWA**：[manifest.json](./manifest.json) 與 [sw.js](./sw.js)（HTML / `data.js` / `events.json` 採 Network-First，避免使用者看到舊版資料）。

---

## 六、常用維運與本機測試指令

```bash
cd /Users/sheldonair/.gemini/antigravity/scratch/lucky-draw-tw

# 1. 手動跑每日爬蟲與靜態頁面重建
python3 scripts/crawler.py && python3 scripts/build_ssg.py

# 2. 本機模擬 Threads 自動發文內容（不實際發佈）
python3 scripts/post_threads.py --pillar daily --dry-run
python3 scripts/post_threads.py --pillar m28 --dry-run
python3 scripts/post_threads.py --pillar sun --dry-run
python3 scripts/post_threads.py --pillar thu --dry-run

# 3. 檢查前端 JS 語法（macOS 內建 JavaScriptCore）
/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc -e "print('ok')"

# 4. 本機預覽網站
python3 -m http.server 8080
```

### 日常營運建議節奏
1. **雲端全自動定時發佈（已完成 Secrets 設定與 Dry-Run 驗證）**：
   - **每週二、三 11:30**：輪流單篇發佈「Threads 範本 1～11」（帶入當日 `events.json` 最新更新資料，每次一篇）。
   - **每週四 20:00**：自動發「週末五六日全聯／好市多／超商康康五必買清單」。
   - **每週日 20:30**：自動發「下週一～週五上班族生存日曆」。
   - **每月 28 號 20:00**：自動發「下個月壽星免費吃喝清單」與「下個月免消費抽 iPhone／機票 Top 10」。
2. **站長加碼手動操作（[/share](https://luckygo-b74.pages.dev/share)）**：若臨時想多發一篇或調整口吻，可點 **「🎲 換個口吻＆活動」** 直接跳轉 Threads 發佈；日常突發推坑亦可在首頁勾選 3～5 檔活動點下方「打包」，甩 `?list=...` 專屬連結給 Threads / LINE 好友。

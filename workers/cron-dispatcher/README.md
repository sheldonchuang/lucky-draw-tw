# LuckyGo 準點定時觸發器（Cloudflare Worker）

解決 GitHub Actions 免費版 `on.schedule` 常延遲 8～15 小時的問題：改由 Cloudflare Workers **Cron Triggers** 準點喚醒，並呼叫 GitHub `workflow_dispatch` API 立即執行發文與爬蟲。

## 排程對照（台灣時間 UTC+8）

| Cron (UTC) | 台灣時間 | 觸發對象 |
| :--- | :--- | :--- |
| `0 0,16 * * *` | 每日 `00:00`、`08:00` | `daily-update.yml`（全站爬蟲與 SSG 更新） |
| `30 3 * * TUE,WED` | 每週二、三 `11:30` | `threads-ritual.yml`、`fb-ritual.yml`、`ig-ritual.yml`（`pillar=daily`） |
| `30 5 * * *` | 每日 `13:30` | `threads-patrol.yml`（海巡雷達與 2～3 行回文通知） |
| `0 12 * * *` | 每日 `20:00`（僅週四或 28 號發） | `pillar=thu`（週四）與 `pillar=m28`（28 號），撞期時兩者皆觸發 |
| `30 12 * * SUN` | 每週日 `20:30` | `threads-ritual.yml`、`fb-ritual.yml`、`ig-ritual.yml`（`pillar=sun`） |

## 3 分鐘部署方式

### 方式 A：直接於本機終端機以 Wrangler 部署（推薦）
```bash
cd /Users/sheldonmbp/.gemini/antigravity/scratch/lucky-draw-tw/workers/cron-dispatcher
npx wrangler login
npx wrangler deploy
npx wrangler secret put GH_TOKEN
```
（執行 `secret put GH_TOKEN` 時，貼上你那組具 `repo` + `workflow` 權限的 GitHub Personal Access Token。）

### 方式 B：直接在 Cloudflare Dashboard 後台貼上
1. 登入 Cloudflare → **Workers & Pages** → **Create** → **Create Worker**（命名 `luckygo-cron-dispatcher`）。
2. 將 [src/index.js](./src/index.js) 內容貼入編輯器並 **Deploy**。
3. 進入該 Worker 的 **Settings → Variables and Secrets** → 新增 Secret：`GH_TOKEN`（填入 GitHub PAT）。
4. 進入 **Settings → Trigger Events → Cron Triggers**，新增上述 4 條 Cron 表達式即可。

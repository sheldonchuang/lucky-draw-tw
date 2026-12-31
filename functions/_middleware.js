// Cloudflare Pages 邊緣防護 Middleware：
// 1. 封鎖外部直接存取原始資料與內部檔案（events.json、scripts/、supabase/、HANDOVER.md、發文紀錄）
// 2. 在邊緣節點直接擋掉已知 AI 訓練／商業 SEO／腳本爬蟲（回傳 403）
// 3. 阻擋直接下載或跨站盜連 data.js（僅允許同站前端 <script> 載入）

const BLOCKED_PATHS = [
  /^\/events\.json$/i,
  /^\/scripts(\/|$)/i,
  /^\/supabase(\/|$)/i,
  /^\/\.github(\/|$)/i,
  /^\/HANDOVER\.md$/i,
  /^\/README\.md$/i,
  /^\/crawler\.log$/i
];

const BLOCKED_UA_RE = /GPTBot|OAI-SearchBot|ChatGPT-User|ClaudeBot|anthropic-ai|Bytespider|CCBot|Amazonbot|PetalBot|AhrefsBot|SemrushBot|MJ12bot|DotBot|BLEXBot|DataForSeoBot|Barkrowler|Rogerbot|SerpstatBot|ZoominfoBot|meta-externalagent|python-requests|scrapy|curl\/|wget\/|go-http-client/i;

export async function onRequest(context) {
  const { request, next } = context;
  const url = new URL(request.url);
  const pathname = url.pathname || '/';
  const ua = request.headers.get('user-agent') || '';

  // 1. 阻擋內部與原始資料檔（不影響 repo 內 Python 腳本執行）
  if (BLOCKED_PATHS.some((re) => re.test(pathname))) {
    return new Response('Not Found', {
      status: 404,
      headers: {
        'Content-Type': 'text/plain; charset=utf-8',
        'X-Robots-Tag': 'noindex, nofollow, noarchive'
      }
    });
  }

  // 2. 邊緣直接封鎖已知無導流價值之 AI／SEO／腳本爬蟲（保留 Googlebot / Bingbot）
  if (ua && BLOCKED_UA_RE.test(ua)) {
    return new Response('Forbidden', {
      status: 403,
      headers: { 'Content-Type': 'text/plain; charset=utf-8' }
    });
  }

  // 3. 保護 data.js、threads_patrol.json 與 *_history.json：禁止直接以瀏覽器網址列開啟或從外部網域盜連
  if (/^\/(data\.js|assets\/threads_patrol\.json|assets\/(threads|fb|ig)_history\.json)$/i.test(pathname)) {
    const fetchDest = (request.headers.get('sec-fetch-dest') || '').toLowerCase();
    const fetchSite = (request.headers.get('sec-fetch-site') || '').toLowerCase();
    const referer = (request.headers.get('referer') || '').toLowerCase();
    const host = url.hostname.toLowerCase();
    const isSameOriginRef = !referer || referer.includes(host) || referer.includes('luckygo-b74.pages.dev') || referer.includes('luckygo-tw.eu.org');
    if (fetchDest === 'document' || fetchSite === 'cross-site' || !isSameOriginRef) {
      return new Response('Forbidden', {
        status: 403,
        headers: {
          'Content-Type': 'text/plain; charset=utf-8',
          'X-Robots-Tag': 'noindex, nofollow, noarchive'
        }
      });
    }
  }

  return next();
}

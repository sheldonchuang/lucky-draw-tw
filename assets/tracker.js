/* LuckyGo 全站流量與點擊統計（Supabase 單次 RPC・跨首頁/子頁/SEO 靜態單頁一致追蹤） */
(function () {
  const SUPABASE_URL = 'https://vqlsxubuluoedjcfapqr.supabase.co';
  const SUPABASE_ANON_KEY = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InZxbHN4dWJ1bHVvZWRqY2ZhcHFyIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTU3NDQ0ODUsImV4cCI6MjExMTMyMDQ4NX0.1hZX7EV64NK40A-iJ-TTjBwUQCOoj5jcTzG3sRlQPXM';
  const CLOUD_NS = 'luckygo-tw';

  const TAG_CLOUD_KEYS = {
    '買一送一': 'bogo',
    '免消費即抽': 'free',
    '抽機票': 'flight',
    '抽3C': '3c',
    '登錄發票即抽': 'invoice',
    '壽星好康': 'birthday',
    '限免遊戲': 'game',
    '免費領點': 'points',
    '每週特價': 'weekly',
    '特賣會/廠拍': 'outlet'
  };

  function getTaiwanDateKey() {
    const twNow = new Date(Date.now() + 8 * 3600 * 1000);
    const y = twNow.getUTCFullYear();
    const m = String(twNow.getUTCMonth() + 1).padStart(2, '0');
    const d = String(twNow.getUTCDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  }

  function sanitizeCloudId(id) {
    return String(id || '').replace(/[^a-zA-Z0-9_-]/g, '_').slice(0, 48);
  }

  function postSupabaseRpc(fnName, payload) {
    return fetch(`${SUPABASE_URL}/rest/v1/rpc/${fnName}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        apikey: SUPABASE_ANON_KEY,
        Authorization: `Bearer ${SUPABASE_ANON_KEY}`
      },
      body: JSON.stringify(payload),
      keepalive: true
    });
  }

  function fallbackAbacusHit(key) {
    return fetch(`https://abacus.jasoncameron.dev/hit/${CLOUD_NS}/${key}`, {
      mode: 'cors',
      keepalive: true
    }).catch(() => {});
  }

  // 對外暴露活動與標籤點擊追蹤
  window.trackLuckyGoClick = function (eventId, evTags) {
    try {
      if (!eventId) return;
      const keys = [`ev-${sanitizeCloudId(eventId)}`];
      if (Array.isArray(evTags)) {
        const matched = evTags.find((t) => TAG_CLOUD_KEYS[t]);
        if (matched) keys.push(`tag-${TAG_CLOUD_KEYS[matched]}`);
      }
      postSupabaseRpc('record_click_stat', { p_keys: keys })
        .then((res) => {
          if (!res.ok) {
            keys.forEach((k) => fallbackAbacusHit(k));
          }
        })
        .catch(() => {
          keys.forEach((k) => fallbackAbacusHit(k));
        });
    } catch (e) {}
  };

  // 過濾自動化瀏覽器與爬蟲，避免機器掃描污染真實人類訪客數據
  function isAutomatedVisitor(uaStr) {
    if (navigator.webdriver === true) return true;
    return /bot\b|crawler|spider|slurp|headlesschrome|phantomjs|selenium|webdriver|puppeteer|playwright|lighthouse|pagespeed|gtmetrix|pingdom|uptimerobot|bytespider|gptbot|claudebot|ccbot|semrush|ahrefs|mj12bot|dotbot|curl\/|wget\/|python-requests|scrapy/i.test(uaStr || '');
  }

  // 管理後台 (/share) 本身不計入訪客流量
  const path = (window.location.pathname || '').toLowerCase();
  if (path.endsWith('/share') || path.endsWith('/share.html')) return;

  // 避免同一頁單次生命週期重複執行
  if (window.__luckygoVisitTracked) return;
  window.__luckygoVisitTracked = true;

  try {
    const todayKey = getTaiwanDateKey();

    // 裝置與作業系統偵測
    const ua = navigator.userAgent || '';
    if (isAutomatedVisitor(ua)) return;
    const isTablet = /iPad|Tablet|PlayBook|Silk/i.test(ua) || (/Android/i.test(ua) && !/Mobile/i.test(ua)) || (navigator.maxTouchPoints > 1 && /Macintosh/i.test(ua));
    const isMobile = !isTablet && (/Mobi|Android|iPhone|iPod|BlackBerry|IEMobile|Opera Mini/i.test(ua) || window.innerWidth <= 768);
    const deviceType = isTablet ? 'tablet' : (isMobile ? 'mobile' : 'desktop');

    let osType = 'other';
    if (/iPhone|iPad|iPod/i.test(ua) || (navigator.maxTouchPoints > 1 && /Macintosh/i.test(ua))) osType = 'ios';
    else if (/Android/i.test(ua)) osType = 'android';
    else if (/Windows/i.test(ua)) osType = 'windows';
    else if (/Mac OS X|Macintosh/i.test(ua)) osType = 'macos';

    // 來源與頁面路徑判定
    const ref = (document.referrer || '').toLowerCase();
    const search = (window.location.search || '').toLowerCase();
    const isThreads = ref.includes('threads') || search.includes('utm_source=threads');
    let sourceType = 'direct';
    if (isThreads) sourceType = 'threads';
    else if (search.includes('utm_source=fb') || ref.includes('facebook.com') || ref.includes('fb.com')) sourceType = 'fb';
    else if (search.includes('utm_source=ig') || ref.includes('instagram.com')) sourceType = 'ig';
    else if (ref.includes('google.')) sourceType = 'google';
    else if (ref && !ref.includes(window.location.hostname)) sourceType = 'other';

    const rawSearch = (window.location.search || '').replace(/([?&])ig_shot=1(&|$)/, '$1').replace(/[?&]$/, '');
    const pagePath = ((window.location.pathname || '/') + (rawSearch.length <= 48 ? rawSearch : '')).slice(0, 120) || '/';

    // UV 去重（跨全站所有頁面，以台灣日期為準）
    let prevUvDay = '';
    try {
      prevUvDay = localStorage.getItem('luckygo_sb_uv_day') || localStorage.getItem('luckygo_cloud_uv_day') || '';
    } catch (e) {}
    const isUv = prevUvDay !== todayKey;
    if (isUv) {
      try {
        localStorage.setItem('luckygo_sb_uv_day', todayKey);
        localStorage.setItem('luckygo_cloud_uv_day', todayKey);
      } catch (e) {}
    }

    // 同步維護本機歷史紀錄（離線／瞬間快取備援）
    try {
      const history = JSON.parse(localStorage.getItem('luckygo_traffic_history') || '{}');
      if (!history[todayKey]) {
        history[todayKey] = { pv: 0, uv: 0, threads: 0, direct: 0, other: 0, visitors: [] };
      }
      history[todayKey].pv = (history[todayKey].pv || 0) + 1;
      if (isUv) history[todayKey].uv = (history[todayKey].uv || 0) + 1;
      if (isThreads) history[todayKey].threads = (history[todayKey].threads || 0) + 1;
      else history[todayKey].direct = (history[todayKey].direct || 0) + 1;
      localStorage.setItem('luckygo_traffic_history', JSON.stringify(history));
    } catch (e) {}

    // 寫入 Supabase 單次原子 RPC
    postSupabaseRpc('record_site_visit', {
      p_stat_date: todayKey,
      p_is_uv: isUv,
      p_is_threads: isThreads,
      p_device: deviceType,
      p_os: osType,
      p_page_path: pagePath,
      p_source: sourceType
    })
      .then((res) => {
        if (!res.ok) {
          // 若 Supabase SQL 尚未部署（404），暫時降級寫入 Abacus 避免漏記
          fallbackAbacusHit(`pv-${todayKey}`);
          if (isUv) fallbackAbacusHit(`uv-${todayKey}`);
          if (isThreads) fallbackAbacusHit(`threads-${todayKey}`);
        }
      })
      .catch(() => {
        fallbackAbacusHit(`pv-${todayKey}`);
        if (isUv) fallbackAbacusHit(`uv-${todayKey}`);
        if (isThreads) fallbackAbacusHit(`threads-${todayKey}`);
      });
  } catch (e) {}
})();

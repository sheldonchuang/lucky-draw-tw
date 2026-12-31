/* LuckyGo「我用過了」實測回報模組（日系文青紙感・免先登入即填・Supabase 雲端同步＋本機備援） */
(function () {
  const SUPABASE_URL = 'https://vqlsxubuluoedjcfapqr.supabase.co';
  const SUPABASE_ANON_KEY = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InZxbHN4dWJ1bHVvZWRqY2ZhcHFyIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTU3NDQ0ODUsImV4cCI6MjExMTMyMDQ4NX0.1hZX7EV64NK40A-iJ-TTjBwUQCOoj5jcTzG3sRlQPXM';
  const LOCAL_KEY = 'luckygo_deal_reports_v1';

  let remoteLoaded = false;
  let allReports = [];
  let activeEventId = '';
  let activeEventTitle = '';
  let selectedRating = 5;

  function loadLocalReports() {
    try {
      const parsed = JSON.parse(localStorage.getItem(LOCAL_KEY) || '[]');
      return Array.isArray(parsed) ? parsed : [];
    } catch (_) {
      return [];
    }
  }

  function saveLocalReports(rows) {
    try {
      localStorage.setItem(LOCAL_KEY, JSON.stringify(rows.slice(0, 120)));
    } catch (_) {}
  }

  function esc(s) {
    return String(s || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function getTodayYmd() {
    const twNow = new Date(Date.now() + 8 * 3600 * 1000);
    return twNow.toISOString().slice(0, 10);
  }

  function injectStyles() {
    if (document.getElementById('dr-style')) return;
    const style = document.createElement('style');
    style.id = 'dr-style';
    style.textContent = `
      .dr-bar {
        display: flex; align-items: center; justify-content: space-between; gap: 0.5rem;
        margin-top: 0.55rem; padding-top: 0.5rem; border-top: 1px dashed #E5E0D8;
        font-size: 0.74rem; color: #7A7670; flex-wrap: wrap;
      }
      .dr-summary { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; min-width: 0; }
      .dr-stat-ok { color: #4E5B48; font-weight: 600; }
      .dr-stat-warn { color: #9B524A; font-weight: 600; }
      .dr-btn {
        border: 1px solid #D8CFC4; background: #F5F2EB; color: #2C2B29;
        padding: 0.24rem 0.62rem; border-radius: 3px; font-size: 0.73rem; font-weight: 600;
        cursor: pointer; white-space: nowrap; font-family: inherit;
        transition: all 0.45s cubic-bezier(0.22,1,0.36,1);
      }
      .dr-btn:hover { background: #4E5B48; border-color: #4E5B48; color: #F9F8F6; }
      .dr-modal-backdrop {
        position: fixed; inset: 0; background: rgba(44,43,41,0.48); z-index: 12000;
        display: none; align-items: center; justify-content: center; padding: 1rem;
      }
      .dr-modal-backdrop.open { display: flex; }
      .dr-modal {
        width: 100%; max-width: 460px; max-height: 92vh; overflow-y: auto;
        background: #F9F8F6; color: #2C2B29; border: 1px solid #D8CFC4; border-radius: 3px;
        padding: 1.35rem 1.4rem;
      }
      .dr-modal h3 { font-family: 'Shippori Mincho','Noto Serif TC',serif; font-size: 1.15rem; margin: 0 0 0.25rem; color: #2C2B29; }
      .dr-subtitle { font-size: 0.8rem; color: #7A7670; margin-bottom: 0.85rem; line-height: 1.5; }
      .dr-hint {
        background: #EFECE4; border: 1px solid #E5E0D8; border-radius: 3px;
        padding: 0.5rem 0.75rem; font-size: 0.76rem; color: #5C5852; margin-bottom: 0.9rem; line-height: 1.5;
      }
      .dr-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.65rem; }
      .dr-field { display: flex; flex-direction: column; gap: 0.25rem; margin-bottom: 0.7rem; }
      .dr-field label { font-size: 0.76rem; font-weight: 600; color: #4E5B48; }
      .dr-input {
        width: 100%; padding: 0.48rem 0.65rem; border: 1px solid #D8CFC4; border-radius: 3px;
        background: #FFFFFF; color: #2C2B29; font-size: 0.86rem; font-family: inherit;
      }
      .dr-stars { display: flex; gap: 0.25rem; align-items: center; }
      .dr-star {
        border: none; background: none; font-size: 1.25rem; cursor: pointer; color: #D8CFC4; padding: 0 2px;
      }
      .dr-star.on { color: #A66E53; }
      .dr-actions { display: flex; justify-content: flex-end; gap: 0.5rem; margin-top: 0.75rem; }
      .dr-btn-cancel {
        border: 1px solid #D8CFC4; background: #F5F2EB; color: #2C2B29;
        padding: 0.48rem 0.95rem; border-radius: 3px; font-size: 0.84rem; cursor: pointer;
      }
      .dr-btn-submit {
        border: 1px solid #4E5B48; background: #4E5B48; color: #F9F8F6;
        padding: 0.48rem 1.15rem; border-radius: 3px; font-size: 0.84rem; font-weight: 600; cursor: pointer;
      }
      .dr-recent-list { margin-top: 0.85rem; padding-top: 0.75rem; border-top: 1px solid #E5E0D8; display: grid; gap: 0.45rem; }
      .dr-recent-item { font-size: 0.76rem; color: #5C5852; background: #F5F2EB; padding: 0.45rem 0.65rem; border-radius: 2px; line-height: 1.5; }
    `;
    document.head.appendChild(style);
  }

  function ensureModal() {
    if (document.getElementById('drModalBackdrop')) return;
    injectStyles();
    const wrap = document.createElement('div');
    wrap.id = 'drModalBackdrop';
    wrap.className = 'dr-modal-backdrop';
    wrap.innerHTML = `
      <div class="dr-modal" role="dialog" aria-modal="true" aria-labelledby="drModalTitle">
        <h3 id="drModalTitle">回報使用狀況</h3>
        <div class="dr-subtitle" id="drModalSub"></div>
        <div class="dr-hint">✨ 免登入即可直接回報！幫其他脆友避雷或確認優惠仍有效。</div>
        <form id="drForm">
          <div class="dr-grid">
            <div class="dr-field">
              <label for="drDate">使用日期 *</label>
              <input id="drDate" class="dr-input" type="date" required>
            </div>
            <div class="dr-field">
              <label for="drResult">結果 *</label>
              <select id="drResult" class="dr-input" required>
                <option value="success">✅ 成功用到了</option>
                <option value="failed">⚠️ 無法使用／已結束</option>
              </select>
            </div>
          </div>
          <div class="dr-grid">
            <div class="dr-field">
              <label for="drSaved">省下金額（元・選填）</label>
              <input id="drSaved" class="dr-input" type="number" min="0" max="500000" placeholder="例：150">
            </div>
            <div class="dr-field">
              <label for="drBranch">門市／通路（選填）</label>
              <input id="drBranch" class="dr-input" type="text" maxlength="60" placeholder="例：台北信義店">
            </div>
          </div>
          <div class="dr-field">
            <label for="drSpent">這次總共花了多少（元・選填）</label>
            <input id="drSpent" class="dr-input" type="number" min="0" max="500000" placeholder="讓大家參考實際大概要準備多少錢">
          </div>
          <div class="dr-field">
            <label>推薦指數</label>
            <div class="dr-stars" id="drStars"></div>
          </div>
          <div class="dr-field">
            <label for="drNote">補充說明／避雷提醒（選填）</label>
            <textarea id="drNote" class="dr-input" rows="2" maxlength="240" placeholder="例如：店員說要提前三天預約，當天去被拒絕"></textarea>
          </div>
          <div class="dr-actions">
            <button type="button" class="dr-btn-cancel" id="drCancelBtn">取消</button>
            <button type="submit" class="dr-btn-submit" id="drSubmitBtn">送出回報</button>
          </div>
        </form>
        <div class="dr-recent-list" id="drRecentList" style="display:none;"></div>
      </div>
    `;
    document.body.appendChild(wrap);
    wrap.addEventListener('click', (e) => {
      if (e.target === wrap) closeModal();
    });
    document.getElementById('drCancelBtn').addEventListener('click', closeModal);
    document.getElementById('drForm').addEventListener('submit', handleSubmit);
    renderStars();
  }

  function renderStars() {
    const box = document.getElementById('drStars');
    if (!box) return;
    box.innerHTML = [1, 2, 3, 4, 5].map((n) =>
      `<button type="button" class="dr-star ${n <= selectedRating ? 'on' : ''}" data-star="${n}" aria-label="${n} 星">★</button>`
    ).join('');
    box.querySelectorAll('.dr-star').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectedRating = Number(btn.dataset.star) || 5;
        renderStars();
      });
    });
  }

  function closeModal() {
    const el = document.getElementById('drModalBackdrop');
    if (el) el.classList.remove('open');
  }

  function getEventReports(eventId) {
    return allReports.filter((r) => String(r.event_id) === String(eventId));
  }

  function renderRecentInModal(eventId) {
    const listEl = document.getElementById('drRecentList');
    if (!listEl) return;
    const rows = getEventReports(eventId).slice(0, 5);
    if (!rows.length) {
      listEl.style.display = 'none';
      return;
    }
    listEl.style.display = 'grid';
    listEl.innerHTML = `<div style="font-size:0.74rem;font-weight:700;color:#4E5B48;">近期網友實測紀錄（${rows.length}）</div>` +
      rows.map((r) => {
        const tag = r.result === 'success' ? '✅ 成功' : '⚠️ 失敗';
        const meta = [
          esc(r.used_date || ''),
          r.branch ? esc(r.branch) : '',
          r.saved_amount ? `省 $${Number(r.saved_amount).toLocaleString()}` : '',
          r.rating ? `★${r.rating}` : ''
        ].filter(Boolean).join(' · ');
        return `<div class="dr-recent-item"><strong>${tag}</strong> ${meta}${r.note ? `<br>${esc(r.note)}` : ''}</div>`;
      }).join('');
  }

  window.openDealReportModal = function (eventId, eventTitle) {
    ensureModal();
    activeEventId = String(eventId || '');
    activeEventTitle = String(eventTitle || '');
    document.getElementById('drModalSub').textContent = activeEventTitle;
    document.getElementById('drDate').value = getTodayYmd();
    document.getElementById('drResult').value = 'success';
    document.getElementById('drSaved').value = '';
    document.getElementById('drBranch').value = '';
    document.getElementById('drSpent').value = '';
    document.getElementById('drNote').value = '';
    selectedRating = 5;
    renderStars();
    renderRecentInModal(activeEventId);
    document.getElementById('drModalBackdrop').classList.add('open');
  };

  function showMiniToast(msg) {
    const t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = 'position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:#2C2B29;color:#F9F8F6;padding:0.5rem 1.05rem;border-radius:3px;font-size:0.84rem;z-index:13000;';
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 2400);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const btn = document.getElementById('drSubmitBtn');
    btn.disabled = true;
    const savedRaw = document.getElementById('drSaved').value.trim();
    const spentRaw = document.getElementById('drSpent').value.trim();
    const payload = {
      event_id: activeEventId,
      event_title: activeEventTitle.slice(0, 120),
      used_date: document.getElementById('drDate').value || getTodayYmd(),
      result: document.getElementById('drResult').value === 'failed' ? 'failed' : 'success',
      saved_amount: savedRaw === '' ? null : Math.max(0, Number(savedRaw) || 0),
      spent_amount: spentRaw === '' ? null : Math.max(0, Number(spentRaw) || 0),
      branch: document.getElementById('drBranch').value.trim().slice(0, 60),
      rating: selectedRating,
      note: document.getElementById('drNote').value.trim().slice(0, 240)
    };

    let storedRemote = false;
    try {
      const res = await fetch(`${SUPABASE_URL}/rest/v1/deal_reports`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          apikey: SUPABASE_ANON_KEY,
          Authorization: `Bearer ${SUPABASE_ANON_KEY}`,
          Prefer: 'return=representation'
        },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        storedRemote = true;
      }
    } catch (_) {}

    const localRow = { ...payload, created_at: new Date().toISOString() };
    allReports.unshift(localRow);
    const localRows = loadLocalReports();
    localRows.unshift(localRow);
    saveLocalReports(localRows);

    btn.disabled = false;
    closeModal();
    window.hydrateDealReports();
    showMiniToast(storedRemote ? '感謝回報！已即時更新實測統計。' : '感謝回報！已記錄於本機（待 Supabase 啟用 deal_reports）。');
  }

  function buildSummaryHtml(eventId) {
    const rows = getEventReports(eventId);
    if (!rows.length) {
      return '<span>尚無實測回報</span>';
    }
    const total = rows.length;
    const okCount = rows.filter((r) => r.result === 'success').length;
    const rate = Math.round((okCount / total) * 100);
    const rated = rows.filter((r) => Number(r.rating) > 0);
    const avgStar = rated.length ? (rated.reduce((s, r) => s + Number(r.rating), 0) / rated.length).toFixed(1) : '';
    const latestNote = rows.find((r) => r.note);
    const cls = rate >= 60 ? 'dr-stat-ok' : 'dr-stat-warn';
    const notePreview = latestNote ? `｜「${esc(latestNote.note.slice(0, 18))}${latestNote.note.length > 18 ? '…' : ''}」` : '';
    return `<span class="${cls}">實測成功率 ${rate}%（${total} 次）</span>${avgStar ? `<span>★${avgStar}</span>` : ''}${notePreview ? `<span style="color:#7A7670;">${notePreview}</span>` : ''}`;
  }

  window.hydrateDealReports = function (root) {
    injectStyles();
    const scope = root || document;
    scope.querySelectorAll('[data-dr-event-id]').forEach((slot) => {
      const id = slot.getAttribute('data-dr-event-id');
      const title = slot.getAttribute('data-dr-event-title') || '';
      slot.className = 'dr-bar';
      slot.innerHTML = `<div class="dr-summary">${buildSummaryHtml(id)}</div><button type="button" class="dr-btn">我用過了</button>`;
      const btn = slot.querySelector('.dr-btn');
      if (btn) {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          window.openDealReportModal(id, title);
        });
      }
    });
  };

  async function init() {
    allReports = loadLocalReports();
    window.hydrateDealReports();
    if (remoteLoaded) return;
    remoteLoaded = true;
    try {
      const res = await fetch(`${SUPABASE_URL}/rest/v1/deal_reports?select=*&order=created_at.desc&limit=300`, {
        headers: { apikey: SUPABASE_ANON_KEY, Authorization: `Bearer ${SUPABASE_ANON_KEY}` }
      });
      if (res.ok) {
        const remote = await res.json();
        if (Array.isArray(remote)) {
          allReports = remote;
          window.hydrateDealReports();
        }
      }
    } catch (_) {}
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();

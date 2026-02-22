/** KOC Union — Professional Document Management */

function getApiBase() {
  const origin = (window.location.origin || '').replace(/\/$/, '');
  if (origin && origin !== 'null' && !origin.startsWith('file:'))
    return origin + '/api';
  return 'http://127.0.0.1:8765/api';
}
const API = getApiBase();
const AUTH_TOKEN_KEY = 'koc_auth_token';

function getAuthToken() {
  try {
    return localStorage.getItem(AUTH_TOKEN_KEY) || '';
  } catch (_) {
    return '';
  }
}
function setAuthToken(token) {
  try {
    if (token) localStorage.setItem(AUTH_TOKEN_KEY, token);
    else localStorage.removeItem(AUTH_TOKEN_KEY);
  } catch (_) {}
}

function showLoginScreen() {
  document.getElementById('loginScreen').style.display = 'flex';
  document.getElementById('appContent').style.display = 'none';
}
function hideLoginScreen() {
  document.getElementById('loginScreen').style.display = 'none';
  document.getElementById('appContent').style.display = '';
}

const labels = {
  docType: { memo: 'مذكرة', meeting: 'اجتماع', report: 'تقرير' },
  found: (n) => n === 1 ? 'وثيقة واحدة' : `${n} وثيقة`,
  noDocs: 'لا توجد وثائق',
  errorLoad: 'خطأ في التحميل',
  table: 'جدول', linkedDocs: 'الوثائق المرتبطة', similarDocs: 'وثائق مشابهة',
  noLinks: 'لا توجد روابط',
  linkPlaceholder: 'رقم الوثيقة', references: 'مراجع', related: 'ذات صلة',
  sequence: 'تسلسل', topic: 'موضوع', link: 'ربط', openPdf: 'فتح PDF',
  subject: 'الموضوع', details: 'التفاصيل', saveChanges: 'حفظ',
  extractedContent: 'المحتوى المستخرج', saved: 'تم الحفظ', saveFailed: 'فشل الحفظ',
  invalidLinkId: 'أدخل رقم وثيقة صحيح', linkAdded: 'تم الربط', linkFailed: 'فشل الربط',
  importing: 'جاري المعالجة...',   collectionSuccess: (r) => {
    const p = r?.processed ?? r;
    const w = r?.with_text;
    const links = r?.links;
    if (typeof p === 'number' && (w != null || links)) {
      let msg = `تم معالجة ${p} وثيقة`;
      if (w != null) msg += ` • ${w} بها نص`;
      const refs = links?.references ?? 0, seq = links?.sequence ?? 0, topics = links?.topic ?? 0;
      if (refs + seq + topics) msg += ` • ${refs + seq + topics} ربط (محتوى)`;
      return msg;
    }
    return `تم معالجة ${p} وثيقة`;
  },
  exportText: 'تم التصدير', subjectAdded: 'تم إضافة الموضوع', subjectFailed: 'فشل',
  exportSuccess: 'تم التصدير', backupSuccess: 'تم النسخ الاحتياطي',
  rescan: 'إعادة التحليل', rescanSuccess: 'تم إعادة التحليل',
  aiOn: 'AI متاح', aiOff: 'AI غير متاح'
};

let debounceTimer, currentTab = 'dashboard';
let currentUser = null;

async function fetchApi(path, opts = {}) {
  const token = getAuthToken();
  const headers = { ...(opts.headers || {}) };
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const res = await fetch(API + path, { ...opts, headers });
  if (res.status === 401) {
    setAuthToken('');
    showLoginScreen();
    let msg = 'يجب تسجيل الدخول';
    try {
      const j = await res.json().catch(() => ({}));
      if (j.message) msg = j.message;
    } catch (_) {}
    throw new Error(msg);
  }
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function showToast(msg, type = 'success') {
  const c = document.getElementById('toastContainer');
  const el = document.createElement('div');
  el.className = 'toast' + (type === 'error' ? ' toast-error' : '');
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function escapeHtml(s) {
  if (s == null) return '';
  const d = document.createElement('div');
  d.textContent = String(s);
  return d.innerHTML;
}

function switchTab(tab) {
  currentTab = tab;
  document.querySelectorAll('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.tab === tab));
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.id === tab + 'View'));
  if (tab === 'dashboard') loadDashboard();
  else if (tab === 'chat') loadChat();
  else if (tab === 'documents') loadDocuments();
  else if (tab === 'clusters') loadClusters();
  else if (tab === 'suggestions') loadSuggestions();
  else if (tab === 'graph') loadGraph();
  else if (tab === 'timeline') loadTimeline();
  else if (tab === 'ai-settings') loadAiSettings();
}

async function loadDashboard() {
  try {
    const stats = await fetchApi('/stats');
    const onboardingCard = document.getElementById('onboardingCard');
    if (onboardingCard) onboardingCard.style.display = (stats.total_documents || 0) === 0 ? 'block' : 'none';
    document.getElementById('kpiTotal').textContent = stats.total_documents;
    document.getElementById('kpiItems').textContent = stats.total_items ?? stats.total_documents;
    document.getElementById('kpiLinks').textContent = stats.topic_links_count ?? stats.links_count ?? 0;
    document.getElementById('kpiMemos').textContent = stats.by_type.memo || 0;
    document.getElementById('kpiMeetings').textContent = stats.by_type.meeting || 0;
    document.getElementById('kpiReports').textContent = stats.by_type.report || 0;
    document.getElementById('statTotal').textContent = stats.total_documents;
    document.getElementById('statItems').textContent = stats.total_items ?? stats.total_documents;
    document.getElementById('statLinks').textContent = stats.links_count || 0;
    const el = document.getElementById('recentDocs');
    el.innerHTML = (stats.recent || []).map(d => `
      <div class="recent-item" data-id="${d.id}">
        <span class="recent-file">${escapeHtml(d.filename)}</span>
        <span class="recent-meta">${labels.docType[d.doc_type] || labels.docType.memo}</span>
      </div>
    `).join('') || '<p style="color:var(--text-muted)">لا توجد وثائق</p>';
    el.querySelectorAll('.recent-item').forEach(e => e.addEventListener('click', () => openDetail(parseInt(e.dataset.id))));
    bindKpiClicks();
    loadCorpusSummary();
  } catch (_) {}
}

function bindKpiClicks() {
  document.querySelectorAll('.kpi-card--clickable').forEach(card => {
    card.onclick = () => handleKpiClick(card.dataset.kpi);
  });
}

function getSelectedDocIds() {
  return Array.from(document.querySelectorAll('.doc-select:checked')).map(c => parseInt(c.dataset.docId)).filter(id => !isNaN(id));
}

async function bulkUpdateField(field) {
  const ids = getSelectedDocIds();
  if (!ids.length) { showToast('لم تختر وثائق', 'error'); return; }
  const label = field === 'subject' ? 'الموضوع' : 'النوع';
  const val = field === 'subject' ? prompt('أدخل الموضوع الجديد:') : prompt('النوع (memo/meeting/report):');
  if (val === null) return;
  const v = val.trim();
  if (!v) { showToast('لم تُدخل قيمة', 'error'); return; }
  const payload = { doc_ids: ids };
  if (field === 'subject') payload.subject = v; else payload.doc_type = v;
  try {
    const r = await fetch(API + '/documents/bulk-update', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.detail || d.error || 'فشل');
    showToast('تم تحديث ' + (d.updated || ids.length) + ' وثيقة');
    document.getElementById('btnBulkClear').click();
    loadDocuments(); loadDashboard();
  } catch (e) { showToast(e.message || 'فشل', 'error'); }
}

async function bulkSoftDelete() {
  const ids = getSelectedDocIds();
  if (!ids.length) { showToast('لم تختر وثائق', 'error'); return; }
  if (!confirm('حذف ' + ids.length + ' وثيقة مؤقتاً؟ يمكن استعادتها لاحقاً.')) return;
  try {
    for (const id of ids) {
      await fetch(API + '/documents/' + id + '/soft-delete', { method: 'POST' });
    }
    showToast('تم الحذف المؤقت');
    document.getElementById('btnBulkClear').click();
    loadDocuments(); loadDashboard();
  } catch (e) { showToast(e.message || 'فشل', 'error'); }
}

function bindBulkSelect() {
  const selectAll = document.getElementById('selectAllDocs');
  const bulkEl = document.getElementById('bulkActions');
  const checkboxes = document.querySelectorAll('.doc-select');
  const updateBulk = () => {
    const n = getSelectedDocIds().length;
    bulkEl.style.display = n ? 'flex' : 'none';
    if (selectAll) selectAll.checked = n && n === checkboxes.length;
  };
  selectAll?.addEventListener('change', () => {
    checkboxes.forEach(c => c.checked = selectAll.checked);
    updateBulk();
  });
  checkboxes.forEach(c => c.addEventListener('change', updateBulk));
}

function handleKpiClick(kpi) {
  const filterType = document.getElementById('filterType');
  const tabByKpi = {
    total: 'documents',
    items: 'documents',
    links: 'graph',
    memo: 'documents',
    meeting: 'documents',
    report: 'documents'
  };
  const tab = tabByKpi[kpi] || 'documents';
  if (tab === 'documents') {
    if (filterType) filterType.value = kpi === 'total' || kpi === 'items' ? '' : kpi;
    switchTab('documents');
    loadDocuments();
  } else {
    switchTab(tab);
    if (tab === 'graph') loadGraph();
    else if (tab === 'clusters') loadClusters();
  }
}

async function loadCorpusSummary() {
  const el = document.getElementById('corpusSummary');
  if (!el) return;
  el.innerHTML = '<p class="summary-loading">جاري إنشاء الملخص...</p>';
  try {
    const r = await fetchApi('/corpus/summary');
    el.innerHTML = `<p class="summary-text">${escapeHtml(r.summary || '').replace(/\n/g, '<br>')}</p>`;
  } catch (_) {
    el.innerHTML = '<p class="summary-text">تعذر تحميل الملخص. تأكد من تشغيل AI.</p>';
  }
}

const CHAT_STORAGE_KEY = 'koc_chat_history';
let chatHistory = [];

function loadChatHistoryFromStorage() {
  try {
    const raw = localStorage.getItem(CHAT_STORAGE_KEY);
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr)) chatHistory = arr;
    }
  } catch (_) {}
}

function saveChatHistoryToStorage() {
  try {
    localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(chatHistory));
  } catch (_) {}
}

const chatSuggestions = [
  'ما المواضيع الرئيسية في الوثائق؟',
  'لخص المحتوى',
  'ما التفاصيل حول الاجتماعات؟',
  'ما المذكرات الصادرة حديثاً؟',
  'ما التقارير المتعلقة بالمشاريع؟'
];

function renderChatMessages() {
  const wrap = document.getElementById('chatMessages');
  if (!wrap) return;
  wrap.innerHTML = '';
  chatHistory.forEach(m => {
    const div = document.createElement('div');
    div.className = 'chat-msg ' + (m.role === 'user' ? 'user' : 'assistant');
    const bubble = document.createElement('div');
    bubble.className = 'chat-bubble';
    bubble.textContent = m.text || '';
    div.appendChild(bubble);
    wrap.appendChild(div);
  });
}

async function loadChat() {
  const wrap = document.getElementById('chatMessages');
  if (!wrap) return;
  if (chatHistory.length === 0) {
    const chips = chatSuggestions.map(q => `<button class="chat-suggestion-chip" data-query="${escapeHtml(q)}">${escapeHtml(q)}</button>`).join('');
    wrap.innerHTML = '<div class="chat-welcome"><p>اسأل عن محتوى الوثائق:</p><div class="chat-suggestions">' + chips + '</div></div>';
    wrap.querySelectorAll('.chat-suggestion-chip').forEach(btn => {
      btn.addEventListener('click', () => {
        document.getElementById('chatInput').value = btn.dataset.query;
        sendChatMessage();
      });
    });
  } else {
    renderChatMessages();
    const clearBtn = document.getElementById('chatClearBtn');
    if (clearBtn) clearBtn.style.display = 'inline-block';
  }
  document.getElementById('chatInput')?.focus();
}

async function sendChatMessage() {
  const input = document.getElementById('chatInput');
  const query = (input?.value || '').trim();
  if (!query) return;
  const wrap = document.getElementById('chatMessages');
  wrap.querySelector('.chat-welcome')?.remove();
  wrap.innerHTML += `<div class="chat-msg user"><div class="chat-bubble">${escapeHtml(query)}</div></div>`;
  input.value = '';
  wrap.innerHTML += '<div class="chat-msg assistant typing"><div class="chat-bubble">جاري الإجابة...</div></div>';
  wrap.scrollTop = wrap.scrollHeight;
  let answer = '';
  try {
    const r = await fetchApi('/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query }) });
    answer = r.answer || 'لا توجد إجابة.';
    wrap.querySelector('.typing .chat-bubble').textContent = answer;
    wrap.querySelector('.typing')?.classList.remove('typing');
  } catch (e) {
    answer = e.message || 'خطأ في الإجابة.';
    wrap.querySelector('.typing .chat-bubble').textContent = answer;
    wrap.querySelector('.typing')?.classList.remove('typing');
  }
  chatHistory.push({ role: 'user', text: query });
  chatHistory.push({ role: 'assistant', text: answer });
  saveChatHistoryToStorage();
  const clearBtn = document.getElementById('chatClearBtn');
  if (clearBtn) clearBtn.style.display = 'inline-block';
  wrap.scrollTop = wrap.scrollHeight;
}

async function loadClusters() {
  const el = document.getElementById('clustersList');
  if (!el) return;
  el.innerHTML = '<div class="loading-state">جاري تحميل المجموعات...</div>';
  try {
    const r = await fetchApi('/ml/clusters?n_clusters=10');
    if (!r.clusters || r.clusters.length === 0) {
      el.innerHTML = '<p style="color:var(--text-muted)">لا توجد مجموعات. قم بمعالجة المجموعة أولاً.</p>';
      return;
    }
    el.innerHTML = r.clusters.map(c => `
      <div class="cluster-card">
        <h4>${escapeHtml(c.label)}</h4>
        <p>${c.doc_ids.length} وثيقة</p>
        <div class="cluster-docs">${c.doc_ids.slice(0, 5).map(id => `<span class="doc-tag" data-id="${id}">#${id}</span>`).join(' ')}${c.doc_ids.length > 5 ? '...' : ''}</div>
      </div>
    `).join('');
    el.querySelectorAll('.doc-tag').forEach(t => t.addEventListener('click', () => openDetail(parseInt(t.dataset.id))));
  } catch (e) {
    el.innerHTML = `<p style="color:var(--danger)">${escapeHtml(e.message || 'خطأ')}</p>`;
  }
}

function highlightSearch(text, query) {
  if (!text || !query || query.length < 2) return escapeHtml(text || '');
  const q = query.trim().replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  try {
    const re = new RegExp(`(${q})`, 'gi');
    return escapeHtml(text || '').replace(re, '<mark>$1</mark>');
  } catch (_) { return escapeHtml(text || ''); }
}

async function loadDocuments() {
  const params = new URLSearchParams();
  const search = document.getElementById('searchInput')?.value?.trim();
  const docType = document.getElementById('filterType')?.value;
  const subject = document.getElementById('filterSubject')?.value?.trim();
  const dateFrom = document.getElementById('filterDateFrom')?.value;
  const dateTo = document.getElementById('filterDateTo')?.value;
  const sort = document.getElementById('filterSort')?.value || 'date';
  const semantic = document.getElementById('filterSemantic')?.checked;
  if (search) params.set('search', search);
  if (docType) params.set('doc_type', docType);
  if (subject) params.set('subject', subject);
  if (dateFrom) params.set('date_from', dateFrom);
  if (dateTo) params.set('date_to', dateTo);
  if (selectedSubjectId) params.set('subject_id', selectedSubjectId);
  if (semantic) params.set('semantic', '1');
  params.set('sort', sort);
  params.set('limit', 200);

  document.getElementById('loading').style.display = 'block';
  document.getElementById('empty').style.display = 'none';
  let items = [], total = null;
  try {
    try {
      const itemsRes = await fetchApi('/items?' + params);
      items = Array.isArray(itemsRes) ? itemsRes : (itemsRes.items || []);
      total = itemsRes.total;
    } catch (itemsErr) {
      params.set('count_total', '1');
      const docs = await fetchApi('/documents?' + params);
      items = Array.isArray(docs) ? docs : (docs.items || []);
      items = items.map(d => ({ id: d.id, document_id: d.id, subject: d.subject, doc_type: d.doc_type, document_date: d.document_date, details: d.details, filename: d.filename, _isDoc: true }));
      total = docs.total;
    }
    const tbody = document.getElementById('resultsBody');
    const cardsView = document.getElementById('docCardsView');
    const tableView = document.getElementById('docTableView');
    const docViewMode = localStorage.getItem('koc-doc-view') || 'table';
    tbody.innerHTML = items.map(i => {
      const subj = (i.subject || '').slice(0, 80);
      const det = (i.details || '').slice(0, 60);
      const subjH = search ? highlightSearch(subj, search) : (escapeHtml(subj) || '—');
      const detH = search ? highlightSearch(det, search) : (escapeHtml(det) || '—') + ((i.details || '').length > 60 ? '...' : '');
      return `<tr data-item-id="${i._isDoc ? '' : i.id}" data-doc-id="${i.document_id}" data-is-doc="${i._isDoc || ''}">
        <td><input type="checkbox" class="doc-select" data-doc-id="${i.document_id}" onclick="event.stopPropagation()"></td>
        <td>${i.id}</td>
        <td>${(i.document_date || '').slice(0, 10) || '—'}</td>
        <td class="doc-subject">${subjH || '—'}</td>
        <td><span class="type-badge">${labels.docType[i.doc_type] || labels.docType.memo}</span></td>
        <td class="doc-details">${detH}</td>
        <td><strong>${escapeHtml(i.filename || '')}</strong></td>
        <td><a href="${API}/documents/${i.document_id}/pdf" target="_blank" onclick="event.stopPropagation()">📄</a></td>
      </tr>`;
    }).join('') || '';
    tbody.querySelectorAll('tr').forEach(tr => {
      const itemId = tr.dataset.itemId, docId = tr.dataset.docId, isDoc = tr.dataset.isDoc;
      tr.addEventListener('click', (e) => {
        if (e.target?.classList?.contains('doc-select')) return;
        const dId = parseInt(docId), iId = parseInt(itemId);
        if (isDoc || !itemId || isNaN(iId)) openDetail(dId);
        else openItemDetail(iId, dId);
      });
    });
    bindBulkSelect();
    const docListSummary = document.getElementById('docListSummary');
    if (docListSummary) {
      if (total != null && total > 0) docListSummary.textContent = `عرض ${items.length} من ${total} وثيقة`;
      else docListSummary.textContent = '';
    }
    if (cardsView) {
      cardsView.innerHTML = items.map(i => `
        <div class="doc-card" data-item-id="${i._isDoc ? '' : i.id}" data-doc-id="${i.document_id}" data-is-doc="${i._isDoc || ''}">
          <div class="doc-card-header">
            <span class="type-badge">${labels.docType[i.doc_type] || labels.docType.memo}</span>
            <span class="doc-card-id">#${i.id}</span>
          </div>
          <div class="doc-card-subject">${escapeHtml((i.subject || '').slice(0, 100)) || '—'}</div>
          <div class="doc-card-meta">${(i.document_date || '').slice(0, 10) || '—'} • ${escapeHtml(i.filename || '')}</div>
          <div class="doc-card-details">${escapeHtml((i.details || '').slice(0, 120)) || ''}${(i.details || '').length > 120 ? '...' : ''}</div>
          <a href="${API}/documents/${i.document_id}/pdf" target="_blank" class="doc-card-pdf" onclick="event.stopPropagation()">📄 PDF</a>
        </div>
      `).join('');
      cardsView.querySelectorAll('.doc-card').forEach(c => {
        const itemId = c.dataset.itemId, docId = c.dataset.docId, isDoc = c.dataset.isDoc;
        c.addEventListener('click', () => {
          const dId = parseInt(docId), iId = parseInt(itemId);
          if (isDoc || !itemId || isNaN(iId)) openDetail(dId);
          else openItemDetail(iId, dId);
        });
      });
      const mode = localStorage.getItem('koc-doc-view') || 'table';
      if (tableView) tableView.style.display = mode === 'table' ? '' : 'none';
      if (cardsView) cardsView.style.display = mode === 'cards' ? 'grid' : 'none';
      document.getElementById('btnViewTable')?.classList.toggle('active', mode === 'table');
      document.getElementById('btnViewCards')?.classList.toggle('active', mode === 'cards');
    }
    document.getElementById('resultsSummary').textContent = items.length ? (items.length === 1 ? 'مراسلة واحدة' : `${items.length} مراسلة`) : labels.noDocs;
  } catch (e) {
    document.getElementById('resultsSummary').textContent = labels.errorLoad;
    document.getElementById('resultsBody').innerHTML = '';
  }
  document.getElementById('loading').style.display = 'none';
  document.getElementById('empty').style.display = items.length ? 'none' : 'block';
}

const linkColors = { sequence: '#58a6ff', topic: '#3fb950', references: '#d29922', related: '#a371f7' };
async function loadGraph() {
  const el = document.getElementById('graphCanvas');
  el.innerHTML = '<div class="graph-loading">جاري تحميل التسلسل...</div>';
  const fullSeq = document.querySelector('input[name="graphMode"][value="full"]')?.checked ?? true;
  try {
    const data = await fetchApi('/graph?full_sequence=' + (fullSeq ? '1' : '0'));
    const nodes = data.nodes || [];
    const links = data.links || [];
    el.innerHTML = '';
    const nodeMap = {};
    const fullSequence = fullSeq && nodes.length > 0;
    const nodeW = 140, nodeH = 60, gapX = 50, gapY = 90;
    if (fullSequence && nodes.length > 1) {
      // تخطيط أفقي زمني: أقدم ← أحدث (يمين لليسار في RTL)
      const perRow = Math.max(8, Math.min(12, Math.ceil(Math.sqrt(nodes.length * 2))));
      const rows = Math.ceil(nodes.length / perRow);
      nodes.forEach((n, i) => {
        const col = i % perRow, row = Math.floor(i / perRow);
        nodeMap[n.id] = { ...n, x: 100 + col * (nodeW + gapX), y: 80 + row * (nodeH + gapY), seqIndex: i };
      });
    } else if (nodes.length > 0) {
      const centerX = 400, centerY = 250, radius = 180;
      nodes.forEach((n, i) => {
        const angle = (2 * Math.PI * i) / Math.max(nodes.length, 1);
        nodeMap[n.id] = { ...n, x: centerX + radius * Math.cos(angle), y: centerY + radius * Math.sin(angle) };
      });
    }
    const perRow = fullSequence && nodes.length > 1 ? Math.max(8, Math.min(12, Math.ceil(Math.sqrt(nodes.length * 2)))) : 1;
    const rows = fullSequence && nodes.length > 1 ? Math.ceil(nodes.length / perRow) : 1;
    const w = fullSequence ? Math.max(800, 120 + perRow * (nodeW + gapX)) : 800;
    const h = fullSequence && nodes.length > 1 ? 120 + rows * (nodeH + gapY) : 500;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', '500');
    svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    svg.style.background = 'var(--bg-elevated)';
    // خطوط ربط التسلسل الزمني (أقدم ← أحدث)
    if (fullSequence && nodes.length > 1) {
      for (let i = 0; i < nodes.length - 1; i++) {
        const a = nodeMap[nodes[i].id], b = nodeMap[nodes[i + 1].id];
        if (a && b) {
          const seqLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
          seqLine.setAttribute('x1', a.x); seqLine.setAttribute('y1', a.y);
          seqLine.setAttribute('x2', b.x); seqLine.setAttribute('y2', b.y);
          seqLine.setAttribute('stroke', 'var(--border)');
          seqLine.setAttribute('stroke-dasharray', '4 6');
          seqLine.setAttribute('stroke-width', '1');
          seqLine.setAttribute('stroke-opacity', '0.5');
          svg.insertBefore(seqLine, svg.firstChild);
        }
      }
    }
    links.forEach(l => {
      const a = nodeMap[l.source_id], b = nodeMap[l.target_id];
      if (a && b) {
        const color = linkColors[l.link_type] || linkColors.sequence;
        const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        line.setAttribute('x1', a.x); line.setAttribute('y1', a.y);
        line.setAttribute('x2', b.x); line.setAttribute('y2', b.y);
        line.setAttribute('stroke', color);
        line.setAttribute('stroke-opacity', '0.6');
        line.setAttribute('stroke-width', '2');
        line.setAttribute('data-type', l.link_type);
        svg.appendChild(line);
      }
    });
    Object.values(nodeMap).forEach(n => {
      const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      const isRect = fullSequence;
      if (isRect) {
        const rect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        rect.setAttribute('x', n.x - nodeW/2); rect.setAttribute('y', n.y - nodeH/2);
        rect.setAttribute('width', nodeW); rect.setAttribute('height', nodeH);
        rect.setAttribute('rx', '8'); rect.setAttribute('ry', '8');
        rect.setAttribute('fill', 'var(--bg-overlay)');
        rect.setAttribute('stroke', 'var(--accent)');
        rect.setAttribute('stroke-width', '2');
        g.appendChild(rect);
      } else {
        const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        circle.setAttribute('cx', n.x); circle.setAttribute('cy', n.y); circle.setAttribute('r', '14');
        circle.setAttribute('fill', 'var(--accent)');
        circle.setAttribute('stroke', 'var(--border)');
        circle.setAttribute('stroke-width', '2');
        g.appendChild(circle);
      }
      if (isRect && n.seqIndex !== undefined) {
        const badge = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        badge.setAttribute('x', n.x - nodeW/2 + 12); badge.setAttribute('y', n.y - nodeH/2 + 14);
        badge.setAttribute('font-size', '9'); badge.setAttribute('fill', 'var(--text-muted)');
        badge.textContent = String(n.seqIndex + 1);
        g.appendChild(badge);
      }
      const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      text.setAttribute('x', n.x); text.setAttribute('y', n.y + (isRect ? 0 : 28));
      text.setAttribute('text-anchor', 'middle'); text.setAttribute('font-size', isRect ? '10' : '11');
      text.setAttribute('fill', 'var(--text-primary)');
      const label = (n.doc_number ? `#${n.doc_number} ` : '') + ((n.filename || '').replace(/\.pdf$/i, ''));
      text.textContent = label.length > 22 ? label.slice(0, 20) + '…' : label;
      g.appendChild(text);
      if (n.document_date && isRect) {
        const dateText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        dateText.setAttribute('x', n.x); dateText.setAttribute('y', n.y + 14);
        dateText.setAttribute('text-anchor', 'middle'); dateText.setAttribute('font-size', '9');
        dateText.setAttribute('fill', 'var(--text-muted)');
        dateText.textContent = (n.document_date || '').slice(0, 10);
        g.appendChild(dateText);
      }
      g.style.cursor = 'pointer';
      g.addEventListener('click', () => openDetail(n.id));
      if (!isRect) {
        g.addEventListener('mouseenter', () => { g.querySelector('circle')?.setAttribute('r', '18'); });
        g.addEventListener('mouseleave', () => { g.querySelector('circle')?.setAttribute('r', '14'); });
      } else {
        g.addEventListener('mouseenter', () => { g.querySelector('rect')?.setAttribute('stroke-width', '3'); });
        g.addEventListener('mouseleave', () => { g.querySelector('rect')?.setAttribute('stroke-width', '2'); });
      }
      svg.appendChild(g);
    });
    if (!nodes.length) {
      el.innerHTML = '<div class="graph-empty"><p>لا توجد وثائق.</p><p>اضغط "إجراءات → معالجة المجموعة" لإنشاء التسلسل.</p></div>';
      document.getElementById('graphLegendHint') && (document.getElementById('graphLegendHint').style.display = 'none');
    } else {
      el.appendChild(svg);
      if (data.truncated && data.total_links != null) {
        const truncHint = document.createElement('div');
        truncHint.className = 'graph-hint';
        truncHint.textContent = `عرض أول ${(data.links || []).length} رابط من ${data.total_links}. لتحميل المزيد زِد limit في الرابط.`;
        el.appendChild(truncHint);
      }
      document.getElementById('graphLegendHint') && (document.getElementById('graphLegendHint').style.display = fullSequence ? 'inline' : 'none');
      if (!links.length && !fullSequence) {
        const hint = document.createElement('div');
        hint.className = 'graph-hint';
        hint.innerHTML = 'لإنشاء ترتيب التسلسل: <strong>إجراءات → معالجة المجموعة</strong>';
        el.appendChild(hint);
      }
    }
  } catch (e) {
    el.innerHTML = `<div class="graph-error"><p>خطأ في تحميل التسلسل</p><p class="error-detail">${escapeHtml(e.message || '')}</p><button class="btn btn-ghost btn-small" onclick="loadGraph()">إعادة المحاولة</button></div>`;
  }
}

async function loadTimeline() {
  try {
    const docs = await fetchApi('/timeline?limit=80');
    const el = document.getElementById('timelineList');
    el.innerHTML = docs.map(d => `
      <div class="timeline-item" data-id="${d.id}">
        <span>${(d.document_date || d.date_added || '').slice(0, 10)}</span>
        <span>${escapeHtml(d.filename)}</span>
        <span>${labels.docType[d.doc_type] || labels.docType.memo}</span>
      </div>
    `).join('') || '<p style="color:var(--text-muted)">لا توجد وثائق</p>';
    el.querySelectorAll('.timeline-item').forEach(e => e.addEventListener('click', () => openDetail(parseInt(e.dataset.id))));
  } catch (_) {}
}

let suggestionsData = [];
let lastSuggestionsHint = null;
function loadSuggestions() {
  const list = document.getElementById('suggestionsList');
  const empty = document.getElementById('suggestionsEmpty');
  const applyBtn = document.getElementById('btnApplySuggestions');
  if (!list) return;
  list.innerHTML = '';
  if (suggestionsData.length) {
    empty.style.display = 'none';
    const selectBtn = document.getElementById('btnSelectAllSuggestions');
    if (selectBtn) selectBtn.textContent = 'تحديد الكل';
    list.innerHTML = suggestionsData.map((s, i) => `
      <label class="suggestion-item">
        <input type="checkbox" class="suggestion-check" data-idx="${i}">
        <span class="suggestion-content">
          <span><a href="#" class="suggestion-link" data-id="${s.source_id}">#${s.source_id}</a> ↔ <a href="#" class="suggestion-link" data-id="${s.target_id}">#${s.target_id}</a></span>
          <span class="suggestion-subjects">${escapeHtml(s.source_subject || '—')} ↔ ${escapeHtml(s.target_subject || '—')}</span>
          ${s.reason ? `<span class="suggestion-reason">${escapeHtml(s.reason)}</span>` : ''}
        </span>
      </label>
    `).join('');
    list.querySelectorAll('.suggestion-link').forEach(a => a.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); openDetail(parseInt(a.dataset.id)); }));
    applyBtn.disabled = false;
  } else {
    if (lastSuggestionsHint) {
      empty.style.display = 'none';
      list.innerHTML = `<p class="suggestion-error">${escapeHtml(lastSuggestionsHint)}</p>`;
      lastSuggestionsHint = null;
    } else {
      empty.style.display = 'block';
      list.innerHTML = '';
    }
    applyBtn.disabled = true;
  }
}

async function generateSuggestions() {
  const list = document.getElementById('suggestionsList');
  const empty = document.getElementById('suggestionsEmpty');
  const applyBtn = document.getElementById('btnApplySuggestions');
  const genBtn = document.getElementById('btnGenerateSuggestions');
  if (!list || !genBtn) return;
  genBtn.disabled = true;
  list.innerHTML = '<p class="loading-state">جاري تحليل الوثائق وإنشاء الاقتراحات...</p>';
  empty.style.display = 'none';
  try {
    const r = await fetchApi('/suggestions/topics', { method: 'POST' });
    if (r.error) {
      list.innerHTML = `<p class="suggestion-error">${escapeHtml(r.error)}</p><p style="color:var(--text-muted);margin-top:0.5rem">تأكد من: 1) معالجة المجموعة أولاً 2) إضافة مفتاح Gemini من الإعدادات (إجراءات → إعدادات)</p>`;
      suggestionsData = [];
    } else {
      suggestionsData = r.suggestions || [];
      lastSuggestionsHint = r.hint || null;
      loadSuggestions();
    }
  } catch (e) {
    list.innerHTML = `<p class="suggestion-error">${escapeHtml(e.message || 'خطأ في الاتصال')}</p>`;
    suggestionsData = [];
  }
  genBtn.disabled = false;
}

async function applySuggestions() {
  const checks = document.querySelectorAll('.suggestion-check:checked');
  const toApply = Array.from(checks).map(c => suggestionsData[parseInt(c.dataset.idx)]).filter(Boolean);
  if (!toApply.length) { showToast('حدد اقتراحات لاعتمادها', 'error'); return; }
  try {
    const r = await fetchApi('/suggestions/apply', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ suggestions: toApply }) });
    showToast(`تم اعتماد ${r.applied || 0} ربط`);
    const appliedSet = new Set(toApply.map(s => `${s.source_id}-${s.target_id}`));
    suggestionsData = suggestionsData.filter(s => !appliedSet.has(`${s.source_id}-${s.target_id}`));
    loadSuggestions();
    loadGraph();
    loadSubjects();
    updateStatus();
  } catch (_) { showToast('فشل اعتماد الاقتراحات', 'error'); }
}

async function openItemDetail(itemId, docId) {
  const safeDocId = parseInt(docId);
  if (!safeDocId || isNaN(safeDocId)) {
    showToast(labels.errorLoad, 'error');
    return;
  }
  try {
    const item = await fetchApi('/items/' + itemId);
    const body = document.getElementById('detailBody');
    body.innerHTML = `
      <div class="detail-header">
        <h2 class="detail-title">${escapeHtml(item.subject || 'بدون موضوع')}</h2>
        <div class="detail-meta">${(item.document_date || '').slice(0, 10) || '—'} • ${labels.docType[item.doc_type] || labels.docType.memo} • ${escapeHtml(item.filename || '')}</div>
        <div class="detail-actions">
          <a class="pdf-link" href="${API}/documents/${item.document_id}/pdf" target="_blank">📄 ${labels.openPdf}</a>
        </div>
      </div>
      <div class="detail-section"><h4>${labels.subject}</h4><p>${escapeHtml(item.subject || '—')}</p></div>
      <div class="detail-section"><h4>التاريخ</h4><p>${(item.document_date || '').slice(0, 10) || '—'}</p></div>
      <div class="detail-section"><h4>النوع</h4><p>${labels.docType[item.doc_type] || labels.docType.memo}</p></div>
      <div class="detail-section"><h4>${labels.details}</h4><pre class="extracted-text">${escapeHtml((item.details || '').slice(0, 1500))}</pre></div>
      ${item.extracted_text ? `<div class="detail-section"><h4>${labels.extractedContent}</h4><pre class="extracted-text">${escapeHtml((item.extracted_text || '').slice(0, 4000))}${(item.extracted_text || '').length > 4000 ? '...' : ''}</pre></div>` : ''}
    `;
    document.getElementById('detailModal').classList.add('active');
  } catch (e) {
    openDetail(safeDocId);
  }
}

async function openDetail(id) {
  const docId = parseInt(id);
  if (!docId || isNaN(docId)) {
    showToast(labels.errorLoad, 'error');
    return;
  }
  try {
    const [doc, links, similar, docSubjects, allSubjects] = await Promise.all([
      fetchApi('/documents/' + docId),
      fetchApi('/links?document_id=' + docId).catch(() => []),
      fetchApi('/documents/' + docId + '/similar').catch(() => []),
      fetchApi('/documents/' + docId + '/subjects').catch(() => []),
      fetchApi('/subjects').catch(() => [])
    ]);
    const body = document.getElementById('detailBody');
    const linkLabel = v => ({references: labels.references, related: labels.related, sequence: labels.sequence, topic: labels.topic}[v] || v);
    const linked = (links || []).filter(l => l.source_id === docId || l.target_id === docId);
    body.innerHTML = `
      <div class="detail-header">
        <h2 class="detail-title">${escapeHtml(doc.filename)}</h2>
        <div class="detail-meta">#${doc.doc_number || '-'} • ${labels.docType[doc.doc_type] || labels.docType.memo}</div>
        <div class="detail-actions">
          <a class="pdf-link" href="${API}/documents/${docId}/pdf" target="_blank">📄 ${labels.openPdf}</a>
          <button class="btn btn-small btn-ghost" id="btnRescan">${labels.rescan}</button>
        </div>
      </div>
      <div class="detail-section edit-section"><h4>${labels.subject}</h4><input id="editSubject" value="${escapeHtml(doc.subject || '')}"/></div>
      <div class="detail-section edit-section"><h4>${labels.details}</h4><textarea id="editDetails" rows="3">${escapeHtml(doc.details || '')}</textarea></div>
      <div class="detail-section"><button class="btn btn-primary" id="btnSaveDoc">${labels.saveChanges}</button></div>
      <div class="detail-section">
        <h4>مواضيع التصنيف</h4>
        ${(docSubjects || []).length ? `<div class="doc-subjects-tags">${(docSubjects || []).map(s => `<span class="subject-tag">${escapeHtml(s.name)} <button class="subject-tag-remove" data-id="${s.id}">×</button></span>`).join('')}</div>` : '<p style="color:var(--text-muted);font-size:0.9rem">لا مواضيع مرتبطة</p>'}
        <div class="add-subject-wrap"><select id="assignSubjectSelect"><option value="">— اختر موضوع للربط —</option>${(allSubjects || []).filter(s => !(docSubjects || []).find(ds => ds.id === s.id)).map(s => `<option value="${s.id}">${escapeHtml(s.name)} (${s.doc_count || 0})</option>`).join('')}</select><button class="btn btn-small btn-ghost" id="btnAssignSubject">ربط</button></div>
      </div>
      <div class="detail-section">
        <h4>${labels.linkedDocs}</h4>
        ${linked.length ? `<ul class="links-list">${linked.map(l => {
          const o = l.source_id === docId ? l.target_file : l.source_file;
          const oid = l.source_id === docId ? l.target_id : l.source_id;
          return `<li><a href="#" data-id="${oid}">${escapeHtml(o)}</a> (${linkLabel(l.link_type)})</li>`;
        }).join('')}</ul>` : `<p style="color:var(--text-muted)">${labels.noLinks}</p>`}
        <div class="add-link"><input type="number" id="linkTargetId" placeholder="${labels.linkPlaceholder}" min="1"/><select id="linkType"><option value="references">${labels.references}</option><option value="related">${labels.related}</option></select><button class="btn btn-small btn-primary" id="btnAddLink">${labels.link}</button></div>
      </div>
      ${(similar || []).length ? `<div class="detail-section"><h4>${labels.similarDocs}</h4><ul class="links-list">${similar.map(s => `<li><a href="#" data-id="${s.id}">${escapeHtml(s.filename)}</a></li>`).join('')}</ul></div>` : ''}
      ${doc.tables?.length ? doc.tables.map(t => `<div class="detail-section"><h4>${labels.table}</h4><table><tbody>${t.map(r => `<tr>${r.map(c => `<td>${escapeHtml(String(c||''))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`).join('') : ''}
      ${doc.extracted_text ? `<div class="detail-section"><h4>${labels.extractedContent}</h4><pre class="extracted-text">${escapeHtml(doc.extracted_text.slice(0,3000))}${doc.extracted_text.length>3000?'...':''}</pre></div>` : ''}
    `;
    body.querySelectorAll('.links-list a').forEach(a => a.addEventListener('click', e => { e.preventDefault(); openDetail(parseInt(a.dataset.id)); }));
    body.querySelector('#btnSaveDoc')?.addEventListener('click', () => saveDocument(docId));
    body.querySelector('#btnAddLink')?.addEventListener('click', () => addLink(docId));
    body.querySelector('#btnRescan')?.addEventListener('click', () => rescanDoc(docId));
    body.querySelector('#btnAssignSubject')?.addEventListener('click', () => assignSubject(docId));
    body.querySelectorAll('.subject-tag-remove').forEach(btn => btn.addEventListener('click', () => unassignSubject(docId, parseInt(btn.dataset.id))));
    document.getElementById('detailModal').classList.add('active');
  } catch (e) { showToast(labels.errorLoad, 'error'); }
}

async function saveDocument(id) {
  try {
    await fetchApi('/documents/' + id, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ subject: document.getElementById('editSubject').value, details: document.getElementById('editDetails').value }) });
    showToast(labels.saved); openDetail(id);
  } catch (_) { showToast(labels.saveFailed, 'error'); }
}

async function addLink(sourceId) {
  const targetId = parseInt(document.getElementById('linkTargetId').value);
  if (!targetId || targetId === sourceId) { showToast(labels.invalidLinkId, 'error'); return; }
  try {
    await fetchApi('/links', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ source_id: sourceId, target_id: targetId, link_type: document.getElementById('linkType').value }) });
    showToast(labels.linkAdded); openDetail(sourceId);
  } catch (_) { showToast(labels.linkFailed, 'error'); }
}

async function assignSubject(docId) {
  const sel = document.getElementById('assignSubjectSelect');
  const sid = parseInt(sel?.value);
  if (!sid) return;
  try {
    await fetchApi('/documents/' + docId + '/subjects/' + sid, { method: 'POST' });
    showToast('تم ربط الموضوع');
    openDetail(docId);
    loadSubjects();
  } catch (_) { showToast('فشل الربط', 'error'); }
}
async function unassignSubject(docId, subjectId) {
  try {
    await fetch(API + '/documents/' + docId + '/subjects/' + subjectId, { method: 'DELETE' });
    showToast('تم إلغاء الربط');
    openDetail(docId);
    loadSubjects();
  } catch (_) { showToast('فشل', 'error'); }
}

async function rescanDoc(id) {
  try {
    await fetchApi('/documents/' + id + '/rescan', { method: 'POST' });
    showToast(labels.rescanSuccess); openDetail(id);
    loadDashboard(); loadDocuments();
  } catch (e) { showToast(e.message || 'فشل', 'error'); }
}

let _progressInterval = null;
let _progressMinimized = false;

function updateProcessingIndicator(p) {
  const el = document.getElementById('processingIndicator');
  const txt = document.getElementById('processingIndicatorText');
  if (!el || !txt) return;
  if (!p?.running) {
    el.style.display = 'none';
    return;
  }
  el.style.display = 'flex';
  const cur = p.current || 0;
  const tot = p.total || 0;
  const pct = p.percent || 0;
  txt.textContent = tot ? `${cur}/${tot} (${pct}%)` : 'جاري المعالجة...';
}

async function checkCollectionRunning() {
  try {
    const p = await fetchApi('/collection/progress');
    if (p?.running) {
      _progressMinimized = true;
      updateProcessingIndicator(p);
      _progressInterval = setInterval(async () => {
        try {
          const prog = await fetchApi('/collection/progress');
          const bar = document.getElementById('progressBar'); if (bar) bar.style.width = (prog.percent || 0) + '%';
          document.getElementById('progressStats') && (document.getElementById('progressStats').textContent = `${prog.current || 0} / ${prog.total || 0} (${prog.percent || 0}%)`);
          document.getElementById('progressFile') && (document.getElementById('progressFile').textContent = prog.phase_label || prog.current_file || prog.status || '');
          updateProcessingIndicator(prog);
          if (!prog.running) {
            clearInterval(_progressInterval);
            _progressMinimized = false;
            updateProcessingIndicator(null);
            loadDashboard(); loadDocuments(); loadGraph(); loadSubjects(); updateStatus();
          }
        } catch (_) {}
      }, 1000);
    }
  } catch (_) {}
}

async function runCollectionProcess() {
  const modal = document.getElementById('progressModal');
  const bar = document.getElementById('progressBar');
  const stats = document.getElementById('progressStats');
  const fileEl = document.getElementById('progressFile');
  const etaEl = document.getElementById('progressEta');
  const withTextEl = document.getElementById('progressWithText');
  if (!modal) return;
  modal.classList.add('active');
  bar.style.width = '0%';
  stats.textContent = '0 / 0';
  fileEl.textContent = 'جاري البدء...';
  etaEl.textContent = '';
  withTextEl.textContent = '';
  try {
    const startRes = await fetchApi('/collection/process', { method: 'POST' });
    if (startRes.error || !startRes.started) {
      modal.classList.remove('active');
      showToast(startRes.error || 'فشل البدء', 'error');
      return;
    }
    const initialTotal = startRes.total || 0;
    if (initialTotal) stats.textContent = `0 / ${initialTotal} (0%)`;
    fileEl.textContent = startRes.message || 'جاري المعالجة...';
    _progressInterval = setInterval(async () => {
      try {
        const p = await fetchApi('/collection/progress');
        bar.style.width = (p.percent || 0) + '%';
        bar.classList.toggle('indeterminate', p.phase === 'loading_ocr');
        stats.textContent = `${p.current || 0} / ${p.total || 0} — النسبة: ${p.percent || 0}%`;
        const summaryEl = document.getElementById('progressSummary');
        if (summaryEl) summaryEl.textContent = p.run_summary || '';
        let fileMsg = (p.phase_label || p.current_file || p.status || '').trim();
        if (p.phase === 'loading_ocr' && p.elapsed_seconds) {
          const mins = Math.floor(p.elapsed_seconds / 60);
          fileMsg = fileMsg ? `${fileMsg} — مضى ${mins} دقيقة` : `جاري تحميل OCR — مضى ${mins} دقيقة`;
        }
        fileEl.textContent = fileMsg ? (fileMsg.includes('.pdf') || fileMsg.includes('\\') ? `الملف: ${fileMsg}` : fileMsg) : '';
        if (p.eta_seconds) {
          const m = Math.floor(p.eta_seconds / 60);
          const s = p.eta_seconds % 60;
          etaEl.textContent = `الوقت المتبقي تقريباً: ${m} د ${s} ث`;
        } else etaEl.textContent = '';
        withTextEl.textContent = p.with_text != null ? `تم استخراج نص من ${p.with_text} ملف` : '';
        if (p.with_text === 0 && p.extraction_hint) {
          withTextEl.textContent += ' — ' + p.extraction_hint;
          withTextEl.style.color = 'var(--accent, #e67e22)';
        } else {
          withTextEl.style.color = '';
        }
        updateProcessingIndicator(p);
        if (p.error) {
          clearInterval(_progressInterval);
          _progressMinimized = false;
          modal.classList.remove('active');
          updateProcessingIndicator(null);
          showToast(p.error, 'error');
          loadDashboard(); loadDocuments(); updateStatus();
          return;
        }
        if (!p.running) {
          clearInterval(_progressInterval);
          _progressMinimized = false;
          modal.classList.remove('active');
          updateProcessingIndicator(null);
          await new Promise(r => setTimeout(r, 400));
          const res = await fetchApi('/collection/result').catch(() => ({}));
          const r = res?.result;
          if (r?.cancelled) showToast('تم إلغاء المعالجة', 'info');
          else if (r) {
            const msg = r.run_summary || (typeof labels.collectionSuccess === 'function' ? labels.collectionSuccess(r) : `تم معالجة ${r?.processed ?? r} وثيقة`);
            showToast(msg, 'success');
          } else if (res?.error) showToast(res.error, 'error');
          else showToast('تمت المعالجة', 'success');
          loadDashboard(); loadDocuments(); loadGraph(); loadSubjects(); updateStatus();
        }
      } catch (_) {}
    }, 1000);
  } catch (e) {
    modal.classList.remove('active');
    showToast(e.message || 'فشل', 'error');
  }
}

function exportUnifiedText() {
  const byTopic = confirm('مرتب حسب الموضوع؟');
  const a = document.createElement('a'); a.href = API + '/collection/export/text?by_topic=' + byTopic; a.download = 'KOC_documents.txt'; a.click();
  showToast(labels.exportText);
}

async function doExport() {
  const p = new URLSearchParams();
  const s = document.getElementById('searchInput')?.value, t = document.getElementById('filterType')?.value;
  if (s) p.set('search', s); if (t) p.set('doc_type', t);
  const a = document.createElement('a'); a.href = API + '/export/documents?' + p; a.download = 'documents.csv'; a.click();
  showToast(labels.exportSuccess);
}

async function doClearExtraction() {
  if (!confirm('مسح كل النص المستخرج والمراسلات الداخلية من القاعدة؟ ستبقى سجلات الوثائق ويمكنك إعادة الاستخراج لاحقاً (معالجة المجموعة).')) return;
  try {
    const r = await fetchApi('/clear-extraction', { method: 'POST' });
    const msg = r.cleared_documents_with_text != null || r.cleared_items != null
      ? `تم المسح: ${r.cleared_documents_with_text ?? 0} وثيقة، ${r.cleared_items ?? 0} مراسلة`
      : 'تم مسح بيانات الاستخراج من القاعدة';
    showToast(msg, 'success');
    loadDashboard(); loadDocuments(); loadGraph(); loadSubjects(); updateStatus();
  } catch (e) {
    showToast(e.message || 'فشل المسح', 'error');
  }
}

async function doClearAllData() {
  if (!confirm('مسح كل البيانات المستخرجة (الوثائق، المحتوى، الروابط، المواضيع)؟ بعدها شغّل "معالجة المجموعة" لاستخراج كل شيء من جديد من ملفات PDF.')) return;
  const tryPath = async (path) => {
    const res = await fetch(API + path, { method: 'POST', headers: { 'Authorization': 'Bearer ' + (getAuthToken() || ''), 'Content-Type': 'application/json' } });
    if (res.status === 401) { setAuthToken(''); showLoginScreen(); throw new Error('يجب تسجيل الدخول'); }
    const text = await res.text();
    if (!res.ok) throw new Error(text || res.statusText);
    return text ? JSON.parse(text) : {};
  };
  try {
    let r;
    r = await tryPath('/admin/clear-all-data');
    let msg = r.documents_removed != null
      ? `تم المسح: ${r.documents_removed} وثيقة. شغّل معالجة المجموعة لإعادة الاستخراج.`
      : 'تم مسح كل البيانات. شغّل معالجة المجموعة لإعادة الاستخراج.';
    if (r.backup_filename) msg += ' تم إنشاء نسخة احتياطية تلقائية: ' + r.backup_filename;
    showToast(msg, 'success');
    loadDashboard(); loadDocuments(); loadGraph(); loadSubjects(); updateStatus();
  } catch (e) {
    let errMsg = e.message || 'فشل المسح';
    try {
      const j = JSON.parse(errMsg);
      if (j.detail) errMsg = j.detail;
    } catch (_) {}
    if (errMsg.includes('Not Found') || errMsg.includes('404')) errMsg = 'المسار غير موجود. 1) أوقف السيرفر (Ctrl+C) 2) شغّله من مجلد koc-docs-system: python -m uvicorn api:app --host 127.0.0.1 --port 8765 3) افتح المتصفح على http://127.0.0.1:8765 ثم جرّب مرة أخرى.';
    showToast(errMsg, 'error');
  }
}

async function doBackup() {
  await fetchApi('/backup', { method: 'POST' });
  showToast(labels.backupSuccess);
}

function doExportWord() {
  const p = new URLSearchParams();
  const s = document.getElementById('searchInput')?.value, t = document.getElementById('filterType')?.value;
  if (s) p.set('search', s); if (t) p.set('doc_type', t);
  const a = document.createElement('a'); a.href = API + '/export/word?' + p; a.download = 'documents.docx'; a.click();
  showToast('تم تصدير Word');
}

function doExportExcel() {
  const p = new URLSearchParams();
  const s = document.getElementById('searchInput')?.value, t = document.getElementById('filterType')?.value;
  if (s) p.set('search', s); if (t) p.set('doc_type', t);
  const a = document.createElement('a'); a.href = API + '/export/excel?' + p; a.download = 'documents.xlsx'; a.click();
  showToast('تم تصدير Excel');
}

async function showRestore() {
  const modal = document.getElementById('restoreModal');
  const list = document.getElementById('restoreList');
  if (!modal || !list) return;
  list.innerHTML = '<p class="summary-loading">جاري التحميل...</p>';
  modal.classList.add('active');
  try {
    const r = await fetchApi('/backup/list');
    const backups = r.backups || [];
    list.innerHTML = backups.length ? backups.map(b => `
      <div class="restore-item">
        <span class="restore-name">${escapeHtml(b.filename)}</span>
        <span class="restore-meta">${b.size_kb} KB</span>
        <button class="btn btn-small btn-primary" data-file="${escapeHtml(b.filename)}">استعادة</button>
      </div>
    `).join('') : '<p style="color:var(--text-muted)">لا توجد نسخ احتياطية</p>';
    list.querySelectorAll('.restore-item button').forEach(btn => {
      btn.addEventListener('click', async () => {
        const f = btn.dataset.file;
        if (!f || !confirm('استعادة من هذه النسخة؟ سيُطلب منك إعادة تشغيل التطبيق.')) return;
        try {
          await fetchApi('/backup/restore?filename=' + encodeURIComponent(f), { method: 'POST' });
          showToast('تم الاستعادة. أعد تشغيل التطبيق.');
          modal.classList.remove('active');
        } catch (e) { showToast(e.message || 'فشل', 'error'); }
      });
    });
  } catch (_) {
    list.innerHTML = '<p style="color:var(--danger)">تعذر تحميل القائمة</p>';
  }
}

async function showSettings() {
  const modal = document.getElementById('settingsModal');
  if (!modal) return;
  try {
    const s = await fetchApi('/settings');
    const geminiInput = document.getElementById('settingGeminiKey');
    if (geminiInput) geminiInput.value = s.gemini_api_key || '';
    const modelSelect = document.getElementById('settingGeminiModel');
    const validModels = ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro', 'gemini-3-flash-preview', 'gemini-3.1-pro-preview'];
    if (modelSelect) {
      const saved = (s.gemini_model || '').trim();
      modelSelect.value = validModels.includes(saved) ? saved : 'gemini-2.5-flash';
    }
  } catch (_) {}
  modal.classList.add('active');
}

function getSelectedGeminiModel(selectId) {
  const validModels = ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro', 'gemini-3-flash-preview', 'gemini-3.1-pro-preview'];
  const el = document.getElementById(selectId);
  if (!el || !el.options || el.options.length === 0) return 'gemini-2.5-flash';
  const idx = el.selectedIndex;
  const val = (idx >= 0 && el.options[idx]) ? el.options[idx].value : '';
  return validModels.includes(val) ? val : 'gemini-2.5-flash';
}

async function saveSettings() {
  try {
    const geminiKey = document.getElementById('settingGeminiKey')?.value?.trim() || '';
    const geminiModel = getSelectedGeminiModel('settingGeminiModel');
    const url = '/settings?gemini_model=' + encodeURIComponent(geminiModel);
    const res = await fetchApi(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gemini_api_key: geminiKey, gemini_model: geminiModel }) });
    const validModels = ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro', 'gemini-3-flash-preview', 'gemini-3.1-pro-preview'];
    const modelEl = document.getElementById('settingGeminiModel');
    if (modelEl && res && res.settings) {
      const saved = String(res.settings.gemini_model || '').trim();
      const toSet = validModels.includes(saved) ? saved : 'gemini-2.5-flash';
      modelEl.value = toSet;
      for (let i = 0; i < modelEl.options.length; i++) {
        modelEl.options[i].selected = (modelEl.options[i].value === toSet);
      }
    }
    showToast('تم حفظ الإعدادات');
    document.getElementById('settingsModal').classList.remove('active');
    updateStatus();
  } catch (e) { showToast(e.message || 'فشل الحفظ', 'error'); }
}

function showProfile() {
  const modal = document.getElementById('profileModal');
  const input = document.getElementById('profileDisplayName');
  if (modal && input && currentUser) {
    input.value = currentUser.display_name || currentUser.username || '';
    modal.classList.add('active');
  }
}

async function saveProfile() {
  try {
    const displayName = document.getElementById('profileDisplayName')?.value?.trim() || null;
    await fetchApi('/auth/profile', { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ display_name: displayName || null }) });
    if (currentUser) currentUser.display_name = displayName;
    const el = document.getElementById('headerUsername');
    if (el) el.textContent = displayName || currentUser?.username || '';
    showToast('تم حفظ الملف الشخصي');
    document.getElementById('profileModal')?.classList.remove('active');
  } catch (e) { showToast(e.message || 'فشل الحفظ', 'error'); }
}

function showMembers() {
  document.getElementById('membersModal')?.classList.add('active');
  document.getElementById('membersError').style.display = 'none';
  loadMembers();
}

async function loadMembers() {
  const list = document.getElementById('membersList');
  if (!list) return;
  list.innerHTML = '<p class="summary-loading">جاري التحميل...</p>';
  try {
    const members = await fetchApi('/admin/members');
    list.innerHTML = members.length ? members.map(m => `
      <div class="members-row" data-id="${m.id}">
        <span class="members-name">${escapeHtml(m.display_name || m.username)}</span>
        <span class="members-username">${escapeHtml(m.username)}</span>
        ${m.is_admin ? '<span class="members-badge">مسؤول</span>' : ''}
        ${m.id !== currentUser?.id ? `<button type="button" class="btn btn-ghost btn-small member-delete" data-id="${m.id}">حذف</button>` : ''}
      </div>
    `).join('') : '<p class="section-desc">لا أعضاء بعد.</p>';
    list.querySelectorAll('.member-delete').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (!confirm('حذف هذا العضو؟')) return;
        try {
          await fetchApi('/admin/members/' + btn.dataset.id, { method: 'DELETE' });
          showToast('تم الحذف');
          loadMembers();
        } catch (e) { showToast(e.message || 'فشل', 'error'); }
      });
    });
  } catch (e) {
    list.innerHTML = '';
    const err = document.getElementById('membersError');
    if (err) { err.textContent = e.message || 'فشل التحميل'; err.style.display = 'block'; }
  }
}

async function addMember() {
  const username = document.getElementById('memberUsername')?.value?.trim();
  const password = document.getElementById('memberPassword')?.value || '';
  const err = document.getElementById('membersError');
  if (!username || !password) {
    if (err) { err.textContent = 'اسم المستخدم وكلمة المرور مطلوبان'; err.style.display = 'block'; }
    return;
  }
  if (err) err.style.display = 'none';
  try {
    await fetchApi('/admin/members', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) });
    showToast('تم إضافة العضو');
    document.getElementById('memberUsername').value = '';
    document.getElementById('memberPassword').value = '';
    loadMembers();
  } catch (e) {
    if (err) { err.textContent = e.message || 'فشل'; err.style.display = 'block'; }
    showToast(e.message || 'فشل', 'error');
  }
}

async function showActionLog() {
  const modal = document.getElementById('actionLogModal');
  const body = document.getElementById('actionLogBody');
  if (!modal || !body) return;
  body.innerHTML = '<p class="summary-loading">جاري التحميل...</p>';
  modal.classList.add('active');
  try {
    const log = await fetchApi('/action-log?limit=100');
    body.innerHTML = log.length ? `
      <table class="action-log-table">
        <thead><tr><th>التوقيت</th><th>الإجراء</th><th>التفاصيل</th></tr></thead>
        <tbody>${log.map(l => `
          <tr>
            <td>${escapeHtml((l.created_at || '').slice(0, 19))}</td>
            <td>${escapeHtml(l.action || '')}</td>
            <td>${escapeHtml((l.details || '').slice(0, 80))}${(l.details || '').length > 80 ? '...' : ''}</td>
          </tr>
        `).join('')}</tbody>
      </table>
    ` : '<p class="summary-loading">لا توجد إجراءات مسجّلة</p>';
  } catch (_) {
    body.innerHTML = '<p class="summary-loading">تعذر تحميل السجل</p>';
  }
}

const THEME_IDS = ['classic', 'glass', 'minimalism'];

function getThemeMode() {
  const m = localStorage.getItem('koc-mode');
  return m === 'light' || m === 'dark' ? m : 'dark';
}

function applyThemeMode(mode) {
  const m = mode === 'light' ? 'light' : 'dark';
  document.body.setAttribute('data-mode', m);
  document.body.classList.toggle('light-theme', m === 'light');
  localStorage.setItem('koc-mode', m);
  updateThemeColor();
  const btn = document.getElementById('btnMode');
  if (btn) btn.textContent = m === 'dark' ? '🌙' : '☀️';
  if (btn) btn.title = m === 'dark' ? 'وضع فاتح' : 'وضع داكن';
}

function updateThemeColor() {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) return;
  const mode = document.body.getAttribute('data-mode') || 'dark';
  const theme = document.body.getAttribute('data-theme') || 'classic';
  if (mode === 'light') {
    meta.setAttribute('content', theme === 'minimalism' ? '#f5f5f5' : '#f6f8fa');
  } else {
    meta.setAttribute('content', '#0d1117');
  }
}

function applyTheme(themeId) {
  const id = THEME_IDS.includes(themeId) ? themeId : 'classic';
  document.body.setAttribute('data-theme', id);
  document.body.classList.remove('light-theme');
  const mode = getThemeMode();
  document.body.setAttribute('data-mode', mode);
  document.body.classList.toggle('light-theme', mode === 'light');
  localStorage.setItem('koc-theme', id);
  updateThemeColor();
  const btn = document.getElementById('btnMode');
  if (btn) btn.textContent = mode === 'dark' ? '🌙' : '☀️';
  if (btn) btn.title = mode === 'dark' ? 'وضع فاتح' : 'وضع داكن';
}

function toggleThemeMode() {
  const next = getThemeMode() === 'dark' ? 'light' : 'dark';
  applyThemeMode(next);
}

function toggleThemeDropdown() {
  document.getElementById('themeDropdown')?.closest('.theme-dropdown-wrap')?.classList.toggle('open');
}

function closeThemeDropdown() {
  document.querySelector('.theme-dropdown-wrap.open')?.classList.remove('open');
}

let selectedSubjectId = null;
async function loadSubjects() {
  try {
    const s = await fetchApi('/subjects');
    const list = document.getElementById('subjectList');
    list.innerHTML = s.map(x => `
      <li class="subject-item ${selectedSubjectId === x.id ? 'active' : ''}" data-id="${x.id}">
        <span class="subject-name">${escapeHtml(x.name)}</span>
        <span class="subject-count">${x.doc_count || 0}</span>
      </li>
    `).join('');
    list.querySelectorAll('.subject-item').forEach(li => {
      li.addEventListener('click', () => {
        selectedSubjectId = selectedSubjectId === parseInt(li.dataset.id) ? null : parseInt(li.dataset.id);
        loadSubjects();
        if (currentTab === 'documents') loadDocuments();
      });
    });
  } catch (_) {}
}

async function updateStatus() {
  try {
    const s = await fetchApi('/status');
    const st = document.getElementById('statTotal');
    if (st) st.textContent = s.documents;
    const ai = document.getElementById('aiStatus');
    const aiHelp = document.getElementById('aiHelp');
    if (ai) {
      ai.textContent = s.ai_available ? labels.aiOn : labels.aiOff;
      ai.classList.toggle('on', s.ai_available);
      ai.classList.toggle('off', !s.ai_available);
    }
    if (aiHelp && s.ai_hint) aiHelp.innerHTML = s.ai_hint.replace(/\n/g, '<br>');
    const card = document.getElementById('aiActivateCard');
    const result = document.getElementById('aiActivateResult');
    if (card) card.style.display = s.ai_available ? 'none' : 'block';
    if (result) { result.textContent = ''; result.className = 'ai-activate-result'; }
  } catch (_) {}
}

async function loadAiSettings() {
  const statusEl = document.getElementById('aiSettingsStatus');
  const infoEl = document.getElementById('aiSettingsInfo');
  if (!statusEl || !infoEl) return;
  statusEl.textContent = 'جاري التحميل...';
  infoEl.innerHTML = 'جاري التحميل...';
  try {
    const [status, settings] = await Promise.all([fetchApi('/status'), fetchApi('/settings')]);
    const geminiInput = document.getElementById('aiSettingGeminiKey');
    if (geminiInput) geminiInput.value = settings.gemini_api_key || '';
    const modelSelect = document.getElementById('aiSettingGeminiModel');
    const validModels = ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro', 'gemini-3-flash-preview', 'gemini-3.1-pro-preview'];
    if (modelSelect) {
      const saved = (settings.gemini_model || '').trim();
      modelSelect.value = validModels.includes(saved) ? saved : 'gemini-2.5-flash';
    }
    statusEl.innerHTML = status.ai_available
      ? '<span class="ai-status-ok">✓ AI متصل ويعمل</span>'
      : '<span class="ai-status-fail">✗ غير متصل</span>' + (status.ai_hint ? '<br><small>' + escapeHtml(status.ai_hint) + '</small>' : '');
    const last = status.last_processed;
    const info = [
      'مجلد PDF: <code>' + escapeHtml((status.pdf_folder || '—').split(/[/\\]/).pop() || '—') + '</code>',
      'عدد الوثائق: ' + (status.documents ?? '—')
    ];
    if (last) {
      info.push('آخر معالجة: ' + (last.run_at || '').slice(0, 19));
      info.push('مُستورَد: ' + (last.imported ?? '—') + ' — روابط: ' + (last.links_created ?? '—'));
    }
    infoEl.innerHTML = info.join('<br>');
  } catch (_) {
    statusEl.textContent = 'تعذر التحميل';
    infoEl.textContent = 'تعذر التحميل';
  }
}

async function aiSettingsTest(provider) {
  const statusEl = document.getElementById('aiSettingsStatus');
  const btns = [document.getElementById('aiSettingsTest'), document.getElementById('aiTestGemini')];
  if (!statusEl) return;
  btns.filter(Boolean).forEach(b => { b.disabled = true; });
  statusEl.textContent = 'جاري الاختبار...';
  try {
    const path = provider ? '/ai-test?provider=' + provider : '/ai-test';
    const r = await fetchApi(path);
    if (r.ok) {
      statusEl.innerHTML = '<span class="ai-status-ok">✓ ' + escapeHtml(r.message || r.provider || 'AI يعمل') + '</span>';
    } else {
      statusEl.innerHTML = '<span class="ai-status-fail">✗ ' + escapeHtml(r.error || 'فشل') + '</span>';
    }
  } catch (e) {
    statusEl.innerHTML = '<span class="ai-status-fail">✗ ' + escapeHtml(e.message || 'خطأ') + '</span>';
  }
  btns.filter(Boolean).forEach(b => { b.disabled = false; });
}

async function aiSettingsSave() {
  try {
    const geminiKey = document.getElementById('aiSettingGeminiKey')?.value?.trim() || '';
    const geminiModel = getSelectedGeminiModel('aiSettingGeminiModel');
    const url = '/settings?gemini_model=' + encodeURIComponent(geminiModel);
    const res = await fetchApi(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ gemini_api_key: geminiKey, gemini_model: geminiModel }) });
    const validModels = ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro', 'gemini-3-flash-preview', 'gemini-3.1-pro-preview'];
    const modelEl = document.getElementById('aiSettingGeminiModel');
    if (modelEl && res && res.settings) {
      const saved = String(res.settings.gemini_model || '').trim();
      const toSet = validModels.includes(saved) ? saved : 'gemini-2.5-flash';
      modelEl.value = toSet;
      for (let i = 0; i < modelEl.options.length; i++) {
        modelEl.options[i].selected = (modelEl.options[i].value === toSet);
      }
    }
    showToast('تم حفظ الإعدادات');
    updateStatus();
  } catch (e) { showToast(e.message || 'فشل الحفظ', 'error'); }
}

async function init() {
  const savedTheme = localStorage.getItem('koc-theme');
  if (savedTheme === 'light') { localStorage.setItem('koc-mode', 'light'); applyTheme('minimalism'); }
  else if (savedTheme === 'dark') applyTheme('classic');
  else applyTheme(savedTheme);
  applyThemeMode(getThemeMode());

  let loggedIn = false;
  const token = getAuthToken();
  if (!token) {
    showLoginScreen();
    bindLoginForm();
  } else {
    try {
      const me = await fetchApi('/auth/me');
      if (me && me.username) {
        currentUser = me;
        const el = document.getElementById('headerUsername');
        if (el) el.textContent = me.display_name || me.username;
        const membersLink = document.getElementById('actionMembers');
        if (membersLink) membersLink.style.display = me.is_admin ? '' : 'none';
        document.querySelectorAll('.admin-only').forEach(el => { el.style.display = me.is_admin ? '' : 'none'; });
        hideLoginScreen();
        loggedIn = true;
        if (me.password_change_recommended && !localStorage.getItem('koc-password-warning-dismissed')) {
          const warn = document.getElementById('adminPasswordWarning');
          if (warn) { warn.style.display = 'block'; warn.classList.add('active'); }
        }
      } else {
        showLoginScreen();
        bindLoginForm();
      }
    } catch (_) {
      showLoginScreen();
      bindLoginForm();
    }
  }

  document.querySelectorAll('.nav-item').forEach(n => n.addEventListener('click', () => switchTab(n.dataset.tab)));
  document.getElementById('searchInput')?.addEventListener('input', () => { clearTimeout(debounceTimer); debounceTimer = setTimeout(() => currentTab === 'documents' && loadDocuments(), 300); });
  document.getElementById('filterType')?.addEventListener('change', () => currentTab === 'documents' && loadDocuments());
  document.getElementById('filterSubject')?.addEventListener('input', () => { clearTimeout(debounceTimer); debounceTimer = setTimeout(() => currentTab === 'documents' && loadDocuments(), 300); });
  document.getElementById('filterSort')?.addEventListener('change', () => currentTab === 'documents' && loadDocuments());
  document.getElementById('actionCollection')?.addEventListener('click', e => { e.preventDefault(); runCollectionProcess(); });
  document.getElementById('btnOnboardingProcess')?.addEventListener('click', () => runCollectionProcess());
  document.getElementById('onboardingUpload')?.addEventListener('click', e => { e.preventDefault(); document.getElementById('uploadFileInput').value = ''; document.getElementById('uploadModal').classList.add('active'); });
  document.getElementById('progressMinimizeBtn')?.addEventListener('click', () => { _progressMinimized = true; document.getElementById('progressModal')?.classList.remove('active'); });
  document.getElementById('progressCancelBtn')?.addEventListener('click', async () => { try { await fetchApi('/collection/cancel', { method: 'POST' }); showToast('تم طلب الإلغاء'); } catch (_) {} });
  document.getElementById('processingIndicator')?.addEventListener('click', () => { _progressMinimized = false; document.getElementById('progressModal')?.classList.add('active'); });
  document.getElementById('actionExportText')?.addEventListener('click', e => { e.preventDefault(); exportUnifiedText(); });
  document.getElementById('actionExportCsv')?.addEventListener('click', e => { e.preventDefault(); doExport(); });
  document.getElementById('actionExportWord')?.addEventListener('click', e => { e.preventDefault(); doExportWord(); });
  document.getElementById('actionExportExcel')?.addEventListener('click', e => { e.preventDefault(); doExportExcel(); });
  document.getElementById('actionClearExtraction')?.addEventListener('click', e => { e.preventDefault(); doClearExtraction(); });
  document.getElementById('actionClearAllData')?.addEventListener('click', e => { e.preventDefault(); doClearAllData(); });
  document.getElementById('adminPasswordWarningDismiss')?.addEventListener('click', () => {
    const w = document.getElementById('adminPasswordWarning');
    if (w) { w.style.display = 'none'; w.classList.remove('active'); }
    localStorage.setItem('koc-password-warning-dismissed', '1');
  });
  document.getElementById('actionBackup')?.addEventListener('click', e => { e.preventDefault(); doBackup(); });
  document.getElementById('actionRestore')?.addEventListener('click', e => { e.preventDefault(); showRestore(); });
  document.getElementById('actionLog')?.addEventListener('click', e => { e.preventDefault(); showActionLog(); });
  document.getElementById('actionProfile')?.addEventListener('click', e => { e.preventDefault(); showProfile(); });
  document.getElementById('actionMembers')?.addEventListener('click', e => { e.preventDefault(); showMembers(); });
  document.getElementById('profileClose')?.addEventListener('click', () => document.getElementById('profileModal')?.classList.remove('active'));
  document.getElementById('profileSave')?.addEventListener('click', saveProfile);
  document.getElementById('membersClose')?.addEventListener('click', () => document.getElementById('membersModal')?.classList.remove('active'));
  document.getElementById('memberAddBtn')?.addEventListener('click', addMember);
  document.getElementById('restoreClose')?.addEventListener('click', () => document.getElementById('restoreModal')?.classList.remove('active'));
  document.getElementById('restoreCancel')?.addEventListener('click', () => document.getElementById('restoreModal')?.classList.remove('active'));
  document.getElementById('actionAddDocsHelp')?.addEventListener('click', async e => { e.preventDefault(); const s = await fetchApi('/status').catch(() => ({})); document.getElementById('addDocsFolderPath').textContent = s.pdf_folder || '—'; document.getElementById('addDocsModal').classList.add('active'); });
  document.getElementById('addDocsClose')?.addEventListener('click', () => document.getElementById('addDocsModal').classList.remove('active'));
  document.getElementById('filterSemantic')?.addEventListener('change', () => { clearTimeout(debounceTimer); debounceTimer = setTimeout(() => currentTab === 'documents' && loadDocuments(), 300); });
  document.getElementById('filterDateFrom')?.addEventListener('change', () => currentTab === 'documents' && loadDocuments());
  document.getElementById('filterDateTo')?.addEventListener('change', () => currentTab === 'documents' && loadDocuments());
  document.getElementById('actionUpload')?.addEventListener('click', e => { e.preventDefault(); document.getElementById('uploadFileInput').value = ''; document.getElementById('uploadModal').classList.add('active'); });
  document.getElementById('uploadClose')?.addEventListener('click', () => document.getElementById('uploadModal').classList.remove('active'));
  document.getElementById('uploadSubmit')?.addEventListener('click', async () => {
    const inp = document.getElementById('uploadFileInput');
    if (!inp?.files?.length) { showToast('اختر ملف PDF', 'error'); return; }
    const fd = new FormData();
    fd.append('file', inp.files[0]);
    try {
      const r = await fetch(API + '/documents/upload', { method: 'POST', body: fd });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || d.error || 'فشل الرفع');
      showToast(d.message || 'تم الرفع');
      document.getElementById('uploadModal').classList.remove('active');
      loadDashboard();
    } catch (e) { showToast(e.message || 'فشل الرفع', 'error'); }
  });
  document.getElementById('btnBulkSubject')?.addEventListener('click', () => bulkUpdateField('subject'));
  document.getElementById('btnBulkType')?.addEventListener('click', () => bulkUpdateField('type'));
  document.getElementById('btnBulkDelete')?.addEventListener('click', bulkSoftDelete);
  document.getElementById('btnBulkClear')?.addEventListener('click', () => { document.querySelectorAll('.doc-select').forEach(c => c.checked = false); document.getElementById('selectAllDocs').checked = false; document.getElementById('bulkActions').style.display = 'none'; });
  document.getElementById('btnViewTable')?.addEventListener('click', () => { localStorage.setItem('koc-doc-view', 'table'); document.getElementById('docTableView').style.display = ''; document.getElementById('docCardsView').style.display = 'none'; document.getElementById('btnViewTable')?.classList.add('active'); document.getElementById('btnViewCards')?.classList.remove('active'); });
  document.getElementById('btnViewCards')?.addEventListener('click', () => { localStorage.setItem('koc-doc-view', 'cards'); document.getElementById('docTableView').style.display = 'none'; document.getElementById('docCardsView').style.display = 'grid'; document.getElementById('btnViewCards')?.classList.add('active'); document.getElementById('btnViewTable')?.classList.remove('active'); });
  document.querySelectorAll('input[name="graphMode"]')?.forEach(r => r.addEventListener('change', () => { if (currentTab === 'graph') loadGraph(); }));
  document.getElementById('actionLogClose')?.addEventListener('click', () => document.getElementById('actionLogModal').classList.remove('active'));
  document.getElementById('profileSettings')?.addEventListener('click', () => {
    document.getElementById('profileModal')?.classList.remove('active');
    showSettings();
  });
  document.getElementById('settingsClose')?.addEventListener('click', () => document.getElementById('settingsModal').classList.remove('active'));
  document.getElementById('settingsSave')?.addEventListener('click', saveSettings);
  document.getElementById('settingsChangePassword')?.addEventListener('click', () => {
    document.getElementById('changePasswordModal').classList.add('active');
    document.getElementById('changePasswordCurrent').value = '';
    document.getElementById('changePasswordNew').value = '';
    document.getElementById('changePasswordConfirm').value = '';
    document.getElementById('changePasswordError').style.display = 'none';
  });
  document.getElementById('changePasswordClose')?.addEventListener('click', () => document.getElementById('changePasswordModal').classList.remove('active'));
  document.getElementById('changePasswordSubmit')?.addEventListener('click', async () => {
    const current = document.getElementById('changePasswordCurrent').value;
    const newP = document.getElementById('changePasswordNew').value;
    const confirmP = document.getElementById('changePasswordConfirm').value;
    const errEl = document.getElementById('changePasswordError');
    errEl.style.display = 'none';
    if (!current || !newP || newP !== confirmP) {
      errEl.textContent = newP !== confirmP ? 'كلمة المرور الجديدة غير متطابقة' : 'املأ جميع الحقول';
      errEl.style.display = 'block';
      return;
    }
    try {
      await fetchApi('/auth/change-password', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: current, new_password: newP }) });
      showToast('تم تغيير كلمة المرور');
      document.getElementById('changePasswordModal').classList.remove('active');
    } catch (e) {
      errEl.textContent = e.message || 'فشل';
      errEl.style.display = 'block';
    }
  });
  document.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 'k') { e.preventDefault(); document.getElementById('searchInput')?.focus(); } });
  document.getElementById('aiSettingsTest')?.addEventListener('click', () => aiSettingsTest());
  document.getElementById('aiSettingsSave')?.addEventListener('click', aiSettingsSave);
  document.getElementById('aiTestGemini')?.addEventListener('click', () => aiSettingsTest('gemini'));
  document.getElementById('btnMode')?.addEventListener('click', toggleThemeMode);
  document.getElementById('btnTheme')?.addEventListener('click', e => { e.stopPropagation(); toggleThemeDropdown(); });
  document.getElementById('themeDropdown')?.addEventListener('click', e => {
    const opt = e.target.closest('.theme-opt');
    if (opt?.dataset.theme) { applyTheme(opt.dataset.theme); closeThemeDropdown(); }
  });
  document.addEventListener('click', e => { if (!e.target.closest('.theme-dropdown-wrap')) closeThemeDropdown(); });
  function doLogout() {
    (async () => {
      const t = getAuthToken();
      setAuthToken('');
      currentUser = null;
      try { await fetch(API + '/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + t } }); } catch (_) {}
      showLoginScreen();
      bindLoginForm();
    })();
  }
  document.getElementById('profileLogout')?.addEventListener('click', () => {
    document.getElementById('profileModal')?.classList.remove('active');
    doLogout();
  });
  document.getElementById('modalClose')?.addEventListener('click', () => document.getElementById('detailModal').classList.remove('active'));
  document.getElementById('detailModal')?.addEventListener('click', e => { if (e.target.id === 'detailModal') e.target.classList.remove('active'); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') document.querySelectorAll('.modal.active').forEach(m => m.classList.remove('active')); });
  document.getElementById('btnAddSubject')?.addEventListener('click', () => { document.getElementById('subjectModal').classList.add('active'); document.getElementById('newSubjectName').value = ''; });
  document.getElementById('btnAllSubjects')?.addEventListener('click', () => { selectedSubjectId = null; loadSubjects(); if (currentTab === 'documents') loadDocuments(); });
  document.getElementById('subjectCancel')?.addEventListener('click', () => document.getElementById('subjectModal').classList.remove('active'));
  document.getElementById('subjectSave')?.addEventListener('click', async () => {
    const name = document.getElementById('newSubjectName').value.trim();
    if (!name) return;
    try {
      await fetchApi('/subjects', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name }) });
      showToast(labels.subjectAdded); loadSubjects(); document.getElementById('subjectModal').classList.remove('active');
    } catch (_) { showToast(labels.subjectFailed, 'error'); }
  });
  document.getElementById('chatSend')?.addEventListener('click', sendChatMessage);
  document.getElementById('chatInput')?.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChatMessage(); } });
  document.getElementById('chatClearBtn')?.addEventListener('click', () => {
    chatHistory = [];
    saveChatHistoryToStorage();
    document.getElementById('chatClearBtn').style.display = 'none';
    loadChat();
    showToast('تم مسح المحادثة');
  });
  document.getElementById('btnGenerateSuggestions')?.addEventListener('click', generateSuggestions);
  document.getElementById('btnSelectAllSuggestions')?.addEventListener('click', () => {
    const checks = document.querySelectorAll('.suggestion-check');
    const allChecked = checks.length && Array.from(checks).every(c => c.checked);
    checks.forEach(c => { c.checked = !allChecked; });
    document.getElementById('btnSelectAllSuggestions').textContent = allChecked ? 'تحديد الكل' : 'إلغاء التحديد';
  });
  document.getElementById('btnApplySuggestions')?.addEventListener('click', applySuggestions);
  loadChatHistoryFromStorage();
  if (loggedIn) {
    loadDashboard();
    loadSubjects();
    updateStatus();
    checkCollectionRunning();
  }
  setInterval(updateStatus, 30000);
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }
}

function bindLoginForm() {
  const form = document.getElementById('loginForm');
  const errEl = document.getElementById('loginError');
  const submitBtn = document.getElementById('loginSubmit');
  if (!form) return;
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (errEl) { errEl.style.display = 'none'; errEl.textContent = ''; }
    const username = (document.getElementById('loginUsername')?.value || '').trim();
    const password = document.getElementById('loginPassword')?.value || '';
    if (!username || !password) {
      if (errEl) { errEl.textContent = 'أدخل اسم المستخدم وكلمة المرور'; errEl.style.display = 'block'; }
      return;
    }
    if (submitBtn) submitBtn.disabled = true;
    try {
      const res = await fetch(API + '/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        let msg = data.detail || data.message || 'فشل تسجيل الدخول';
        if (res.status === 404 || msg === 'Not Found' || (typeof msg === 'string' && msg.toLowerCase().includes('not found')))
          msg = 'لم يُعثر على خدمة تسجيل الدخول. تأكد من تشغيل التطبيق (السيرفر) ثم حدّث الصفحة.';
        if (errEl) { errEl.textContent = msg; errEl.style.display = 'block'; }
        if (submitBtn) submitBtn.disabled = false;
        return;
      }
      setAuthToken(data.token || '');
      hideLoginScreen();
      try {
        const me = await fetchApi('/auth/me');
        if (me && me.username) {
          currentUser = me;
          const u = document.getElementById('headerUsername');
          if (u) u.textContent = me.display_name || me.username;
          const membersLink = document.getElementById('actionMembers');
          if (membersLink) membersLink.style.display = me.is_admin ? '' : 'none';
          document.querySelectorAll('.admin-only').forEach(el => { el.style.display = me.is_admin ? '' : 'none'; });
        }
        if (me && me.password_change_recommended && !localStorage.getItem('koc-password-warning-dismissed')) {
          const warn = document.getElementById('adminPasswordWarning');
          if (warn) { warn.style.display = 'block'; warn.classList.add('active'); }
        }
      } catch (_) {}
      loadDashboard();
      loadSubjects();
      updateStatus();
      if (typeof checkCollectionRunning === 'function') checkCollectionRunning();
      showToast('مرحباً، ' + (data.username || username));
    } catch (err) {
      if (errEl) { errEl.textContent = err.message || 'خطأ في الاتصال'; errEl.style.display = 'block'; }
    }
    if (submitBtn) submitBtn.disabled = false;
  };
}

init();

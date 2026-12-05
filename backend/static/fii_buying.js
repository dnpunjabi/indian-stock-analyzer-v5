/**
 * fii_buying.js — Dedicated FII Buying & Early Opportunity Radar
 * Supports Desktop Table, Mobile Responsive View, Mobile Nav Sidebar, Full Pagination (All Records),
 * Sorting, Debounced Search, Instant SWR Caching, Watchlist Quick-Add, and Technical/FII Prospectus Drawer.
 */
(function () {
    const isCapacitor = (window.hasOwnProperty('Capacitor') ||
        (window.Capacitor !== undefined) ||
        (window.parent && window.parent.hasOwnProperty('Capacitor'))) &&
        !((location.hostname === 'localhost' || location.hostname === '127.0.0.1') &&
            (location.port === '8000' || location.port === '8001' || location.port === '8002' || location.port === '5000'));
    const apiBaseUrl = isCapacitor ? 'https://my-stock-advisor.duckdns.org' : '';
    const SWR_CACHE_KEY = 'fii_buying_swr_v1';
    const CLIENT_STALE_MS = 300000;

    let fiiPayload = null;
    let allItems = [];
    let currentPageItems = [];
    let stageFilter = 'ALL'; // 'ALL' | 'EARLY' | 'BREAKOUT' | 'EXTENDED'
    let searchQuery = '';
    let sortCol = 'default';
    let sortDir = 'asc';
    let currentPage = 1;
    let pageSize = 10;
    let cachedWatchlists = [];
    let isLoading = false;
    let inFlightLoad = null;
    let lastLoadedAt = 0;
    let searchTimer = null;
    let bgPollTimer = null;
    let bgPollAttempts = 0;

    const STAGE_MAP = {
        ALL: 'fii-stage-pill-all',
        EARLY: 'fii-stage-pill-early',
        BREAKOUT: 'fii-stage-pill-breakout',
        EXTENDED: 'fii-stage-pill-extended'
    };
    const STAGE_RANK = { EARLY: 0, BREAKOUT: 1, EXTENDED: 2 };

    async function fetchApiJson(endpoint) {
        const urls = apiBaseUrl ? [apiBaseUrl + endpoint, endpoint] : [endpoint];
        for (const url of urls) {
            try {
                const res = await fetch(url);
                if (res.ok) return await res.json();
            } catch (e) {}
        }
        throw new Error('Failed to reach FII Buying API');
    }

    async function ensureWatchlists() {
        if (cachedWatchlists.length > 0) return;
        try {
            const data = await fetchApiJson('/api/watchlists');
            if (Array.isArray(data)) cachedWatchlists = data;
        } catch (e) {}
    }

    function showToast(msg, type = 'success') {
        if (typeof window.showToast === 'function') {
            window.showToast(msg, type);
            return;
        }
        const t = document.createElement('div');
        t.style.cssText = `position:fixed;bottom:20px;right:20px;z-index:99999;padding:10px 18px;border-radius:6px;font-size:12.5px;font-weight:700;color:#fff;box-shadow:0 4px 15px rgba(0,0,0,0.3);background:${type === 'success' ? 'rgba(16,185,129,0.95)' : 'rgba(239,68,68,0.95)'};`;
        t.textContent = msg;
        document.body.appendChild(t);
        setTimeout(() => t.remove(), 2800);
    }

    function renderWatchlistMenu(symbol, container) {
        if (!cachedWatchlists || cachedWatchlists.length === 0) {
            container.innerHTML = `<div class="wl-dropdown-item" style="color:var(--text-muted);">No Watchlists</div>`;
            return;
        }
        container.innerHTML = cachedWatchlists.map(wl =>
            `<div class="wl-dropdown-item" data-wl-id="${wl.id}" data-symbol="${symbol}">${wl.name}</div>`
        ).join('');
    }

    function stageBadgeHtml(stage) {
        if (stage === 'EARLY') {
            return `<span class="signal-badge buy" style="min-width:86px;background:rgba(16,185,129,0.16);color:#10b981;border:1px solid rgba(16,185,129,0.35);">🟢 EARLY</span>`;
        }
        if (stage === 'BREAKOUT') {
            return `<span class="signal-badge volume-surge" style="min-width:86px;background:rgba(56,189,248,0.16);color:#38bdf8;border:1px solid rgba(56,189,248,0.35);">🚀 BREAKOUT</span>`;
        }
        return `<span class="signal-badge hold" style="min-width:86px;background:rgba(245,158,11,0.16);color:#f59e0b;border:1px solid rgba(245,158,11,0.35);">⚠️ EXTENDED</span>`;
    }

    function updateStageButtons() {
        Object.entries(STAGE_MAP).forEach(([key, id]) => {
            const btn = document.getElementById(id);
            if (!btn) return;
            const active = stageFilter === key;
            btn.classList.toggle('active', active);
            btn.style.background = active ? 'rgba(16, 185, 129, 0.16)' : 'transparent';
            btn.style.borderColor = active ? 'rgba(16, 185, 129, 0.55)' : 'var(--border-glass)';
            btn.style.color = active ? 'var(--text-primary)' : 'var(--text-secondary)';
        });

        if (fiiPayload) {
            const cAll = document.getElementById('fii-count-all');
            const cEarly = document.getElementById('fii-count-early');
            const cBreak = document.getElementById('fii-count-breakout');
            const cExt = document.getElementById('fii-count-extended');
            if (cAll) cAll.textContent = fiiPayload.total ?? allItems.length;
            if (cEarly) cEarly.textContent = fiiPayload.early_count ?? 0;
            if (cBreak) cBreak.textContent = fiiPayload.breakout_count ?? 0;
            if (cExt) cExt.textContent = fiiPayload.extended_count ?? 0;
        }
    }

    function updateSortHeaders() {
        const headers = document.querySelectorAll('#tab-fii-buying .fii-sortable-header');
        headers.forEach(h => {
            const col = h.getAttribute('data-sort');
            const isActive = col === sortCol && sortDir !== 'none';
            const dirSpan = h.querySelector('.sort-direction');
            if (dirSpan) {
                dirSpan.textContent = isActive ? (sortDir === 'asc' ? ' ▴' : ' ▾') : '';
            }
            h.classList.toggle('fii-sort-active', isActive);
            h.style.color = isActive ? 'var(--color-primary)' : '';
        });
    }

    function prepareItems(items) {
        return items.map(it => {
            if (!it._search) {
                it._search = `${it.symbol || ''} ${it.name || ''} ${it.sector || ''} ${it.segment || ''}`.toLowerCase();
            }
            return it;
        });
    }

    function renderFiiBuyingTable() {
        const tbody = document.getElementById('fii-buying-table-body');
        const countBadge = document.getElementById('fii-buying-count-badge');
        const pagContainer = document.getElementById('fii-buying-pagination');
        if (!tbody) return;

        updateStageButtons();
        updateSortHeaders();

        if (isLoading && allItems.length === 0) {
            return;
        }

        let filtered = stageFilter === 'ALL'
            ? allItems.slice()
            : allItems.filter(it => it.stage === stageFilter);

        if (searchQuery) {
            const q = searchQuery.toLowerCase().trim();
            if (q) {
                filtered = filtered.filter(it => (it._search || '').includes(q));
            }
        }

        if (sortCol !== 'default' && sortDir !== 'none') {
            filtered.sort((a, b) => {
                let va = sortCol === 'stage' ? (STAGE_RANK[a.stage] ?? 9) : a[sortCol];
                let vb = sortCol === 'stage' ? (STAGE_RANK[b.stage] ?? 9) : b[sortCol];
                if (typeof va === 'string') va = va.toLowerCase();
                if (typeof vb === 'string') vb = vb.toLowerCase();
                if (va === undefined || va === null) return 1;
                if (vb === undefined || vb === null) return -1;
                if (va < vb) return sortDir === 'asc' ? -1 : 1;
                if (va > vb) return sortDir === 'asc' ? 1 : -1;
                return 0;
            });
        }

        if (countBadge) countBadge.textContent = `${filtered.length} Stocks`;

        const totalPages = Math.ceil(filtered.length / pageSize) || 1;
        if (currentPage < 1) currentPage = 1;
        if (currentPage > totalPages) currentPage = totalPages;

        const startIdx = (currentPage - 1) * pageSize;
        currentPageItems = filtered.slice(startIdx, startIdx + pageSize);

        if (pagContainer) pagContainer.style.display = filtered.length > 0 ? 'flex' : 'none';
        const pageInfo = document.getElementById('fii-buying-page-info');
        if (pageInfo) pageInfo.textContent = `Page ${currentPage} of ${totalPages} (${filtered.length} total)`;
        const prevBtn = document.getElementById('fii-buying-prev-btn');
        const nextBtn = document.getElementById('fii-buying-next-btn');
        if (prevBtn) prevBtn.disabled = currentPage <= 1;
        if (nextBtn) nextBtn.disabled = currentPage >= totalPages;

        if (currentPageItems.length === 0) {
            tbody.innerHTML = `<tr><td colspan="9" class="recent-research-empty" style="padding:32px 0;text-align:center;">No stocks match your current FII Buying filters.</td></tr>`;
            return;
        }

        tbody.innerHTML = currentPageItems.map((item, idx) => {
            const compName = (item.name || '').replace(/(Limited|Ltd\.|\(India\)|\(I\))/gi, '').trim();
            const priceDisp = item.price != null ? `₹${Number(item.price).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '--';
            const chg = Number(item.change_pct || 0);
            const chgDisp = `<span class="${chg >= 0 ? 'cmp-badge-up' : 'cmp-badge-down'}" style="font-size:12px;display:block;">${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%</span>`;
            const fiiDelta = Number(item.fii_delta || 0);
            const fiiPrev = Number(item.fii_prev || 0).toFixed(2);
            const fiiCurr = Number(item.fii_curr || 0).toFixed(2);
            const m1 = Number(item.move_1m_pct || 0);
            const m1Color = m1 > 25 ? '#f59e0b' : (m1 >= 0 ? '#10b981' : '#ef4444');
            const qTag = item.quarter && item.quarter !== 'Latest Qtr' ? item.quarter : 'QoQ';

            return `
                <tr class="technical-scan-row fii-buying-row" data-index="${idx}" data-symbol="${item.symbol}" title="Click for FII & Technical Prospectus" style="border-bottom:1px solid var(--border-glass);height:48px;cursor:pointer;">
                    <td class="col-hide-mobile" style="padding:8px 12px;color:var(--text-secondary);">${startIdx + idx + 1}</td>
                    <td style="padding:8px 12px;font-weight:800;color:var(--text-primary);font-family:'Outfit',sans-serif;">
                        <span>${item.symbol}</span>
                    </td>
                    <td style="padding:8px 12px;color:var(--text-secondary);max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${compName}</td>
                    <td class="col-hide-mobile" style="padding:8px 12px;color:var(--text-secondary);">${item.sector || 'N/A'}</td>
                    <td class="col-hide-mobile" style="padding:8px 12px;color:var(--text-secondary);">${item.segment || 'N/A'}</td>
                    <td style="padding:8px 12px;text-align:right;font-family:'Inter',monospace;font-weight:700;color:var(--text-primary);">
                        ${priceDisp}
                        ${chgDisp}
                    </td>
                    <td style="padding:8px 12px;text-align:right;font-family:'Inter',monospace;">
                        <div style="font-weight:800;color:#10b981;">+${fiiDelta.toFixed(2)}%</div>
                        <div style="font-size:11px;color:var(--text-muted);">${fiiPrev}% → ${fiiCurr}% (${qTag})</div>
                    </td>
                    <td style="padding:8px 12px;text-align:right;font-family:'Inter',monospace;font-weight:700;color:${m1Color};">
                        ${m1 >= 0 ? '+' : ''}${m1.toFixed(2)}%
                    </td>
                    <td style="padding:8px 12px;text-align:center;">
                        <div style="display:flex;align-items:center;justify-content:center;gap:8px;">
                            ${stageBadgeHtml(item.stage)}
                            <div class="wl-quick-add-wrap">
                                <button type="button" class="wl-quick-add-btn" title="Quick Add to Watchlist">+</button>
                                <div class="wl-dropdown-menu"></div>
                            </div>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');
    }

    function wireControlsOnce() {
        const searchEl = document.getElementById('fii-buying-search');
        if (searchEl && !searchEl.dataset.fiiWired) {
            searchEl.dataset.fiiWired = 'true';
            searchEl.addEventListener('input', (e) => {
                searchQuery = e.target.value || '';
                currentPage = 1;
                if (searchTimer) clearTimeout(searchTimer);
                if (!searchQuery.trim()) {
                    renderFiiBuyingTable();
                    return;
                }
                searchTimer = setTimeout(() => {
                    searchTimer = null;
                    renderFiiBuyingTable();
                }, 60);
            });
            searchEl.addEventListener('keydown', (e) => {
                if (e.key === 'Enter') {
                    if (searchTimer) {
                        clearTimeout(searchTimer);
                        searchTimer = null;
                    }
                    searchQuery = searchEl.value || '';
                    currentPage = 1;
                    renderFiiBuyingTable();
                }
            });
        }

        const pillsBar = document.getElementById('fii-stage-pills-bar');
        if (pillsBar && !pillsBar.dataset.fiiWired) {
            pillsBar.dataset.fiiWired = 'true';
            pillsBar.addEventListener('click', (e) => {
                const btn = e.target.closest('.fii-stage-pill-btn');
                if (!btn) return;
                const stageKey = btn.getAttribute('data-fii-stage');
                if (!stageKey || !STAGE_MAP[stageKey]) return;
                stageFilter = stageKey;
                currentPage = 1;
                renderFiiBuyingTable();
            });
        } else {
            Object.entries(STAGE_MAP).forEach(([key, id]) => {
                const btn = document.getElementById(id);
                if (btn && !btn.dataset.fiiWired) {
                    btn.dataset.fiiWired = 'true';
                    btn.addEventListener('click', () => {
                        stageFilter = key;
                        currentPage = 1;
                        renderFiiBuyingTable();
                    });
                }
            });
        }

        document.querySelectorAll('#tab-fii-buying .fii-sortable-header').forEach(h => {
            if (!h.dataset.fiiWired) {
                h.dataset.fiiWired = 'true';
                h.addEventListener('click', () => {
                    const col = h.getAttribute('data-sort');
                    if (col === sortCol) {
                        if (sortDir === 'asc') sortDir = 'desc';
                        else if (sortDir === 'desc') { sortCol = 'default'; sortDir = 'asc'; }
                        else sortDir = 'asc';
                    } else {
                        sortCol = col;
                        sortDir = (col === 'fii_delta' || col === 'price' || col === 'move_1m_pct') ? 'desc' : 'asc';
                    }
                    currentPage = 1;
                    renderFiiBuyingTable();
                });
            }
        });

        const tbody = document.getElementById('fii-buying-table-body');
        if (tbody && !tbody.dataset.fiiWired) {
            tbody.dataset.fiiWired = 'true';
            tbody.addEventListener('click', async (e) => {
                const wlItem = e.target.closest('.wl-dropdown-item');
                if (wlItem) {
                    e.stopPropagation();
                    const wlId = wlItem.getAttribute('data-wl-id');
                    const symbol = wlItem.getAttribute('data-symbol');
                    const wlName = wlItem.innerText;
                    const menu = wlItem.closest('.wl-dropdown-menu');
                    if (menu) menu.classList.remove('show');
                    if (!wlId || !symbol) return;
                    try {
                        const url = (apiBaseUrl || '') + `/api/watchlists/${wlId}/items`;
                        const resp = await fetch(url, {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ symbol })
                        });
                        if (resp.ok) {
                            showToast(`Added ${symbol} to "${wlName}"`, 'success');
                            if (typeof window.loadWatchlistStrip === 'function') window.loadWatchlistStrip();
                        } else {
                            const err = await resp.json().catch(() => ({}));
                            showToast(err.detail || `Failed to add ${symbol}`, 'error');
                        }
                    } catch (err) {
                        showToast(`Error adding ${symbol}`, 'error');
                    }
                    return;
                }

                const wlBtn = e.target.closest('.wl-quick-add-btn');
                if (wlBtn) {
                    e.stopPropagation();
                    await ensureWatchlists();
                    const menu = wlBtn.nextElementSibling;
                    const row = wlBtn.closest('.fii-buying-row');
                    const sym = row ? row.getAttribute('data-symbol') : '';
                    if (!menu || !sym) return;
                    const isShown = menu.classList.contains('show');
                    document.querySelectorAll('.wl-dropdown-menu').forEach(m => m.classList.remove('show'));
                    if (!isShown) {
                        const rect = wlBtn.getBoundingClientRect();
                        if (window.innerHeight - rect.bottom < 160) {
                            menu.style.top = 'auto';
                            menu.style.bottom = 'calc(100% + 4px)';
                        } else {
                            menu.style.top = 'calc(100% + 4px)';
                            menu.style.bottom = 'auto';
                        }
                        renderWatchlistMenu(sym, menu);
                        menu.classList.add('show');
                    }
                    return;
                }

                if (e.target.closest('.wl-quick-add-wrap')) return;
                const row = e.target.closest('.fii-buying-row');
                if (!row) return;
                const item = currentPageItems[parseInt(row.getAttribute('data-index'), 10)];
                if (item && typeof window.openTechnicalScanProspectus === 'function') {
                    window.openTechnicalScanProspectus(item, 'fii_buying');
                } else if (item && typeof window.loadStockAnalyzer === 'function') {
                    window.loadStockAnalyzer(item.symbol);
                }
            });
        }

        const prevBtn = document.getElementById('fii-buying-prev-btn');
        const nextBtn = document.getElementById('fii-buying-next-btn');
        const sizeSel = document.getElementById('fii-buying-pagesize-select');
        const refreshBtn = document.getElementById('fii-buying-refresh-btn');

        if (prevBtn && !prevBtn.dataset.fiiWired) {
            prevBtn.dataset.fiiWired = 'true';
            prevBtn.addEventListener('click', () => {
                if (currentPage > 1) {
                    currentPage--;
                    renderFiiBuyingTable();
                }
            });
        }
        if (nextBtn && !nextBtn.dataset.fiiWired) {
            nextBtn.dataset.fiiWired = 'true';
            nextBtn.addEventListener('click', () => {
                currentPage++;
                renderFiiBuyingTable();
            });
        }
        if (sizeSel && !sizeSel.dataset.fiiWired) {
            sizeSel.dataset.fiiWired = 'true';
            sizeSel.addEventListener('change', (e) => {
                pageSize = parseInt(e.target.value, 10) || 10;
                currentPage = 1;
                renderFiiBuyingTable();
            });
        }
        if (refreshBtn && !refreshBtn.dataset.fiiWired) {
            refreshBtn.dataset.fiiWired = 'true';
            refreshBtn.addEventListener('click', () => {
                window.loadFiiBuyingData(true);
            });
        }
    }

    function applyPayload(data, preserveViewState = false) {
        if (!data || !Array.isArray(data.items)) return;
        fiiPayload = data;
        allItems = prepareItems(data.items);
        lastLoadedAt = Date.now();

        const syncEl = document.getElementById('fii-buying-sync-time');
        if (syncEl && data.synced_at) {
            syncEl.textContent = data.refreshing
                ? `Synced: ${data.synced_at} (live sync...)`
                : `Synced: ${data.synced_at}`;
        }

        if (!data.is_stale && !data.refreshing) {
            try {
                localStorage.setItem(SWR_CACHE_KEY, JSON.stringify(data));
            } catch (e) {}
        }

        if (!preserveViewState) {
            currentPage = 1;
        }
        renderFiiBuyingTable();
    }

    function scheduleBackgroundLivePoll() {
        if (bgPollTimer || bgPollAttempts >= 4) return;
        bgPollAttempts++;
        bgPollTimer = setTimeout(async () => {
            bgPollTimer = null;
            try {
                const fresh = await fetchApiJson('/api/fii-buying?min_delta=0.5');
                if (fresh && Array.isArray(fresh.items)) {
                    applyPayload(fresh, true);
                    if (fresh.refreshing && bgPollAttempts < 4) {
                        scheduleBackgroundLivePoll();
                    }
                }
            } catch (e) {}
        }, 3500);
    }

    function setRefreshBtnBusy(busy) {
        const refreshBtn = document.getElementById('fii-buying-refresh-btn');
        if (!refreshBtn) return;
        refreshBtn.disabled = busy;
        refreshBtn.textContent = busy ? '↻ Syncing...' : '↻ Refresh FII Scan';
    }

    window.loadFiiBuyingData = async function (forceRefresh = false) {
        wireControlsOnce();
        ensureWatchlists();

        if (!forceRefresh && allItems.length > 0) {
            renderFiiBuyingTable();
            if ((Date.now() - lastLoadedAt) < CLIENT_STALE_MS) {
                return;
            }
        }

        let hadImmediateData = allItems.length > 0;
        if (!forceRefresh && !hadImmediateData) {
            try {
                const rawCached = localStorage.getItem(SWR_CACHE_KEY);
                if (rawCached) {
                    const cached = JSON.parse(rawCached);
                    if (cached && Array.isArray(cached.items) && cached.items.length > 0) {
                        applyPayload({ ...cached, refreshing: true, is_stale: true }, false);
                        hadImmediateData = true;
                    }
                }
            } catch (e) {}
        }

        if (inFlightLoad && !forceRefresh) {
            return inFlightLoad;
        }

        const tbody = document.getElementById('fii-buying-table-body');
        if (!hadImmediateData && tbody) {
            tbody.innerHTML = `<tr><td colspan="9" class="recent-research-empty" style="padding:36px 0;text-align:center;">Scanning FII QoQ buying + live 1M price impact across NSE 500...</td></tr>`;
        }
        if (forceRefresh) {
            setRefreshBtnBusy(true);
            bgPollAttempts = 0;
        }

        isLoading = true;
        const reqPromise = (async () => {
            try {
                const url = `/api/fii-buying?min_delta=0.5${forceRefresh ? '&refresh=true' : ''}`;
                const data = await fetchApiJson(url);
                isLoading = false;
                if (data && Array.isArray(data.items)) {
                    applyPayload(data, hadImmediateData && !forceRefresh);
                    if (data.refreshing && !forceRefresh) {
                        bgPollAttempts = 0;
                        scheduleBackgroundLivePoll();
                    }
                }
            } catch (err) {
                isLoading = false;
                console.error('[FiiBuying] Load error:', err);
                if (!hadImmediateData && tbody) {
                    tbody.innerHTML = `<tr><td colspan="9" class="recent-research-empty" style="padding:32px 0;text-align:center;color:var(--neon-red,#ef4444);">Failed to load FII Buying scanner.</td></tr>`;
                } else {
                    showToast('Failed to refresh FII Buying data.', 'error');
                }
            } finally {
                if (inFlightLoad === reqPromise) inFlightLoad = null;
                if (forceRefresh) setRefreshBtnBusy(false);
            }
        })();

        if (!forceRefresh) {
            inFlightLoad = reqPromise;
        }
        return reqPromise;
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', wireControlsOnce);
    } else {
        wireControlsOnce();
    }
})();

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
    const SWR_CACHE_KEY_PREFIX = 'fii_buying_swr_v2_';
    const CLIENT_STALE_MS = 300000;

    let fiiPayload = null;
    let allItems = [];
    let filteredSortedItems = [];
    let filterDirty = true;
    let currentPageItems = [];
    let flowMode = 'fii'; // 'fii' | 'dii' | 'combined' | 'both'
    let stageFilter = 'ALL'; // 'ALL' | 'EARLY' | 'BREAKOUT' | 'EXTENDED'
    let searchQuery = '';
    let sortCol = 'default';
    let sortDir = 'asc';
    let currentPage = 1;
    let pageSize = 10;
    let cachedWatchlists = [];
    let isLoading = false;
    let inFlightLoad = null;
    let lastLoadedAtByMode = {};
    let searchTimer = null;
    let bgPollTimer = null;
    let bgPollAttempts = 0;
    let prefetchDone = false;
    let dom = null;

    function getSwrCacheKey(mode = flowMode) {
        return `${SWR_CACHE_KEY_PREFIX}${mode}`;
    }

    const MODE_META = {
        fii: { colLabel: 'FII Δ (Prev→Curr)', pillId: 'fii-mode-pill-fii' },
        dii: { colLabel: 'DII Δ (Prev→Curr)', pillId: 'fii-mode-pill-dii' },
        combined: { colLabel: 'FII+DII Δ (Prev→Curr)', pillId: 'fii-mode-pill-combined' },
        both: { colLabel: 'FII+DII Δ (Both ↑)', pillId: 'fii-mode-pill-both' }
    };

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

    function getDom() {
        if (dom && dom.tbody && dom.tbody.isConnected) return dom;
        dom = {
            tbody: document.getElementById('fii-buying-table-body'),
            countBadge: document.getElementById('fii-buying-count-badge'),
            pagContainer: document.getElementById('fii-buying-pagination'),
            pageInfo: document.getElementById('fii-buying-page-info'),
            prevBtn: document.getElementById('fii-buying-prev-btn'),
            nextBtn: document.getElementById('fii-buying-next-btn'),
            sizeSel: document.getElementById('fii-buying-pagesize-select'),
            refreshBtn: document.getElementById('fii-buying-refresh-btn'),
            syncEl: document.getElementById('fii-buying-sync-time'),
            searchEl: document.getElementById('fii-buying-search'),
            flowModesBar: document.getElementById('fii-flow-modes-bar'),
            deltaColLabel: document.getElementById('fii-delta-col-label'),
            pillsBar: document.getElementById('fii-stage-pills-bar'),
            tabBtn: document.getElementById('tab-fii-buying-btn'),
            stageBtns: {
                ALL: document.getElementById(STAGE_MAP.ALL),
                EARLY: document.getElementById(STAGE_MAP.EARLY),
                BREAKOUT: document.getElementById(STAGE_MAP.BREAKOUT),
                EXTENDED: document.getElementById(STAGE_MAP.EXTENDED)
            },
            stageCounts: {
                ALL: document.getElementById('fii-count-all'),
                EARLY: document.getElementById('fii-count-early'),
                BREAKOUT: document.getElementById('fii-count-breakout'),
                EXTENDED: document.getElementById('fii-count-extended')
            },
            sortHeaders: Array.from(document.querySelectorAll('#tab-fii-buying .fii-sortable-header'))
        };
        return dom;
    }

    function stageBadgeHtml(stage) {
        if (stage === 'EARLY') {
            return `<span class="signal-badge buy fii-stage-badge" style="background:rgba(16,185,129,0.16);color:#10b981;border:1px solid rgba(16,185,129,0.35);">🟢 EARLY</span>`;
        }
        if (stage === 'BREAKOUT') {
            return `<span class="signal-badge volume-surge fii-stage-badge" style="background:rgba(56,189,248,0.16);color:#38bdf8;border:1px solid rgba(56,189,248,0.35);">🚀 BREAKOUT</span>`;
        }
        return `<span class="signal-badge hold fii-stage-badge" style="background:rgba(245,158,11,0.16);color:#f59e0b;border:1px solid rgba(245,158,11,0.35);">⚠️ EXTENDED</span>`;
    }

    function updateModeButtons() {
        const d = getDom();
        Object.entries(MODE_META).forEach(([key, meta]) => {
            const btn = document.getElementById(meta.pillId);
            if (!btn) return;
            const active = flowMode === key;
            btn.classList.toggle('active', active);
            btn.style.background = active ? 'rgba(56, 189, 248, 0.16)' : 'transparent';
            btn.style.borderColor = active ? 'rgba(56, 189, 248, 0.55)' : 'var(--border-glass)';
            btn.style.color = active ? 'var(--text-primary)' : 'var(--text-secondary)';
        });
        if (d.deltaColLabel && MODE_META[flowMode]) {
            d.deltaColLabel.textContent = MODE_META[flowMode].colLabel;
        }
    }

    function updateStageButtons() {
        const d = getDom();
        Object.entries(d.stageBtns).forEach(([key, btn]) => {
            if (!btn) return;
            const active = stageFilter === key;
            btn.classList.toggle('active', active);
            btn.style.background = active ? 'rgba(16, 185, 129, 0.16)' : 'transparent';
            btn.style.borderColor = active ? 'rgba(16, 185, 129, 0.55)' : 'var(--border-glass)';
            btn.style.color = active ? 'var(--text-primary)' : 'var(--text-secondary)';
        });

        if (fiiPayload) {
            if (d.stageCounts.ALL) d.stageCounts.ALL.textContent = fiiPayload.total ?? allItems.length;
            if (d.stageCounts.EARLY) d.stageCounts.EARLY.textContent = fiiPayload.early_count ?? 0;
            if (d.stageCounts.BREAKOUT) d.stageCounts.BREAKOUT.textContent = fiiPayload.breakout_count ?? 0;
            if (d.stageCounts.EXTENDED) d.stageCounts.EXTENDED.textContent = fiiPayload.extended_count ?? 0;
        }
    }

    function updateSortHeaders() {
        const { sortHeaders } = getDom();
        sortHeaders.forEach(h => {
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

    function invalidateFilterCache() {
        filterDirty = true;
    }

    function getFilteredSortedItems() {
        if (!filterDirty) return filteredSortedItems;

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

        filteredSortedItems = filtered;
        filterDirty = false;
        return filteredSortedItems;
    }

    function renderFiiBuyingTable() {
        const d = getDom();
        const { tbody, countBadge, pagContainer, pageInfo, prevBtn, nextBtn } = d;
        if (!tbody) return;

        updateModeButtons();
        updateStageButtons();
        updateSortHeaders();

        if (isLoading && allItems.length === 0) {
            return;
        }

        const filtered = getFilteredSortedItems();

        if (countBadge) countBadge.textContent = `${filtered.length} Stocks`;

        const totalPages = Math.ceil(filtered.length / pageSize) || 1;
        if (currentPage < 1) currentPage = 1;
        if (currentPage > totalPages) currentPage = totalPages;

        const startIdx = (currentPage - 1) * pageSize;
        currentPageItems = filtered.slice(startIdx, startIdx + pageSize);

        if (pagContainer) pagContainer.style.display = filtered.length > 0 ? 'flex' : 'none';
        if (pageInfo) pageInfo.textContent = `Page ${currentPage} of ${totalPages} (${filtered.length} total)`;
        if (prevBtn) prevBtn.disabled = currentPage <= 1;
        if (nextBtn) nextBtn.disabled = currentPage >= totalPages;

        if (currentPageItems.length === 0) {
            tbody.innerHTML = `<tr><td colspan="10" class="recent-research-empty" style="padding:32px 0;text-align:center;">No stocks match your current filters.</td></tr>`;
            return;
        }

        tbody.innerHTML = currentPageItems.map((item, idx) => {
            const compName = (item.name || '').replace(/(Limited|Ltd\.|\(India\)|\(I\))/gi, '').trim();
            const priceDisp = item.price != null ? `₹${Number(item.price).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '--';
            const chg = Number(item.change_pct || 0);
            const chgDisp = `<span class="${chg >= 0 ? 'cmp-badge-up' : 'cmp-badge-down'}" style="font-size:12px;display:block;">${chg >= 0 ? '+' : ''}${chg.toFixed(2)}%</span>`;

            let deltaVal = Number(item.active_delta ?? item.fii_delta ?? 0);
            let prevVal = Number(item.fii_prev || 0);
            let currVal = Number(item.fii_curr || 0);
            if (flowMode === 'dii') {
                deltaVal = Number(item.dii_delta || 0);
                prevVal = Number(item.dii_prev ?? item.dii_curr ?? 0);
                currVal = Number(item.dii_curr || 0);
            } else if (flowMode === 'combined' || flowMode === 'both') {
                deltaVal = Number(item.combined_delta ?? ((item.fii_delta || 0) + (item.dii_delta || 0)));
                prevVal = Number(item.combined_prev ?? ((item.fii_prev || 0) + (item.dii_prev ?? item.dii_curr ?? 0)));
                currVal = Number(item.combined_curr ?? ((item.fii_curr || 0) + (item.dii_curr || 0)));
            }

            const m1 = Number(item.move_1m_pct || 0);
            const m1Color = m1 > 25 ? '#f59e0b' : (m1 >= 0 ? '#10b981' : '#ef4444');
            const qTag = item.quarter && item.quarter !== 'Latest Qtr' ? item.quarter : 'QoQ';

            const oppScore = item.opp_score != null ? Number(item.opp_score) : null;
            const scoreColor = oppScore == null ? '#94a3b8' : (oppScore >= 70 ? '#10b981' : (oppScore >= 50 ? '#38bdf8' : '#94a3b8'));
            const scoreBg = oppScore == null ? 'rgba(148,163,184,0.12)' : (oppScore >= 70 ? 'rgba(16,185,129,0.15)' : (oppScore >= 50 ? 'rgba(56,189,248,0.14)' : 'rgba(148,163,184,0.12)'));
            const scoreDisp = oppScore != null ? `<span style="display:inline-block;padding:2px 8px;border-radius:10px;font-weight:800;font-size:12px;color:${scoreColor};background:${scoreBg};border:1px solid ${scoreColor}44;">${oppScore.toFixed(0)}</span>` : '--';

            const flowMicro = item.flow_tag === 'BOTH'
                ? `<span style="display:inline-block;margin-left:4px;font-size:10.5px;font-weight:700;color:#38bdf8;">🤝 FII+DII</span>`
                : (item.prom_delta != null && Number(item.prom_delta) <= -1.0
                    ? `<span style="display:inline-block;margin-left:4px;font-size:10.5px;font-weight:700;color:#f59e0b;" title="Promoter stake change">⚠️ Prom ${Number(item.prom_delta).toFixed(1)}%</span>`
                    : '');

            return `
                <tr class="technical-scan-row fii-buying-row" data-index="${idx}" data-symbol="${item.symbol}" title="Click for Institutional & Technical Prospectus">
                    <td class="col-hide-mobile fii-cell fii-cell-num">${startIdx + idx + 1}</td>
                    <td class="fii-cell fii-cell-symbol"><span>${item.symbol}</span></td>
                    <td class="fii-cell fii-cell-name">${compName}</td>
                    <td class="col-hide-mobile fii-cell fii-cell-muted">${item.sector || 'N/A'}</td>
                    <td class="col-hide-mobile fii-cell fii-cell-muted">${item.segment || 'N/A'}</td>
                    <td class="fii-cell fii-cell-price">${priceDisp}${chgDisp}</td>
                    <td class="fii-cell fii-cell-delta">
                        <div class="fii-delta-val">${deltaVal >= 0 ? '+' : ''}${deltaVal.toFixed(2)}%</div>
                        <div class="fii-delta-sub">${prevVal.toFixed(2)}% → ${currVal.toFixed(2)}% (${qTag})${flowMicro}</div>
                    </td>
                    <td class="fii-cell fii-cell-impact" style="color:${m1Color};">${m1 >= 0 ? '+' : ''}${m1.toFixed(2)}%</td>
                    <td class="fii-cell" style="text-align:center;">${scoreDisp}</td>
                    <td class="fii-cell fii-cell-opp">
                        <div class="fii-opp-wrap">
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
        const d = getDom();
        const { searchEl, flowModesBar, pillsBar, sortHeaders, tbody, prevBtn, nextBtn, sizeSel, refreshBtn, tabBtn } = d;
        if (flowModesBar && !flowModesBar.dataset.fiiWired) {
            flowModesBar.dataset.fiiWired = 'true';
            flowModesBar.addEventListener('click', (e) => {
                const btn = e.target.closest('.fii-mode-pill-btn');
                if (!btn) return;
                const nextMode = btn.getAttribute('data-fii-mode');
                if (!nextMode || !MODE_META[nextMode] || nextMode === flowMode) return;
                flowMode = nextMode;
                currentPage = 1;
                allItems = [];
                filteredSortedItems = [];
                invalidateFilterCache();
                updateModeButtons();
                window.loadFiiBuyingData(false);
            });
        }
        if (searchEl && !searchEl.dataset.fiiWired) {
            searchEl.dataset.fiiWired = 'true';
            searchEl.addEventListener('input', (e) => {
                searchQuery = e.target.value || '';
                currentPage = 1;
                invalidateFilterCache();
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
                    invalidateFilterCache();
                    renderFiiBuyingTable();
                }
            });
        }

        if (pillsBar && !pillsBar.dataset.fiiWired) {
            pillsBar.dataset.fiiWired = 'true';
            pillsBar.addEventListener('click', (e) => {
                const btn = e.target.closest('.fii-stage-pill-btn');
                if (!btn) return;
                const stageKey = btn.getAttribute('data-fii-stage');
                if (!stageKey || !STAGE_MAP[stageKey]) return;
                stageFilter = stageKey;
                currentPage = 1;
                invalidateFilterCache();
                renderFiiBuyingTable();
            });
        } else {
            Object.entries(d.stageBtns).forEach(([key, btn]) => {
                if (btn && !btn.dataset.fiiWired) {
                    btn.dataset.fiiWired = 'true';
                    btn.addEventListener('click', () => {
                        stageFilter = key;
                        currentPage = 1;
                        invalidateFilterCache();
                        renderFiiBuyingTable();
                    });
                }
            });
        }

        sortHeaders.forEach(h => {
            if (!h.dataset.fiiWired) {
                h.dataset.fiiWired = 'true';
                h.addEventListener('click', () => {
                    const col = h.getAttribute('data-sort');
                    const defaultDir = (col === 'fii_delta' || col === 'active_delta' || col === 'price' || col === 'move_1m_pct' || col === 'opp_score') ? 'desc' : 'asc';
                    if (col === sortCol) {
                        if (sortDir === defaultDir) {
                            sortDir = defaultDir === 'desc' ? 'asc' : 'desc';
                        } else {
                            sortCol = 'default';
                            sortDir = 'asc';
                        }
                    } else {
                        sortCol = col;
                        sortDir = defaultDir;
                    }
                    currentPage = 1;
                    invalidateFilterCache();
                    renderFiiBuyingTable();
                });
            }
        });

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
                    tbody.querySelectorAll('.wl-dropdown-menu.show').forEach(m => m.classList.remove('show'));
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

        if (tabBtn && !tabBtn.dataset.fiiPrefetchWired) {
            tabBtn.dataset.fiiPrefetchWired = 'true';
            tabBtn.addEventListener('pointerenter', prefetchFiiBuying, { passive: true, once: true });
        }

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

    function applyPayload(data, preserveViewState = false, targetMode = flowMode) {
        if (!data || !Array.isArray(data.items)) return;
        if (targetMode !== flowMode) return;
        fiiPayload = data;
        allItems = prepareItems(data.items);
        invalidateFilterCache();
        lastLoadedAtByMode[targetMode] = Date.now();

        const { syncEl } = getDom();
        if (syncEl && data.synced_at) {
            syncEl.textContent = data.refreshing
                ? `Synced: ${data.synced_at} (live sync...)`
                : `Synced: ${data.synced_at}`;
        }

        if (!data.is_stale && !data.refreshing) {
            try {
                localStorage.setItem(getSwrCacheKey(targetMode), JSON.stringify(data));
            } catch (e) {}
        }

        if (!preserveViewState) {
            currentPage = 1;
        }
        renderFiiBuyingTable();
    }

    function scheduleBackgroundLivePoll(targetMode = flowMode) {
        if (bgPollTimer || bgPollAttempts >= 4) return;
        bgPollAttempts++;
        bgPollTimer = setTimeout(async () => {
            bgPollTimer = null;
            if (targetMode !== flowMode) return;
            try {
                const sinceParam = (fiiPayload && fiiPayload.synced_at)
                    ? `&since=${encodeURIComponent(fiiPayload.synced_at)}`
                    : '';
                const fresh = await fetchApiJson(`/api/fii-buying?min_delta=0.5&mode=${encodeURIComponent(targetMode)}${sinceParam}`);
                if (fresh && fresh.status === 'unchanged') {
                    if (fresh.refreshing && bgPollAttempts < 4) {
                        scheduleBackgroundLivePoll(targetMode);
                    }
                    return;
                }
                if (fresh && Array.isArray(fresh.items)) {
                    applyPayload(fresh, true, targetMode);
                    if (fresh.refreshing && bgPollAttempts < 4) {
                        scheduleBackgroundLivePoll(targetMode);
                    }
                }
            } catch (e) {}
        }, 3500);
    }

    function setRefreshBtnBusy(busy) {
        const { refreshBtn } = getDom();
        if (!refreshBtn) return;
        refreshBtn.disabled = busy;
        refreshBtn.textContent = busy ? '↻ Syncing...' : '↻ Refresh FII Scan';
    }

    function prefetchFiiBuying() {
        if (prefetchDone || allItems.length > 0 || inFlightLoad || isLoading) return;
        prefetchDone = true;
        const targetMode = flowMode;
        try {
            const rawCached = localStorage.getItem(getSwrCacheKey(targetMode));
            if (rawCached) {
                const cached = JSON.parse(rawCached);
                if (cached && Array.isArray(cached.items) && cached.items.length > 0) {
                    fiiPayload = { ...cached, refreshing: true, is_stale: true };
                    allItems = prepareItems(cached.items);
                    invalidateFilterCache();
                }
            }
        } catch (e) {}
        const req = fetchApiJson(`/api/fii-buying?min_delta=0.5&mode=${encodeURIComponent(targetMode)}`)
            .then(data => {
                if (data && Array.isArray(data.items) && targetMode === flowMode) {
                    fiiPayload = data;
                    allItems = prepareItems(data.items);
                    invalidateFilterCache();
                    lastLoadedAtByMode[targetMode] = Date.now();
                    if (!data.is_stale && !data.refreshing) {
                        try {
                            localStorage.setItem(getSwrCacheKey(targetMode), JSON.stringify(data));
                        } catch (e) {}
                    }
                }
            })
            .catch(() => {})
            .finally(() => {
                if (inFlightLoad === req) inFlightLoad = null;
            });
        inFlightLoad = req;
    }

    window.loadFiiBuyingData = async function (forceRefresh = false) {
        wireControlsOnce();
        ensureWatchlists();
        const targetMode = flowMode;
        const lastAt = lastLoadedAtByMode[targetMode] || 0;

        if (!forceRefresh && allItems.length > 0 && fiiPayload && (fiiPayload.mode || 'fii') === targetMode) {
            renderFiiBuyingTable();
            if ((Date.now() - lastAt) < CLIENT_STALE_MS) {
                return;
            }
        }

        let hadImmediateData = allItems.length > 0 && fiiPayload && (fiiPayload.mode || 'fii') === targetMode;
        if (!forceRefresh && !hadImmediateData) {
            try {
                const rawCached = localStorage.getItem(getSwrCacheKey(targetMode));
                if (rawCached) {
                    const cached = JSON.parse(rawCached);
                    if (cached && Array.isArray(cached.items) && cached.items.length > 0) {
                        applyPayload({ ...cached, refreshing: true, is_stale: true }, false, targetMode);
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
            tbody.innerHTML = `<tr><td colspan="10" class="recent-research-empty" style="padding:36px 0;text-align:center;">Scanning institutional QoQ buying + live 1M price impact across NSE 500...</td></tr>`;
        }
        if (forceRefresh) {
            setRefreshBtnBusy(true);
            bgPollAttempts = 0;
        }

        isLoading = true;
        const reqPromise = (async () => {
            try {
                const url = `/api/fii-buying?min_delta=0.5&mode=${encodeURIComponent(targetMode)}${forceRefresh ? '&refresh=true' : ''}`;
                const data = await fetchApiJson(url);
                isLoading = false;
                if (data && Array.isArray(data.items)) {
                    applyPayload(data, hadImmediateData && !forceRefresh, targetMode);
                    if (data.refreshing && !forceRefresh && targetMode === flowMode) {
                        bgPollAttempts = 0;
                        scheduleBackgroundLivePoll(targetMode);
                    }
                }
            } catch (err) {
                isLoading = false;
                console.error('[FiiBuying] Load error:', err);
                if (!hadImmediateData && tbody) {
                    tbody.innerHTML = `<tr><td colspan="10" class="recent-research-empty" style="padding:32px 0;text-align:center;color:var(--neon-red,#ef4444);">Failed to load institutional buying scanner.</td></tr>`;
                } else {
                    showToast('Failed to refresh institutional buying data.', 'error');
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

    function initFiiBuying() {
        wireControlsOnce();
        if (typeof window.requestIdleCallback === 'function') {
            window.requestIdleCallback(() => prefetchFiiBuying(), { timeout: 4000 });
        } else {
            setTimeout(prefetchFiiBuying, 3000);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initFiiBuying);
    } else {
        initFiiBuying();
    }
})();

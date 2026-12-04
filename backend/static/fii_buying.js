/**
 * fii_buying.js — Dedicated FII Buying & Early Opportunity Radar
 * Supports Desktop Table, Mobile Responsive View, Mobile Nav Sidebar, Full Pagination (All Records),
 * Sorting, Search, Watchlist Quick-Add, and Shared Technical/FII Prospectus Drawer.
 */
(function () {
    const isCapacitor = (window.hasOwnProperty('Capacitor') ||
        (window.Capacitor !== undefined) ||
        (window.parent && window.parent.hasOwnProperty('Capacitor'))) &&
        !((location.hostname === 'localhost' || location.hostname === '127.0.0.1') &&
            (location.port === '8000' || location.port === '8001' || location.port === '8002' || location.port === '5000'));
    const apiBaseUrl = isCapacitor ? 'https://my-stock-advisor.duckdns.org' : '';

    let fiiPayload = null;
    let allItems = [];
    let stageFilter = 'ALL'; // 'ALL' | 'EARLY' | 'BREAKOUT' | 'EXTENDED'
    let searchQuery = '';
    let sortCol = 'default';
    let sortDir = 'asc';
    let currentPage = 1;
    let pageSize = 10;
    let cachedWatchlists = [];

    async function fetchApiJson(endpoint) {
        if (!isCapacitor && typeof window.safeFetchJson === 'function' && !endpoint.includes('refresh=true')) {
            const d = await window.safeFetchJson(endpoint);
            if (d) return d;
        }
        try {
            const res = await fetch(endpoint);
            if (res.ok) return await res.json();
        } catch (e) {}
        if (apiBaseUrl) {
            const res2 = await fetch(apiBaseUrl + endpoint);
            if (res2.ok) return await res2.json();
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
            `<div class="wl-dropdown-item" data-wl-id="${wl.id}">${wl.name}</div>`
        ).join('');

        container.querySelectorAll('.wl-dropdown-item').forEach(el => {
            el.onclick = async (e) => {
                e.stopPropagation();
                const wlId = el.getAttribute('data-wl-id');
                const wlName = el.innerText;
                container.classList.remove('show');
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
            };
        });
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
        const map = {
            ALL: 'fii-stage-pill-all',
            EARLY: 'fii-stage-pill-early',
            BREAKOUT: 'fii-stage-pill-breakout',
            EXTENDED: 'fii-stage-pill-extended'
        };
        Object.entries(map).forEach(([key, id]) => {
            const btn = document.getElementById(id);
            if (!btn) return;
            const active = stageFilter === key;
            btn.classList.toggle('active', active);
            btn.style.background = active ? 'rgba(16, 185, 129, 0.16)' : 'transparent';
            btn.style.borderColor = active ? 'rgba(16, 185, 129, 0.45)' : 'var(--border-glass)';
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

    function renderFiiBuyingTable() {
        const tbody = document.getElementById('fii-buying-table-body');
        const countBadge = document.getElementById('fii-buying-count-badge');
        const pagContainer = document.getElementById('fii-buying-pagination');
        if (!tbody) return;

        updateStageButtons();

        let filtered = allItems.slice();
        if (stageFilter !== 'ALL') {
            filtered = filtered.filter(it => it.stage === stageFilter);
        }
        if (searchQuery) {
            const q = searchQuery.toLowerCase().trim();
            filtered = filtered.filter(it =>
                (it.symbol || '').toLowerCase().includes(q) ||
                (it.name || '').toLowerCase().includes(q) ||
                (it.sector || '').toLowerCase().includes(q) ||
                (it.segment || '').toLowerCase().includes(q)
            );
        }

        if (sortCol !== 'default' && sortDir !== 'none') {
            const stageRank = { EARLY: 0, BREAKOUT: 1, EXTENDED: 2 };
            filtered.sort((a, b) => {
                let va = sortCol === 'stage' ? (stageRank[a.stage] ?? 9) : a[sortCol];
                let vb = sortCol === 'stage' ? (stageRank[b.stage] ?? 9) : b[sortCol];
                if (typeof va === 'string') va = va.toLowerCase();
                if (typeof vb === 'string') vb = vb.toLowerCase();
                if (va === undefined || va === null) return 1;
                if (vb === undefined || vb === null) return -1;
                if (va < vb) return sortDir === 'asc' ? -1 : 1;
                if (va > vb) return sortDir === 'asc' ? 1 : -1;
                return 0;
            });
        }

        document.querySelectorAll('.fii-sortable-header').forEach(h => {
            const col = h.getAttribute('data-sort');
            const dirSpan = h.querySelector('.sort-direction');
            if (dirSpan) {
                dirSpan.textContent = col === sortCol ? (sortDir === 'asc' ? ' ▴' : (sortDir === 'desc' ? ' ▾' : '')) : '';
            }
            h.style.color = col === sortCol && sortDir !== 'none' ? 'var(--color-primary)' : 'var(--text-secondary)';
        });

        if (countBadge) countBadge.textContent = `${filtered.length} Stocks`;

        const totalPages = Math.ceil(filtered.length / pageSize) || 1;
        if (currentPage < 1) currentPage = 1;
        if (currentPage > totalPages) currentPage = totalPages;

        const startIdx = (currentPage - 1) * pageSize;
        const pageItems = filtered.slice(startIdx, startIdx + pageSize);

        if (pagContainer) pagContainer.style.display = filtered.length > 0 ? 'flex' : 'none';
        const pageInfo = document.getElementById('fii-buying-page-info');
        if (pageInfo) pageInfo.textContent = `Page ${currentPage} of ${totalPages} (${filtered.length} total)`;
        const prevBtn = document.getElementById('fii-buying-prev-btn');
        const nextBtn = document.getElementById('fii-buying-next-btn');
        if (prevBtn) prevBtn.disabled = currentPage <= 1;
        if (nextBtn) nextBtn.disabled = currentPage >= totalPages;

        if (pageItems.length === 0) {
            tbody.innerHTML = `<tr><td colspan="9" class="recent-research-empty" style="padding:32px 0;text-align:center;">No stocks match your current FII Buying filters.</td></tr>`;
            return;
        }

        tbody.innerHTML = pageItems.map((item, idx) => {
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
                                <button class="wl-quick-add-btn" title="Quick Add to Watchlist">+</button>
                                <div class="wl-dropdown-menu"></div>
                            </div>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');

        tbody.querySelectorAll('.fii-buying-row').forEach(row => {
            row.onclick = (e) => {
                if (e.target.closest('.wl-quick-add-wrap')) return;
                const item = pageItems[parseInt(row.getAttribute('data-index'), 10)];
                if (item && typeof window.openTechnicalScanProspectus === 'function') {
                    window.openTechnicalScanProspectus(item, 'fii_buying');
                } else if (item && typeof window.loadStockAnalyzer === 'function') {
                    window.loadStockAnalyzer(item.symbol);
                }
            };
        });

        tbody.querySelectorAll('.wl-quick-add-btn').forEach(btn => {
            btn.onclick = async (e) => {
                e.stopPropagation();
                await ensureWatchlists();
                const menu = btn.nextElementSibling;
                const sym = btn.closest('.fii-buying-row').getAttribute('data-symbol');
                const isShown = menu.classList.contains('show');
                document.querySelectorAll('.wl-dropdown-menu').forEach(m => m.classList.remove('show'));
                if (!isShown) {
                    const rect = btn.getBoundingClientRect();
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
            };
        });
    }

    function wireControlsOnce() {
        const searchEl = document.getElementById('fii-buying-search');
        if (searchEl && !searchEl.dataset.wired) {
            searchEl.dataset.wired = 'true';
            searchEl.addEventListener('input', (e) => {
                searchQuery = e.target.value || '';
                currentPage = 1;
                renderFiiBuyingTable();
            });
        }

        [
            ['ALL', 'fii-stage-pill-all'],
            ['EARLY', 'fii-stage-pill-early'],
            ['BREAKOUT', 'fii-stage-pill-breakout'],
            ['EXTENDED', 'fii-stage-pill-extended']
        ].forEach(([key, id]) => {
            const btn = document.getElementById(id);
            if (btn && !btn.dataset.wired) {
                btn.dataset.wired = 'true';
                btn.addEventListener('click', () => {
                    stageFilter = key;
                    currentPage = 1;
                    renderFiiBuyingTable();
                });
            }
        });

        document.querySelectorAll('.fii-sortable-header').forEach(h => {
            if (!h.dataset.wired) {
                h.dataset.wired = 'true';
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

        const prevBtn = document.getElementById('fii-buying-prev-btn');
        const nextBtn = document.getElementById('fii-buying-next-btn');
        const sizeSel = document.getElementById('fii-buying-pagesize-select');
        const refreshBtn = document.getElementById('fii-buying-refresh-btn');

        if (prevBtn && !prevBtn.dataset.wired) {
            prevBtn.dataset.wired = 'true';
            prevBtn.addEventListener('click', () => {
                if (currentPage > 1) {
                    currentPage--;
                    renderFiiBuyingTable();
                }
            });
        }
        if (nextBtn && !nextBtn.dataset.wired) {
            nextBtn.dataset.wired = 'true';
            nextBtn.addEventListener('click', () => {
                currentPage++;
                renderFiiBuyingTable();
            });
        }
        if (sizeSel && !sizeSel.dataset.wired) {
            sizeSel.dataset.wired = 'true';
            sizeSel.addEventListener('change', (e) => {
                pageSize = parseInt(e.target.value, 10) || 10;
                currentPage = 1;
                renderFiiBuyingTable();
            });
        }
        if (refreshBtn && !refreshBtn.dataset.wired) {
            refreshBtn.dataset.wired = 'true';
            refreshBtn.addEventListener('click', () => {
                window.loadFiiBuyingData(true);
            });
        }
    }

    window.loadFiiBuyingData = async function (forceRefresh = false) {
        wireControlsOnce();
        ensureWatchlists();

        if (!forceRefresh && allItems.length > 0) {
            renderFiiBuyingTable();
            return;
        }

        const tbody = document.getElementById('fii-buying-table-body');
        if (tbody) {
            tbody.innerHTML = `<tr><td colspan="9" class="recent-research-empty" style="padding:36px 0;text-align:center;">Scanning FII QoQ buying + live 1M price impact across NSE 500...</td></tr>`;
        }

        try {
            const url = `/api/fii-buying?min_delta=0.5${forceRefresh ? '&refresh=true' : ''}`;
            const data = await fetchApiJson(url);
            fiiPayload = data;
            allItems = (data && Array.isArray(data.items)) ? data.items : [];
            const syncEl = document.getElementById('fii-buying-sync-time');
            if (syncEl && data && data.synced_at) {
                syncEl.textContent = `Synced: ${data.synced_at}`;
            }
            currentPage = 1;
            renderFiiBuyingTable();
        } catch (err) {
            console.error('[FiiBuying] Load error:', err);
            if (tbody) {
                tbody.innerHTML = `<tr><td colspan="9" class="recent-research-empty" style="padding:32px 0;text-align:center;color:var(--neon-red,#ef4444);">Failed to load FII Buying scanner.</td></tr>`;
            }
        }
    };
})();

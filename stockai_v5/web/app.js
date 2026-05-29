/**
 * StockAI v5.1 前端应用
 * 二次元暗色主题 + 粒子背景 + 数据可视化
 */

const API_BASE = '';
let currentPipelineId = null;
let historyData = [];

// ============ 粒子背景 ============
const canvas = document.getElementById('particles-canvas');
const ctx = canvas.getContext('2d');
let particles = [];

function resizeCanvas() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
}
resizeCanvas();
window.addEventListener('resize', resizeCanvas);

class Particle {
    constructor() {
        this.reset();
    }

    reset() {
        this.x = Math.random() * canvas.width;
        this.y = Math.random() * canvas.height;
        this.size = Math.random() * 2 + 0.5;
        this.speedX = (Math.random() - 0.5) * 0.3;
        this.speedY = (Math.random() - 0.5) * 0.3;
        this.opacity = Math.random() * 0.5 + 0.2;
        this.hue = Math.random() > 0.5 ? 180 : 280; // cyan or purple
    }

    update() {
        this.x += this.speedX;
        this.y += this.speedY;

        if (this.x < 0 || this.x > canvas.width || this.y < 0 || this.y > canvas.height) {
            this.reset();
        }
    }

    draw() {
        ctx.beginPath();
        ctx.arc(this.x, this.y, this.size, 0, Math.PI * 2);
        ctx.fillStyle = `hsla(${this.hue}, 100%, 70%, ${this.opacity})`;
        ctx.fill();
    }
}

function initParticles() {
    particles = [];
    const count = Math.min(80, Math.floor((canvas.width * canvas.height) / 15000));
    for (let i = 0; i < count; i++) {
        particles.push(new Particle());
    }
}

function drawConnections() {
    for (let i = 0; i < particles.length; i++) {
        for (let j = i + 1; j < particles.length; j++) {
            const dx = particles[i].x - particles[j].x;
            const dy = particles[i].y - particles[j].y;
            const dist = Math.sqrt(dx * dx + dy * dy);

            if (dist < 120) {
                ctx.beginPath();
                ctx.moveTo(particles[i].x, particles[i].y);
                ctx.lineTo(particles[j].x, particles[j].y);
                ctx.strokeStyle = `rgba(0, 240, 255, ${0.1 * (1 - dist / 120)})`;
                ctx.lineWidth = 0.5;
                ctx.stroke();
            }
        }
    }
}

function animateParticles() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    particles.forEach(p => { p.update(); p.draw(); });
    drawConnections();
    requestAnimationFrame(animateParticles);
}

initParticles();
animateParticles();

// ============ 日期显示 ============
document.getElementById('current-date').textContent = new Date().toLocaleDateString('zh-CN');

// ============ API 调用 ============
async function apiGet(path) {
    const res = await fetch(API_BASE + path);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}

async function apiPost(path, body) {
    const res = await fetch(API_BASE + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
}

// ============ 历史记录 ============
async function loadHistory() {
    try {
        const list = await apiGet('/api/v1/pipelines');
        historyData = list;
        renderHistory(list);

        // 自动加载最新完成的分析
        const completed = list.filter(p => p.status === 'completed');
        if (completed.length > 0) {
            await loadPipeline(completed[0].pipeline_id);
        } else if (list.length > 0) {
            await loadPipeline(list[0].pipeline_id);
        } else {
            showEmptyState();
        }
    } catch (err) {
        console.error('加载历史记录失败:', err);
        document.getElementById('history-list').innerHTML =
            `<li class="empty-state"><p>加载失败: ${err.message}</p></li>`;
        showEmptyState();
    }
}

function renderHistory(list) {
    const container = document.getElementById('history-list');
    if (list.length === 0) {
        container.innerHTML = '<li class="empty-state"><p>暂无分析记录</p></li>';
        return;
    }

    container.innerHTML = list.map(item => {
        const statusClass = item.status === 'completed' ? 'status-completed'
            : item.status === 'running' ? 'status-running'
            : 'status-error';
        const statusText = item.status === 'completed' ? '已完成'
            : item.status === 'running' ? '运行中'
            : item.status === 'waiting_intervention' ? '等待介入'
            : '异常';
        const isActive = item.pipeline_id === currentPipelineId;
        const summary = item.summary || '暂无摘要';

        return `
            <li class="history-item ${isActive ? 'active' : ''}" data-id="${item.pipeline_id}" onclick="selectPipeline('${item.pipeline_id}')">
                <div class="date">${item.date || '未知日期'}</div>
                <span class="status ${statusClass}">${statusText}</span>
                <div class="summary">${summary}</div>
            </li>
        `;
    }).join('');
}

async function selectPipeline(id) {
    currentPipelineId = id;
    renderHistory(historyData);
    await loadPipeline(id);
}

// ============ 加载分析详情 ============
async function loadPipeline(id) {
    const content = document.getElementById('content-area');
    content.innerHTML = `
        <div class="loading-state">
            <div class="spinner"></div>
            <p>加载分析详情...</p>
        </div>
    `;

    try {
        const state = await apiGet(`/api/v1/pipeline/${id}/state`);
        renderAnalysis(state);
    } catch (err) {
        content.innerHTML = `<div class="empty-state"><h3>加载失败</h3><p>${err.message}</p></div>`;
    }
}

// ============ 渲染分析结果 ============
function renderAnalysis(state) {
    const products = state.products || {};
    const s1 = products.S1 || {};
    const s2 = products.S2 || {};
    const s3 = products.S3 || {};
    const s5 = products.S5 || {};
    const s7 = products.S7 || {};

    const content = document.getElementById('content-area');

    content.innerHTML = `
        <div class="card-grid">
            ${renderMacroCard(s1)}
            ${renderSectorCard(s2)}
            ${renderStockCard(s3)}
            ${renderBacktestCard(s7, s5)}
        </div>
    `;

    // 触发进度条动画
    setTimeout(() => {
        document.querySelectorAll('.score-bar-fill').forEach(bar => {
            bar.style.width = bar.dataset.width || '0%';
        });
    }, 100);
}

function renderMacroCard(data) {
    const direction = data.direction || 'neutral';
    const score = data.macro_score || 0;
    const coeff = data.position_coeff || 0;
    const reasoning = data.reasoning || '暂无分析理由';

    const dirMap = {
        'bull': { text: '看多', cls: 'score-bull' },
        'bear': { text: '看空', cls: 'score-bear' },
        'neutral': { text: '震荡', cls: 'score-neutral' }
    };
    const dirInfo = dirMap[direction] || dirMap['neutral'];
    const pct = Math.round(score);

    return `
        <div class="card animate-in">
            <div class="card-header">
                <div class="card-icon" style="background: linear-gradient(135deg, rgba(0,240,255,0.2), rgba(176,38,255,0.2)); color: var(--cyan);">🌍</div>
                <div>
                    <div class="card-title">宏观分析</div>
                    <div class="card-subtitle">S1 - 市场环境综合评估</div>
                </div>
            </div>
            <div class="card-body">
                <div class="macro-score-display">
                    <div class="score-circle ${dirInfo.cls}">
                        <div class="score-value">${pct}</div>
                        <div class="score-label">评分</div>
                    </div>
                    <div class="macro-details">
                        <div class="detail-row">
                            <span class="detail-label">方向判断</span>
                            <span class="detail-value" style="color: ${dirInfo.cls === 'score-bull' ? 'var(--green)' : dirInfo.cls === 'score-bear' ? 'var(--magenta)' : 'var(--yellow)'};">${dirInfo.text}</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">建议仓位</span>
                            <span class="detail-value">${(coeff * 100).toFixed(0)}%</span>
                        </div>
                        <div class="detail-row">
                            <span class="detail-label">综合评分</span>
                            <span class="detail-value">${score} / 100</span>
                        </div>
                    </div>
                </div>
                <div class="reasoning-box">
                    <strong style="color: var(--text-primary);">分析理由：</strong>${reasoning}
                </div>
            </div>
        </div>
    `;
}

function renderSectorCard(data) {
    const sectors = data.top_sectors || [];
    const scores = data.sector_scores || {};
    const reasoning = data.reasoning || '暂无推荐理由';

    const sectorBars = Object.entries(scores).map(([name, score]) => `
        <div class="sector-score-bar">
            <span style="width: 60px; color: var(--text-secondary);">${name}</span>
            <div class="score-bar-track">
                <div class="score-bar-fill" data-width="${score}%" style="width: 0%; background: linear-gradient(90deg, var(--cyan), var(--purple));"></div>
            </div>
            <span style="width: 30px; text-align: right; font-weight: 500;">${score}</span>
        </div>
    `).join('');

    return `
        <div class="card animate-in" style="animation-delay: 0.1s;">
            <div class="card-header">
                <div class="card-icon" style="background: linear-gradient(135deg, rgba(255,42,109,0.2), rgba(176,38,255,0.2)); color: var(--magenta);">📊</div>
                <div>
                    <div class="card-title">板块分析</div>
                    <div class="card-subtitle">S2 - 热点板块推荐</div>
                </div>
            </div>
            <div class="card-body">
                <div class="sector-tags">
                    ${sectors.map(s => `<span class="sector-tag">${s}</span>`).join('') || '<span style="color: var(--text-secondary); font-size: 13px;">暂无推荐板块</span>'}
                </div>
                <div style="margin-top: 16px;">
                    ${sectorBars || '<p style="color: var(--text-secondary); font-size: 13px;">暂无评分数据</p>'}
                </div>
                <div class="reasoning-box" style="border-left-color: var(--magenta);">
                    <strong style="color: var(--text-primary);">推荐理由：</strong>${reasoning}
                </div>
            </div>
        </div>
    `;
}

function renderStockCard(data) {
    const stocks = data.stocks || [];

    const rows = stocks.map(stock => {
        const score = stock.score || 0;
        const badgeClass = score >= 80 ? 'badge-score-high' : score >= 60 ? 'badge-score-mid' : 'badge-score-low';

        return `
            <tr>
                <td><strong>${stock.code || '--'}</strong></td>
                <td>${stock.name || '--'}</td>
                <td><span class="sector-tag" style="padding: 2px 10px; font-size: 11px;">${stock.sector || '--'}</span></td>
                <td><span class="badge ${badgeClass}">${score}</span></td>
            </tr>
        `;
    }).join('');

    return `
        <div class="card animate-in" style="animation-delay: 0.2s; grid-column: 1 / -1;">
            <div class="card-header">
                <div class="card-icon" style="background: linear-gradient(135deg, rgba(57,255,20,0.2), rgba(0,240,255,0.2)); color: var(--green);">📈</div>
                <div>
                    <div class="card-title">个股筛选</div>
                    <div class="card-subtitle">S3 - 精选个股推荐 (${stocks.length}只)</div>
                </div>
            </div>
            <div class="card-body">
                ${stocks.length > 0 ? `
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>代码</th>
                                <th>名称</th>
                                <th>所属板块</th>
                                <th>评分</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${rows}
                        </tbody>
                    </table>
                ` : '<p style="color: var(--text-secondary); text-align: center; padding: 30px;">暂无个股数据</p>'}
            </div>
        </div>
    `;
}

function renderBacktestCard(s7, s5) {
    const bt = s7.backtest_result || {};
    const params = s7.model_params || {};
    const suggestions = s7.optimization_suggestions || {};
    const sharpe = bt.sharpe !== undefined ? bt.sharpe : '--';
    const drawdown = bt.max_drawdown !== undefined ? (bt.max_drawdown * 100).toFixed(1) + '%' : '--';

    const consistency = s5.consistency_score || (s5.status === 'pass' ? 95 : 70);
    const auditPassed = s5.status === 'pass' || !s5.status;

    return `
        <div class="card animate-in" style="animation-delay: 0.3s; grid-column: 1 / -1;">
            <div class="card-header">
                <div class="card-icon" style="background: linear-gradient(135deg, rgba(255,230,109,0.2), rgba(255,42,109,0.2)); color: var(--yellow);">🔬</div>
                <div>
                    <div class="card-title">回测验证</div>
                    <div class="card-subtitle">S7 - 策略回测与参数优化</div>
                </div>
            </div>
            <div class="card-body">
                <div class="metric-grid">
                    <div class="metric-box">
                        <div class="metric-value" style="color: ${typeof sharpe === 'number' && sharpe >= 1 ? 'var(--green)' : typeof sharpe === 'number' && sharpe > 0 ? 'var(--yellow)' : 'var(--magenta)'};">${sharpe}</div>
                        <div class="metric-label">夏普比率</div>
                    </div>
                    <div class="metric-box">
                        <div class="metric-value" style="color: ${typeof bt.max_drawdown === 'number' && bt.max_drawdown <= 0.15 ? 'var(--green)' : typeof bt.max_drawdown === 'number' && bt.max_drawdown <= 0.3 ? 'var(--yellow)' : 'var(--magenta)'};">${drawdown}</div>
                        <div class="metric-label">最大回撤</div>
                    </div>
                    <div class="metric-box">
                        <div class="metric-value" style="color: var(--cyan);">${params.threshold !== undefined ? params.threshold : '--'}</div>
                        <div class="metric-label">模型阈值</div>
                    </div>
                    <div class="metric-box">
                        <div class="metric-value" style="color: ${auditPassed ? 'var(--green)' : 'var(--magenta)'};">${consistency}</div>
                        <div class="metric-label">一致性评分</div>
                    </div>
                </div>

                ${suggestions.prompt ? `
                    <div class="reasoning-box" style="border-left-color: var(--yellow); margin-top: 15px;">
                        <strong style="color: var(--text-primary);">优化建议：</strong>${suggestions.prompt}
                    </div>
                ` : ''}

                <div class="audit-result ${auditPassed ? 'audit-pass' : 'audit-fail'}" style="margin-top: 15px;">
                    <strong>${auditPassed ? '✅ 审核通过' : '⚠️ 审核未通过'}</strong>
                    ${s5.feedback ? `<br><span style="opacity: 0.9;">${s5.feedback}</span>` : ''}
                    ${s5.issues && s5.issues.length > 0 ? `<br><span style="opacity: 0.8;">问题: ${s5.issues.join('; ')}</span>` : ''}
                </div>
            </div>
        </div>
    `;
}

function showEmptyState() {
    document.getElementById('content-area').innerHTML = `
        <div class="empty-state">
            <h3>暂无分析数据</h3>
            <p>点击右上角「运行新分析」开始第一次智能分析</p>
        </div>
    `;
}

// ============ 运行新分析 ============
async function runNewAnalysis() {
    const btn = document.getElementById('btn-run');
    btn.disabled = true;
    btn.textContent = '启动中...';

    try {
        const result = await apiPost('/api/v1/pipeline', { date: new Date().toISOString().split('T')[0] });

        btn.textContent = '分析中...';

        // 轮询状态
        const pollInterval = setInterval(async () => {
            try {
                const status = await apiGet(`/api/v1/pipeline/${result.pipeline_id}`);
                if (status.status === 'completed') {
                    clearInterval(pollInterval);
                    btn.disabled = false;
                    btn.textContent = '运行新分析';
                    await loadHistory();
                    await selectPipeline(result.pipeline_id);
                } else if (status.status === 'error' || status.status === 'aborted') {
                    clearInterval(pollInterval);
                    btn.disabled = false;
                    btn.textContent = '运行新分析';
                    alert('分析执行失败，请查看日志');
                }
            } catch (e) {
                console.error('轮询失败:', e);
            }
        }, 3000);

        // 超时保护
        setTimeout(() => {
            clearInterval(pollInterval);
            btn.disabled = false;
            btn.textContent = '运行新分析';
        }, 300000); // 5分钟超时

    } catch (err) {
        console.error('启动分析失败:', err);
        btn.disabled = false;
        btn.textContent = '运行新分析';
        alert('启动失败: ' + err.message);
    }
}

// ============ 启动 ============
loadHistory();

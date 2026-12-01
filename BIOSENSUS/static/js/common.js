/* Utilidades compartilhadas: API, lista de talhões (sidebar), formatação e avisos.
   Nenhum dado de talhão/leitura é escrito aqui: tudo vem da API Flask. */
(function () {
  const MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'];
  const STORE_KEY = 'biosensus.talhao';
  let memoria = null; // fallback se localStorage estiver indisponível

  const B = (window.BIOSENSUS = {});

  B.esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  B.isNum = (v) => typeof v === 'number' && Number.isFinite(v);

  /** Número com casas decimais (ponto decimal, como no protótipo) ou null se ausente. */
  B.num = (v, dec = 1, mult = 1) => (B.isNum(v) ? (v * mult).toFixed(dec) : null);

  B.pad = (n) => String(n).padStart(2, '0');
  /** '2026-11-10 14:30:00' -> Date local */
  B.parseDH = (s) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(s || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]) : null;
  };
  B.fmtDH = (s) => { const d = B.parseDH(s); return d ? `${B.pad(d.getDate())}/${MESES[d.getMonth()]} - ${B.pad(d.getHours())}:${B.pad(d.getMinutes())}` : '—'; };
  B.fmtDHnum = (s) => { const d = B.parseDH(s); return d ? `${B.pad(d.getDate())}/${B.pad(d.getMonth() + 1)} ${B.pad(d.getHours())}:${B.pad(d.getMinutes())}` : '—'; };
  B.fmtData = (d) => `${B.pad(d.getDate())}/${B.pad(d.getMonth() + 1)}/${d.getFullYear()}`;
  B.iso = (d) => `${d.getFullYear()}-${B.pad(d.getMonth() + 1)}-${B.pad(d.getDate())}`;
  B.mesAbr = (i) => MESES[i];
  B.ha = (v) => (B.isNum(v) ? v.toFixed(1).replace('.', ',') : '—');

  B.showToast = function (msg) {
    const t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(B.showToast.timer);
    B.showToast.timer = setTimeout(() => t.classList.remove('show'), 3200);
  };

  /** fetch JSON; lança Error com mensagem amigável (nunca detalhes internos). */
  B.api = async function (path, opts = {}) {
    const init = { method: opts.method || 'GET', headers: { Accept: 'application/json' } };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    let res;
    try {
      res = await fetch(path, init);
    } catch (e) {
      const err = new Error('Não foi possível conectar ao servidor.');
      err.network = true;
      throw err;
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* corpo não JSON */ }
    if (!res.ok) {
      const err = new Error((data && data.erro) || `Erro ${res.status}`);
      err.status = res.status;
      err.detalhes = data && data.detalhes;
      throw err;
    }
    return data;
  };

  // ---------------- talhão selecionado ----------------
  function lerSel() {
    try { return localStorage.getItem(STORE_KEY); } catch (e) { return memoria; }
  }
  function gravarSel(v) {
    memoria = v;
    try { localStorage.setItem(STORE_KEY, String(v)); } catch (e) { /* ignora */ }
  }

  B.plots = [];
  B.selected = null;
  B.onPlotChange = null; // definido pela página

  function plotHTML(p, ativo) {
    return `<button class="plot${ativo ? ' active' : ''}" data-plot="${p.id}">
      <div class="plot-icon"><i class="bi ${ativo ? 'bi-geo-alt-fill' : 'bi-geo-alt'}"></i></div>
      <div class="plot-info"><strong>${B.esc(p.nome)}</strong>
      <span>${B.esc([p.cultura, p.estagio_fenologico, B.isNum(p.area_hectares) ? B.ha(p.area_hectares) + ' ha' : null].filter(Boolean).join(' | '))}</span></div></button>`;
  }

  B.renderPlots = function () {
    const box = document.getElementById('plotList');
    if (!box) return;
    if (!B.plots.length) {
      box.innerHTML = '<div class="plot-list-msg">Nenhum talhão ativo. Cadastre um em Configurações.</div>';
      return;
    }
    box.innerHTML = B.plots.map((p) => plotHTML(p, p.id === B.selected)).join('');
    box.querySelectorAll('.plot').forEach((b) => b.addEventListener('click', () => B.selectPlot(Number(b.dataset.plot))));
  };

  B.selectPlot = function (id, silencioso) {
    if (!B.plots.some((p) => p.id === id)) return;
    const mudou = B.selected !== id;
    B.selected = id;
    gravarSel(id);
    B.renderPlots();
    if ((mudou || !silencioso) && typeof B.onPlotChange === 'function') B.onPlotChange(B.plotAtual());
  };

  B.plotAtual = () => B.plots.find((p) => p.id === B.selected) || null;

  /** Carrega talhões ativos. `notificar` = dispara onPlotChange com o talhão resultante. */
  B.loadPlots = async function (notificar = true) {
    const box = document.getElementById('plotList');
    try {
      B.plots = await B.api('/api/talhoes?status=ativo');
    } catch (e) {
      if (box) {
        box.innerHTML = `<div class="plot-list-msg">Não foi possível carregar os talhões. <button type="button" id="retryPlots">Tentar novamente</button></div>`;
        document.getElementById('retryPlots').addEventListener('click', () => B.loadPlots(notificar));
      }
      if (typeof B.onPlotsError === 'function') B.onPlotsError(e);
      return false;
    }
    const salvo = Number(lerSel());
    const anterior = B.selected;
    B.selected = B.plots.some((p) => p.id === salvo) ? salvo : (B.plots[0] ? B.plots[0].id : null);
    if (B.selected !== null) gravarSel(B.selected);
    B.renderPlots();
    if (notificar && typeof B.onPlotChange === 'function') B.onPlotChange(B.plotAtual(), anterior !== B.selected);
    return true;
  };

  // ---------------- sino de alertas ----------------
  async function sino() {
    const dot = document.getElementById('bellDot');
    const btn = document.getElementById('bell');
    if (!dot) return;
    try {
      const r = await B.api('/api/alertas?status=aberto&limite=1');
      dot.style.display = r.abertos > 0 ? '' : 'none';
      if (btn) btn.title = r.abertos > 0 ? `${r.abertos} alerta(s) em aberto` : 'Nenhum alerta em aberto';
    } catch (e) { dot.style.display = 'none'; }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const bell = document.getElementById('bell');
    if (bell) bell.addEventListener('click', async () => {
      try {
        const r = await B.api('/api/alertas?status=aberto&limite=3');
        if (!r.abertos) return B.showToast('Nenhum alerta em aberto.');
        const a = r.alertas[0];
        B.showToast(`${r.abertos} alerta(s) em aberto. Mais recente: ${a.talhao_nome || ''} – ${a.titulo}`);
      } catch (e) { B.showToast(e.message); }
    });
    sino();
  });
})();

/* Histórico: leituras vindas de GET /api/talhoes/<id>/leituras?inicio&fim. */
(function () {
  const B = window.BIOSENSUS;
  const $ = (id) => document.getElementById(id);
  const body = $('readingsBody');
  const search = $('searchInput');
  const canvas = $('historyChart');
  const ctx = canvas.getContext('2d');

  let selectedDays = 7;
  let custom = null;     // {ini: Date, fim: Date} quando "Personalizado"
  let leituras = [];     // ordem decrescente (como vem da API)
  let estado = 'loading'; // loading | ok | error
  let erroMsg = '';
  let token = 0;

  const STATUS = {
    favoravel: ['FAVORÁVEL', 'favoravel'], atencao: ['ATENÇÃO', 'alerta'],
    desfavoravel: ['DESFAVORÁVEL', 'estresse'], indeterminado: ['SEM AVALIAÇÃO', 'indeterminado'],
  };

  function periodo() {
    if (custom) return custom;
    const fim = new Date(); fim.setHours(0, 0, 0, 0);
    const ini = new Date(fim); ini.setDate(ini.getDate() - (selectedDays - 1));
    return { ini, fim };
  }

  function renderDate() {
    const p = periodo();
    $('dateLabel').textContent = `${B.fmtData(p.ini)} - ${B.fmtData(p.fim)}`;
  }

  const fmtCel = (v, dec, unit, mult) => { const t = B.num(v, dec, mult || 1); return t === null ? null : `${t} ${unit}`; };

  function linhaValores(r) {
    return [
      B.fmtDH(r.data_hora),
      fmtCel(r.temperatura_ar, 1, '°C'),
      fmtCel(r.umidade_relativa, 0, '%'),
      fmtCel(r.velocidade_vento, 1, 'km/h', 3.6),
      fmtCel(r.radiacao_solar, 0, 'W/m²'),
      fmtCel(r.vpd, 2, 'kPa'),
    ];
  }

  function renderTable() {
    const plot = B.plotAtual();
    $('tableTitle').textContent = `Histórico de Leituras${plot ? ' - ' + plot.nome : ''}`;
    const foot = $('rowCount');
    if (estado === 'loading') { body.innerHTML = '<tr class="empty-row"><td colspan="7">Carregando leituras…</td></tr>'; foot.textContent = '—'; $('demoNote').hidden = true; return; }
    if (estado === 'error') { body.innerHTML = `<tr class="empty-row is-error"><td colspan="7">Falha ao consultar os dados: ${B.esc(erroMsg)}</td></tr>`; foot.textContent = '—'; $('demoNote').hidden = true; return; }
    const q = search.value.trim().toLocaleLowerCase('pt-BR');
    const rows = leituras.filter((r) => {
      if (!q) return true;
      const st = (STATUS[r.status_condicao] || ['', ''])[0];
      return (linhaValores(r).map((v) => v ?? '').join(' ') + ' ' + st + ' ' + r.origem_dado).toLocaleLowerCase('pt-BR').includes(q);
    });
    if (!rows.length) {
      body.innerHTML = `<tr class="empty-row"><td colspan="7">Nenhum registro encontrado${leituras.length ? ' para a busca' : ' no período selecionado'}.</td></tr>`;
    } else {
      body.innerHTML = rows.map((r) => {
        const v = linhaValores(r);
        const [rot, cls] = STATUS[r.status_condicao] || ['—', ''];
        const tds = v.map((x, i) => (i === 0 ? `<td>${B.esc(x)}</td>` : x === null ? '<td class="is-missing" title="Não disponível">N/D</td>' : `<td>${B.esc(x)}</td>`)).join('');
        return `<tr>${tds}<td><span class="status ${cls}">${rot}</span></td></tr>`;
      }).join('');
    }
    foot.textContent = `${rows.length} ${rows.length === 1 ? 'registro' : 'registros'}`;
    const demo = leituras.filter((r) => r.origem_dado === 'demonstracao').length;
    $('demoNote').hidden = demo === 0;
    $('demoNoteText').textContent = demo === leituras.length ? 'Dados demonstrativos do protótipo (não são medições reais)' : `${demo} registro(s) demonstrativo(s) do protótipo`;
  }

  // ---------------- gráfico (canvas) ----------------
  function drawChart() {
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width, h = rect.height;
    ctx.clearRect(0, 0, w, h);
    const pad = { l: 28, r: 8, t: 10, b: 25 };
    const cw = w - pad.l - pad.r, ch = h - pad.t - pad.b;
    ctx.font = '9px Segoe UI, Arial'; ctx.textBaseline = 'middle';
    for (let i = 0; i < 5; i++) {
      const y = pad.t + ch * i / 4;
      ctx.beginPath(); ctx.strokeStyle = '#223044'; ctx.setLineDash([3, 4]); ctx.moveTo(pad.l, y); ctx.lineTo(w - pad.r, y); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = '#718198'; ctx.textAlign = 'left'; ctx.fillText(`${40 - i * 10}°C`, 2, y);
    }
    const msg = (t) => { ctx.fillStyle = '#718198'; ctx.textAlign = 'center'; ctx.font = '11px Segoe UI, Arial'; ctx.fillText(t, pad.l + cw / 2, pad.t + ch / 2); };
    if (estado === 'loading') return msg('Carregando…');
    if (estado === 'error') return msg('Não foi possível carregar os dados.');
    const pts = leituras.map((r) => ({ t: B.parseDH(r.data_hora).getTime(), r })).sort((a, b) => a.t - b.t);
    if (!pts.length) return msg('Nenhum registro encontrado.');

    const t0 = pts[0].t, t1 = pts[pts.length - 1].t, span = Math.max(1, t1 - t0);
    const X = (t) => pad.l + (pts.length === 1 ? cw / 2 : cw * (t - t0) / span);
    const nTicks = Math.min(7, Math.max(2, pts.length));
    ctx.fillStyle = '#718198'; ctx.textAlign = 'center';
    for (let i = 0; i < nTicks; i++) {
      const t = nTicks === 1 ? t0 : t0 + span * i / (nTicks - 1); const d = new Date(t);
      ctx.fillText(`${B.pad(d.getDate())}/${B.mesAbr(d.getMonth())}`, Math.min(w - 18, Math.max(pad.l + 12, X(t))), h - 9);
    }
    // cada série tem sua própria escala (como no Dashboard); apenas a temperatura tem eixo rotulado
    const series = [
      { k: 'temperatura_dossel', c: '#16c767', lo: 0, hi: 40 },
      { k: 'delta_ar_dossel', c: '#ffad0a', lo: -10, hi: 10 },
      { k: 'condutancia_estomatica', c: '#06c5df', lo: 0, hi: 0.6 },
    ];
    series.forEach((s) => {
      ctx.beginPath(); ctx.strokeStyle = s.c; ctx.lineWidth = 1.7; ctx.lineJoin = 'round'; ctx.lineCap = 'round';
      let aberto = false;
      pts.forEach((p) => {
        const v = p.r[s.k];
        if (!B.isNum(v)) { aberto = false; return; }  // valor ausente: interrompe a linha (nunca vira zero)
        const y = pad.t + ch * (1 - Math.max(0, Math.min(1, (v - s.lo) / (s.hi - s.lo))));
        if (!aberto) { ctx.moveTo(X(p.t), y); aberto = true; } else ctx.lineTo(X(p.t), y);
      });
      ctx.stroke();
    });
  }

  // ---------------- carregamento ----------------
  async function carregar() {
    const plot = B.plotAtual();
    renderDate();
    if (!plot) { leituras = []; estado = 'ok'; renderTable(); drawChart(); return; }
    const meu = ++token;
    estado = 'loading'; renderTable(); drawChart();
    const p = periodo();
    try {
      const r = await B.api(`/api/talhoes/${plot.id}/leituras?inicio=${B.iso(p.ini)}&fim=${B.iso(p.fim)}&limite=5000`);
      if (meu !== token) return;
      leituras = r.leituras; estado = 'ok';
    } catch (e) {
      if (meu !== token) return;
      leituras = []; estado = 'error'; erroMsg = e.message;
    }
    renderTable(); drawChart();
  }

  // ---------------- eventos ----------------
  document.querySelectorAll('.period[data-days]').forEach((btn) => btn.addEventListener('click', () => {
    selectedDays = Number(btn.dataset.days); custom = null;
    document.querySelectorAll('.period').forEach((b) => b.classList.toggle('active', b === btn));
    carregar();
  }));

  function lerBR(txt) {
    const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec((txt || '').trim());
    if (!m) return null;
    const d = new Date(+m[3], +m[2] - 1, +m[1]);
    return d.getFullYear() === +m[3] && d.getMonth() === +m[2] - 1 && d.getDate() === +m[1] ? d : null;
  }
  $('customPeriod').addEventListener('click', () => {
    const hoje = new Date(), ini7 = new Date(); ini7.setDate(hoje.getDate() - 6);
    const a = prompt('Informe a data inicial (DD/MM/AAAA):', B.fmtData(ini7)); if (!a) return;
    const b = prompt('Informe a data final (DD/MM/AAAA):', B.fmtData(hoje)); if (!b) return;
    const ini = lerBR(a), fim = lerBR(b);
    if (!ini || !fim) return B.showToast('Data inválida. Use o formato DD/MM/AAAA.');
    if (ini > fim) return B.showToast('A data inicial é posterior à data final.');
    custom = { ini, fim };
    document.querySelectorAll('.period').forEach((x) => x.classList.remove('active'));
    $('customPeriod').classList.add('active');
    carregar();
  });
  search.addEventListener('input', renderTable);

  $('exportCsv').addEventListener('click', () => {
    if (estado !== 'ok' || !leituras.length) return B.showToast('Não há registros para exportar.');
    const plot = B.plotAtual();
    const cab = ['Data/Hora', 'Temperatura do ar (°C)', 'Temperatura do dossel (°C)', 'Umidade relativa (%)', 'Vento (m/s)', 'Radiação solar (W/m²)', 'Precipitação (mm)', 'VPD (kPa)', 'Delta ar-dossel (°C)', 'Fluorescência da clorofila', 'Condutância (mol/m²/s)', 'Status', 'Origem do dado'];
    const campos = ['temperatura_ar', 'temperatura_dossel', 'umidade_relativa', 'velocidade_vento', 'radiacao_solar', 'precipitacao', 'vpd', 'delta_ar_dossel', 'fluorescencia_clorofila', 'condutancia_estomatica'];
    const linhas = leituras.map((r) => [r.data_hora, ...campos.map((k) => (B.isNum(r[k]) ? String(r[k]).replace('.', ',') : '')), r.status_condicao || '', r.origem_dado]);
    const csv = [cab, ...linhas].map((l) => l.map((v) => '"' + String(v).replace(/"/g, '""') + '"').join(';')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8;' }));
    const a = document.createElement('a');
    a.href = url; a.download = `biosensus_historico_${(plot.nome || 'talhao').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_')}.csv`;
    document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    B.showToast('Relatório CSV exportado.');
  });

  window.addEventListener('resize', drawChart);
  B.onPlotChange = () => { search.value = ''; carregar(); };
  B.onPlotsError = (e) => { estado = 'error'; erroMsg = e.message; renderTable(); drawChart(); };
  renderDate(); renderTable(); drawChart();
  B.loadPlots(true);
})();

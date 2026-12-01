/* Dashboard: tudo vem de GET /api/talhoes/<id>/dashboard. */
(function () {
  const B = window.BIOSENSUS;
  const $ = (id) => document.getElementById(id);
  const banner = $('statusBanner');
  let token = 0;           // descarta respostas antigas ao trocar de talhão
  let renderedPlot = null; // talhão cujos dados estão na tela

  const ROTULO = {
    favoravel: 'Favorável', atencao: 'Atenção', desfavoravel: 'Desfavorável',
    indeterminado: 'Indeterminada', desatualizado: 'Desatualizada', sem_dados: 'Sem dados',
  };
  const ESTADOS = ['atencao', 'desfavoravel', 'indeterminado', 'desatualizado'];

  function setBanner(texto, tipo) {
    if (!texto) { banner.hidden = true; return; }
    banner.className = 'data-banner ' + (tipo || 'is-info');
    banner.innerHTML = `<i class="bi ${tipo === 'is-error' ? 'bi-x-octagon' : 'bi-exclamation-triangle'}"></i><span>${B.esc(texto)}</span>`;
    banner.hidden = false;
  }

  function setValor(el, v) {
    const txt = B.num(v, +el.dataset.dec, el.dataset.mult ? +el.dataset.mult : 1);
    if (txt === null) {
      el.textContent = 'Não disponível';
      el.classList.add('is-missing');
    } else {
      el.classList.remove('is-missing');
      el.innerHTML = `${txt} <small>${B.esc(el.dataset.unit || '')}</small>`;
    }
  }

  function limparValores(msg) {
    document.querySelectorAll('[data-f]').forEach((el) => { el.textContent = msg; el.classList.add('is-missing'); });
    document.querySelectorAll('[data-vpd-sub]').forEach((el) => { el.textContent = ''; });
    ['estresseHidrico', 'estagio'].forEach((id) => { $(id).textContent = msg; $(id).classList.add('is-missing'); });
    ['estresseHidricoSub', 'fase', 'chuvaSub'].forEach((id) => { $(id).textContent = ''; });
    $('condAplicacao').textContent = msg;
    $('condAplicacao').classList.add('is-missing');
    $('thermalAlert').hidden = true;
  }

  function classeEstado(el, estado) {
    ESTADOS.forEach((e) => el.classList.remove('is-' + e));
    if (ESTADOS.includes(estado)) el.classList.add('is-' + estado);
  }

  function motivoTxt(m) {
    const kmh = m.indicador === 'velocidade_vento';
    const f = (v) => (kmh ? +(v * 3.6).toFixed(1) : +(+v).toFixed(2));
    const unid = kmh ? 'km/h' : m.unidade;
    return `${m.rotulo} ${f(m.valor)} ${unid} ${m.condicao === 'max' ? 'acima' : 'abaixo'} do limite (${f(m.limite)} ${unid})`;
  }

  function linhaConclusao(el, disponivel, motivos, okTxt, naTxt) {
    let icone, cls, txt;
    if (!disponivel) { icone = 'bi-dash-circle-fill'; cls = 'is-na'; txt = naTxt; }
    else if (motivos.length) { icone = 'bi-exclamation-triangle-fill'; cls = motivos.length > 1 ? 'is-bad' : 'is-warn'; txt = motivos.map(motivoTxt).join('; ') + '.'; }
    else { icone = 'bi-check-circle-fill'; cls = ''; txt = okTxt; }
    el.innerHTML = `<i class="bi ${icone} ${cls}"></i> ${B.esc(txt)}`;
  }

  function render(d) {
    const t = d.talhao;
    const u = d.ultima_leitura;
    const av = d.avaliacao;
    document.title = `BIOSENSUS | Dashboard – ${t.nome}`;
    const nome = t.nome.toUpperCase();
    $('physLabel').textContent = nome;
    $('weatherLabel').textContent = nome;
    $('thermalImg').alt = `Mapa térmico ilustrativo – ${t.nome}`;
    $('estagio').textContent = t.estagio_fenologico || 'Não informado';
    $('estagio').classList.toggle('is-missing', !t.estagio_fenologico);
    $('fase').textContent = t.fase_fenologica || '';
    $('thermalAlert').hidden = true;

    const secao = $('conclusion');
    if (!u) {
      limparValores('Sem dados');
      $('estagio').textContent = t.estagio_fenologico || 'Não informado';
      $('physStatusText').textContent = ROTULO.sem_dados;
      classeEstado($('physStatus'), 'indeterminado');
      $('updateText').textContent = 'Nenhuma leitura registrada';
      $('weatherUpdate').className = 'weather-update';
      $('concStatus').textContent = 'SEM DADOS';
      $('concSub').textContent = 'Este talhão ainda não possui leituras.';
      classeEstado(secao, 'indeterminado');
      $('concFisio').textContent = 'Sem leituras: nada a avaliar.';
      $('concMeteo').textContent = 'Sem leituras: nada a avaliar.';
      renderCharts(d);
      setBanner('Este talhão ainda não possui leituras. Nenhum valor é exibido até que existam dados.', 'is-info');
      return;
    }

    document.querySelectorAll('[data-f]').forEach((el) => setValor(el, u[el.dataset.f]));
    document.querySelectorAll('[data-vpd-sub]').forEach((el) => {
      el.textContent = d.vpd_status ? d.vpd_status.charAt(0).toUpperCase() + d.vpd_status.slice(1) : '';
    });
    const eh = $('estresseHidrico');
    if (u.estresse_hidrico) { eh.textContent = u.estresse_hidrico.charAt(0).toUpperCase() + u.estresse_hidrico.slice(1); eh.classList.remove('is-missing'); $('estresseHidricoSub').textContent = 'Nível registrado'; }
    else { eh.textContent = 'Não disponível'; eh.classList.add('is-missing'); $('estresseHidricoSub').textContent = ''; }
    $('chuvaSub').textContent = B.isNum(u.precipitacao) ? (u.precipitacao > 0 ? 'Com chuva' : 'Sem chuva') : '';

    if (B.isNum(u.area_estresse_termico_pct) && u.area_estresse_termico_pct > 0) {
      $('thermalAlert').hidden = false;
      $('thermalAlertText').textContent = `em ${Math.round(u.area_estresse_termico_pct)}% da área do talhão`;
    }

    // estado geral
    const stale = d.desatualizada;
    const estado = stale ? 'desatualizado' : av.status;
    const dh = B.fmtDHnum(u.data_hora);
    const upd = $('weatherUpdate');
    upd.className = 'weather-update' + (stale ? ' is-stale' : '') + (u.demonstrativo ? ' is-demo' : '');
    if (stale) $('updateText').textContent = `Dados desatualizados – última leitura em ${dh} (há ${Math.round(d.idade_horas)} h)${u.demonstrativo ? ' · demonstração' : ''}`;
    else $('updateText').textContent = u.demonstrativo ? `Leitura demonstrativa de ${dh}` : `Última leitura: ${dh}`;

    $('physStatusText').textContent = ROTULO[estado];
    classeEstado($('physStatus'), estado);

    const cond = $('condAplicacao');
    cond.classList.remove('is-missing');
    cond.textContent = stale ? 'Desatualizada' : ROTULO[av.status];
    classeEstado(cond, estado);
    const ic = $('condIcon');
    ic.className = 'bi ' + (estado === 'favoravel' ? 'bi-check-circle' : estado === 'indeterminado' ? 'bi-question-circle' : 'bi-exclamation-triangle');

    // conclusão
    classeEstado(secao, estado);
    const nomesEstado = { favoravel: 'FAVORÁVEL', atencao: 'ATENÇÃO', desfavoravel: 'DESFAVORÁVEL', indeterminado: 'INDETERMINADA', desatualizado: 'DADOS DESATUALIZADOS' };
    $('concStatus').textContent = nomesEstado[estado];
    const nota = '<span class="conclusion-note">Classificação por limites configuráveis (protótipo, sem validação agronômica).</span>';
    if (stale) $('concSub').innerHTML = `a última leitura tem ${Math.round(d.idade_horas)} h; não representa a condição atual.${nota}`;
    else if (estado === 'indeterminado') $('concSub').innerHTML = `sem dados suficientes para concluir (${B.esc(av.dados_ausentes.join(' e '))}).${nota}`;
    else $('concSub').innerHTML = `para aplicação foliar, segundo os limites configurados.${nota}`;

    linhaConclusao($('concFisio'), av.fisiologia_disponivel, av.motivos.filter((m) => m.tipo === 'fisiologico'),
      'Indicadores dentro dos limites configurados.', 'Indicadores fisiológicos indisponíveis: não avaliado.');
    linhaConclusao($('concMeteo'), av.meteorologia_disponivel, av.motivos.filter((m) => m.tipo === 'meteorologico'),
      'Temperatura, umidade, vento e VPD dentro dos limites configurados.', 'Indicadores meteorológicos indisponíveis: não avaliado.');

    renderCharts(d);

    if (stale) setBanner(`Última leitura de ${dh}, há ${Math.round(d.idade_horas)} h (limite configurado: ${d.limite_horas_desatualizado} h). Os valores abaixo não são medições recentes.`, 'is-warn');
    else if (u.demonstrativo) setBanner('Dados demonstrativos do protótipo: não são medições reais de sensores.', 'is-info');
    else setBanner('');
  }

  // ---------------- gráficos ----------------
  const eixoBase = (extra) => Object.assign({ grid: { color: 'rgba(30,70,85,.25)' }, ticks: { color: '#607984', font: { size: 7 } }, border: { display: false } }, extra);
  function opcoes(escalas) {
    return {
      responsive: true, maintainAspectRatio: false, spanGaps: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { display: false }, tooltip: { backgroundColor: '#061b27', borderColor: '#174253', borderWidth: 1, titleColor: '#e5eff2', bodyColor: '#8da2ac' } },
      scales: Object.assign({ x: eixoBase({ ticks: { color: '#607984', font: { size: 7 }, maxTicksLimit: 12, maxRotation: 0 } }) }, escalas),
    };
  }
  const ds = (label, color, axis, extra) => Object.assign({ label, data: [], borderColor: color, backgroundColor: 'transparent', borderWidth: 2, tension: 0.4, pointRadius: 0, yAxisID: axis }, extra || {});
  let metChart = null, phyChart = null;

  function criarGraficos() {
    if (typeof Chart === 'undefined') return false;
    metChart = new Chart($('meteorologicalChart'), {
      type: 'line',
      data: { labels: [], datasets: [ds('Temperatura', '#f59e0b', 'temperature'), ds('Umidade', '#22d3ee', 'humidity'), ds('VPD', '#39e75f', 'vpd'), ds('Radiação', '#fbbf24', 'radiation', { backgroundColor: 'rgba(251,191,36,.08)', fill: true })] },
      options: opcoes({
        temperature: eixoBase({ position: 'left', suggestedMin: 0, suggestedMax: 40 }),
        humidity: { position: 'right', min: 0, max: 100, display: false },
        vpd: { position: 'right', min: 0, suggestedMax: 3, display: false },
        radiation: { position: 'right', min: 0, suggestedMax: 800, display: false },
      }),
    });
    phyChart = new Chart($('physiologicalChart'), {
      type: 'line',
      data: { labels: [], datasets: [ds('Temperatura foliar', '#f59e0b', 'temperature'), ds('ΔT', '#39e75f', 'delta'), ds('Condutância', '#38bdf8', 'conductance')] },
      options: opcoes({
        temperature: eixoBase({ position: 'left', suggestedMin: 20, suggestedMax: 40 }),
        delta: { position: 'right', suggestedMin: -2, suggestedMax: 2, display: false },
        conductance: { position: 'right', min: 0, suggestedMax: 0.6, display: false },
      }),
    });
    return true;
  }

  function renderCharts(d) {
    const s = d.series || [];
    const faixa = d.ultima_leitura ? `(24h até ${B.fmtDHnum(d.ultima_leitura.data_hora)})` : '(sem leituras)';
    document.querySelectorAll('.range-label').forEach((e) => { e.textContent = faixa; });
    const col = (k) => s.map((r) => (B.isNum(r[k]) ? r[k] : null));
    const temAlgum = (ks) => s.some((r) => ks.some((k) => B.isNum(r[k])));
    const labels = s.map((r) => B.parseDH(r.data_hora)).map((x) => `${B.pad(x.getHours())}:${B.pad(x.getMinutes())}`);
    if (metChart) {
      metChart.data.labels = labels;
      ['temperatura_ar', 'umidade_relativa', 'vpd', 'radiacao_solar'].forEach((k, i) => { metChart.data.datasets[i].data = col(k); });
      metChart.update();
      phyChart.data.labels = labels;
      ['temperatura_dossel', 'delta_ar_dossel', 'condutancia_estomatica'].forEach((k, i) => { phyChart.data.datasets[i].data = col(k); });
      phyChart.update();
    }
    const msg = (id, vazio, txt) => { const e = $(id); e.hidden = !vazio; e.textContent = txt; };
    msg('metEmpty', !temAlgum(['temperatura_ar', 'umidade_relativa', 'vpd', 'radiacao_solar']), 'Sem dados meteorológicos no período.');
    msg('phyEmpty', !temAlgum(['temperatura_dossel', 'delta_ar_dossel', 'condutancia_estomatica']), 'Sem indicadores fisiológicos no período.');
  }

  // ---------------- carregamento ----------------
  async function carregar(plot) {
    const meu = ++token;
    if (!plot) {
      limparValores('—');
      $('physLabel').textContent = $('weatherLabel').textContent = 'TALHÃO';
      $('updateText').textContent = 'Nenhum talhão ativo';
      renderCharts({ series: [] });
      setBanner('Nenhum talhão ativo cadastrado.', 'is-info');
      renderedPlot = null;
      return;
    }
    if (renderedPlot !== plot.id) {      // troca de talhão: nunca deixar dados do anterior na tela
      limparValores('…');
      $('physLabel').textContent = $('weatherLabel').textContent = plot.nome.toUpperCase();
      $('updateText').textContent = 'Carregando…';
      $('physStatusText').textContent = '…';
      renderCharts({ series: [] });
    }
    try {
      const d = await B.api(`/api/talhoes/${plot.id}/dashboard`);
      if (meu !== token) return;
      render(d);
      renderedPlot = plot.id;
    } catch (e) {
      if (meu !== token) return;
      if (renderedPlot !== plot.id) {
        limparValores('—');
        $('updateText').textContent = 'Erro ao carregar';
        $('physStatusText').textContent = 'Erro';
        classeEstado($('physStatus'), 'indeterminado');
        renderCharts({ series: [] });
      }
      setBanner(`Falha ao consultar os dados: ${e.message}`, 'is-error');
    }
  }

  criarGraficos();
  if (typeof Chart === 'undefined') setBanner('Biblioteca de gráficos indisponível (sem acesso à internet?). Os indicadores continuam disponíveis.', 'is-warn');
  B.onPlotChange = (plot) => carregar(plot);
  B.onPlotsError = (e) => setBanner(`Falha ao consultar os talhões: ${e.message}`, 'is-error');
  B.loadPlots(true);
})();

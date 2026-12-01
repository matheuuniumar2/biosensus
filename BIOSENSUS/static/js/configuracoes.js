/* Configurações: perfil, limites, notificações, sensores e talhões, tudo via API. */
(function () {
  const B = window.BIOSENSUS;
  const $ = (id) => document.getElementById(id);
  const msg = $('saveMessage');

  const CAMPOS_LIMITE = ['limite_temperatura_dossel', 'limite_temperatura_dossel_min', 'limite_vpd', 'limite_umidade_solo', 'limite_condutancia', 'limite_delta_ar_dossel'];
  const CAMPOS_SW = ['notif_estresse_hidrico', 'notif_temp_dossel', 'notif_vpd', 'notif_queda_umidade_solo'];
  const CAMPOS_USUARIO = ['nome', 'email', 'fazenda'];

  function aviso(texto, erro) {
    msg.textContent = texto; msg.classList.toggle('error', !!erro);
    clearTimeout(aviso.t); aviso.t = setTimeout(() => { msg.textContent = ''; }, erro ? 7000 : 3500);
  }
  const limparInvalidos = () => document.querySelectorAll('.invalid').forEach((e) => e.classList.remove('invalid'));

  function preencher(cfg) {
    const u = cfg.usuario, c = cfg.configuracoes;
    CAMPOS_USUARIO.forEach((k) => { $(k).value = u[k] ?? ''; });
    $('idioma').value = c.idioma;
    CAMPOS_LIMITE.forEach((k) => { $(k).value = c[k] ?? ''; });
    CAMPOS_SW.forEach((k) => { $(k).checked = !!c[k]; });
    atualizarFazendaTela(u.fazenda);
  }
  function atualizarFazendaTela(f) {
    ['navFarm', 'sideFarm'].forEach((id) => { const e = $(id); if (e) e.textContent = f || ''; });
  }

  async function carregarConfig() {
    try { preencher(await B.api('/api/configuracoes')); }
    catch (e) { aviso(`Falha ao carregar configurações: ${e.message}`, true); }
  }

  function coletar() {
    const usuario = {}, configuracoes = {};
    CAMPOS_USUARIO.forEach((k) => { usuario[k] = $(k).value; });
    configuracoes.idioma = $('idioma').value;
    CAMPOS_LIMITE.forEach((k) => { const v = $(k).value.trim(); configuracoes[k] = v === '' ? null : v; });
    CAMPOS_SW.forEach((k) => { configuracoes[k] = $(k).checked; });
    return { usuario, configuracoes };
  }

  $('salvar').addEventListener('click', async () => {
    limparInvalidos();
    try {
      preencher(await B.api('/api/configuracoes', { method: 'PUT', body: coletar() }));
      aviso('Configurações salvas.');
    } catch (e) {
      const det = e.detalhes || {};
      Object.keys(det).forEach((k) => { const el = $(k); if (el) el.classList.add('invalid'); });
      const lista = Object.entries(det).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${v}`).join(' | ');
      aviso(`Não foi possível salvar. ${lista || e.message}`, true);
    }
  });

  $('resetar').addEventListener('click', async () => {
    if (!confirm('Restaurar limites, notificações e idioma para os valores padrão?')) return;
    limparInvalidos();
    try {
      preencher(await B.api('/api/configuracoes/resetar', { method: 'POST', body: { confirmar: true } }));
      aviso('Valores padrão restaurados.');
    } catch (e) { aviso(`Falha ao restaurar: ${e.message}`, true); }
  });

  // ---------------- sensores ----------------
  const SENSOR_ICON = { meteorologico: 'bi-thermometer-half', espectral: 'bi-cloud', termico: 'bi-thermometer-sun' };
  const SENSOR_ST = { planejado: ['PLANEJADO', 'is-planned', 'Não integrado'], ativo: ['ATIVO', '', 'Integrado'], inativo: ['INATIVO', 'is-off', 'Inativo'], indisponivel: ['INDISPONÍVEL', 'is-off', 'Indisponível'] };
  async function carregarSensores() {
    const box = $('sensorsList');
    try {
      const l = await B.api('/api/sensores');
      box.innerHTML = l.length ? l.map((s) => {
        const [rot, cls, txt] = SENSOR_ST[s.status] || [s.status.toUpperCase(), '', ''];
        const det = [s.identificador_externo, txt, s.origem_dado === 'demonstracao' ? 'demonstrativo' : null].filter(Boolean).join(' - ');
        return `<div class="sensor-row"><i class="bi ${SENSOR_ICON[s.tipo] || 'bi-cpu'} sensor-icon"></i><div><strong>${B.esc(s.nome)}</strong><p>${B.esc(det)}</p></div><span class="status ${cls}">${rot}</span></div>`;
      }).join('') : '<p class="config-empty">Nenhum sensor cadastrado.</p>';
    } catch (e) { box.innerHTML = `<p class="config-empty">Falha ao carregar sensores: ${B.esc(e.message)}</p>`; }
  }

  // ---------------- talhões ----------------
  let todos = [];
  function cardTalhao(p) {
    const inativo = p.status !== 'ativo';
    const botoes = inativo
      ? `<button title="Reativar" class="reactivate-plot" data-id="${p.id}"><i class="bi bi-arrow-counterclockwise"></i></button>`
      : `<button title="Editar" class="edit-plot" data-id="${p.id}"><i class="bi bi-pencil-square"></i></button><button title="Desativar" class="delete-plot" data-id="${p.id}"><i class="bi bi-trash-fill"></i></button>`;
    return `<article class="plot-config${inativo ? ' is-inactive' : ''}"><div class="plot-title">${B.esc(p.nome)} <span>${botoes}</span></div>
      <p>Área: ${B.esc(B.isNum(p.area_hectares) ? p.area_hectares.toFixed(1) : '—')} ha</p><p>Cultura: ${B.esc(p.cultura || 'Não informada')}</p>
      <em>${inativo ? 'Inativo (histórico preservado)' : (p.estagio_fenologico ? 'Estádio ' + B.esc(p.estagio_fenologico) : 'Estádio não informado')}</em></article>`;
  }
  async function carregarTalhoes() {
    const grid = $('plotsGrid');
    try {
      todos = await B.api('/api/talhoes');
      grid.innerHTML = todos.length ? todos.map(cardTalhao).join('') : '<p class="config-empty">Nenhum talhão cadastrado.</p>';
    } catch (e) { grid.innerHTML = `<p class="config-empty">Falha ao carregar talhões: ${B.esc(e.message)}</p>`; }
    await B.loadPlots(false); // atualiza a lista lateral
  }

  function erroTxt(e) {
    const det = e.detalhes && !e.detalhes.leitura_id ? Object.values(e.detalhes).join(' ') : '';
    return det && !e.message.includes(det) ? `${e.message} ${det}` : e.message;
  }

  // ---------------- popup de talhão (cadastro e edição) ----------------
  const dlg = $('plotDialog'), form = $('plotForm'), formErro = $('plotFormError');
  const PF = { nome: $('pf_nome'), identificacao: $('pf_identificacao'), area_hectares: $('pf_area'), cultura: $('pf_cultura'), estagio_fenologico: $('pf_estagio') };
  let editando = null; // talhão em edição (null = novo)

  function abrirPopup(p) {
    editando = p || null;
    $('plotDialogTitle').textContent = p ? `Editar ${p.nome}` : 'Novo Talhão';
    $('plotSubmit').textContent = p ? 'Salvar alterações' : 'Cadastrar talhão';
    PF.nome.value = p ? p.nome : '';
    PF.identificacao.value = p ? (p.identificacao || '') : '';
    PF.area_hectares.value = p && B.isNum(p.area_hectares) ? String(p.area_hectares) : '';
    PF.cultura.value = p ? (p.cultura || '') : 'Soja';
    PF.estagio_fenologico.value = p ? (p.estagio_fenologico || '') : '';
    formErro.textContent = '';
    Object.values(PF).forEach((i) => i.classList.remove('invalid'));
    dlg.showModal();
    PF.nome.focus();
  }

  Object.values(PF).forEach((i) => i.addEventListener('input', () => { i.classList.remove('invalid'); formErro.textContent = ''; }));
  $('plotCancel').addEventListener('click', () => dlg.close());
  dlg.addEventListener('click', (ev) => { if (ev.target === dlg) dlg.close(); }); // clique fora fecha

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    Object.values(PF).forEach((i) => i.classList.remove('invalid'));
    const d = {};
    Object.keys(PF).forEach((k) => { d[k] = PF[k].value.trim(); });
    d.area_hectares = d.area_hectares.replace(',', '.');   // aceita 12,5
    if (!d.nome) { PF.nome.classList.add('invalid'); formErro.textContent = 'Informe o nome do talhão.'; PF.nome.focus(); return; }
    if (!d.area_hectares || !(Number(d.area_hectares) > 0)) { PF.area_hectares.classList.add('invalid'); formErro.textContent = 'Informe a área em hectares (maior que zero).'; PF.area_hectares.focus(); return; }
    if (editando && !d.identificacao) d.identificacao = editando.identificacao;

    const botao = $('plotSubmit'); botao.disabled = true; formErro.textContent = '';
    try {
      if (editando) {
        await B.api(`/api/talhoes/${editando.id}`, { method: 'PUT', body: d });
        B.showToast('Talhão atualizado.');
      } else {
        const t = await B.api('/api/talhoes', { method: 'POST', body: d });
        B.showToast(`${t.nome} cadastrado (${t.identificacao}).`);
      }
      dlg.close();
      await carregarTalhoes();          // atualiza a lista de Configurações e a sidebar
    } catch (e) {
      Object.keys(e.detalhes || {}).forEach((k) => PF[k] && PF[k].classList.add('invalid'));
      formErro.textContent = erroTxt(e);
    } finally { botao.disabled = false; }
  });

  $('novoTalhao').addEventListener('click', () => abrirPopup(null));

  $('plotsGrid').addEventListener('click', async (ev) => {
    const btn = ev.target.closest('button[data-id]'); if (!btn) return;
    const p = todos.find((x) => x.id === Number(btn.dataset.id)); if (!p) return;
    try {
      if (btn.classList.contains('edit-plot')) {
        abrirPopup(p);
        return;
      } else if (btn.classList.contains('delete-plot')) {
        if (!confirm(`Desativar ${p.nome}? As leituras, alertas e aplicações anteriores serão preservados.`)) return;
        await B.api(`/api/talhoes/${p.id}`, { method: 'DELETE' });
        B.showToast(`${p.nome} desativado.`);
      } else if (btn.classList.contains('reactivate-plot')) {
        await B.api(`/api/talhoes/${p.id}`, { method: 'PUT', body: { status: 'ativo' } });
        B.showToast(`${p.nome} reativado.`);
      }
      await carregarTalhoes();
    } catch (e) { alert(`Operação não realizada. ${erroTxt(e)}`); }
  });

  carregarConfig(); carregarSensores(); carregarTalhoes();
})();

"""Conexão, esquema, operações de escrita compartilhadas e dados demonstrativos do BIOSENSUS."""
import math
import os
import random
import sqlite3
from datetime import timedelta

from flask import current_app, g, has_request_context, session
from werkzeug.security import generate_password_hash

import rules

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("BIOSENSUS_DB", os.path.join(BASE_DIR, "biosensus.db"))

# Credenciais do usuário inicial (demonstração). Troque a senha: `flask --app app set-password FAZ-4817`
# ou defina BIOSENSUS_SENHA_INICIAL antes da primeira execução.
FAZENDA_ID_PADRAO = "FAZ-4817"
SENHA_INICIAL = os.environ.get("BIOSENSUS_SENHA_INICIAL", "Gv7k-Ndp2-Qx8m")

# Valores padrão (também usados por "Restaurar padrão"). São parâmetros do projeto,
# não recomendações agronômicas validadas.
CONFIG_PADRAO = {
    "limite_temperatura_ar": 35.0,
    "limite_temperatura_dossel": 35.0,
    "limite_temperatura_dossel_min": 15.0,
    "limite_umidade": 40.0,              # umidade relativa mínima
    "limite_vento": 5.5,                 # m/s (~20 km/h)
    "limite_vpd": 2.2,
    "limite_umidade_solo": 20.0,
    "limite_condutancia": 0.15,
    "limite_delta_ar_dossel": -2.0,
    "horas_desatualizado": 6.0,
    "notificacao_alertas": 1,
    "notificacao_condicoes": 1,
    "notificacao_aplicacoes": 0,
    "notificacao_relatorios": 0,
    "notif_estresse_hidrico": 1,
    "notif_temp_dossel": 1,
    "notif_vpd": 0,
    "notif_queda_umidade_solo": 1,
    "idioma": "pt-BR",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL CHECK (length(trim(nome)) > 0),
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    fazenda_id TEXT,
    senha_hash TEXT NOT NULL,
    perfil TEXT NOT NULL DEFAULT 'usuario' CHECK (perfil IN ('administrador','usuario')),
    status TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo','inativo')),
    fazenda TEXT,
    fazenda_local TEXT,
    data_cadastro TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS talhoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(nome)) > 0),
    identificacao TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(identificacao)) > 0),
    cultura TEXT NOT NULL DEFAULT 'Soja',
    area_hectares REAL NOT NULL CHECK (area_hectares > 0),
    cultivar TEXT,
    data_plantio TEXT,
    estagio_fenologico TEXT,
    latitude REAL CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90),
    longitude REAL CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180),
    status TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo','inativo')),
    data_cadastro TEXT NOT NULL,
    data_atualizacao TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS leituras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    talhao_id INTEGER NOT NULL REFERENCES talhoes(id) ON DELETE RESTRICT,
    data_hora TEXT NOT NULL,              -- quando a leitura ocorreu
    data_registro TEXT NOT NULL,          -- quando o sistema a armazenou
    temperatura_ar REAL,
    temperatura_dossel REAL,
    umidade_relativa REAL CHECK (umidade_relativa IS NULL OR umidade_relativa BETWEEN 0 AND 100),
    velocidade_vento REAL CHECK (velocidade_vento IS NULL OR velocidade_vento >= 0),   -- m/s
    radiacao_solar REAL CHECK (radiacao_solar IS NULL OR radiacao_solar >= 0),
    precipitacao REAL CHECK (precipitacao IS NULL OR precipitacao >= 0),
    vpd REAL CHECK (vpd IS NULL OR vpd >= 0),
    delta_ar_dossel REAL,                 -- temperatura_ar - temperatura_dossel
    fluorescencia_clorofila REAL,
    indice_espectral REAL,
    condutancia_estomatica REAL CHECK (condutancia_estomatica IS NULL OR condutancia_estomatica >= 0),
    umidade_solo REAL CHECK (umidade_solo IS NULL OR umidade_solo BETWEEN 0 AND 100),
    nebulosidade REAL CHECK (nebulosidade IS NULL OR nebulosidade BETWEEN 0 AND 100),
    estresse_hidrico TEXT CHECK (estresse_hidrico IS NULL OR estresse_hidrico IN ('baixo','moderado','alto')),
    area_estresse_termico_pct REAL CHECK (area_estresse_termico_pct IS NULL OR area_estresse_termico_pct BETWEEN 0 AND 100),
    condicao_fisiologica TEXT,
    status_condicao TEXT CHECK (status_condicao IS NULL OR status_condicao IN
        ('favoravel','atencao','desfavoravel','indeterminado')),
    origem_dado TEXT NOT NULL CHECK (origem_dado IN ('demonstracao','manual','sensor','importacao')),
    qualidade_dado TEXT,
    observacao TEXT,
    UNIQUE (talhao_id, data_hora)         -- política de duplicidade: uma leitura por talhão/instante
);
CREATE INDEX IF NOT EXISTS idx_leituras_talhao_data ON leituras (talhao_id, data_hora);

CREATE TABLE IF NOT EXISTS configuracoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL UNIQUE REFERENCES usuarios(id) ON DELETE CASCADE,
    limite_temperatura_ar REAL,
    limite_temperatura_dossel REAL,
    limite_temperatura_dossel_min REAL,
    limite_umidade REAL,
    limite_vento REAL,
    limite_vpd REAL,
    limite_umidade_solo REAL,
    limite_condutancia REAL,
    limite_delta_ar_dossel REAL,
    horas_desatualizado REAL NOT NULL DEFAULT 6 CHECK (horas_desatualizado > 0),
    notificacao_alertas INTEGER NOT NULL DEFAULT 1,
    notificacao_condicoes INTEGER NOT NULL DEFAULT 1,
    notificacao_aplicacoes INTEGER NOT NULL DEFAULT 0,
    notificacao_relatorios INTEGER NOT NULL DEFAULT 0,
    notif_estresse_hidrico INTEGER NOT NULL DEFAULT 1,
    notif_temp_dossel INTEGER NOT NULL DEFAULT 1,
    notif_vpd INTEGER NOT NULL DEFAULT 0,
    notif_queda_umidade_solo INTEGER NOT NULL DEFAULT 1,
    idioma TEXT NOT NULL DEFAULT 'pt-BR' CHECK (idioma IN ('pt-BR','en','es')),
    data_atualizacao TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    talhao_id INTEGER REFERENCES talhoes(id) ON DELETE RESTRICT,
    leitura_id INTEGER REFERENCES leituras(id) ON DELETE SET NULL,
    titulo TEXT NOT NULL,
    descricao TEXT,
    tipo TEXT NOT NULL CHECK (tipo IN ('meteorologico','fisiologico','operacional')),
    nivel TEXT NOT NULL CHECK (nivel IN ('informativo','atencao','critico')),
    status TEXT NOT NULL DEFAULT 'aberto' CHECK (status IN ('aberto','visualizado','resolvido')),
    origem_dado TEXT NOT NULL DEFAULT 'manual',
    data_criacao TEXT NOT NULL,
    data_resolucao TEXT
);
CREATE INDEX IF NOT EXISTS idx_alertas_talhao_status ON alertas (talhao_id, status);

CREATE TABLE IF NOT EXISTS sensores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    talhao_id INTEGER REFERENCES talhoes(id) ON DELETE RESTRICT,
    nome TEXT NOT NULL,
    tipo TEXT,
    fabricante TEXT,
    modelo TEXT,
    identificador_externo TEXT,
    status TEXT NOT NULL DEFAULT 'planejado' CHECK (status IN ('planejado','ativo','inativo','indisponivel')),
    origem_dado TEXT NOT NULL DEFAULT 'demonstracao',
    ultima_comunicacao TEXT,
    data_cadastro TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS aplicacoes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    talhao_id INTEGER NOT NULL REFERENCES talhoes(id) ON DELETE RESTRICT,
    data_planejada TEXT,
    data_realizada TEXT,
    tipo_insumo TEXT,
    produto TEXT,
    dose REAL CHECK (dose IS NULL OR dose >= 0),
    unidade_dose TEXT,
    volume_calda REAL CHECK (volume_calda IS NULL OR volume_calda >= 0),
    status TEXT NOT NULL DEFAULT 'planejada' CHECK (status IN ('planejada','realizada','cancelada')),
    origem_dado TEXT NOT NULL DEFAULT 'manual',
    observacao TEXT
);
CREATE INDEX IF NOT EXISTS idx_aplicacoes_talhao ON aplicacoes (talhao_id, status);
"""


# ----------------------------------------------------------------------------
# Conexão
# ----------------------------------------------------------------------------
def _connect(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_db():
    if "db" not in g:
        g.db = _connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(path):
    """Cria arquivo, tabelas e (apenas no primeiro uso) usuário padrão + dados demonstrativos."""
    conn = _connect(path)
    try:
        conn.executescript(SCHEMA)
        with conn:
            _migrar_login(conn)
        primeiro_uso = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0
        if primeiro_uso:
            with conn:
                seed_demo(conn)
    finally:
        conn.close()


def _migrar_login(conn):
    """Bancos criados antes do login não têm `fazenda_id`: adiciona a coluna e habilita o 1º usuário."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(usuarios)")]
    if "fazenda_id" not in cols:
        conn.execute("ALTER TABLE usuarios ADD COLUMN fazenda_id TEXT")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_usuarios_fazenda_id ON usuarios(fazenda_id COLLATE NOCASE)")
    sem_id = conn.execute("SELECT id FROM usuarios WHERE fazenda_id IS NULL ORDER BY id LIMIT 1").fetchone()
    tem_algum = conn.execute("SELECT 1 FROM usuarios WHERE fazenda_id IS NOT NULL LIMIT 1").fetchone()
    if sem_id and not tem_algum:
        conn.execute("UPDATE usuarios SET fazenda_id=?, senha_hash=? WHERE id=?",
                     (FAZENDA_ID_PADRAO, generate_password_hash(SENHA_INICIAL), sem_id["id"]))


def buscar_usuario_por_fazenda(conn, fazenda_id):
    return conn.execute("SELECT * FROM usuarios WHERE fazenda_id=? COLLATE NOCASE",
                        ((fazenda_id or "").strip(),)).fetchone()


def definir_senha(conn, fazenda_id, senha):
    """Troca a senha (guardada só como hash). Devolve False se a fazenda não existir."""
    with conn:
        cur = conn.execute("UPDATE usuarios SET senha_hash=? WHERE fazenda_id=? COLLATE NOCASE",
                           (generate_password_hash(senha), fazenda_id.strip()))
    return cur.rowcount > 0


# ----------------------------------------------------------------------------
# Escrita compartilhada
# ----------------------------------------------------------------------------
def get_limites(conn, usuario_id=None):
    if usuario_id is None and has_request_context():
        usuario_id = session.get("uid")      # limites do usuário logado
    if usuario_id is None:
        row = conn.execute("SELECT * FROM configuracoes ORDER BY usuario_id LIMIT 1").fetchone()
    else:
        row = conn.execute("SELECT * FROM configuracoes WHERE usuario_id=?", (usuario_id,)).fetchone()
    return row


def inserir_leitura(conn, dados, talhao_id, limites, resolver_alerta_antigo=False):
    """Insere leitura + alerta (se houver motivo) dentro da transação do chamador.

    `dados` já foi validado por rules.validar_leitura. Retorna (leitura_id, avaliacao).
    """
    av = rules.avaliar(dados, limites)
    dados = dict(dados)
    dados["status_condicao"] = av["status"]
    if not dados.get("condicao_fisiologica"):
        if av["tem_motivo_fisiologico"]:
            dados["condicao_fisiologica"] = "possível estresse (limite fisiológico ultrapassado)"
        elif not av["fisiologia_disponivel"]:
            dados["condicao_fisiologica"] = "não avaliada (sem indicadores fisiológicos)"
    cols = ["talhao_id", "data_registro"] + [k for k in dados]
    vals = [talhao_id, rules.fmt(rules.agora())] + [dados[k] for k in dados]
    cur = conn.execute(
        f"INSERT INTO leituras ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    leitura_id = cur.lastrowid
    _criar_alerta(conn, talhao_id, leitura_id, dados, av, resolver_alerta_antigo)
    return leitura_id, av


def _criar_alerta(conn, talhao_id, leitura_id, dados, av, resolvido):
    if av["motivos"]:
        tipo = "fisiologico" if av["tem_motivo_fisiologico"] else "meteorologico"
        nivel = "critico" if av["status"] == "desfavoravel" else "atencao"
        titulo = ("Vários indicadores fora dos limites configurados" if len(av["motivos"]) > 1
                  else av["motivos"][0]["rotulo"] + " fora do limite configurado")
        desc = "; ".join(m["descricao"] for m in av["motivos"]) + "."
    elif av["dados_ausentes"]:
        tipo, nivel = "operacional", "informativo"
        titulo = "Leitura incompleta"
        desc = "Sem " + " e ".join(av["dados_ausentes"]) + ": a condição não foi avaliada nesses aspectos."
    else:
        return
    agora = rules.fmt(rules.agora())
    conn.execute(
        """INSERT INTO alertas (talhao_id, leitura_id, titulo, descricao, tipo, nivel, status,
                                origem_dado, data_criacao, data_resolucao)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (talhao_id, leitura_id, titulo, desc, tipo, nivel,
         "resolvido" if resolvido else "aberto", dados["origem_dado"],
         dados["data_hora"] if resolvido else agora,
         dados["data_hora"] if resolvido else None))


def reavaliar_leituras(conn, limites):
    """Recalcula status_condicao de todas as leituras com os limites atuais.
    Alertas já emitidos são histórico e não são alterados."""
    rows = conn.execute("SELECT * FROM leituras").fetchall()
    for r in rows:
        st = rules.avaliar(r, limites)["status"]
        if st != r["status_condicao"]:
            conn.execute("UPDATE leituras SET status_condicao=? WHERE id=?", (st, r["id"]))


# ----------------------------------------------------------------------------
# Dados demonstrativos (identificados como origem_dado='demonstracao')
# ----------------------------------------------------------------------------
def _es(t):
    return 0.6108 * math.exp(17.27 * t / (t + 237.3))


def seed_demo(conn):
    agora = rules.agora()
    ts = rules.fmt(agora)
    cur = conn.execute(
        "INSERT INTO usuarios (nome,email,fazenda_id,senha_hash,perfil,status,fazenda,fazenda_local,data_cadastro)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        ("Carlos S. Ribeiro", "carlos.ribeiro@progressoagri.com.br", FAZENDA_ID_PADRAO,
         generate_password_hash(SENHA_INICIAL),
         "administrador", "ativo", "Fazenda Santa Rita", "São Paulo - SP", ts))
    uid = cur.lastrowid
    cols = ["usuario_id"] + list(CONFIG_PADRAO) + ["data_atualizacao"]
    conn.execute(f"INSERT INTO configuracoes ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                 [uid] + list(CONFIG_PADRAO.values()) + [ts])

    talhoes = [
        ("Talhão 03", "TAL-03", "Soja", 42.5, "V5"),
        ("Talhão 04", "TAL-04", "Soja", 38.2, "V3"),
        ("Talhão 05", "TAL-05", "Milho", 56.7, "V6"),
        ("Talhão 06", "TAL-06", "Soja", 29.4, "R1"),
    ]
    ids = {}
    for nome, cod, cult, area, est in talhoes:
        c = conn.execute(
            "INSERT INTO talhoes (nome,identificacao,cultura,area_hectares,estagio_fenologico,status,"
            "data_cadastro,data_atualizacao) VALUES (?,?,?,?,?,'ativo',?,?)",
            (nome, cod, cult, area, est, ts, ts))
        ids[cod] = c.lastrowid
    gerar_leituras_demo(conn, ids, agora)
    _seed_aplicacoes_sensores(conn, ids, agora)


def gerar_leituras_demo(conn, ids, agora):
    """30 dias de leituras a cada 2 h por talhão, com cenários do documento do projeto.

    Talhão 03: último ponto favorável (+ episódio de estresse fisiológico há ~3 dias)
    Talhão 04: último ponto desfavorável
    Talhão 05: última leitura com ~52 h (dados desatualizados)
    Talhão 06: último ponto com dados incompletos (sem dossel/fluorescência)
    """
    perfis = {"TAL-03": (0.0, 0), "TAL-04": (0.8, 0), "TAL-05": (1.6, 52), "TAL-06": (-0.5, 0)}
    base_fim = agora.replace(minute=0, second=0, microsecond=0)
    limites = get_limites(conn)
    for cod, (desvio, atraso_h) in perfis.items():
        rnd = random.Random(f"biosensus-{cod}")
        calor_dia = lambda d, c=cod: 1 if random.Random(f"{c}-calor-{d}").random() < 0.18 else 0
        ventoso_dia = lambda d, c=cod: 1 if random.Random(f"{c}-vento-{d}").random() < 0.12 else 0
        fim = base_fim - timedelta(hours=atraso_h)
        n = 30 * 12
        solo = 32.0
        for i in range(n, -1, -1):
            t = fim - timedelta(hours=2 * i)
            h = t.hour + t.minute / 60
            dia = max(0.0, math.sin(math.pi * (h - 6) / 12)) if 6 <= h <= 18 else 0.0
            ar = 19.5 + desvio + 9 * (max(0.0, math.sin(math.pi * (h - 8) / 14)) if 8 <= h <= 22 else 0.0)
            quente = calor_dia(t.date())
            ar += quente * 6 * dia + rnd.gauss(0, 0.9)
            ur = max(25, min(98, 92 - 2.3 * (ar - 18) + rnd.gauss(0, 3.5)))
            vento = max(0.2, 1.4 + 1.6 * dia + 3.5 * ventoso_dia(t.date()) * dia + rnd.gauss(0, 0.6))
            rad = max(0, 900 * dia * (0.75 + rnd.random() * 0.3) * (0.4 if rnd.random() < 0.12 else 1))
            chuva = round(rnd.uniform(1, 14), 1) if (rnd.random() < 0.03) else 0.0
            if chuva:
                solo = min(45, solo + chuva * 0.6)
            solo = max(18, solo - 0.05 - 0.06 * dia)
            vpd = round(_es(ar) * (1 - ur / 100), 2)
            delta = (1.6 * dia - 0.4 - 3.2 * quente * dia + rnd.gauss(0, 0.5)) if dia > 0 else rnd.gauss(0.2, 0.2)
            dossel = round(ar - delta, 1)
            gs = max(0.05, 0.21 + 0.14 * dia - 0.06 * max(0, vpd - 1.5) + rnd.gauss(0, 0.02))
            fv = round(min(0.84, 0.81 + rnd.gauss(0, 0.01)), 3)
            neb = round(max(0, min(100, 22 + rnd.gauss(0, 18) + (50 if chuva else 0))))
            eh = "alto" if (vpd > 2.4 and gs < 0.15) else "moderado" if vpd > 1.9 else "baixo"
            reg = dict(
                data_hora=rules.fmt(t), temperatura_ar=round(ar, 1), temperatura_dossel=dossel,
                umidade_relativa=round(ur), velocidade_vento=round(vento, 1),
                radiacao_solar=round(rad), precipitacao=chuva, vpd=vpd,
                delta_ar_dossel=round(round(ar, 1) - dossel, 2), fluorescencia_clorofila=fv,
                indice_espectral=None, condutancia_estomatica=round(gs, 2),
                umidade_solo=round(solo, 1), nebulosidade=neb, estresse_hidrico=eh,
                area_estresse_termico_pct=(round(rnd.uniform(5, 25)) if dossel > 33 else 0),
                condicao_fisiologica=None, origem_dado="demonstracao",
                qualidade_dado="demonstrativa", observacao=None,
            )
            # incompletos aleatórios (~4 %): sem leitura fisiológica
            if rnd.random() < 0.04:
                for k in ("temperatura_dossel", "delta_ar_dossel", "fluorescencia_clorofila",
                          "condutancia_estomatica", "estresse_hidrico", "area_estresse_termico_pct"):
                    reg[k] = None
            # episódio de estresse fisiológico no Talhão 03 (~3 dias atrás), clima "bom"
            if cod == "TAL-03" and 34 <= i <= 36:
                reg.update(temperatura_ar=29.0, umidade_relativa=62, vpd=1.5, velocidade_vento=2.0,
                           temperatura_dossel=36.5, delta_ar_dossel=-7.5, fluorescencia_clorofila=0.71,
                           condutancia_estomatica=0.11, estresse_hidrico="alto", area_estresse_termico_pct=22,
                           observacao="Demonstração: clima aparentemente adequado, indicadores fisiológicos alterados.")
            # cenários do último ponto
            if i == 0:
                if cod == "TAL-03":    # 5.1 favorável
                    reg.update(temperatura_ar=25.0, temperatura_dossel=23.0, umidade_relativa=70,
                               velocidade_vento=2.0, radiacao_solar=450, precipitacao=0.0, vpd=0.95,
                               delta_ar_dossel=2.0, fluorescencia_clorofila=0.80, condutancia_estomatica=0.32,
                               umidade_solo=24.0, nebulosidade=18, estresse_hidrico="baixo",
                               area_estresse_termico_pct=0)
                elif cod == "TAL-04":  # 5.2 desfavorável
                    reg.update(temperatura_ar=36.0, temperatura_dossel=39.0, umidade_relativa=28,
                               velocidade_vento=7.0, radiacao_solar=900, precipitacao=0.0, vpd=3.2,
                               delta_ar_dossel=-3.0, fluorescencia_clorofila=0.68, condutancia_estomatica=0.09,
                               umidade_solo=19.0, nebulosidade=5, estresse_hidrico="alto",
                               area_estresse_termico_pct=41)
                elif cod == "TAL-06":  # 5.4 incompleto
                    reg.update(temperatura_ar=27.0, umidade_relativa=65, vpd=1.1, temperatura_dossel=None,
                               delta_ar_dossel=None, fluorescencia_clorofila=None,
                               condutancia_estomatica=None, estresse_hidrico=None,
                               area_estresse_termico_pct=None, umidade_solo=None)
            resolvido = (agora - t) > timedelta(hours=24)
            inserir_leitura(conn, reg, ids[cod], limites, resolver_alerta_antigo=resolvido)


def _seed_aplicacoes_sensores(conn, ids, agora):
    d = lambda dias: rules.fmt(agora + timedelta(days=dias))
    apl = [
        ("TAL-03", d(-6), d(-6), "Bioestimulante", "Produto demonstrativo A", 0.5, "L/ha", 120, "realizada"),
        ("TAL-03", d(3), None, "Fertilizante foliar", "Produto demonstrativo B", 2.0, "L/ha", 100, "planejada"),
        ("TAL-04", d(-2), None, "Bioestimulante", "Produto demonstrativo A", 0.5, "L/ha", 120, "cancelada"),
        ("TAL-05", d(5), None, "Fertilizante foliar", "Produto demonstrativo C", 1.5, "L/ha", 100, "planejada"),
        ("TAL-06", d(-10), d(-10), "Bioestimulante", "Produto demonstrativo A", 0.5, "L/ha", 120, "realizada"),
    ]
    for cod, pl, re, tipo, prod, dose, un, vol, st in apl:
        conn.execute(
            "INSERT INTO aplicacoes (talhao_id,data_planejada,data_realizada,tipo_insumo,produto,dose,"
            "unidade_dose,volume_calda,status,origem_dado,observacao) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (ids[cod], pl, re, tipo, prod, dose, un, vol, st, "demonstracao",
             "Registro demonstrativo do protótipo."))
    ts = rules.fmt(agora)
    for nome, tipo, fab, ident in [
        ("Estação Meteorológica Hobo", "meteorologico", "Onset", "S/N: 2049921"),
        ("API Sentinel-2 Copernicus", "espectral", "ESA / Copernicus", "Leituras multiespectrais"),
    ]:
        conn.execute(
            "INSERT INTO sensores (talhao_id,nome,tipo,fabricante,identificador_externo,status,origem_dado,"
            "data_cadastro) VALUES (NULL,?,?,?,?,'planejado','demonstracao',?)",
            (nome, tipo, fab, ident, ts))


def reseed_demo(path):
    """Apaga APENAS leituras/alertas de origem demonstracao e as regera a partir de agora."""
    conn = _connect(path)
    try:
        with conn:
            conn.execute("DELETE FROM alertas WHERE origem_dado='demonstracao'")
            conn.execute("DELETE FROM leituras WHERE origem_dado='demonstracao'")
            ids = {r["identificacao"].upper(): r["id"] for r in conn.execute("SELECT * FROM talhoes")}
            if all(k in ids for k in ("TAL-03", "TAL-04", "TAL-05", "TAL-06")):
                gerar_leituras_demo(conn, ids, rules.agora())
    finally:
        conn.close()

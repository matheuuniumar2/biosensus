"""BIOSENSUS - backend Flask. O navegador nunca acessa o SQLite: tudo passa por esta API."""
import logging
import os
import re
import secrets
import sqlite3
import time
from datetime import timedelta

import click
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import database as dbm
import rules

log = logging.getLogger("biosensus")

STATUS_TALHAO = ("ativo", "inativo")
STATUS_ALERTA = ("aberto", "visualizado", "resolvido")
STATUS_APLICACAO = ("planejada", "realizada", "cancelada")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Login: 5 erros seguidos para o mesmo ID+IP bloqueiam por 30 s (memória do processo).
MAX_FALHAS, BLOQUEIO_S = 5, 30
_falhas = {}
_HASH_FALSO = generate_password_hash("sem-usuario")   # iguala o tempo de resposta quando o ID não existe


def _chave_secreta(db_path):
    """SECRET_KEY: variável de ambiente ou arquivo gerado uma vez ao lado do banco (fora do código)."""
    env = os.environ.get("BIOSENSUS_SECRET_KEY")
    if env:
        return env
    arq = os.path.join(os.path.dirname(os.path.abspath(db_path)), ".biosensus_secret")
    try:
        with open(arq, encoding="utf-8") as f:
            k = f.read().strip()
            if k:
                return k
    except OSError:
        pass
    k = secrets.token_hex(32)
    try:
        with open(arq, "w", encoding="utf-8") as f:
            f.write(k)
        os.chmod(arq, 0o600)
    except OSError:
        log.warning("Não foi possível gravar %s; a sessão não sobreviverá a reinícios.", arq)
    return k


def usuario_atual():
    uid = session.get("uid")
    if uid is None:
        return None
    u = dbm.get_db().execute("SELECT * FROM usuarios WHERE id=? AND status='ativo'", (uid,)).fetchone()
    if u is None:
        session.clear()
    return u


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DATABASE"] = db_path or dbm.DB_PATH
    app.config["JSON_AS_ASCII"] = False
    app.config["SECRET_KEY"] = _chave_secreta(app.config["DATABASE"])
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
    app.json.ensure_ascii = False
    dbm.init_db(app.config["DATABASE"])
    app.teardown_appcontext(dbm.close_db)
    register_auth(app)
    register_pages(app)
    register_api(app)
    register_errors(app)

    @app.cli.command("reseed-demo")
    def reseed_demo():
        """Regera as leituras demonstrativas a partir de agora (não toca em dados reais)."""
        dbm.reseed_demo(app.config["DATABASE"])
        click.echo("Leituras demonstrativas regeneradas.")

    @app.cli.command("set-password")
    @click.argument("fazenda_id")
    @click.password_option(confirmation_prompt=True, prompt="Nova senha")
    def set_password(fazenda_id, password):
        """Define/troca a senha de uma fazenda: flask --app app set-password FAZ-4817"""
        if len(password) < 8:
            raise click.ClickException("A senha deve ter pelo menos 8 caracteres.")
        conn = dbm._connect(app.config["DATABASE"])
        try:
            ok = dbm.definir_senha(conn, fazenda_id, password)
        finally:
            conn.close()
        if not ok:
            raise click.ClickException(f"ID de fazenda '{fazenda_id}' não encontrado.")
        click.echo("Senha atualizada.")

    return app


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, msg, status=400, detalhes=None):
        self.msg, self.status, self.detalhes = msg, status, detalhes


def body_json():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        raise ApiError("Envie um corpo JSON (objeto).", 400)
    return d


def rowdict(r):
    return dict(r) if r is not None else None


def talhao_out(r):
    d = dict(r)
    d["fase_fenologica"] = rules.fase_fenologica(d.get("estagio_fenologico"))
    return d


def get_talhao_or_404(db, tid):
    r = db.execute("SELECT * FROM talhoes WHERE id=?", (tid,)).fetchone()
    if r is None:
        raise ApiError("Talhão não encontrado.", 404)
    return r


def parse_periodo():
    """inicio/fim (AAAA-MM-DD, fim inclusivo) -> strings 'AAAA-MM-DD HH:MM:SS' ou None."""
    ini, fim = request.args.get("inicio"), request.args.get("fim")
    di = df = None
    if ini:
        di = rules.parse_data(ini)
        if di is None:
            raise ApiError("Parâmetro 'inicio' inválido. Use AAAA-MM-DD.", 400)
    if fim:
        df = rules.parse_data(fim)
        if df is None:
            raise ApiError("Parâmetro 'fim' inválido. Use AAAA-MM-DD.", 400)
    if di and df and di > df:
        raise ApiError("A data inicial é posterior à data final.", 400)
    return (rules.fmt(di) if di else None,
            rules.fmt(df + timedelta(days=1) - timedelta(seconds=1)) if df else None)


def num_opt(v, nome, lo=None, hi=None, erros=None, obrigatorio=False):
    if v is None or (isinstance(v, str) and not v.strip()):
        if obrigatorio:
            erros[nome] = "Campo obrigatório."
        return None
    try:
        f = rules._num(v)
    except (ValueError, TypeError):
        erros[nome] = "Valor numérico inválido."
        return None
    if (lo is not None and f < lo) or (hi is not None and f > hi):
        erros[nome] = f"Valor fora do intervalo permitido ({lo if lo is not None else '-∞'} a {hi if hi is not None else '∞'})."
        return None
    return f


def texto(d, k, erros, max_len=120, obrigatorio=False):
    v = d.get(k)
    if v is None or (isinstance(v, str) and not v.strip()):
        if obrigatorio:
            erros[k] = "Campo obrigatório."
        return None
    if not isinstance(v, str):
        erros[k] = "Deve ser texto."
        return None
    v = v.strip()
    if len(v) > max_len:
        erros[k] = f"No máximo {max_len} caracteres."
        return None
    return v


def agora_s():
    return rules.fmt(rules.agora())


def validar_ou_erro(erros):
    if erros:
        raise ApiError("Dados inválidos.", 422, erros)


# ----------------------------------------------------------------------------
# Autenticação (sessão em cookie assinado; senha só como hash no SQLite)
# ----------------------------------------------------------------------------
def register_auth(app):
    ABERTAS = {"pagina_login", "api_login", "saude", "static"}

    @app.before_request
    def exigir_login():
        if request.endpoint in ABERTAS or request.endpoint is None:
            return None
        if usuario_atual() is not None:
            return None
        if request.path.startswith("/api/"):
            return jsonify({"erro": "Sessão expirada ou não autenticada. Faça login."}), 401
        return redirect(url_for("pagina_login"))

    @app.after_request
    def sem_cache(resp):
        if request.endpoint != "static":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/login")
    def pagina_login():
        if usuario_atual() is not None:
            return redirect(url_for("pagina_dashboard"))
        return render_template("login.html")

    @app.post("/api/login")
    def api_login():
        d = body_json()
        fid = str(d.get("id_fazenda") or "").strip().upper()
        senha = d.get("senha")
        if not fid or not isinstance(senha, str) or not senha:
            raise ApiError("Preencha os campos para continuar.", 400)

        chave = (fid, request.remote_addr)
        n, ate = _falhas.get(chave, (0, 0.0))
        agora = time.time()
        if ate > agora:
            raise ApiError(f"Muitas tentativas. Tente novamente em {int(ate - agora) + 1} segundos.", 429)

        u = dbm.buscar_usuario_por_fazenda(dbm.get_db(), fid)
        ok = check_password_hash(u["senha_hash"] if u else _HASH_FALSO, senha)
        if not (u and ok and u["status"] == "ativo"):
            n += 1
            _falhas[chave] = (0, agora + BLOQUEIO_S) if n >= MAX_FALHAS else (n, 0.0)
            raise ApiError("ID da fazenda ou senha incorretos.", 401)

        _falhas.pop(chave, None)
        session.clear()                       # nova sessão a cada login
        session["uid"] = u["id"]
        session.permanent = True
        return jsonify({"id_fazenda": u["fazenda_id"], "fazenda": u["fazenda"], "nome": u["nome"]})

    @app.post("/api/perfil")
    def api_perfil():
        """Etapa 2 do login: como o usuário quer ser chamado. O nome da fazenda é fixo (vinculado ao ID)."""
        d = body_json()
        u = usuario_atual()
        nome = re.sub(r"\s+", " ", str(d.get("nome") or "")).strip()
        if not 2 <= len(nome) <= 60:
            validar_ou_erro({"nome": "Informe como gostaria de ser chamado (2 a 60 caracteres)."})
        conn = dbm.get_db()
        with conn:
            conn.execute("UPDATE usuarios SET nome=? WHERE id=?", (nome, u["id"]))
        return jsonify({"fazenda": u["fazenda"], "nome": nome})

    @app.get("/api/sessao")
    def api_sessao():
        u = usuario_atual()
        return jsonify({"id_fazenda": u["fazenda_id"], "fazenda": u["fazenda"], "nome": u["nome"]})

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("pagina_login"))


# ----------------------------------------------------------------------------
# Páginas
# ----------------------------------------------------------------------------
def register_pages(app):
    @app.context_processor
    def inject_user():
        try:
            u = usuario_atual()
        except sqlite3.Error:
            u = None
        return {"usuario": u}

    @app.get("/")
    def pagina_dashboard():
        return render_template("index.html", ativo="dashboard")

    @app.get("/historico")
    def pagina_historico():
        return render_template("historico.html", ativo="historico")

    @app.get("/configuracoes")
    def pagina_config():
        return render_template("configuracoes.html", ativo="configuracoes")

    # compatibilidade com os links .html do protótipo original
    @app.get("/index.html")
    def _i():
        return redirect(url_for("pagina_dashboard"))

    @app.get("/historico.html")
    def _h():
        return redirect(url_for("pagina_historico"))

    @app.get("/configuracoes.html")
    def _c():
        return redirect(url_for("pagina_config"))


# ----------------------------------------------------------------------------
# Erros
# ----------------------------------------------------------------------------
def register_errors(app):
    @app.errorhandler(ApiError)
    def _api(e):
        out = {"erro": e.msg}
        if e.detalhes:
            out["detalhes"] = e.detalhes
        return jsonify(out), e.status

    @app.errorhandler(sqlite3.Error)
    def _db(e):
        log.exception("Erro de banco de dados")
        return jsonify({"erro": "Banco de dados indisponível no momento. Tente novamente."}), 503

    @app.errorhandler(404)
    def _404(e):
        if request.path.startswith("/api/"):
            return jsonify({"erro": "Recurso não encontrado."}), 404
        return "Página não encontrada.", 404

    @app.errorhandler(405)
    def _405(e):
        return jsonify({"erro": "Método não permitido."}), 405

    @app.errorhandler(500)
    def _500(e):
        log.exception("Erro interno")
        return jsonify({"erro": "Erro interno do servidor."}), 500


# ----------------------------------------------------------------------------
# API
# ----------------------------------------------------------------------------
def register_api(app):
    db = dbm.get_db

    # ---------------- saúde ----------------
    @app.get("/api/saude")
    def saude():
        db().execute("SELECT 1")
        return jsonify({"status": "ok", "agora": agora_s()})

    # ---------------- talhões ----------------
    def validar_talhao(d, atual=None):
        erros = {}
        out = {}
        parcial = atual is not None

        def quer(k):
            return (k in d) or not parcial

        if quer("nome"):
            out["nome"] = texto(d, "nome", erros, 80, obrigatorio=True)
        if quer("identificacao"):
            out["identificacao"] = texto(d, "identificacao", erros, 30,
                                          obrigatorio=parcial)  # na criação pode ser gerado
        if quer("cultura"):
            out["cultura"] = texto(d, "cultura", erros, 40) or "Soja"
        if quer("area_hectares"):
            a = num_opt(d.get("area_hectares"), "area_hectares", erros=erros, obrigatorio=True)
            if a is not None and a <= 0:
                erros["area_hectares"] = "A área deve ser maior que zero."
            out["area_hectares"] = a
        for k in ("cultivar", "estagio_fenologico"):
            if k in d:
                out[k] = texto(d, k, erros, 60)
        if "data_plantio" in d:
            v = d["data_plantio"]
            if v in (None, ""):
                out["data_plantio"] = None
            elif rules.parse_data(v) is None:
                erros["data_plantio"] = "Data inválida. Use AAAA-MM-DD."
            else:
                out["data_plantio"] = v
        if "latitude" in d:
            out["latitude"] = num_opt(d["latitude"], "latitude", -90, 90, erros)
        if "longitude" in d:
            out["longitude"] = num_opt(d["longitude"], "longitude", -180, 180, erros)
        if "status" in d:
            if d["status"] not in STATUS_TALHAO:
                erros["status"] = "Use 'ativo' ou 'inativo'."
            out["status"] = d["status"]
        return out, erros

    def checar_duplicidade(conn, out, ignorar_id=None):
        for campo, rotulo in (("identificacao", "O código"), ("nome", "O nome")):
            v = out.get(campo)
            if v:
                r = conn.execute(f"SELECT id FROM talhoes WHERE {campo}=? COLLATE NOCASE AND id IS NOT ?",
                                 (v, ignorar_id)).fetchone()
                if r:
                    raise ApiError(f"{rotulo} '{v}' já está sendo utilizado por outro talhão.", 409,
                                   {campo: "Valor já cadastrado."})

    @app.get("/api/talhoes")
    def listar_talhoes():
        st = request.args.get("status", "todos")
        if st not in STATUS_TALHAO + ("todos",):
            raise ApiError("Parâmetro 'status' inválido.", 400)
        sql, args = "SELECT * FROM talhoes", ()
        if st != "todos":
            sql, args = sql + " WHERE status=?", (st,)
        rows = db().execute(sql + " ORDER BY identificacao", args).fetchall()
        return jsonify([talhao_out(r) for r in rows])

    @app.get("/api/talhoes/<int:tid>")
    def obter_talhao(tid):
        return jsonify(talhao_out(get_talhao_or_404(db(), tid)))

    @app.post("/api/talhoes")
    def criar_talhao():
        conn = db()
        out, erros = validar_talhao(body_json())
        validar_ou_erro(erros)
        if not out.get("identificacao"):
            n = conn.execute("SELECT COALESCE(MAX(id),0)+1 FROM talhoes").fetchone()[0]
            while conn.execute("SELECT 1 FROM talhoes WHERE identificacao=? COLLATE NOCASE",
                               (f"TAL-{n:02d}",)).fetchone():
                n += 1
            out["identificacao"] = f"TAL-{n:02d}"
        checar_duplicidade(conn, out)
        ts = agora_s()
        out.setdefault("status", "ativo")
        out.update(data_cadastro=ts, data_atualizacao=ts)
        try:
            with conn:
                cur = conn.execute(
                    f"INSERT INTO talhoes ({','.join(out)}) VALUES ({','.join('?' * len(out))})",
                    list(out.values()))
        except sqlite3.IntegrityError:
            raise ApiError("Já existe um talhão com esse nome ou código.", 409)
        return jsonify(talhao_out(get_talhao_or_404(conn, cur.lastrowid))), 201

    @app.put("/api/talhoes/<int:tid>")
    def atualizar_talhao(tid):
        conn = db()
        atual = get_talhao_or_404(conn, tid)
        d = body_json()
        out, erros = validar_talhao(d, atual)
        validar_ou_erro(erros)
        if not out:
            raise ApiError("Nenhum campo para atualizar.", 400)
        checar_duplicidade(conn, out, tid)
        out["data_atualizacao"] = agora_s()
        try:
            with conn:
                conn.execute(f"UPDATE talhoes SET {','.join(k + '=?' for k in out)} WHERE id=?",
                             list(out.values()) + [tid])
        except sqlite3.IntegrityError:
            raise ApiError("Já existe um talhão com esse nome ou código.", 409)
        return jsonify(talhao_out(get_talhao_or_404(conn, tid)))

    @app.delete("/api/talhoes/<int:tid>")
    def remover_talhao(tid):
        """Padrão: desativa (preserva histórico). ?definitivo=true só exclui talhão sem nenhum registro."""
        conn = db()
        get_talhao_or_404(conn, tid)
        if request.args.get("definitivo", "").lower() in ("1", "true", "sim"):
            deps = {t: conn.execute(f"SELECT COUNT(*) FROM {t} WHERE talhao_id=?", (tid,)).fetchone()[0]
                    for t in ("leituras", "alertas", "sensores", "aplicacoes")}
            if any(deps.values()):
                raise ApiError("Talhão possui histórico e não pode ser excluído; desative-o.", 409, deps)
            with conn:
                conn.execute("DELETE FROM talhoes WHERE id=?", (tid,))
            return jsonify({"mensagem": "Talhão excluído definitivamente."})
        with conn:
            conn.execute("UPDATE talhoes SET status='inativo', data_atualizacao=? WHERE id=?", (agora_s(), tid))
        return jsonify({"mensagem": "Talhão desativado. O histórico foi preservado.",
                        "talhao": talhao_out(get_talhao_or_404(conn, tid))})

    # ---------------- leituras ----------------
    def leitura_out(r):
        d = dict(r)
        d["demonstrativo"] = d["origem_dado"] == "demonstracao"
        return d

    @app.get("/api/talhoes/<int:tid>/leituras")
    def listar_leituras(tid):
        conn = db()
        get_talhao_or_404(conn, tid)
        ini, fim = parse_periodo()
        try:
            limite = int(request.args.get("limite", 2000))
        except ValueError:
            raise ApiError("Parâmetro 'limite' inválido.", 400)
        limite = max(1, min(limite, 10000))
        sql, args = "SELECT * FROM leituras WHERE talhao_id=?", [tid]
        if ini:
            sql, args = sql + " AND data_hora>=?", args + [ini]
        if fim:
            sql, args = sql + " AND data_hora<=?", args + [fim]
        total = conn.execute(sql.replace("SELECT *", "SELECT COUNT(*)"), args).fetchone()[0]
        rows = conn.execute(sql + " ORDER BY data_hora DESC LIMIT ?", args + [limite]).fetchall()
        origens = {}
        for r in rows:
            origens[r["origem_dado"]] = origens.get(r["origem_dado"], 0) + 1
        return jsonify({"talhao_id": tid, "inicio": request.args.get("inicio"), "fim": request.args.get("fim"),
                        "total": total, "retornadas": len(rows), "origens": origens,
                        "leituras": [leitura_out(r) for r in rows]})

    @app.post("/api/leituras")
    def registrar_leitura():
        conn = db()
        d = body_json()
        tid = d.get("talhao_id")
        if isinstance(tid, bool) or not isinstance(tid, int):
            raise ApiError("Dados inválidos.", 422, {"talhao_id": "Informe o id (inteiro) do talhão."})
        talhao = conn.execute("SELECT * FROM talhoes WHERE id=?", (tid,)).fetchone()
        if talhao is None:
            raise ApiError("Talhão inexistente.", 404, {"talhao_id": "Talhão não encontrado."})
        out, erros = rules.validar_leitura(d, talhao)
        validar_ou_erro(erros)
        dup = conn.execute("SELECT id FROM leituras WHERE talhao_id=? AND data_hora=?",
                           (tid, out["data_hora"])).fetchone()
        if dup:
            raise ApiError("Já existe uma leitura deste talhão nesse instante.", 409, {"leitura_id": dup["id"]})
        limites = dbm.get_limites(conn)
        try:
            with conn:
                lid, av = dbm.inserir_leitura(conn, out, tid, limites)
        except sqlite3.IntegrityError:
            raise ApiError("Leitura duplicada ou inconsistente com o esquema.", 409)
        r = conn.execute("SELECT * FROM leituras WHERE id=?", (lid,)).fetchone()
        return jsonify({"leitura": leitura_out(r), "avaliacao": av}), 201

    # ---------------- dashboard ----------------
    @app.get("/api/talhoes/<int:tid>/dashboard")
    def dashboard(tid):
        conn = db()
        t = get_talhao_or_404(conn, tid)
        lim = dbm.get_limites(conn)
        u = usuario_atual()
        ult = conn.execute("SELECT * FROM leituras WHERE talhao_id=? ORDER BY data_hora DESC LIMIT 1",
                           (tid,)).fetchone()
        resp = {"talhao": talhao_out(t), "fazenda": u["fazenda"] if u else None, "agora": agora_s(),
                "ultima_leitura": None, "avaliacao": None, "desatualizada": None,
                "idade_horas": None, "limite_horas_desatualizado": lim["horas_desatualizado"],
                "vpd_status": None, "series": [], "alertas_abertos": []}
        resp["alertas_abertos"] = [dict(a) for a in conn.execute(
            "SELECT * FROM alertas WHERE talhao_id=? AND status!='resolvido' "
            "ORDER BY data_criacao DESC LIMIT 20", (tid,))]
        if ult is None:
            resp["mensagem"] = "Este talhão ainda não possui leituras."
            return jsonify(resp)
        dt = rules.parse_datahora(ult["data_hora"])
        idade = (rules.agora() - dt).total_seconds() / 3600
        resp["ultima_leitura"] = leitura_out(ult)
        resp["idade_horas"] = round(idade, 1)
        resp["desatualizada"] = idade > lim["horas_desatualizado"]
        resp["avaliacao"] = rules.avaliar(ult, lim)
        resp["vpd_status"] = rules.vpd_status(ult["vpd"], lim)
        inicio = rules.fmt(dt - timedelta(hours=24))
        rows = conn.execute(
            "SELECT data_hora,temperatura_ar,umidade_relativa,vpd,radiacao_solar,temperatura_dossel,"
            "delta_ar_dossel,condutancia_estomatica FROM leituras WHERE talhao_id=? AND data_hora>? "
            "AND data_hora<=? ORDER BY data_hora", (tid, inicio, ult["data_hora"])).fetchall()
        resp["series"] = [dict(r) for r in rows]
        return jsonify(resp)

    # ---------------- relatório (consolidação) ----------------
    @app.get("/api/talhoes/<int:tid>/relatorio")
    def relatorio(tid):
        conn = db()
        get_talhao_or_404(conn, tid)
        ini, fim = parse_periodo()
        where, args = "talhao_id=?", [tid]
        if ini:
            where, args = where + " AND data_hora>=?", args + [ini]
        if fim:
            where, args = where + " AND data_hora<=?", args + [fim]
        # AVG ignora NULL: ausência nunca vira zero
        r = conn.execute(
            f"""SELECT COUNT(*) n, AVG(temperatura_ar) m_ar, AVG(temperatura_dossel) m_dossel,
                       AVG(umidade_relativa) m_ur, COUNT(temperatura_dossel) n_dossel,
                       COUNT(temperatura_ar) n_ar, COUNT(umidade_relativa) n_ur,
                       SUM(precipitacao) chuva_total
                FROM leituras WHERE {where}""", args).fetchone()
        por_status = {x["status_condicao"] or "sem_status": x["c"] for x in conn.execute(
            f"SELECT status_condicao, COUNT(*) c FROM leituras WHERE {where} GROUP BY 1", args)}
        por_origem = {x["origem_dado"]: x["c"] for x in conn.execute(
            f"SELECT origem_dado, COUNT(*) c FROM leituras WHERE {where} GROUP BY 1", args)}
        # alertas/aplicações pelo mesmo período
        a_where, a_args = "talhao_id=?", [tid]
        p_where, p_args = "talhao_id=?", [tid]
        if ini:
            a_where, a_args = a_where + " AND data_criacao>=?", a_args + [ini]
            p_where, p_args = p_where + " AND COALESCE(data_realizada,data_planejada)>=?", p_args + [ini]
        if fim:
            a_where, a_args = a_where + " AND data_criacao<=?", a_args + [fim]
            p_where, p_args = p_where + " AND COALESCE(data_realizada,data_planejada)<=?", p_args + [fim]
        alertas = conn.execute(f"SELECT COUNT(*) FROM alertas WHERE {a_where}", a_args).fetchone()[0]
        apl = {x["status"]: x["c"] for x in conn.execute(
            f"SELECT status, COUNT(*) c FROM aplicacoes WHERE {p_where} GROUP BY 1", p_args)}
        rnd = lambda v: None if v is None else round(v, 2)
        return jsonify({
            "talhao_id": tid, "inicio": request.args.get("inicio"), "fim": request.args.get("fim"),
            "quantidade_leituras": r["n"],
            "media_temperatura_ar": rnd(r["m_ar"]), "leituras_com_temperatura_ar": r["n_ar"],
            "media_temperatura_dossel": rnd(r["m_dossel"]), "leituras_com_temperatura_dossel": r["n_dossel"],
            "media_umidade_relativa": rnd(r["m_ur"]), "leituras_com_umidade": r["n_ur"],
            "precipitacao_total_mm": rnd(r["chuva_total"]),
            "leituras_por_condicao": por_status, "leituras_por_origem": por_origem,
            "quantidade_alertas": alertas,
            "aplicacoes": {s: apl.get(s, 0) for s in STATUS_APLICACAO},
        })

    # ---------------- configurações ----------------
    CAMPOS_LIMITE = {
        "limite_temperatura_ar": (-20, 70), "limite_temperatura_dossel": (-20, 70),
        "limite_temperatura_dossel_min": (-20, 70), "limite_umidade": (0, 100),
        "limite_vento": (0, 100), "limite_vpd": (0, 10), "limite_umidade_solo": (0, 100),
        "limite_condutancia": (0, 3), "limite_delta_ar_dossel": (-30, 30),
    }
    CAMPOS_BOOL = ("notificacao_alertas", "notificacao_condicoes", "notificacao_aplicacoes",
                   "notificacao_relatorios", "notif_estresse_hidrico", "notif_temp_dossel",
                   "notif_vpd", "notif_queda_umidade_solo")

    def config_payload(conn):
        u = usuario_atual()
        c = dbm.get_limites(conn, u["id"])
        cfg = dict(c)
        for k in CAMPOS_BOOL:
            cfg[k] = bool(cfg[k])
        return {"usuario": {k: u[k] for k in ("id", "nome", "email", "perfil", "fazenda", "fazenda_local")},
                "configuracoes": cfg}

    @app.get("/api/configuracoes")
    def obter_config():
        return jsonify(config_payload(db()))

    @app.put("/api/configuracoes")
    def atualizar_config():
        conn = db()
        d = body_json()
        du = d.get("usuario", {}) if isinstance(d.get("usuario", {}), dict) else None
        dc = d.get("configuracoes", {}) if isinstance(d.get("configuracoes", {}), dict) else None
        if du is None or dc is None:
            raise ApiError("'usuario' e 'configuracoes' devem ser objetos.", 400)
        u = usuario_atual()
        c = dbm.get_limites(conn, u["id"])
        erros = {}
        uout, cout = {}, {}

        if "nome" in du:
            uout["nome"] = texto(du, "nome", erros, 100, obrigatorio=True)
        if "email" in du:
            e = texto(du, "email", erros, 120, obrigatorio=True)
            if e and not EMAIL_RE.match(e):
                erros["email"] = "E-mail inválido."
            uout["email"] = e
        for k in ("fazenda", "fazenda_local"):
            if k in du:
                uout[k] = texto(du, k, erros, 100)
        for k, (lo, hi) in CAMPOS_LIMITE.items():
            if k in dc:
                cout[k] = num_opt(dc[k], k, lo, hi, erros)       # null desativa o limite
        if "horas_desatualizado" in dc:
            cout["horas_desatualizado"] = num_opt(dc["horas_desatualizado"], "horas_desatualizado",
                                                  0.1, 720, erros, obrigatorio=True)
        for k in CAMPOS_BOOL:
            if k in dc:
                if not isinstance(dc[k], (bool, int)) or dc[k] not in (0, 1, True, False):
                    erros[k] = "Use true ou false."
                else:
                    cout[k] = int(dc[k])
        if "idioma" in dc:
            if dc["idioma"] not in ("pt-BR", "en", "es"):
                erros["idioma"] = "Use pt-BR, en ou es."
            cout["idioma"] = dc["idioma"]
        mx = cout.get("limite_temperatura_dossel", c["limite_temperatura_dossel"])
        mn = cout.get("limite_temperatura_dossel_min", c["limite_temperatura_dossel_min"])
        if mx is not None and mn is not None and mn >= mx and not erros:
            erros["limite_temperatura_dossel_min"] = "A mínima deve ser menor que a máxima."
        validar_ou_erro(erros)

        try:
            with conn:
                if uout:
                    conn.execute(f"UPDATE usuarios SET {','.join(k + '=?' for k in uout)} WHERE id=?",
                                 list(uout.values()) + [u["id"]])
                if cout:
                    cout["data_atualizacao"] = agora_s()
                    conn.execute(f"UPDATE configuracoes SET {','.join(k + '=?' for k in cout)} "
                                 "WHERE usuario_id=?", list(cout.values()) + [u["id"]])
                    dbm.reavaliar_leituras(conn, dbm.get_limites(conn, u["id"]))
        except sqlite3.IntegrityError:
            raise ApiError("E-mail já utilizado por outro usuário.", 409, {"email": "Já cadastrado."})
        return jsonify(config_payload(conn))

    @app.post("/api/configuracoes/resetar")
    def resetar_config():
        d = body_json()
        if d.get("confirmar") is not True:
            raise ApiError("Confirmação necessária: envie {\"confirmar\": true}.", 400)
        conn = db()
        u = usuario_atual()
        padrao = dict(dbm.CONFIG_PADRAO, data_atualizacao=agora_s())
        with conn:
            conn.execute(f"UPDATE configuracoes SET {','.join(k + '=?' for k in padrao)} WHERE usuario_id=?",
                         list(padrao.values()) + [u["id"]])
            dbm.reavaliar_leituras(conn, dbm.get_limites(conn, u["id"]))
        return jsonify(config_payload(conn))

    # ---------------- alertas ----------------
    @app.get("/api/alertas")
    def listar_alertas():
        sql, args = "SELECT a.*, t.nome AS talhao_nome FROM alertas a LEFT JOIN talhoes t ON t.id=a.talhao_id WHERE 1=1", []
        for param, col, validos in (("status", "a.status", STATUS_ALERTA),
                                    ("nivel", "a.nivel", ("informativo", "atencao", "critico")),
                                    ("tipo", "a.tipo", ("meteorologico", "fisiologico", "operacional"))):
            v = request.args.get(param)
            if v:
                if v not in validos:
                    raise ApiError(f"Parâmetro '{param}' inválido.", 400)
                sql, args = sql + f" AND {col}=?", args + [v]
        if request.args.get("talhao_id"):
            try:
                args.append(int(request.args["talhao_id"]))
            except ValueError:
                raise ApiError("Parâmetro 'talhao_id' inválido.", 400)
            sql += " AND a.talhao_id=?"
        try:
            limite = max(1, min(int(request.args.get("limite", 200)), 1000))
        except ValueError:
            raise ApiError("Parâmetro 'limite' inválido.", 400)
        rows = db().execute(sql + " ORDER BY a.data_criacao DESC LIMIT ?", args + [limite]).fetchall()
        abertos = db().execute("SELECT COUNT(*) FROM alertas WHERE status!='resolvido'").fetchone()[0]
        return jsonify({"abertos": abertos, "alertas": [dict(r) for r in rows]})

    @app.put("/api/alertas/<int:aid>")
    def atualizar_alerta(aid):
        conn = db()
        if conn.execute("SELECT 1 FROM alertas WHERE id=?", (aid,)).fetchone() is None:
            raise ApiError("Alerta não encontrado.", 404)
        st = body_json().get("status")
        if st not in STATUS_ALERTA:
            raise ApiError("Dados inválidos.", 422, {"status": f"Use um de: {', '.join(STATUS_ALERTA)}."})
        with conn:
            conn.execute("UPDATE alertas SET status=?, data_resolucao=? WHERE id=?",
                         (st, agora_s() if st == "resolvido" else None, aid))
        return jsonify(rowdict(conn.execute("SELECT * FROM alertas WHERE id=?", (aid,)).fetchone()))

    # ---------------- aplicações ----------------
    def validar_aplicacao(d, atual=None):
        erros, out = {}, {}
        parcial = atual is not None
        if "talhao_id" in d or not parcial:
            tid = d.get("talhao_id")
            if isinstance(tid, bool) or not isinstance(tid, int):
                erros["talhao_id"] = "Informe o id (inteiro) do talhão."
            else:
                t = db().execute("SELECT status FROM talhoes WHERE id=?", (tid,)).fetchone()
                if t is None:
                    raise ApiError("Talhão inexistente.", 404, {"talhao_id": "Talhão não encontrado."})
                if t["status"] != "ativo":
                    erros["talhao_id"] = "Talhão inativo."
                out["talhao_id"] = tid
        for k in ("data_planejada", "data_realizada"):
            if k in d:
                v = d[k]
                if v in (None, ""):
                    out[k] = None
                else:
                    dt = rules.parse_datahora(v) or rules.parse_data(v)
                    if dt is None:
                        erros[k] = "Data inválida. Use AAAA-MM-DD ou AAAA-MM-DDTHH:MM."
                    else:
                        out[k] = rules.fmt(dt)
        for k in ("tipo_insumo", "produto", "unidade_dose", "observacao"):
            if k in d:
                out[k] = texto(d, k, erros, 300 if k == "observacao" else 100)
        for k in ("dose", "volume_calda"):
            if k in d:
                out[k] = num_opt(d[k], k, 0, None, erros)
        if "status" in d or not parcial:
            st = d.get("status", "planejada")
            if st not in STATUS_APLICACAO:
                erros["status"] = f"Use um de: {', '.join(STATUS_APLICACAO)}."
            out["status"] = st
        if "origem_dado" in d:
            if d["origem_dado"] not in rules.ORIGENS:
                erros["origem_dado"] = "Origem inválida."
            out["origem_dado"] = d["origem_dado"]
        final = dict(atual) if atual else {}
        final.update(out)
        if not erros:
            if final.get("status") == "planejada" and not final.get("data_planejada"):
                erros["data_planejada"] = "Obrigatória para aplicação planejada."
            if final.get("status") == "realizada" and not final.get("data_realizada"):
                erros["data_realizada"] = "Obrigatória para aplicação realizada."
        return out, erros

    @app.get("/api/aplicacoes")
    def listar_aplicacoes():
        sql, args = ("SELECT a.*, t.nome AS talhao_nome FROM aplicacoes a "
                     "JOIN talhoes t ON t.id=a.talhao_id WHERE 1=1"), []
        if request.args.get("talhao_id"):
            try:
                args.append(int(request.args["talhao_id"]))
            except ValueError:
                raise ApiError("Parâmetro 'talhao_id' inválido.", 400)
            sql += " AND a.talhao_id=?"
        if request.args.get("status"):
            if request.args["status"] not in STATUS_APLICACAO:
                raise ApiError("Parâmetro 'status' inválido.", 400)
            sql, args = sql + " AND a.status=?", args + [request.args["status"]]
        rows = db().execute(sql + " ORDER BY COALESCE(a.data_realizada,a.data_planejada) DESC", args)
        return jsonify([dict(r) for r in rows])

    @app.post("/api/aplicacoes")
    def criar_aplicacao():
        conn = db()
        out, erros = validar_aplicacao(body_json())
        validar_ou_erro(erros)
        out.setdefault("origem_dado", "manual")
        with conn:
            cur = conn.execute(f"INSERT INTO aplicacoes ({','.join(out)}) VALUES ({','.join('?' * len(out))})",
                               list(out.values()))
        return jsonify(rowdict(conn.execute("SELECT * FROM aplicacoes WHERE id=?", (cur.lastrowid,)).fetchone())), 201

    @app.put("/api/aplicacoes/<int:aid>")
    def atualizar_aplicacao(aid):
        conn = db()
        atual = conn.execute("SELECT * FROM aplicacoes WHERE id=?", (aid,)).fetchone()
        if atual is None:
            raise ApiError("Aplicação não encontrada.", 404)
        out, erros = validar_aplicacao(body_json(), atual)
        validar_ou_erro(erros)
        if not out:
            raise ApiError("Nenhum campo para atualizar.", 400)
        with conn:   # cancelar mantém o registro (só muda o status)
            conn.execute(f"UPDATE aplicacoes SET {','.join(k + '=?' for k in out)} WHERE id=?",
                         list(out.values()) + [aid])
        return jsonify(rowdict(conn.execute("SELECT * FROM aplicacoes WHERE id=?", (aid,)).fetchone()))

    # ---------------- sensores ----------------
    @app.get("/api/sensores")
    def listar_sensores():
        rows = db().execute("SELECT * FROM sensores ORDER BY id").fetchall()
        return jsonify([dict(r, integrado=(r["status"] == "ativo" and r["origem_dado"] == "sensor"))
                        for r in rows])


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)

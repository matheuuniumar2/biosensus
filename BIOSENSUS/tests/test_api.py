"""Testes dos cenários do documento. Rode:  python -m unittest discover -s tests -v"""
import os, sys, tempfile, unittest
from datetime import timedelta

os.environ.setdefault("BIOSENSUS_DB", os.path.join(tempfile.gettempdir(), "biosensus_import_test.db"))  # evita criar biosensus.db na pasta do projeto
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rules
from app import create_app
import app as app_mod
from database import SENHA_INICIAL as SENHA


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(os.path.join(self.tmp.name, "t.db"))
        self.c = self.app.test_client()
        self.c.post("/api/login", json={"id_fazenda": "FAZ-4817", "senha": SENHA})   # todas as rotas exigem login

    def tearDown(self):
        self.tmp.cleanup()

    def leitura(self, **kw):
        base = {"talhao_id": 1, "data_hora": rules.fmt(rules.agora() - timedelta(minutes=1)).replace(" ", "T"),
                "origem_dado": "manual"}
        base.update(kw)
        return self.c.post("/api/leituras", json=base)


class Talhoes(Base):
    def test_lista_quatro_demonstrativos(self):
        r = self.c.get("/api/talhoes").json
        self.assertEqual([t["identificacao"] for t in r], ["TAL-03", "TAL-04", "TAL-05", "TAL-06"])

    def test_codigo_duplicado_recusado_e_preserva(self):               # 5.6
        r = self.c.post("/api/talhoes", json={"nome": "Outro", "identificacao": "tal-03", "area_hectares": 10})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.c.get("/api/talhoes/1").json["nome"], "Talhão 03")

    def test_validacoes_cadastro(self):
        for corpo in ({"nome": "", "area_hectares": 5}, {"nome": "X", "area_hectares": -1},
                      {"nome": "X", "area_hectares": 0}, {"nome": "X", "area_hectares": "abc"}):
            self.assertEqual(self.c.post("/api/talhoes", json=corpo).status_code, 422, corpo)

    def test_novo_talhao_aparece_sem_historico(self):                  # recém-cadastrado
        r = self.c.post("/api/talhoes", json={"nome": "Talhão 07", "area_hectares": 12.5})
        self.assertEqual(r.status_code, 201)
        tid = r.json["id"]
        self.assertTrue(r.json["identificacao"].startswith("TAL-"))
        d = self.c.get(f"/api/talhoes/{tid}/dashboard").json
        self.assertIsNone(d["ultima_leitura"])
        self.assertEqual(self.c.get(f"/api/talhoes/{tid}/leituras").json["total"], 0)
        self.assertIn(tid, [t["id"] for t in self.c.get("/api/talhoes?status=ativo").json])

    def test_desativar_preserva_historico_e_bloqueia_leitura(self):    # 5.7
        n = self.c.get("/api/talhoes/2/leituras").json["total"]
        self.assertEqual(self.c.delete("/api/talhoes/2").status_code, 200)
        self.assertEqual(self.c.get("/api/talhoes/2").json["status"], "inativo")
        self.assertEqual(self.c.get("/api/talhoes/2/leituras").json["total"], n)
        self.assertNotIn(2, [t["id"] for t in self.c.get("/api/talhoes?status=ativo").json])
        self.assertEqual(self.leitura(talhao_id=2, temperatura_ar=20).status_code, 422)
        self.assertEqual(self.leitura(talhao_id=2, temperatura_ar=20, origem_dado="importacao").status_code, 201)

    def test_exclusao_definitiva_so_sem_historico(self):
        self.assertEqual(self.c.delete("/api/talhoes/1?definitivo=true").status_code, 409)
        tid = self.c.post("/api/talhoes", json={"nome": "Vazio", "area_hectares": 1}).json["id"]
        self.assertEqual(self.c.delete(f"/api/talhoes/{tid}?definitivo=true").status_code, 200)
        self.assertEqual(self.c.get(f"/api/talhoes/{tid}").status_code, 404)


class Leituras(Base):
    def test_favoravel_5_1(self):
        r = self.leitura(temperatura_ar=25, temperatura_dossel=23, umidade_relativa=70, velocidade_vento=2,
                         radiacao_solar=450, vpd=0.95, delta_ar_dossel=2, precipitacao=0)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json["avaliacao"]["status"], "favoravel")
        self.assertEqual(r.json["leitura"]["delta_ar_dossel"], 2)

    def test_desfavoravel_5_2_gera_alerta_com_motivos(self):
        r = self.leitura(talhao_id=2, temperatura_ar=36, temperatura_dossel=39, umidade_relativa=28,
                         velocidade_vento=7, radiacao_solar=900, vpd=3.2, delta_ar_dossel=-3)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json["avaliacao"]["status"], "desfavoravel")
        ind = {m["indicador"] for m in r.json["avaliacao"]["motivos"]}
        self.assertTrue({"temperatura_ar", "temperatura_dossel", "velocidade_vento", "vpd"} <= ind)
        al = [a for a in self.c.get("/api/alertas?talhao_id=2&status=aberto").json["alertas"]
              if a["leitura_id"] == r.json["leitura"]["id"]]
        self.assertEqual(len(al), 1)
        self.assertIn("limite configurado", al[0]["descricao"])
        # leitura ruim continua no histórico
        self.assertTrue(any(x["id"] == r.json["leitura"]["id"] for x in self.c.get("/api/talhoes/2/leituras").json["leituras"]))

    def test_estresse_fisiologico_com_clima_ok_nao_e_favoravel(self):  # 5.3
        r = self.leitura(temperatura_ar=26, umidade_relativa=65, velocidade_vento=2, vpd=1.2,
                         temperatura_dossel=37, delta_ar_dossel=-11)
        self.assertNotEqual(r.json["avaliacao"]["status"], "favoravel")
        self.assertTrue(r.json["avaliacao"]["tem_motivo_fisiologico"])
        self.assertFalse(r.json["avaliacao"]["tem_motivo_meteorologico"])

    def test_incompleta_fica_null_e_indeterminada(self):               # 5.4
        r = self.leitura(temperatura_ar=27, umidade_relativa=65, vpd=1.1)
        self.assertEqual(r.status_code, 201)
        l = r.json["leitura"]
        for k in ("temperatura_dossel", "fluorescencia_clorofila", "delta_ar_dossel", "velocidade_vento"):
            self.assertIsNone(l[k], k)
        self.assertEqual(r.json["avaliacao"]["status"], "indeterminado")
        self.assertFalse(r.json["avaliacao"]["fisiologia_disponivel"])

    def test_desatualizado_5_5(self):
        d = self.c.get("/api/talhoes/3/dashboard").json
        self.assertTrue(d["desatualizada"])
        self.assertGreater(d["idade_horas"], 48)
        self.assertIsNotNone(d["ultima_leitura"]["data_hora"])
        self.assertFalse(self.c.get("/api/talhoes/1/dashboard").json["desatualizada"])

    def test_dados_demonstrativos_identificados(self):
        d = self.c.get("/api/talhoes/1/dashboard").json
        self.assertTrue(d["ultima_leitura"]["demonstrativo"])
        self.assertEqual(d["ultima_leitura"]["origem_dado"], "demonstracao")

    def test_validacoes_de_integridade(self):
        casos = [dict(umidade_relativa=150), dict(umidade_relativa=-1), dict(velocidade_vento=-2),
                 dict(radiacao_solar=-5), dict(temperatura_ar=300), dict(temperatura_ar="quente"),
                 dict(data_hora="ontem"), dict(origem_dado="inventado"),
                 dict(data_hora="2099-01-01T00:00:00"), dict(temperatura_ar=25, temperatura_dossel=23, delta_ar_dossel=9)]
        for c in casos:
            self.assertEqual(self.leitura(**c).status_code, 422, c)
        self.assertEqual(self.leitura(talhao_id=999).status_code, 404)

    def test_duplicada(self):
        dh = "2026-01-01T10:00:00"
        self.assertEqual(self.leitura(data_hora=dh, temperatura_ar=20).status_code, 201)
        self.assertEqual(self.leitura(data_hora=dh, temperatura_ar=21).status_code, 409)

    def test_temperatura_alta_e_registrada_nao_e_erro(self):
        self.assertEqual(self.leitura(temperatura_ar=45).status_code, 201)

    def test_filtro_por_periodo_e_talhao(self):
        r = self.c.get("/api/talhoes/1/leituras?inicio=2000-01-01&fim=2000-01-02").json
        self.assertEqual(r["total"], 0)
        self.assertEqual(self.c.get("/api/talhoes/1/leituras?inicio=2026-13-01").status_code, 400)
        self.assertEqual(self.c.get("/api/talhoes/1/leituras?inicio=2026-02-01&fim=2026-01-01").status_code, 400)
        hoje = rules.agora().strftime("%Y-%m-%d")
        a = self.c.get(f"/api/talhoes/1/leituras?inicio={hoje}&fim={hoje}").json["leituras"]
        self.assertTrue(a and all(x["talhao_id"] == 1 and x["data_hora"].startswith(hoje) for x in a))

    def test_dashboards_diferentes_por_talhao(self):
        v = {i: self.c.get(f"/api/talhoes/{i}/dashboard").json["ultima_leitura"]["temperatura_ar"] for i in (1, 2, 4)}
        self.assertEqual(v[1], 25.0)
        self.assertEqual(v[2], 36.0)
        self.assertEqual(v[4], 27.0)


class Config(Base):
    def test_persistir_e_reavaliar(self):
        antes = self.c.get("/api/talhoes/1/dashboard").json["avaliacao"]["status"]
        self.assertEqual(antes, "favoravel")
        r = self.c.put("/api/configuracoes", json={"configuracoes": {"limite_vpd": 0.5}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/configuracoes").json["configuracoes"]["limite_vpd"], 0.5)
        self.assertEqual(self.c.get("/api/talhoes/1/dashboard").json["avaliacao"]["status"], "atencao")

    def test_invalidos(self):
        for corpo in ({"configuracoes": {"limite_vpd": "abc"}}, {"configuracoes": {"limite_umidade": 150}},
                      {"usuario": {"email": "sem-arroba"}}, {"configuracoes": {"notif_vpd": "sim"}},
                      {"configuracoes": {"idioma": "xx"}},
                      {"configuracoes": {"limite_temperatura_dossel": 10, "limite_temperatura_dossel_min": 20}}):
            self.assertEqual(self.c.put("/api/configuracoes", json=corpo).status_code, 422, corpo)

    def test_resetar_exige_confirmacao(self):
        self.c.put("/api/configuracoes", json={"configuracoes": {"limite_vpd": 0.5, "notif_vpd": True}})
        self.assertEqual(self.c.post("/api/configuracoes/resetar", json={}).status_code, 400)
        r = self.c.post("/api/configuracoes/resetar", json={"confirmar": True}).json["configuracoes"]
        self.assertEqual(r["limite_vpd"], 2.2)
        self.assertFalse(r["notif_vpd"])

    def test_senha_nao_exposta(self):
        self.assertNotIn("senha", str(self.c.get("/api/configuracoes").json).lower())


class Alertas_Aplicacoes_Relatorio(Base):
    def test_alerta_resolvido_mantem_registro(self):
        a = self.c.get("/api/alertas?status=aberto").json["alertas"][0]
        r = self.c.put(f"/api/alertas/{a['id']}", json={"status": "resolvido"}).json
        self.assertEqual(r["status"], "resolvido")
        self.assertIsNotNone(r["data_resolucao"])
        self.assertEqual(self.c.put(f"/api/alertas/{a['id']}", json={"status": "x"}).status_code, 422)

    def test_aplicacao_cancelada_mantem_registro(self):
        r = self.c.post("/api/aplicacoes", json={"talhao_id": 1, "data_planejada": "2026-12-01",
                                                  "tipo_insumo": "Bioestimulante", "dose": 1.5, "unidade_dose": "L/ha"})
        self.assertEqual(r.status_code, 201)
        aid = r.json["id"]
        self.assertEqual(self.c.put(f"/api/aplicacoes/{aid}", json={"status": "cancelada"}).json["status"], "cancelada")
        self.assertIn(aid, [a["id"] for a in self.c.get("/api/aplicacoes?talhao_id=1").json])
        self.assertEqual(self.c.post("/api/aplicacoes", json={"talhao_id": 1, "status": "realizada"}).status_code, 422)
        self.assertEqual(self.c.post("/api/aplicacoes", json={"talhao_id": 999, "data_planejada": "2026-12-01"}).status_code, 404)

    def test_relatorio_medias_ignoram_null(self):
        # talhão novo: 2 leituras, uma sem dossel -> média do dossel usa só 1 valor (não vira zero)
        tid = self.c.post("/api/talhoes", json={"nome": "R", "area_hectares": 1}).json["id"]
        self.leitura(talhao_id=tid, data_hora="2026-02-01T10:00:00", temperatura_ar=20, temperatura_dossel=22)
        self.leitura(talhao_id=tid, data_hora="2026-02-01T12:00:00", temperatura_ar=30)
        r = self.c.get(f"/api/talhoes/{tid}/relatorio").json
        self.assertEqual(r["quantidade_leituras"], 2)
        self.assertEqual(r["media_temperatura_ar"], 25.0)
        self.assertEqual(r["media_temperatura_dossel"], 22.0)
        self.assertEqual(r["leituras_com_temperatura_dossel"], 1)

    def test_sensores_nao_aparecem_como_conectados(self):
        for s in self.c.get("/api/sensores").json:
            self.assertEqual(s["status"], "planejado")
            self.assertFalse(s["integrado"])


class Erros(Base):
    def test_json_ruim_e_rotas(self):
        self.assertEqual(self.c.post("/api/leituras", data="x", content_type="application/json").status_code, 400)
        self.assertEqual(self.c.get("/api/nada").status_code, 404)
        self.assertEqual(self.c.get("/api/talhoes/999").status_code, 404)
        self.assertEqual(self.c.patch("/api/talhoes").status_code, 405)

    def test_banco_indisponivel_erro_controlado(self):
        import sqlite3
        from unittest import mock
        with mock.patch("database._connect", side_effect=sqlite3.OperationalError("disk I/O error /secreto.db")):
            r = self.c.get("/api/talhoes")
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("secreto", r.get_data(as_text=True))

    def test_fk_ativas(self):
        from database import _connect
        c = _connect(self.app.config["DATABASE"])
        self.assertEqual(c.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        with self.assertRaises(Exception):
            c.execute("INSERT INTO leituras (talhao_id,data_hora,data_registro,origem_dado) VALUES (999,'2026-01-01 00:00:00','x','manual')")


class Paginas(Base):
    def test_paginas_renderizam(self):
        for p in ("/", "/historico", "/configuracoes"):
            r = self.c.get(p)
            self.assertEqual(r.status_code, 200, p)
        self.assertEqual(self.c.get("/historico.html").status_code, 302)
        for f in ("css/style_page_1.css", "img/talhao-ideal.png", "js/dashboard.js"):
            self.assertEqual(self.c.get("/static/" + f).status_code, 200, f)


class Login(unittest.TestCase):
    def setUp(self):
        app_mod._falhas.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(os.path.join(self.tmp.name, "t.db"))
        self.c = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def entrar(self, fid="FAZ-4817", senha=SENHA):
        return self.c.post("/api/login", json={"id_fazenda": fid, "senha": senha})

    def test_paginas_e_api_exigem_login(self):
        for rota in ("/", "/historico", "/configuracoes"):
            r = self.c.get(rota)
            self.assertEqual((r.status_code, r.headers["Location"]), (302, "/login"), rota)
        self.assertEqual(self.c.get("/api/talhoes").status_code, 401)
        self.assertEqual(self.c.post("/api/leituras", json={}).status_code, 401)
        self.assertEqual(self.c.get("/login").status_code, 200)
        self.assertEqual(self.c.get("/api/saude").status_code, 200)

    def test_login_correto_abre_sessao(self):
        r = self.entrar("faz-4817")                      # ID não diferencia maiúsculas
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["fazenda"], "Fazenda Santa Rita")
        self.assertEqual(self.c.get("/").status_code, 200)
        self.assertEqual(self.c.get("/api/talhoes").status_code, 200)
        self.assertEqual(self.c.get("/login").status_code, 302)

    def test_senha_ou_id_errados_mesma_mensagem(self):
        a, b = self.entrar(senha="errada"), self.entrar(fid="FAZ-0000")
        self.assertEqual((a.status_code, b.status_code), (401, 401))
        self.assertEqual(a.json, b.json)
        self.assertEqual(self.c.get("/api/talhoes").status_code, 401)

    def test_campos_vazios(self):
        self.assertEqual(self.entrar(fid="", senha="x").status_code, 400)
        self.assertEqual(self.entrar(senha="").status_code, 400)

    def test_bloqueio_apos_5_falhas(self):
        for _ in range(5):
            self.assertEqual(self.entrar(senha="errada").status_code, 401)
        self.assertEqual(self.entrar().status_code, 429)  # nem a senha certa entra durante o bloqueio

    def test_logout(self):
        self.entrar()
        self.assertEqual(self.c.post("/logout").status_code, 302)
        self.assertEqual(self.c.get("/api/talhoes").status_code, 401)

    def test_perfil_altera_so_o_nome(self):
        self.assertEqual(self.c.post("/api/perfil", json={"nome": "Y"}).status_code, 401)
        self.entrar()
        self.assertEqual(self.c.post("/api/perfil", json={"nome": "  "}).status_code, 422)
        r = self.c.post("/api/perfil", json={"nome": "  Ana   Paula ", "fazenda": "Hackeada"})
        self.assertEqual(r.json, {"fazenda": "Fazenda Santa Rita", "nome": "Ana Paula"})
        u = self.c.get("/api/configuracoes").json["usuario"]
        self.assertEqual((u["nome"], u["fazenda"]), ("Ana Paula", "Fazenda Santa Rita"))

    def test_senha_guardada_como_hash(self):
        import sqlite3
        h = sqlite3.connect(os.path.join(self.tmp.name, "t.db")).execute("SELECT senha_hash FROM usuarios").fetchone()[0]
        self.assertNotIn(SENHA, h)
        self.assertTrue(h.startswith(("scrypt:", "pbkdf2:")))

    def test_migra_banco_antigo_sem_fazenda_id(self):
        import sqlite3, database
        p = os.path.join(self.tmp.name, "antigo.db")
        c = sqlite3.connect(p)
        c.executescript(database.SCHEMA.replace("    fazenda_id TEXT,\n", ""))
        c.execute("INSERT INTO usuarios (nome,email,senha_hash,fazenda,data_cadastro) VALUES ('A','a@a.com','x','F','2026-01-01 00:00:00')")
        c.commit(); c.close()
        cli = create_app(p).test_client()
        self.assertEqual(cli.post("/api/login", json={"id_fazenda": "FAZ-4817", "senha": SENHA}).status_code, 200)


if __name__ == "__main__":
    unittest.main()

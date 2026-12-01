"""Validação de integridade e avaliação por limites configuráveis.

Duas camadas separadas (como pede o documento do projeto):

* validação de integridade  -> impede dados impossíveis (umidade 150 %, vento negativo...)
* avaliação / interpretação -> compara a leitura com os limites configurados pelo usuário.
  Os limites são parâmetros do projeto/usuário, NÃO recomendações agronômicas validadas.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Sao_Paulo")
FMT = "%Y-%m-%d %H:%M:%S"

ORIGENS = ("demonstracao", "manual", "sensor", "importacao")
CAMPOS_NUMERICOS = (
    "temperatura_ar", "temperatura_dossel", "umidade_relativa", "velocidade_vento",
    "radiacao_solar", "precipitacao", "vpd", "delta_ar_dossel", "fluorescencia_clorofila",
    "indice_espectral", "condutancia_estomatica", "umidade_solo", "nebulosidade",
    "area_estresse_termico_pct",
)
# (mínimo, máximo) fisicamente plausíveis; None = sem limite naquele lado.
FAIXAS = {
    "temperatura_ar": (-20, 60),
    "temperatura_dossel": (-20, 70),
    "umidade_relativa": (0, 100),
    "velocidade_vento": (0, 100),          # m/s
    "radiacao_solar": (0, 1600),           # W/m²
    "precipitacao": (0, 1000),             # mm
    "vpd": (0, 10),                        # kPa
    "delta_ar_dossel": (-30, 30),
    "fluorescencia_clorofila": (0, None),
    "indice_espectral": (-1, 1),
    "condutancia_estomatica": (0, 3),      # mol/m²/s
    "umidade_solo": (0, 100),
    "nebulosidade": (0, 100),
    "area_estresse_termico_pct": (0, 100),
}
NIVEIS_ESTRESSE_HIDRICO = ("baixo", "moderado", "alto")


def agora():
    """Hora local (naive) usada em todo o banco."""
    return datetime.now(TZ).replace(tzinfo=None, microsecond=0)


def fmt(dt):
    return dt.strftime(FMT)


def parse_datahora(valor):
    """Aceita 'AAAA-MM-DDTHH:MM[:SS]' ou com espaço. Retorna datetime naive ou None."""
    if not isinstance(valor, str):
        return None
    txt = valor.strip().replace("T", " ")
    for f in (FMT, "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(txt, f)
        except ValueError:
            pass
    return None


def parse_data(valor):
    if not isinstance(valor, str):
        return None
    try:
        return datetime.strptime(valor.strip(), "%Y-%m-%d")
    except ValueError:
        return None


def _num(v):
    """float ou levanta ValueError. bool e strings não numéricas são recusados."""
    if isinstance(v, bool):
        raise ValueError
    if isinstance(v, (int, float)):
        f = float(v)
    elif isinstance(v, str) and v.strip() != "":
        f = float(v.strip().replace(",", "."))
    else:
        raise ValueError
    if f != f or f in (float("inf"), float("-inf")):
        raise ValueError
    return f


# ----------------------------------------------------------------------------
# Validação de leitura
# ----------------------------------------------------------------------------
def validar_leitura(d, talhao):
    """Retorna (dados_limpos, erros). `talhao` é a linha do talhão já consultada."""
    erros = {}
    out = {}
    if not isinstance(d, dict):
        return None, {"corpo": "Envie um objeto JSON."}

    dh = parse_datahora(d.get("data_hora"))
    if dh is None:
        erros["data_hora"] = "Data/hora inválida. Use AAAA-MM-DDTHH:MM:SS."
    elif dh > agora() + timedelta(minutes=5):
        erros["data_hora"] = "A leitura não pode estar no futuro."
    else:
        out["data_hora"] = fmt(dh)

    for campo in CAMPOS_NUMERICOS:
        v = d.get(campo)
        if v is None or (isinstance(v, str) and v.strip() == ""):
            out[campo] = None          # ausente => NULL, nunca zero
            continue
        try:
            f = _num(v)
        except (ValueError, TypeError):
            erros[campo] = "Valor numérico inválido."
            continue
        lo, hi = FAIXAS[campo]
        if (lo is not None and f < lo) or (hi is not None and f > hi):
            faixa = f"{lo if lo is not None else '-∞'} a {hi if hi is not None else '∞'}"
            erros[campo] = f"Valor fora da faixa fisicamente plausível ({faixa})."
            continue
        out[campo] = f

    # delta = ar - dossel (mesma definição do documento). Calcula se possível.
    ar, dos, delta = out.get("temperatura_ar"), out.get("temperatura_dossel"), out.get("delta_ar_dossel")
    if ar is not None and dos is not None:
        calc = round(ar - dos, 2)
        if delta is None:
            out["delta_ar_dossel"] = calc
        elif abs(delta - calc) > 0.1 and "delta_ar_dossel" not in erros:
            erros["delta_ar_dossel"] = (
                f"Inconsistente com temperatura_ar - temperatura_dossel ({calc})."
            )

    origem = d.get("origem_dado", "manual")
    if origem not in ORIGENS:
        erros["origem_dado"] = f"Use um de: {', '.join(ORIGENS)}."
    out["origem_dado"] = origem

    eh = d.get("estresse_hidrico")
    if eh is not None and eh not in NIVEIS_ESTRESSE_HIDRICO:
        erros["estresse_hidrico"] = f"Use um de: {', '.join(NIVEIS_ESTRESSE_HIDRICO)}."
    out["estresse_hidrico"] = eh

    for campo in ("condicao_fisiologica", "observacao", "qualidade_dado"):
        v = d.get(campo)
        if v is not None and not isinstance(v, str):
            erros[campo] = "Deve ser texto."
        out[campo] = v.strip() if isinstance(v, str) and v.strip() else None

    if talhao is not None and talhao["status"] != "ativo" and origem != "importacao":
        erros["talhao_id"] = "Talhão inativo: só aceita leituras de importação histórica."
    return out, erros


# ----------------------------------------------------------------------------
# Avaliação por limites
# ----------------------------------------------------------------------------
def avaliar(leitura, lim):
    """Compara a leitura com os limites configurados.

    Retorna dict com status e motivos. Só avalia o que existe: campos NULL nunca viram
    zero nem geram interpretação.
      status: favoravel | atencao | desfavoravel | indeterminado
    """
    motivos = []

    def add(ind, tipo, rotulo, valor, limite, sentido, unid):
        motivos.append({
            "indicador": ind, "tipo": tipo, "rotulo": rotulo, "valor": valor,
            "limite": limite, "condicao": sentido, "unidade": unid,
            "descricao": f"{rotulo} {valor:g} {unid} {'acima' if sentido == 'max' else 'abaixo'} do limite configurado ({limite:g} {unid})",
        })

    def g(k):
        return leitura[k] if k in leitura.keys() else None

    def maior(ind, tipo, rot, unid, lk):
        v, l = g(ind), lim[lk]
        if v is not None and l is not None and v > l:
            add(ind, tipo, rot, v, l, "max", unid)

    def menor(ind, tipo, rot, unid, lk):
        v, l = g(ind), lim[lk]
        if v is not None and l is not None and v < l:
            add(ind, tipo, rot, v, l, "min", unid)

    maior("temperatura_ar", "meteorologico", "Temperatura do ar", "°C", "limite_temperatura_ar")
    menor("umidade_relativa", "meteorologico", "Umidade relativa", "%", "limite_umidade")
    maior("velocidade_vento", "meteorologico", "Velocidade do vento", "m/s", "limite_vento")
    maior("vpd", "meteorologico", "VPD", "kPa", "limite_vpd")
    menor("umidade_solo", "meteorologico", "Umidade do solo", "%", "limite_umidade_solo")
    maior("temperatura_dossel", "fisiologico", "Temperatura do dossel", "°C", "limite_temperatura_dossel")
    menor("temperatura_dossel", "fisiologico", "Temperatura do dossel", "°C", "limite_temperatura_dossel_min")
    menor("delta_ar_dossel", "fisiologico", "Delta ar–dossel", "°C", "limite_delta_ar_dossel")
    menor("condutancia_estomatica", "fisiologico", "Condutância estomática", "mol/m²/s", "limite_condutancia")

    met_ok = any(g(k) is not None for k in ("temperatura_ar", "umidade_relativa", "velocidade_vento", "vpd"))
    fis_ok = any(g(k) is not None for k in ("temperatura_dossel", "delta_ar_dossel", "condutancia_estomatica"))

    if motivos:
        status = "atencao" if len(motivos) == 1 else "desfavoravel"
    elif met_ok and fis_ok:
        status = "favoravel"
    else:
        # sem dados suficientes para concluir: nunca assume "favorável"
        status = "indeterminado"

    ausentes = []
    if not met_ok:
        ausentes.append("indicadores meteorológicos")
    if not fis_ok:
        ausentes.append("indicadores fisiológicos")
    return {
        "status": status,
        "motivos": motivos,
        "meteorologia_disponivel": met_ok,
        "fisiologia_disponivel": fis_ok,
        "dados_ausentes": ausentes,
        "tem_motivo_fisiologico": any(m["tipo"] == "fisiologico" for m in motivos),
        "tem_motivo_meteorologico": any(m["tipo"] == "meteorologico" for m in motivos),
    }


def vpd_status(vpd, lim):
    if vpd is None:
        return None
    return "acima do limite" if lim["limite_vpd"] is not None and vpd > lim["limite_vpd"] else "dentro do limite"


def fase_fenologica(estagio):
    """Rótulo da fase derivado do código do estádio (V5, R1...). None se não reconhecer."""
    if not estagio:
        return None
    e = estagio.strip().upper()
    if e[0] == "V" or e in ("VE", "VC"):
        return "Vegetativo"
    if e[0] == "R" and len(e) > 1 and e[1].isdigit():
        return {"1": "Floração", "2": "Floração", "3": "Formação de vagens", "4": "Formação de vagens",
                "5": "Enchimento de grãos", "6": "Enchimento de grãos"}.get(e[1], "Maturação")
    return None


def formatar_ha(v):
    return f"{v:.1f}".replace(".", ",") if v is not None else None

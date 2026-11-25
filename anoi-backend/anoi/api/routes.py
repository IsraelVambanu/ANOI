"""Rotas REST da API ANOI (prefixo /api/v1). Todas as respostas JSON usam o envelope {"dados": ..., "meta": {...}}."""
from __future__ import annotations

import time
from typing import Any, Optional

from flask import Blueprint, Response, current_app, jsonify, request

from ..domain import breakeven, report as report_mod, scoring
from ..services import FONTE_PAIS, FONTE_VOLUMES, AVISO_SATELITE, Service
from ..domain.units import mm3_year_to_mmscfd
from .errors import ApiError
from .params import (b_float, b_map, json_body, model_params, q_bool, q_choice, q_float, q_int)

bp = Blueprint("api", __name__)

LICENCAS = ("Dados EOG (Colorado School of Mines): CC BY-NC 4.0, uso não comercial com atribuição; uso comercial exige "
            "permissão (eog@mines.edu). Confirmar a licença dos ficheiros do Banco Mundial de 2026 e do GEM antes da fase comercial.")


def svc() -> Service:
    return current_app.extensions["anoi_service"]


def ok(dados: Any, **meta) -> Response:
    repo = current_app.extensions["anoi_repo"]
    base = {"versao_dados": repo.fingerprint}
    base.update(meta)
    return jsonify({"dados": dados, "meta": base})


def _fonte_locais(**extra) -> dict:
    return {"fonte": FONTE_VOLUMES, "unidade": "milhões de m³ por ano", "aviso": AVISO_SATELITE, **extra}


# ------------------------------------------------------------------ sistema
@bp.get("/")
def index():
    rotas = sorted({f"{'|'.join(sorted(r.methods - {'HEAD', 'OPTIONS'}))} {r.rule}" for r in current_app.url_map.iter_rules()
                    if r.rule.startswith("/api/v1")})
    return ok({"nome": "ANOI - Angola Opportunity Intelligence", "versao": current_app.extensions["anoi_version"],
               "rotas": rotas})


@bp.get("/health")
def health():
    """Liveness: o processo está vivo."""
    return jsonify({"estado": "ok", "uptime_s": round(time.time() - current_app.extensions["anoi_started"], 1)})


@bp.get("/ready")
def ready():
    """Readiness: os dados estão carregados."""
    repo = current_app.extensions["anoi_repo"]
    return jsonify({"estado": "pronto", "locais": len(repo.locations), "anos": [repo.years[0], repo.years[-1]],
                    "versao_dados": repo.fingerprint})


@bp.get("/meta")
def meta():
    repo = current_app.extensions["anoi_repo"]
    return ok({"versao_api": current_app.extensions["anoi_version"], "pais": "Angola",
               "anos": repo.years, "ano_mais_recente": repo.latest_year, "n_locais": len(repo.locations),
               "n_tochas": sum(len(l.flare_ids) for l in repo.locations.values()),
               "fontes_de_dados": [FONTE_VOLUMES, FONTE_PAIS], "licencas": LICENCAS,
               "parametros_modelo": {**breakeven.DEFAULTS, "henry_hub_2025_usd_mmbtu": svc().henry_hub,
                                     "nota_henry_hub": "preço de hub; não é o preço recebido por um produtor em Angola"},
               "pesos_iniciais": scoring.DEFAULT_WEIGHTS, "soma_pesos_iniciais": sum(scoring.DEFAULT_WEIGHTS.values()),
               "manifesto_dados": repo.manifest.get("saidas", {}), "gerado_em": repo.manifest.get("gerado_em")})


@bp.get("/sources")
def sources():
    return ok(current_app.extensions["anoi_repo"].sources, licencas=LICENCAS)


@bp.get("/checks")
def checks():
    """Confirmação dos números da proposta contra os ficheiros (vale o valor dos ficheiros)."""
    c = svc().checks()
    return ok(c, resumo={"confirmado": sum(x["estado"] == "confirmado" for x in c),
                         "diferente": sum(x["estado"] == "diferente" for x in c),
                         "informativo": sum(x["estado"] == "informativo" for x in c)})


# ---------------------------------------------------------------- país/locais
@bp.get("/country")
def country():
    return ok(svc().country(), fonte=FONTE_PAIS)


_ORDENS = {"volume": ("volume_mm3", True), "nome": ("nome", False), "variacao": ("variacao_anual", True),
           "participacao": ("participacao_nacional", True), "persistencia": ("persistencia_5a", True)}


@bp.get("/locations")
def locations():
    s = svc()
    settings = current_app.extensions["anoi_settings"]
    limite = q_int("limite", 50, 1, settings.max_page_size)
    desvio = q_int("desvio", 0, 0)
    min_mm3 = q_float("min_mm3", 0.0, 0.0)
    ordem = q_choice("ordem", tuple(_ORDENS), "volume")
    tipo = request.args.get("tipo")
    operador = request.args.get("operador")
    texto = (request.args.get("q") or "").strip().lower()
    so_activos = q_bool("so_com_queima", True)

    itens = [s.summary(l) for l in s.repo.locations.values()]
    if so_activos:
        itens = [i for i in itens if i["volume_mm3"] > 0]
    itens = [i for i in itens if i["volume_mm3"] >= min_mm3]
    if tipo:
        itens = [i for i in itens if i["tipo"].lower() == tipo.lower()]
    if operador:
        itens = [i for i in itens if operador.lower() in i["operador"].lower()]
    if texto:
        itens = [i for i in itens if texto in i["nome"].lower() or texto in i["slug"]]
    campo, desc = _ORDENS[ordem]
    com = sorted((i for i in itens if i[campo] is not None), key=lambda i: (i[campo], i["slug"]), reverse=desc)
    if desc:  # empates por slug em ordem crescente
        com.sort(key=lambda i: (-i[campo], i["slug"]))
    itens = com + sorted((i for i in itens if i[campo] is None), key=lambda i: i["slug"])
    total = len(itens)
    return ok(itens[desvio:desvio + limite], **_fonte_locais(total=total, limite=limite, desvio=desvio, ordem=ordem,
                                                             ano=s.repo.latest_year))


@bp.get("/locations/<slug>")
def location(slug: str):
    s = svc()
    return ok(s.detail(s.location(slug)), **_fonte_locais())


@bp.get("/locations/<slug>/series")
def location_series(slug: str):
    s = svc()
    return ok(s.series(s.location(slug)), **_fonte_locais())


@bp.get("/locations/<slug>/context")
def location_context(slug: str):
    s = svc()
    return ok(s.context(s.location(slug)), fonte="Conjunto curado de infraestruturas e blocos (cada registo traz fonte, data e estado)")


@bp.get("/locations/<slug>/score")
def location_score(slug: str):
    s = svc()
    return ok(s.score(s.location(slug), normalizar=q_bool("normalizar")))


@bp.get("/locations/<slug>/report")
def location_report(slug: str):
    """Ficha de oportunidade em json, markdown ou html. ?descarregar=true força o descarregamento do ficheiro."""
    s = svc()
    loc = s.location(slug)
    formato = q_choice("formato", ("json", "markdown", "html"), "json")
    par = model_params(request.args, from_body=False)
    ficha = s.report(loc, investimento=q_float("investimento", 100e6, 1.0), preco=q_float("preco", 2.0, 0.0),
                     fracao=q_float("fracao", 0.5, 0.0, 1.0), normalizar=q_bool("normalizar"), **par)
    if formato == "json":
        return ok(ficha)
    corpo = report_mod.to_html(ficha) if formato == "html" else report_mod.to_markdown(ficha)
    resp = Response(corpo, mimetype="text/html" if formato == "html" else "text/markdown")
    if q_bool("descarregar"):
        ext = "html" if formato == "html" else "md"
        resp.headers["Content-Disposition"] = f'attachment; filename="ficha_{slug}.{ext}"'
    return resp


@bp.get("/map/geojson")
def geojson():
    """Locais com queima num ano disponível, em GeoJSON (para folium, Leaflet, QGIS)."""
    s = svc()
    ano = q_int("ano", s.repo.latest_year, min(s.repo.years), max(s.repo.years))
    if ano not in s.repo.years:
        raise ApiError(f"Ano sem dados: {ano}. Anos disponíveis: {s.repo.years[0]}–{s.repo.years[-1]}.")
    min_mm3 = q_float("min_mm3", 0.0, 0.0)
    feats = []
    for l in s.repo.locations.values():
        i = s.summary(l)
        volume = l.series.get(ano, 0.0)
        total = s.repo.country_total_mm3(ano)
        if volume <= 0 or volume < min_mm3:
            continue
        i.update({"ano": ano, "volume_mm3": round(volume, 3),
                  "volume_mmscfd": round(mm3_year_to_mmscfd(volume), 3),
                  "participacao_nacional": round(100 * volume / total, 4) if total else None})
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [l.lon, l.lat]},
                      "properties": {k: i[k] for k in ("slug", "nome", "operador", "tipo", "localizacao", "ano",
                                                       "volume_mm3", "volume_mmscfd", "participacao_nacional",
                                                       "variacao_anual", "regime_eog")}})
    feats.sort(key=lambda f: -f["properties"]["volume_mm3"])
    return ok({"type": "FeatureCollection", "features": feats}, **_fonte_locais(n=len(feats), ano=ano))


# ---------------------------------------------------------------- priorização
def _prioritization(corpo: dict) -> Response:
    s = svc()
    pesos = b_map(corpo, "pesos")
    aval = b_map(corpo, "avaliacoes")
    normalizar = bool(corpo.get("normalizar", False))
    limite = corpo.get("limite")
    if limite is not None and (isinstance(limite, bool) or not isinstance(limite, int) or limite < 1):
        raise ApiError("'limite' deve ser um inteiro >= 1")
    min_mm3 = b_float(corpo, "min_mm3", 0.0)
    if aval is not None and not all(isinstance(v, dict) for v in aval.values()):
        raise ApiError("'avaliacoes' deve mapear slug -> {notas, confianca}")
    linhas = s.ranking(pesos, aval, min_mm3, normalizar, limite)
    pesos_usados, renorm = scoring.resolve_weights(pesos, normalizar)
    return ok(linhas, pesos={k: round(v, 2) for k, v in pesos_usados.items()}, soma_pesos=round(sum(pesos_usados.values()), 2),
              pesos_renormalizados=renorm, total=len(linhas), ano=s.repo.latest_year,
              aviso="Pontuação de triagem: não é probabilidade de sucesso nem recomendação de investimento.")


@bp.get("/prioritization")
def prioritization_get():
    corpo: dict = {"normalizar": q_bool("normalizar"), "min_mm3": q_float("min_mm3", 0.0, 0.0)}
    if request.args.get("limite"):
        corpo["limite"] = q_int("limite", None, 1)
    return _prioritization(corpo)


@bp.post("/prioritization")
def prioritization_post():
    return _prioritization(json_body())


# ------------------------------------------------------------ ponto de equilíbrio
def _src(from_body: bool) -> dict:
    return json_body() if from_body else {}


def _num(src: dict, nome: str, from_body: bool, default: Optional[float] = None,
         minimo: Optional[float] = None, maximo: Optional[float] = None, obrigatorio: bool = False) -> Optional[float]:
    v = b_float(src, nome, default) if from_body else q_float(nome, default, minimo, maximo)
    if obrigatorio and v is None:
        raise ApiError(f"Parâmetro '{nome}' em falta")
    if from_body and v is not None:
        if minimo is not None and v < minimo:
            raise ApiError(f"Parâmetro '{nome}' inválido: deve ser >= {minimo}")
        if maximo is not None and v > maximo:
            raise ApiError(f"Parâmetro '{nome}' inválido: deve ser <= {maximo}")
    return v


def _queima(src: dict, from_body: bool) -> float:
    """Volume queimado de referência: pelo 'local' (slug) ou explícito em 'queima_mmscfd' (por omissão Lombo East)."""
    explicito = _num(src, "queima_mmscfd", from_body, None, 0.0)
    if explicito is not None:
        return explicito
    slug = (src.get("local") if from_body else request.args.get("local")) or "lombo-east"
    s = svc()
    return s.indicators(s.location(str(slug)))["volume_mmscfd"]


@bp.route("/breakeven/volume", methods=["GET", "POST"])
def breakeven_volume():
    """Volume de equilíbrio (MMscf/d) para um investimento e um preço. ILUSTRATIVO."""
    fb = request.method == "POST"
    src = _src(fb)
    inv = _num(src, "investimento", fb, None, 1.0, obrigatorio=True)
    preco = _num(src, "preco", fb, None, 0.0, obrigatorio=True)
    res = breakeven.volume_result(inv, preco, _queima(src, fb), **model_params(src if fb else request.args, fb))
    return ok(res, rotulo="ILUSTRATIVO")


@bp.route("/breakeven/price", methods=["GET", "POST"])
def breakeven_price():
    """Preço de equilíbrio (US$/MMBtu) para um investimento e uma fração aproveitada. ILUSTRATIVO."""
    fb = request.method == "POST"
    src = _src(fb)
    inv = _num(src, "investimento", fb, None, 1.0, obrigatorio=True)
    fr = _num(src, "fracao", fb, None, 0.0, 1.0, obrigatorio=True)
    res = breakeven.price_result(inv, fr, _queima(src, fb), **model_params(src if fb else request.args, fb))
    return ok(res, rotulo="ILUSTRATIVO")


def _lista(nome: str, default: tuple, from_body: bool, src: dict, escala: float = 1.0) -> list[float]:
    if from_body:
        raw = src.get(nome)
        if raw is None:
            return [float(x) * escala for x in default]
        if not isinstance(raw, list) or not raw or len(raw) > 20 or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in raw):
            raise ApiError(f"'{nome}' deve ser uma lista de 1 a 20 números")
        return [float(x) * escala for x in raw]
    raw = request.args.get(nome)
    if not raw:
        return [float(x) * escala for x in default]
    try:
        vals = [float(x.replace(",", ".")) * escala for x in raw.split(";" if ";" in raw else ",")]
    except ValueError:
        raise ApiError(f"Parâmetro '{nome}' inválido: lista de números separados por ';'")
    if not 1 <= len(vals) <= 20:
        raise ApiError(f"Parâmetro '{nome}' inválido: 1 a 20 valores")
    return vals


@bp.route("/breakeven/grid", methods=["GET", "POST"])
def breakeven_grid():
    """Tabela da proposta: investimento × preço. `investimentos_musd` em milhões de US$. ILUSTRATIVO."""
    fb = request.method == "POST"
    src = _src(fb)
    invs = _lista("investimentos_musd", tuple(x / 1e6 for x in breakeven.DEFAULT_INVESTMENTS), fb, src, 1e6)
    precos = _lista("precos", breakeven.DEFAULT_PRICES, fb, src)
    queima = _queima(src, fb)
    if queima <= 0:
        raise ApiError("O local não tem volume queimado de referência")
    return ok(breakeven.grid(queima, invs, precos, **model_params(src if fb else request.args, fb)), rotulo="ILUSTRATIVO")


@bp.route("/breakeven/curves", methods=["GET", "POST"])
def breakeven_curves():
    """Dados do gráfico preço de equilíbrio vs fração aproveitada, com a linha de referência do Henry Hub. ILUSTRATIVO."""
    fb = request.method == "POST"
    src = _src(fb)
    invs = _lista("investimentos_musd", tuple(x / 1e6 for x in breakeven.DEFAULT_INVESTMENTS), fb, src, 1e6)
    fr = _lista("fracoes", breakeven.DEFAULT_FRACTIONS, fb, src)
    if any(not 0 < f <= 1 for f in fr):
        raise ApiError("'fracoes' devem estar em (0, 1]")
    queima = _queima(src, fb)
    if queima <= 0:
        raise ApiError("O local não tem volume queimado de referência")
    return ok(breakeven.curves(queima, invs, fr, svc().henry_hub, **model_params(src if fb else request.args, fb)),
              rotulo="ILUSTRATIVO")

"""Rotas REST da API ANOI (prefixo /api/v1). Todas as respostas JSON usam o envelope {"dados": ..., "meta": {...}}."""
from __future__ import annotations

import time
from typing import Any, Optional

from flask import Blueprint, Response, current_app, jsonify, request

from ..data.geo import ESTADO_DISPONIVEL, ESTADO_INVALIDO
from ..domain import breakeven, report as report_mod, scoring
from ..domain.geo import PRECISAO_CENTROIDE, PRECISAO_TOCHA
from ..services import FONTE_PAIS, FONTE_VOLUMES, AVISO_SATELITE, Service
from .errors import ApiError
from .params import (b_float, b_map, json_body, model_params, q_bool, q_choice, q_float, q_int)

bp = Blueprint("api", __name__)

LICENCAS = ("Dados EOG (Colorado School of Mines): CC BY-NC 4.0, uso não comercial com atribuição; uso comercial exige "
            "permissão (eog@mines.edu). Confirmar a licença dos ficheiros do Banco Mundial de 2026 e do GEM antes da fase comercial.")


UNIDADES_FOCOS = {
    "volume_mm3": "milhões de m³ por ano",
    "volume_mmscfd": "milhões de pés cúbicos padrão por dia (MMscf/d); = milhões de m³ × 35,315 ÷ 365",
    "participacao_nacional": "fração (0 a 1) da queima nacional do mesmo ano; o total vem da série do país do Banco Mundial",
    "variacao_anual": "fração face ao ano anterior (0,12 = +12 %); null se o ano anterior não existe ou foi zero",
    "lat_lon": "graus decimais, WGS 84 (EPSG:4326); a geometria GeoJSON usa [lon, lat]",
    "dispersao_max_km": "km em linha recta entre as duas tochas mais afastadas do local; null se há uma só tocha",
}

PRECISAO_FOCOS = {
    "campo": "properties.precisao_geografica",
    "tipos": {
        PRECISAO_TOCHA: "O local tem uma só tocha: o ponto é a coordenada de detecção por satélite dessa tocha (GFMR).",
        PRECISAO_CENTROIDE: "O local agrega várias tochas: o ponto é um centroide derivado (ponderado pelo volume do ano mais "
                            "recente, fixo entre anos) e não corresponde a nenhuma instalação. As coordenadas de cada tocha "
                            "vão em properties.tochas e a dispersão em properties.dispersao_max_km.",
    },
    "origem_coordenadas": "Ficheiro por tocha do Banco Mundial (GFMR). As coordenadas não mudam ao longo dos anos.",
    "limitacoes": [
        "Nenhuma coordenada é a posição levantada ou cadastral de uma instalação: são posições de detecção de tochas por satélite "
        "(ou derivadas delas).",
        "O ficheiro não indica a precisão posicional; trate-a como da ordem da resolução do sensor (centenas de metros) até "
        "confirmar na metodologia (fonte F07 do inventário).",
        "O ponto de um local com várias tochas pode estar entre tochas, e em plataformas offshore o ponto fica no mar.",
        "Não há atribuição de focos a províncias; os focos offshore não caem em nenhum polígono provincial.",
    ],
}

AVISOS_MAPA_FOCOS = [
    AVISO_SATELITE,
    "Só entram locais com queima (> 0) no ano pedido. Um ano sem queima num local não significa que o local deixou de existir.",
    "regime_eog só existe para o ano mais recente; vem a null nos restantes anos.",
    "operador, tipo e localizacao são os do ficheiro GFMR e não variam com o ano.",
]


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


def _fmt_anos(anos: list[int]) -> str:
    return f"{anos[0]}–{anos[-1]}" if anos == list(range(anos[0], anos[-1] + 1)) else ", ".join(map(str, anos))


def _ano_dos_focos() -> int:
    """`ano` do pedido, validado contra os anos que existem nos dados por tocha; por omissão o mais recente."""
    anos = current_app.extensions["anoi_repo"].location_years
    ano = q_int("ano")                       # 400 se não for inteiro
    if ano is None:
        return anos[-1]
    if ano not in anos:
        raise ApiError(f"Ano {ano} indisponível: os dados de focos cobrem {_fmt_anos(anos)}. "
                       f"Omita 'ano' para obter {anos[-1]}.",
                       details={"parametro": "ano", "valor": ano, "anos_disponiveis": anos, "ano_mais_recente": anos[-1]},
                       status=422, code="ano_indisponivel")
    return ano


@bp.get("/map/geojson")
def geojson():
    """Locais com queima no ano pedido (por omissão o mais recente), em GeoJSON (para o globo 3D, folium, Leaflet, QGIS)."""
    s = svc()
    repo = current_app.extensions["anoi_repo"]
    min_mm3 = q_float("min_mm3", 0.0, 0.0)
    ano = _ano_dos_focos()
    feats = s.map_features(ano, min_mm3)
    return ok({"type": "FeatureCollection", "features": feats},
              **_fonte_locais(n=len(feats), ano=ano, ano_mais_recente=repo.location_years[-1],
                              anos_disponiveis=repo.location_years, min_mm3=min_mm3, unidades=UNIDADES_FOCOS,
                              precisao_geografica=PRECISAO_FOCOS, avisos=AVISOS_MAPA_FOCOS, licenca=LICENCAS,
                              fonte_participacao_nacional=FONTE_PAIS))


def _provincias_info() -> dict:
    """Metadados da camada de províncias; com a camada indisponível, diz porquê."""
    repo = current_app.extensions["anoi_repo"]
    base = {"rota": "/api/v1/map/provinces", "geometria": "Polygon | MultiPolygon",
            "crs": "WGS 84 (EPSG:4326), coordenadas [lon, lat] em graus decimais"}
    camada = repo.provinces
    if camada is None:
        motivo = ("Os ficheiros de limites provinciais estão instalados mas são inválidos (ver os logs do servidor)."
                  if repo.provinces_state == ESTADO_INVALIDO else
                  "Os limites provinciais não estão instalados neste servidor (ver README, «Limites provinciais»).")
        return {**base, "disponivel": False, "estado": repo.provinces_state, "motivo": motivo}
    m = camada.meta
    oficial = m["oficial"]
    avisos = list(m.get("avisos") or [])
    avisos.append("Limites oficiais, na versão indicada em «fonte» e «ano_referencia»." if oficial else
                  "Limites NÃO oficiais, aproximados e (se «simplificado») generalizados, para visualização: não têm valor "
                  "legal ou administrativo e não servem para licenciamento, delimitação de blocos ou direitos.")
    avisos.append("A divisão administrativa de Angola mudou (a reorganização de 2024 passou as províncias de 18 para 21, "
                  "a confirmar): compare o ano de referência da fonte com a divisão em vigor.")
    avisos.append("Os focos não são atribuídos a províncias; esta camada é só de contexto visual.")
    campos = ("fonte", "url", "url_download", "licenca", "detalhe_licenca", "atribuicao", "oficial", "tipo_limites",
              "ano_referencia", "data_construcao", "data_acesso", "simplificado", "sha256_origem")
    return {**base, "disponivel": True, "estado": ESTADO_DISPONIVEL,
            "n_unidades": len(camada.collection["features"]), **{k: m[k] for k in campos if k in m},
            "versao_limites": camada.version, "avisos": avisos}


@bp.get("/map/provinces")
def provinces():
    """Limites provinciais de Angola em GeoJSON (Polygon/MultiPolygon), com `id` e `nome` em cada feature."""
    repo = current_app.extensions["anoi_repo"]
    info = _provincias_info()
    if not info["disponivel"]:
        raise ApiError(info["motivo"], details={"estado": info["estado"]}, status=503, code="limites_indisponiveis")
    info.pop("rota"), info.pop("disponivel"), info.pop("estado")
    return ok(repo.provinces.collection, camada="provincias", n=info.pop("n_unidades"), **info)


@bp.get("/map/meta")
def map_meta():
    """Anos, fontes, unidades e avisos de cada camada do mapa (para o front montar controlos e legendas)."""
    s = svc()
    repo = current_app.extensions["anoi_repo"]
    anos = repo.location_years
    focos = {
        "rota": "/api/v1/map/geojson", "geometria": "Point", "parametros": {"ano": anos, "min_mm3": "número >= 0"},
        "anos": anos, "ano_mais_recente": anos[-1], "ano_padrao": anos[-1],
        "focos_por_ano": [{"ano": a, "n_focos": n} for a, n in s.focos_por_ano().items()],
        "fonte": FONTE_VOLUMES, "fonte_participacao_nacional": FONTE_PAIS, "licenca": LICENCAS,
        "unidades": UNIDADES_FOCOS, "precisao_geografica": PRECISAO_FOCOS, "avisos": AVISOS_MAPA_FOCOS,
    }
    return ok({"pais": "Angola", "camadas": {"focos": focos, "provincias": _provincias_info()}})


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

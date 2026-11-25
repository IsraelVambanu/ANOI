"""Camada de serviço: junta o repositório de dados às regras do domínio. Sem dependência de Flask."""
from __future__ import annotations

from typing import Mapping, Optional

from .data.repository import Location, Repository
from .domain import breakeven, indicators as ind, report, scoring
from .domain.errors import DomainError
from .domain.geo import classify_precision, haversine_km, max_spread_km
from .domain.units import mm3_year_to_mmscfd

FONTE_VOLUMES = "Banco Mundial (GFMR) / Colorado School of Mines (EOG): Flare-Volume-Estimates-by-individual-Flare-Location-2012-2025"
FONTE_PAIS = "Banco Mundial (GFMR): Flare-volume-and-intensity-estimates-2012-2025"
AVISO_SATELITE = ("Estimativas por satélite (VIIRS), não são medições no activo; valores de edições anteriores "
                  "não são directamente comparáveis.")

# Valores citados na proposta ANOI, a confirmar nos dados (Passo 4 do guia).
# (id, descrição, valor na proposta, unidade, tolerância absoluta, função que calcula o valor nos dados)


class NotFound(LookupError):
    pass


class Service:
    def __init__(self, repo: Repository, henry_hub: float = 3.52):
        self.repo = repo
        self.henry_hub = henry_hub

    # ------------------------------------------------------------------ locais
    def location(self, slug: str) -> Location:
        loc = self.repo.get(slug)
        if loc is None:
            raise NotFound(f"Local {slug!r} não encontrado")
        return loc

    def indicators(self, loc: Location, ano_inicio_offset: int = 3, ano: Optional[int] = None) -> dict:
        ano = self.repo.latest_year if ano is None else ano
        ano_ini = ano - ano_inicio_offset
        v = loc.series.get(ano, 0.0)
        total = self.repo.country_total_mm3(ano)
        total_ini = self.repo.country_total_mm3(ano_ini)
        v_ini = loc.series.get(ano_ini)
        return {
            "ano": ano,
            "volume_mm3": round(v, 3),
            "volume_mmscfd": round(mm3_year_to_mmscfd(v), 3),
            "participacao_nacional": ind.share(v, total),
            "ano_inicio": ano_ini,
            "participacao_nacional_inicio": ind.share(v_ini, total_ini) if v_ini is not None else None,
            "variacao_anual": ind.yoy(loc.series, ano),
            "tendencia_3a": ind.trend(v_ini, v),
            "persistencia_5a": ind.persistence(loc.series, 5, ano),
            "anos_com_queima": sum(1 for x in loc.series.values() if x > 0),
            "nota_magnitude_auto": ind.auto_magnitude_note(loc.series, ano),
            "nota_persistencia_auto": ind.auto_persistence_note(loc.series, ano),
        }

    def summary(self, loc: Location, ano: Optional[int] = None) -> dict:
        i = self.indicators(loc, ano=ano)
        return {
            "slug": loc.slug, "nome": loc.nome, "operador": loc.operador, "tipo": loc.tipo,
            "localizacao": loc.localizacao, "nivel_queima": loc.nivel_queima, "lat": loc.lat, "lon": loc.lon,
            "n_tochas": len(loc.flare_ids), "regime_eog": loc.regime_eog,
            "ano": i["ano"], "volume_mm3": i["volume_mm3"], "volume_mmscfd": i["volume_mmscfd"],
            "participacao_nacional": _r(i["participacao_nacional"], 4), "variacao_anual": _r(i["variacao_anual"], 4),
            "persistencia_5a": i["persistencia_5a"],
        }

    # --------------------------------------------------------------------- mapa
    def map_feature(self, loc: Location, ano: int) -> dict:
        """Feature GeoJSON de um local para `ano`. A geometria é fixa entre anos (não salta ao mudar o ano).

        Com uma só tocha, o ponto é a coordenada de detecção dessa tocha. Com várias, é o centroide ponderado
        (pelo volume do ano mais recente) e fica identificado como tal, com a dispersão máxima entre tochas.
        """
        i = self.summary(loc, ano)
        precisao = classify_precision(len(loc.flares))
        dispersao = max_spread_km([(f.lat, f.lon) for f in loc.flares])
        if precisao == "tocha_unica":
            origem = "Banco Mundial (GFMR): coordenada de detecção por satélite da tocha; não é a posição levantada da instalação"
        else:
            origem = (f"Derivada: centroide das coordenadas GFMR de {len(loc.flares)} tochas, ponderado pelo volume de "
                      f"{self.repo.latest_year}; não corresponde a nenhuma instalação em concreto")
        props = {
            "slug": i["slug"], "nome": i["nome"], "lat": loc.lat, "lon": loc.lon, "ano": i["ano"],
            "volume_mm3": i["volume_mm3"], "volume_mmscfd": i["volume_mmscfd"],
            "participacao_nacional": i["participacao_nacional"], "variacao_anual": i["variacao_anual"],
            "operador": i["operador"], "tipo": i["tipo"], "localizacao": i["localizacao"],
            # o regime EOG só existe para o ano mais recente; não se atribui a anos anteriores
            "regime_eog": i["regime_eog"] if ano == self.repo.latest_year else None,
            "n_tochas": len(loc.flares), "precisao_geografica": precisao,
            "dispersao_max_km": None if dispersao is None else round(dispersao, 2),
            "origem_coordenadas": origem,
            "tochas": [{"flare_id": f.flare_id, "lat": f.lat, "lon": f.lon,
                        "volume_mm3": round(f.series.get(ano, 0.0), 3)} for f in loc.flares],
        }
        return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [loc.lon, loc.lat]}, "properties": props}

    def map_features(self, ano: int, min_mm3: float = 0.0) -> list[dict]:
        """Locais com queima em `ano` (volume > 0 e >= min_mm3), do maior para o menor."""
        feats = []
        for loc in self.repo.locations.values():
            f = self.map_feature(loc, ano)
            v = f["properties"]["volume_mm3"]            # já arredondado: mesmo critério do /map/geojson anterior
            if v <= 0 or v < min_mm3:
                continue
            feats.append(f)
        feats.sort(key=lambda f: (-f["properties"]["volume_mm3"], f["properties"]["slug"]))
        return feats

    def focos_por_ano(self) -> dict[int, int]:
        """Número de locais com queima (> 0) em cada ano com dados."""
        return {a: sum(1 for l in self.repo.locations.values() if l.series.get(a, 0.0) > 0)
                for a in self.repo.location_years}

    def detail(self, loc: Location) -> dict:
        d = self.summary(loc)
        i = self.indicators(loc)
        d["tochas"] = list(loc.flare_ids)
        d["indicadores"] = {k: (_r(v, 4) if isinstance(v, float) else v) for k, v in i.items()}
        d["meses_detectados"] = loc.meses_detectados
        d["meses_observaveis"] = loc.meses_observaveis
        return d

    def series(self, loc: Location) -> dict:
        total = {a: self.repo.country_total_mm3(a) for a in self.repo.years}
        pts = []
        for a in self.repo.years:
            v = loc.series.get(a, 0.0)
            pts.append({"ano": a, "volume_mm3": round(v, 3), "volume_mmscfd": round(mm3_year_to_mmscfd(v), 3),
                        "participacao_nacional": _r(ind.share(v, total[a]), 4)})
        return {"slug": loc.slug, "nome": loc.nome, "unidade_volume": "milhões de m³ por ano", "pontos": pts}

    def country(self) -> dict:
        ano = self.repo.latest_year
        c = self.repo.country_records()
        q = lambda y, col: self.repo.country_value(y, col)  # noqa: E731
        return {
            "pais": "Angola", "ano": ano, "serie": c,
            "variacao_queima": ind.trend(q(ano - 1, "queima_bcm"), q(ano, "queima_bcm")),
            "variacao_queima_bcm": _r((q(ano, "queima_bcm") or 0) - (q(ano - 1, "queima_bcm") or 0), 4),
            "variacao_intensidade": ind.trend(q(ano - 1, "intensidade_m3_bbl"), q(ano, "intensidade_m3_bbl")),
            "variacao_producao": ind.trend(q(ano - 1, "producao_kbbl_d"), q(ano, "producao_kbbl_d")),
            "unidades": {"queima_bcm": "mil milhões de m³", "intensidade_m3_bbl": "m³ por barril",
                         "producao_kbbl_d": "milhares de barris por dia"},
        }

    # ---------------------------------------------------------------- contexto
    def context(self, loc: Location) -> dict:
        itens = []
        for i in self.repo.infra:
            item = dict(i)
            dist = None
            if i.get("lat") is not None and i.get("lon") is not None:
                dist = round(haversine_km(loc.lat, loc.lon, i["lat"], i["lon"]), 1)
            item["distancia_linha_recta_km"] = dist
            lac = []
            if i.get("lat") is None or i.get("lon") is None:
                lac.append("coordenadas em falta")
            if not i.get("capacidade"):
                lac.append("capacidade em falta")
            if i.get("estado") != "verificado":
                lac.append(f"estado «{i.get('estado')}»: confirmar na fonte")
            item["lacunas"] = lac
            itens.append(item)
        itens.sort(key=lambda x: (x["distancia_linha_recta_km"] is None, x["distancia_linha_recta_km"] or 0))
        return {
            "local": {"slug": loc.slug, "nome": loc.nome, "lat": loc.lat, "lon": loc.lon, "operador": loc.operador},
            "infraestruturas": itens,
            "avisos": ["A distância é em linha recta e não representa um traçado de gasoduto.",
                       "Proximidade não prova capacidade, acesso nem viabilidade de ligação.",
                       "Bloco e operador do conjunto curado ainda não estão confirmados para este local."
                       if loc.slug == "lombo-east" else
                       "O operador vem do ficheiro GFMR; o bloco e os direitos sobre o gás não estão confirmados."],
        }

    # --------------------------------------------------------------- pontuação
    def evaluation_inputs(self, loc: Location, pedido: Optional[Mapping] = None) -> tuple[dict, dict, dict]:
        """Notas, campos de confiança e origens: automático -> equipa (curado) -> pedido."""
        ano = self.repo.latest_year
        notas = {
            "persistencia": float(ind.auto_persistence_note(loc.series, ano)),
            "magnitude": float(ind.auto_magnitude_note(loc.series, ano)),
            "producao": scoring.NEUTRAL_NOTE, "infra": scoring.NEUTRAL_NOTE, "economico": scoring.NEUTRAL_NOTE,
        }
        origens = {"persistencia": "automática", "magnitude": "automática",
                   "producao": "neutra (sem dados)", "infra": "neutra (sem dados)", "economico": "neutra (sem dados)"}
        operador_ok = bool(loc.operador) and loc.operador.upper() not in ("NA", "N/A", "NAN")
        campos = {"bloco_operador": 0.5 if operador_ok else 0.0, "destino": 0.0, "distancia": 0.0, "capacidade": 0.0,
                  "direitos": 0.0, "serie": ind.series_confidence(loc.series)}
        for k in campos:
            origens[f"conf:{k}"] = "automática" if k in ("bloco_operador", "serie") else "em falta"

        for fonte_nome, cfg in ((self.repo.evaluations.get(loc.slug, {}).get("origem", "equipa"),
                                 self.repo.evaluations.get(loc.slug)), ("pedido", pedido)):
            if not cfg:
                continue
            for k, v in scoring.validate_notes(cfg.get("notas", {})).items():
                notas[k], origens[k] = v, fonte_nome
            for k, v in scoring.validate_confidence(cfg.get("confianca", {})).items():
                campos[k], origens[f"conf:{k}"] = v, fonte_nome
        return notas, campos, origens

    def score(self, loc: Location, pesos: Optional[Mapping] = None, pedido: Optional[Mapping] = None,
              normalizar: bool = False) -> dict:
        notas, campos, origens = self.evaluation_inputs(loc, pedido)
        return scoring.score(notas, campos, pesos, origens, normalizar)

    def ranking(self, pesos: Optional[Mapping] = None, avaliacoes: Optional[Mapping] = None, min_mm3: float = 0.0,
                normalizar: bool = False, limite: Optional[int] = None) -> list[dict]:
        avaliacoes = avaliacoes or {}
        desconhecidos = set(avaliacoes) - set(self.repo.locations)
        if desconhecidos:
            raise DomainError(f"Locais desconhecidos em 'avaliacoes': {sorted(desconhecidos)}")
        linhas = []
        ano = self.repo.latest_year
        for loc in self.repo.locations.values():
            v = loc.series.get(ano, 0.0)
            if v <= 0 or v < min_mm3:
                continue
            s = self.score(loc, pesos, avaliacoes.get(loc.slug), normalizar)
            linhas.append({"slug": loc.slug, "nome": loc.nome, "operador": loc.operador, "ano": ano,
                           "volume_mm3": round(v, 3), "volume_mmscfd": round(mm3_year_to_mmscfd(v), 2),
                           "bruta": s["bruta"], "confianca": s["confianca"], "ajustada": s["ajustada"],
                           "ajustada_0_100": s["ajustada_0_100"],
                           "origens_notas": {c["criterio"]: c["origem"] for c in s["criterios"]}})
        linhas.sort(key=lambda r: (-r["ajustada"], -r["volume_mm3"], r["slug"]))
        for n, r in enumerate(linhas, 1):
            r["posicao"] = n
        return linhas[:limite] if limite else linhas

    # ------------------------------------------------------------------- ficha
    def report(self, loc: Location, investimento: float = 100e6, preco: float = 2.0, fracao: float = 0.5,
               pesos: Optional[Mapping] = None, pedido: Optional[Mapping] = None, normalizar: bool = False,
               **par) -> dict:
        i = self.indicators(loc)
        queima = i["volume_mmscfd"]
        cenario = {"parametros": {**breakeven.DEFAULTS, **par}}
        if queima > 0:
            cenario["volume"] = breakeven.volume_result(investimento, preco, queima, **par)
            cenario["preco"] = breakeven.price_result(investimento, fracao, queima, **par)
        textos = self.repo.texts.get(loc.slug) or self.repo.texts.get("default", {})
        ctx = self.context(loc)
        local = {**self.summary(loc), "meses_detectados": loc.meses_detectados, "meses_observaveis": loc.meses_observaveis}
        fontes = [FONTE_VOLUMES, FONTE_PAIS, "Conjunto curado de infraestruturas e blocos (ver fonte e estado de cada registo)",
                  AVISO_SATELITE]
        return report.build(local, i, self.score(loc, pesos, pedido, normalizar), ctx, cenario, textos, fontes,
                            self.repo.fingerprint)

    # ------------------------------------------------------------ verificações
    def checks(self) -> list[dict]:
        """Confronta os números citados na proposta com os ficheiros (Passo 4 do guia). Vale o valor dos ficheiros."""
        r = self.repo
        ano = r.latest_year
        lombo = r.get("lombo-east")
        cing = r.get("cinguvu")
        out: list[dict] = []

        def add(id_, desc, proposta, dados, unidade, tol, nota=None):
            ok = dados is not None and abs(dados - proposta) <= tol
            out.append({"id": id_, "descricao": desc, "valor_proposta": proposta,
                        "valor_dados": None if dados is None else round(dados, 3), "unidade": unidade,
                        "tolerancia": tol, "estado": "confirmado" if ok else "diferente",
                        "nota": nota if not ok or nota else None})

        if lombo:
            v = lombo.series.get(ano, 0.0)
            add("lombo_east_volume", f"Lombo East, {ano}: volume", 862, v, "milhões de m³", 5)
            add("lombo_east_mmscfd", f"Lombo East, {ano}: volume em MMscf/d", 83.4, mm3_year_to_mmscfd(v), "MMscf/d", 0.2)
            add("lombo_east_peso_final", f"Lombo East: peso na queima nacional em {ano}", 37,
                100 * (ind.share(v, r.country_total_mm3(ano)) or 0), "%", 1.0)
            v0 = lombo.series.get(ano - 3, 0.0)
            add("lombo_east_peso_inicial", f"Lombo East: peso na queima nacional em {ano - 3}", 6,
                100 * (ind.share(v0, r.country_total_mm3(ano - 3)) or 0), "%", 1.0)
            share_prev = 100 * (ind.share(lombo.series.get(ano - 1, 0.0), r.country_total_mm3(ano - 1)) or 0)
            out.append({"id": "lombo_east_pico", "descricao": f"Lombo East: peso em {ano - 1}", "valor_proposta": None,
                        "valor_dados": round(share_prev, 1), "unidade": "%", "tolerancia": None, "estado": "informativo",
                        "nota": f"O peso em {ano - 1} foi superior ao de {ano}: o máximo da série não é {ano}."})
        c = self.country()
        add("angola_variacao_queima", f"Angola {ano}: variação da queima", 12, 100 * c["variacao_queima"], "%", 1.0)
        add("angola_variacao_bcm", f"Angola {ano}: variação da queima em mil milhões de m³", 0.3, c["variacao_queima_bcm"], "bcm", 0.05)
        add("angola_variacao_producao", f"Angola {ano}: variação da produção de petróleo", -9, 100 * c["variacao_producao"], "%", 1.0)
        add("angola_intensidade", f"Angola {ano}: intensidade de queima", 6.2, r.country_value(ano, "intensidade_m3_bbl"), "m³/bbl", 0.05)
        add("angola_variacao_intensidade", f"Angola {ano}: variação da intensidade", 24, 100 * c["variacao_intensidade"], "%", 1.0)
        if cing:
            add("cinguvu_variacao", f"Cinguvu {ano}: variação da queima", 60,
                100 * (ind.yoy(cing.series, ano) or 0), "%", 2.0,
                "A proposta cita +60 % do relatório; o ficheiro dá um valor diferente. Corrigir o texto para o valor do ficheiro.")
            add("cinguvu_variacao_volume", f"Cinguvu {ano}: variação em mil milhões de m³", 0.1,
                (cing.series.get(ano, 0) - cing.series.get(ano - 1, 0)) / 1000, "bcm", 0.02)
        soma = sum(scoring.DEFAULT_WEIGHTS.values())
        out.append({"id": "pesos_somam_100", "descricao": "Soma dos pesos iniciais da matriz", "valor_proposta": 100,
                    "valor_dados": soma, "unidade": "pontos", "tolerancia": 0,
                    "estado": "confirmado" if soma == 100 else "diferente",
                    "nota": "Os pesos da proposta (20+25+10+20+15) somam 90, não 100. O backend usa-os tal como estão para "
                            "reproduzir 68 e 48; use normalizar=true para reescalar a 100." if soma != 100 else None})
        return out


def _r(v: Optional[float], n: int) -> Optional[float]:
    return None if v is None else round(v, n)

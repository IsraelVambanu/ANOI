"""Testes do suporte de dados ao mapa 3D: focos por ano, metadados das camadas e limites provinciais.

Os limites provinciais usados aqui são FIXTURES SINTÉTICAS (quadrados com nomes «Província de teste»): servem para testar o
carregamento, a validação e os endpoints, e não representam Angola. Os testes dos focos usam os dados reais.
"""
import contextlib
import copy
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from anoi.api import create_app
from anoi.config import Settings
from anoi.data.geo import (ESTADO_DISPONIVEL, ESTADO_INVALIDO, ESTADO_NAO_INSTALADO, GEOJSON_NAME, META_NAME, GeoDataError,
                           load_province_layer, validate_collection, validate_meta)
from anoi.data.repository import Repository
from anoi.domain.geo import PRECISAO_CENTROIDE, PRECISAO_TOCHA, classify_precision, haversine_km, max_spread_km

DATA = Path(__file__).resolve().parent.parent / "data"
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "fetch_provinces.py"


# ------------------------------------------------------------------ fixtures sintéticas
def _quadrado(lon0: float, lat0: float, d: float = 1.0) -> dict:
    anel = [[lon0, lat0], [lon0 + d, lat0], [lon0 + d, lat0 + d], [lon0, lat0 + d], [lon0, lat0]]
    return {"type": "Polygon", "coordinates": [anel]}


def colecao_teste() -> dict:
    letras = "ABC"
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "id": f"TESTE-{l}", "properties": {"id": f"TESTE-{l}", "nome": f"Província de teste {l}"},
         "geometry": _quadrado(13.0 + 2 * i, -10.0)} for i, l in enumerate(letras)]}


def meta_teste(oficial: bool = False) -> dict:
    return {"fonte": "FIXTURE DE TESTE (dados sintéticos; não são limites de Angola)", "url": "https://exemplo.invalid/teste",
            "licenca": "Sem licença: só para testes", "data_acesso": "2026-11-25", "oficial": oficial,
            "tipo_limites": "oficiais" if oficial else "aproximados e não oficiais", "simplificado": True,
            "ano_referencia": 2020, "atribuicao": "Teste"}


def app_com_geo(tmp: Path, colecao=None, meta=None, bruto_geojson=None, **kw):
    """Cópia dos dados reais para `tmp` (sem data/geo), mais os ficheiros de limites que o teste pedir."""
    dst = tmp / "data"
    shutil.copytree(DATA, dst, ignore=shutil.ignore_patterns("geo"))
    geo = dst / "geo"
    if colecao is not None or meta is not None or bruto_geojson is not None:
        geo.mkdir()
        if bruto_geojson is not None:
            (geo / GEOJSON_NAME).write_text(bruto_geojson, encoding="utf-8")
        elif colecao is not None:
            (geo / GEOJSON_NAME).write_text(json.dumps(colecao), encoding="utf-8")
        if meta is not None:
            (geo / META_NAME).write_text(json.dumps(meta), encoding="utf-8")
    return create_app(Settings(env="testing", data_dir=dst, log_level="CRITICAL", **kw)).test_client()


def csv_locais() -> pd.DataFrame:
    return pd.read_csv(DATA / "processed" / "angola_locais.csv", keep_default_na=False, na_values=[""])


# ------------------------------------------------------------------ focos por ano (dados reais)
class FocosPorAnoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(Settings(env="testing", data_dir=DATA, log_level="CRITICAL"))
        cls.c = cls.app.test_client()
        cls.repo: Repository = cls.app.extensions["anoi_repo"]
        cls.df = csv_locais()

    def feats(self, query="", status=200):
        r = self.c.get(f"/api/v1/map/geojson{query}")
        self.assertEqual(r.status_code, status, r.data[:300])
        return r.json

    def test_por_omissao_devolve_o_ano_mais_recente(self):
        j = self.feats()
        self.assertEqual(j["meta"]["ano"], self.repo.latest_year)
        self.assertEqual(j["meta"]["ano_mais_recente"], self.repo.latest_year)
        self.assertEqual(j["dados"], self.feats(f"?ano={self.repo.latest_year}")["dados"])
        self.assertTrue(all(f["properties"]["ano"] == self.repo.latest_year for f in j["dados"]["features"]))

    def test_filtro_por_ano_confere_com_o_csv(self):
        """Independente do serviço: soma por local e ano calculada directamente no CSV tratado."""
        for ano in (2012, 2018, 2022, 2025):
            esperado = self.df[self.df.ano == ano].groupby("slug").volume_mm3.sum()
            esperado = esperado[esperado > 0]
            j = self.feats(f"?ano={ano}")
            obtido = {f["properties"]["slug"]: f["properties"]["volume_mm3"] for f in j["dados"]["features"]}
            self.assertEqual(set(obtido), set(esperado.index), ano)
            for slug, v in esperado.items():
                self.assertAlmostEqual(obtido[slug], v, delta=0.001, msg=f"{slug} {ano}")
            self.assertEqual(j["meta"]["n"], len(esperado))

    def test_so_ha_focos_com_queima_no_ano(self):
        for ano in self.repo.location_years:
            for f in self.feats(f"?ano={ano}")["dados"]["features"]:
                self.assertGreater(f["properties"]["volume_mm3"], 0)
                self.assertEqual(f["properties"]["ano"], ano)

    def test_soma_dos_focos_igual_ao_total_nacional_em_cada_ano(self):
        for ano in self.repo.location_years:
            soma = sum(f["properties"]["volume_mm3"] for f in self.feats(f"?ano={ano}")["dados"]["features"])
            self.assertAlmostEqual(soma, self.repo.country_total_mm3(ano), delta=0.5, msg=str(ano))

    def test_ordenacao_por_volume_decrescente(self):
        vols = [f["properties"]["volume_mm3"] for f in self.feats("?ano=2020")["dados"]["features"]]
        self.assertEqual(vols, sorted(vols, reverse=True))

    def test_participacao_e_variacao_dependem_do_ano(self):
        def lombo(ano):
            return next(f["properties"] for f in self.feats(f"?ano={ano}")["dados"]["features"] if f["properties"]["slug"] == "lombo-east")
        self.assertAlmostEqual(lombo(2022)["participacao_nacional"], 0.064, delta=0.002)     # README: 6,4 % em 2022
        self.assertAlmostEqual(lombo(2025)["participacao_nacional"], 0.368, delta=0.002)     # README: 36,8 % em 2025
        self.assertAlmostEqual(lombo(2025)["volume_mmscfd"], 83.4, delta=0.1)
        self.assertIsNotNone(lombo(2022)["variacao_anual"])

    def test_primeiro_ano_nao_tem_variacao_anual(self):
        primeiro = self.repo.location_years[0]
        self.assertTrue(all(f["properties"]["variacao_anual"] is None for f in self.feats(f"?ano={primeiro}")["dados"]["features"]))

    def test_campos_pedidos_presentes(self):
        pedidos = {"slug", "nome", "lat", "lon", "volume_mm3", "volume_mmscfd", "participacao_nacional", "variacao_anual",
                   "operador", "tipo", "localizacao", "ano"}
        for f in self.feats("?ano=2024")["dados"]["features"]:
            self.assertLessEqual(pedidos, set(f["properties"]))
            self.assertEqual(f["properties"]["lon"], f["geometry"]["coordinates"][0])
            self.assertEqual(f["properties"]["lat"], f["geometry"]["coordinates"][1])

    def test_propriedades_anteriores_mantidas(self):
        antigas = {"slug", "nome", "operador", "tipo", "localizacao", "ano", "volume_mm3", "volume_mmscfd",
                   "participacao_nacional", "variacao_anual", "regime_eog"}
        f = self.feats()["dados"]["features"][0]
        self.assertLessEqual(antigas, set(f["properties"]))
        self.assertEqual(f["properties"]["slug"], "lombo-east")
        self.assertEqual(self.feats()["meta"]["unidade"], "milhões de m³ por ano")

    def test_regime_eog_so_no_ano_mais_recente(self):
        self.assertTrue(any(f["properties"]["regime_eog"] for f in self.feats()["dados"]["features"]))
        self.assertTrue(all(f["properties"]["regime_eog"] is None for f in self.feats("?ano=2015")["dados"]["features"]))

    def test_min_mm3_combina_com_ano(self):
        j = self.feats("?ano=2016&min_mm3=100")
        self.assertTrue(j["dados"]["features"])
        self.assertTrue(all(f["properties"]["volume_mm3"] >= 100 for f in j["dados"]["features"]))
        self.assertLess(j["meta"]["n"], self.feats("?ano=2016")["meta"]["n"])
        self.feats("?min_mm3=-1", 400)

    # ---- validação do ano
    def test_ano_indisponivel_devolve_422_com_os_anos_disponiveis(self):
        for ano in (2026, self.repo.latest_year + 1, 2011, 0, -5):
            r = self.c.get(f"/api/v1/map/geojson?ano={ano}")
            self.assertEqual(r.status_code, 422, ano)
            e = r.json["erro"]
            self.assertEqual(e["codigo"], "ano_indisponivel")
            self.assertIn(str(ano), e["mensagem"])
            self.assertIn("2012–2025", e["mensagem"])
            self.assertEqual(e["detalhes"]["anos_disponiveis"], self.repo.location_years)
            self.assertEqual(e["detalhes"]["ano_mais_recente"], self.repo.latest_year)
            self.assertTrue(e["pedido_id"])

    def test_ano_mal_formado_devolve_400(self):
        for ano in ("abc", "2025.5", "20x5"):
            r = self.c.get(f"/api/v1/map/geojson?ano={ano}")
            self.assertEqual(r.status_code, 400, ano)
            self.assertEqual(r.json["erro"]["detalhes"]["parametro"], "ano")

    def test_ano_vazio_usa_o_padrao(self):
        self.assertEqual(self.feats("?ano=")["meta"]["ano"], self.repo.latest_year)

    def test_2026_nao_esta_nos_anos_disponiveis(self):
        self.assertNotIn(2026, self.feats()["meta"]["anos_disponiveis"])

    # ---- precisão geográfica
    def test_local_com_uma_tocha(self):
        p = next(f["properties"] for f in self.feats()["dados"]["features"] if f["properties"]["slug"] == "lombo-east")
        self.assertEqual(p["n_tochas"], 1)
        self.assertEqual(p["precisao_geografica"], PRECISAO_TOCHA)
        self.assertIsNone(p["dispersao_max_km"])
        self.assertIn("GFMR", p["origem_coordenadas"])
        self.assertEqual(len(p["tochas"]), 1)

    def test_local_com_varias_tochas_e_centroide_identificado(self):
        multi = [f for f in self.feats("?ano=2022")["dados"]["features"] if f["properties"]["n_tochas"] > 1]
        self.assertTrue(multi)
        for f in multi:
            p = f["properties"]
            self.assertEqual(p["precisao_geografica"], PRECISAO_CENTROIDE)
            self.assertGreater(p["dispersao_max_km"], 0)
            self.assertIn("centroide", p["origem_coordenadas"].lower())
            self.assertEqual(len(p["tochas"]), p["n_tochas"])

    def test_coordenadas_vem_do_csv_e_nao_sao_inventadas(self):
        por_tocha = self.df.drop_duplicates("flare_id").set_index("flare_id")[["lat", "lon"]]
        for ano in (2012, 2025):
            for f in self.feats(f"?ano={ano}")["dados"]["features"]:
                p, (lon, lat) = f["properties"], f["geometry"]["coordinates"]
                for t in p["tochas"]:
                    self.assertAlmostEqual(t["lat"], por_tocha.loc[t["flare_id"], "lat"], places=6)
                    self.assertAlmostEqual(t["lon"], por_tocha.loc[t["flare_id"], "lon"], places=6)
                lats, lons = [t["lat"] for t in p["tochas"]], [t["lon"] for t in p["tochas"]]
                self.assertTrue(min(lats) - 1e-6 <= lat <= max(lats) + 1e-6, p["slug"])
                self.assertTrue(min(lons) - 1e-6 <= lon <= max(lons) + 1e-6, p["slug"])
                if p["n_tochas"] == 1:
                    self.assertEqual((lat, lon), (p["tochas"][0]["lat"], p["tochas"][0]["lon"]))
                self.assertTrue(8 <= lon <= 26 and -20 <= lat <= -3, p["slug"])        # envelope largo de Angola

    def test_geometria_fixa_entre_anos(self):
        def pos(ano):
            return {f["properties"]["slug"]: f["geometry"]["coordinates"] for f in self.feats(f"?ano={ano}")["dados"]["features"]}
        a, b = pos(2014), pos(2025)
        comuns = set(a) & set(b)
        self.assertGreater(len(comuns), 20)
        self.assertTrue(all(a[s] == b[s] for s in comuns))

    def test_volumes_das_tochas_somam_o_volume_do_local(self):
        for f in self.feats("?ano=2023")["dados"]["features"]:
            p = f["properties"]
            self.assertAlmostEqual(sum(t["volume_mm3"] for t in p["tochas"]), p["volume_mm3"], delta=0.01 * p["n_tochas"])

    def test_meta_do_geojson_traz_fonte_unidades_e_limitacoes(self):
        m = self.feats("?ano=2020")["meta"]
        for k in ("fonte", "unidades", "precisao_geografica", "avisos", "licenca", "anos_disponiveis", "versao_dados"):
            self.assertIn(k, m)
        self.assertIn(PRECISAO_CENTROIDE, m["precisao_geografica"]["tipos"])
        self.assertTrue(any("posição levantada" in x for x in m["precisao_geografica"]["limitacoes"]))


# ------------------------------------------------------------------ metadados do mapa
class MetaMapaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = create_app(Settings(env="testing", data_dir=DATA, log_level="CRITICAL")).test_client()
        cls.df = csv_locais()

    def test_anos_e_ano_mais_recente_vem_da_base(self):
        r = self.c.get("/api/v1/map/meta")
        self.assertEqual(r.status_code, 200)
        focos = r.json["dados"]["camadas"]["focos"]
        self.assertEqual(focos["anos"], sorted(int(a) for a in self.df.ano.unique()))
        self.assertEqual(focos["ano_mais_recente"], int(self.df.ano.max()))
        self.assertEqual(focos["ano_padrao"], focos["ano_mais_recente"])
        self.assertNotIn(2026, focos["anos"])
        self.assertNotIn(2026, [x["ano"] for x in focos["focos_por_ano"]])

    def test_focos_por_ano_confere_com_o_csv(self):
        focos = self.c.get("/api/v1/map/meta").json["dados"]["camadas"]["focos"]
        for item in focos["focos_por_ano"]:
            n = int((self.df[self.df.ano == item["ano"]].groupby("slug").volume_mm3.sum() > 0).sum())
            self.assertEqual(item["n_focos"], n, item["ano"])

    def test_fonte_unidades_e_avisos_por_camada(self):
        c = self.c.get("/api/v1/map/meta").json["dados"]["camadas"]
        f = c["focos"]
        self.assertIn("Banco Mundial", f["fonte"])
        self.assertIn("CC BY-NC", f["licenca"])
        self.assertEqual(f["unidades"]["volume_mm3"], "milhões de m³ por ano")
        self.assertIn("MMscf/d", f["unidades"]["volume_mmscfd"])
        self.assertTrue(f["avisos"] and f["precisao_geografica"]["limitacoes"])
        self.assertIn("provincias", c)
        self.assertEqual(c["provincias"]["rota"], "/api/v1/map/provinces")
        self.assertIn("disponivel", c["provincias"])

    def test_meta_existente_continua_igual(self):
        m = self.c.get("/api/v1/meta").json["dados"]
        self.assertEqual(m["ano_mais_recente"], 2025)
        self.assertEqual(m["anos"], list(range(2012, 2026)))

    def test_rota_listada_no_indice(self):
        rotas = self.c.get("/api/v1/").json["dados"]["rotas"]
        for r in ("GET /api/v1/map/geojson", "GET /api/v1/map/meta", "GET /api/v1/map/provinces"):
            self.assertIn(r, rotas)


# ------------------------------------------------------------------ limites provinciais
class ProvinciasTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_sem_ficheiros_devolve_503_e_nao_afecta_os_focos(self):
        c = app_com_geo(self.tmp)
        r = c.get("/api/v1/map/provinces")
        self.assertEqual(r.status_code, 503)
        e = r.json["erro"]
        self.assertEqual(e["codigo"], "limites_indisponiveis")
        self.assertEqual(e["detalhes"]["estado"], ESTADO_NAO_INSTALADO)
        self.assertEqual(c.get("/api/v1/map/geojson").status_code, 200)
        prov = c.get("/api/v1/map/meta").json["dados"]["camadas"]["provincias"]
        self.assertFalse(prov["disponivel"])
        self.assertEqual(prov["estado"], ESTADO_NAO_INSTALADO)

    def test_geojson_provincial_com_nomes_ids_fonte_e_licenca(self):
        c = app_com_geo(self.tmp, colecao_teste(), meta_teste())
        r = c.get("/api/v1/map/provinces")
        self.assertEqual(r.status_code, 200, r.data[:300])
        fc, meta = r.json["dados"], r.json["meta"]
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual([f["properties"]["nome"] for f in fc["features"]],
                         ["Província de teste A", "Província de teste B", "Província de teste C"])
        self.assertEqual([f["properties"]["id"] for f in fc["features"]], ["TESTE-A", "TESTE-B", "TESTE-C"])
        self.assertTrue(all(f["geometry"]["type"] == "Polygon" for f in fc["features"]))
        self.assertEqual(fc["features"][0]["geometry"], colecao_teste()["features"][0]["geometry"])      # sem alterar geometrias
        self.assertEqual(meta["n"], 3)
        self.assertEqual(meta["camada"], "provincias")
        self.assertIn("FIXTURE DE TESTE", meta["fonte"])
        self.assertEqual(meta["licenca"], "Sem licença: só para testes")
        self.assertIs(meta["oficial"], False)
        self.assertIn("WGS 84", meta["crs"])
        self.assertTrue(meta["versao_limites"])
        self.assertTrue(any("NÃO oficiais" in a for a in meta["avisos"]))
        self.assertTrue(any("18 para 21" in a for a in meta["avisos"]))

    def test_limites_oficiais_nao_levam_o_aviso_de_nao_oficial(self):
        c = app_com_geo(self.tmp, colecao_teste(), meta_teste(oficial=True))
        avisos = c.get("/api/v1/map/provinces").json["meta"]["avisos"]
        self.assertFalse(any("NÃO oficiais" in a for a in avisos))
        self.assertTrue(any("oficiais" in a for a in avisos))

    def test_meta_do_mapa_descreve_a_camada_provincial(self):
        c = app_com_geo(self.tmp, colecao_teste(), meta_teste())
        prov = c.get("/api/v1/map/meta").json["dados"]["camadas"]["provincias"]
        self.assertTrue(prov["disponivel"])
        self.assertEqual(prov["estado"], ESTADO_DISPONIVEL)
        self.assertEqual(prov["n_unidades"], 3)
        self.assertEqual(prov["licenca"], "Sem licença: só para testes")
        self.assertTrue(prov["avisos"])

    def test_adicionar_limites_nao_altera_os_focos(self):
        sem = app_com_geo(self.tmp / "sem")
        com = app_com_geo(self.tmp / "com", colecao_teste(), meta_teste())
        for q in ("", "?ano=2012", "?ano=2019&min_mm3=50"):
            a, b = sem.get(f"/api/v1/map/geojson{q}").json, com.get(f"/api/v1/map/geojson{q}").json
            self.assertEqual(a["dados"], b["dados"], q)
            self.assertEqual(a["meta"]["versao_dados"], b["meta"]["versao_dados"])      # fingerprint dos dados não muda
        self.assertEqual(sem.get("/api/v1/locations?limite=200").json, com.get("/api/v1/locations?limite=200").json)

    def test_cache_com_etag(self):
        c = app_com_geo(self.tmp, colecao_teste(), meta_teste())
        r = c.get("/api/v1/map/provinces")
        self.assertIn("max-age", r.headers["Cache-Control"])
        self.assertEqual(c.get("/api/v1/map/provinces", headers={"If-None-Match": r.headers["ETag"]}).status_code, 304)

    def test_chave_de_api_tambem_protege_as_novas_rotas(self):
        c = app_com_geo(self.tmp, colecao_teste(), meta_teste(), api_key="segredo")
        for u in ("/api/v1/map/provinces", "/api/v1/map/meta", "/api/v1/map/geojson"):
            self.assertEqual(c.get(u).status_code, 401, u)
            self.assertEqual(c.get(u, headers={"X-API-Key": "segredo"}).status_code, 200, u)

    def test_ficheiros_invalidos_desactivam_so_a_camada(self):
        def mau(f):
            fc = colecao_teste()
            f(fc)
            return fc
        casos = {
            "ponto em vez de polígono": mau(lambda fc: fc["features"][0].update(geometry={"type": "Point", "coordinates": [13, -10]})),
            "anel por fechar": mau(lambda fc: fc["features"][0]["geometry"]["coordinates"][0].pop()),
            "lat e lon trocados": mau(lambda fc: fc["features"][0].update(
                geometry={"type": "Polygon", "coordinates": [[[-10, 13], [-10, 14], [-9, 14], [-9, 13], [-10, 13]]]})),
            "id repetido": mau(lambda fc: fc["features"][1]["properties"].update(id="TESTE-A")),
            "sem nome": mau(lambda fc: fc["features"][0]["properties"].pop("nome")),
            "sem features": {"type": "FeatureCollection", "features": []},
        }
        for nome, fc in casos.items():
            with self.subTest(nome):
                sub = self.tmp / nome.replace(" ", "_")
                c = app_com_geo(sub, fc, meta_teste())
                r = c.get("/api/v1/map/provinces")
                self.assertEqual(r.status_code, 503)
                self.assertEqual(r.json["erro"]["detalhes"]["estado"], ESTADO_INVALIDO)
                self.assertNotIn("Província de teste", r.get_data(as_text=True))      # nada do ficheiro inválido vaza
                self.assertEqual(c.get("/api/v1/map/geojson").status_code, 200)

    def test_metadados_incompletos_ou_json_invalido(self):
        sem_licenca = {k: v for k, v in meta_teste().items() if k != "licenca"}
        oficial_texto = {**meta_teste(), "oficial": "sim"}
        for nome, kw in {"sem licença": dict(colecao=colecao_teste(), meta=sem_licenca),
                         "oficial não booleano": dict(colecao=colecao_teste(), meta=oficial_texto),
                         "só o geojson": dict(colecao=colecao_teste()),
                         "só os metadados": dict(meta=meta_teste()),
                         "JSON inválido": dict(bruto_geojson="{não é json", meta=meta_teste())}.items():
            with self.subTest(nome):
                c = app_com_geo(self.tmp / nome.replace(" ", "_"), **kw)
                r = c.get("/api/v1/map/provinces")
                self.assertEqual(r.status_code, 503)
                self.assertEqual(r.json["erro"]["detalhes"]["estado"], ESTADO_INVALIDO)
                self.assertFalse(c.get("/api/v1/map/meta").json["dados"]["camadas"]["provincias"]["disponivel"])


# ------------------------------------------------------------------ validação (unidade)
class ValidacaoGeoTest(unittest.TestCase):
    def test_colecao_valida(self):
        validate_collection(colecao_teste())

    def test_multipolygon_valido_e_invalido(self):
        fc = colecao_teste()
        q = _quadrado(15, -12)["coordinates"]
        fc["features"][0]["geometry"] = {"type": "MultiPolygon", "coordinates": [q, _quadrado(17, -12)["coordinates"]]}
        validate_collection(fc)
        fc["features"][0]["geometry"] = {"type": "MultiPolygon", "coordinates": []}
        with self.assertRaises(GeoDataError):
            validate_collection(fc)

    def test_rejeita_posicoes_nao_numericas_ou_infinitas(self):
        for pos in (["a", -10], [float("nan"), -10], [True, -10], [13]):
            fc = colecao_teste()
            fc["features"][0]["geometry"]["coordinates"][0][1] = pos
            with self.assertRaises(GeoDataError, msg=str(pos)):
                validate_collection(fc)

    def test_rejeita_poligono_de_outro_pais(self):
        fc = colecao_teste()
        fc["features"][0]["geometry"] = _quadrado(-9.0, 38.0)          # Portugal
        with self.assertRaises(GeoDataError):
            validate_collection(fc)

    def test_metadados_obrigatorios(self):
        validate_meta(meta_teste())
        for k in ("fonte", "url", "licenca", "data_acesso", "oficial", "tipo_limites"):
            m = meta_teste()
            del m[k]
            with self.assertRaises(GeoDataError, msg=k):
                validate_meta(m)

    def test_load_province_layer_estados(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(load_province_layer(d), (None, ESTADO_NAO_INSTALADO))
            (d / GEOJSON_NAME).write_text(json.dumps(colecao_teste()), encoding="utf-8")
            (d / META_NAME).write_text(json.dumps(meta_teste()), encoding="utf-8")
            camada, estado = load_province_layer(d)
            self.assertEqual(estado, ESTADO_DISPONIVEL)
            self.assertEqual(len(camada.collection["features"]), 3)
            self.assertEqual(camada.version, load_province_layer(d)[0].version)       # versão estável

    def test_helpers_de_precisao(self):
        self.assertEqual(classify_precision(1), PRECISAO_TOCHA)
        self.assertEqual(classify_precision(3), PRECISAO_CENTROIDE)
        self.assertIsNone(max_spread_km([(-6.0, 12.0)]))
        self.assertAlmostEqual(max_spread_km([(-6.0, 12.0), (-6.0, 12.1), (-6.0, 12.05)]), haversine_km(-6.0, 12.0, -6.0, 12.1), places=6)

    def test_repositorio_expoe_anos_e_tochas(self):
        repo = Repository.load(DATA)
        self.assertEqual(repo.location_years, list(range(2012, 2026)))
        self.assertEqual(sum(len(l.flares) for l in repo.locations.values()), 75)
        self.assertTrue(all(tuple(f.flare_id for f in l.flares) == l.flare_ids for l in repo.locations.values()))


# ------------------------------------------------------------------ script de instalação (offline)
def _carregar_script():
    spec = importlib.util.spec_from_file_location("fetch_provinces", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _formato_geoboundaries() -> dict:
    """Dados SINTÉTICOS com a forma das propriedades do geoBoundaries (shapeName/shapeISO/shapeID)."""
    feats = []
    for i, nome in enumerate(["Zeta teste", "Alfa teste"]):
        g = _quadrado(13.123456789 + 2 * i, -10.987654321)
        feats.append({"type": "Feature", "properties": {"shapeName": nome, "shapeISO": f"AO-T{'AB'[i]}", "shapeID": f"TESTE-ADM1-{i}",
                                                        "shapeGroup": "AGO", "shapeType": "ADM1"}, "geometry": g})
    return {"type": "FeatureCollection", "features": feats}


class ScriptInstalacaoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fp = _carregar_script()

    def run_main(self, *args):
        """Corre o main do script sem poluir a saída dos testes."""
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.fp.main(list(args))

    def test_normaliza_propriedades_ordena_e_arredonda(self):
        fc = self.fp.normalizar_colecao(_formato_geoboundaries())
        self.assertEqual([f["properties"]["nome"] for f in fc["features"]], ["Alfa teste", "Zeta teste"])
        p = fc["features"][0]["properties"]
        self.assertEqual(p["id"], "AO-TB")
        self.assertEqual(p["id_fonte"], "TESTE-ADM1-1")
        self.assertEqual(p["iso_3166_2"], "AO-TB")
        self.assertEqual(fc["features"][0]["id"], "AO-TB")
        self.assertEqual(fc["features"][1]["geometry"]["coordinates"][0][0], [13.12346, -10.98765])
        validate_collection(fc)

    def test_usa_shapeid_quando_nao_ha_iso(self):
        raw = _formato_geoboundaries()
        for f in raw["features"]:
            f["properties"]["shapeISO"] = ""
        fc = self.fp.normalizar_colecao(raw)
        self.assertEqual(fc["features"][0]["properties"]["id"], "TESTE-ADM1-1")
        self.assertNotIn("iso_3166_2", fc["features"][0]["properties"])

    def test_recusa_origem_sem_nome_ou_sem_id(self):
        raw = _formato_geoboundaries()
        del raw["features"][0]["properties"]["shapeName"]
        with self.assertRaises(GeoDataError):
            self.fp.normalizar_colecao(raw)
        raw = _formato_geoboundaries()
        raw["features"][0]["properties"].update(shapeISO="", shapeID="")
        with self.assertRaises(GeoDataError):
            self.fp.normalizar_colecao(raw)
        with self.assertRaises(GeoDataError):
            self.fp.normalizar_colecao({"type": "Feature"})

    def test_nao_altera_o_original(self):
        raw = _formato_geoboundaries()
        antes = copy.deepcopy(raw)
        self.fp.normalizar_colecao(raw)
        self.assertEqual(raw, antes)

    def test_meta_geoboundaries_exige_licenca_da_api(self):
        info = {"boundaryLicense": "Licença de teste", "licenseDetail": "detalhe", "boundaryYearRepresented": "2020",
                "buildDate": "Jan 1, 2026", "boundarySource": "fonte primária de teste"}
        m = self.fp.meta_geoboundaries(info, "https://exemplo.invalid/x.geojson", True, b"abc", "2026-11-25")
        self.assertEqual(m["licenca"], "Licença de teste")
        self.assertIs(m["oficial"], False)
        self.assertTrue(m["simplificado"])
        self.assertEqual(len(m["sha256_origem"]), 64)
        validate_meta(m)
        with self.assertRaises(SystemExit):
            self.fp.meta_geoboundaries({k: v for k, v in info.items() if k != "boundaryLicense"}, "u", True, b"", "2026-11-25")

    def test_instalacao_de_ficheiro_local_e_carregada_pela_api(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            origem = d / "origem.geojson"
            origem.write_text(json.dumps(_formato_geoboundaries()), encoding="utf-8")
            saida = d / "geo"
            self.run_main("--de-ficheiro", str(origem), "--saida", str(saida), "--fonte", "Fonte de teste",
                          "--url", "https://exemplo.invalid", "--licenca", "Licença de teste")
            camada, estado = load_province_layer(saida)
            self.assertEqual(estado, ESTADO_DISPONIVEL)
            self.assertEqual(camada.meta["fonte"], "Fonte de teste")
            self.assertIs(camada.meta["oficial"], False)
            self.assertEqual(len(camada.collection["features"]), 2)

    def test_ficheiro_local_exige_fonte_url_e_licenca(self):
        with tempfile.TemporaryDirectory() as d:
            origem = Path(d) / "o.geojson"
            origem.write_text(json.dumps(_formato_geoboundaries()), encoding="utf-8")
            with self.assertRaises(SystemExit):
                self.run_main("--de-ficheiro", str(origem), "--saida", str(Path(d) / "geo"))
            self.assertFalse((Path(d) / "geo").exists())

    def test_nao_escreve_nada_se_a_origem_for_invalida(self):
        with tempfile.TemporaryDirectory() as d:
            origem = Path(d) / "o.geojson"
            raw = _formato_geoboundaries()
            raw["features"][0]["geometry"] = {"type": "Point", "coordinates": [13, -10]}
            origem.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(SystemExit):
                self.run_main("--de-ficheiro", str(origem), "--saida", str(Path(d) / "geo"), "--fonte", "f",
                              "--url", "u", "--licenca", "l")
            self.assertFalse((Path(d) / "geo" / GEOJSON_NAME).exists())


if __name__ == "__main__":
    unittest.main()

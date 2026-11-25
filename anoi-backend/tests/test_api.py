"""Testes de integração da API sobre os dados reais de Angola (GFMR/EOG)."""
import unittest
from pathlib import Path

from anoi.api import create_app
from anoi.config import Settings

DATA = Path(__file__).resolve().parent.parent / "data"


def make_client(**kw):
    app = create_app(Settings(env="testing", data_dir=DATA, log_level="CRITICAL", **kw))
    return app.test_client()


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client()

    def get(self, url, status=200):
        r = self.c.get(url)
        self.assertEqual(r.status_code, status, r.data[:300])
        return r

    def test_saude(self):
        self.assertEqual(self.get("/api/v1/health").json["estado"], "ok")
        self.assertEqual(self.get("/api/v1/ready").json["locais"], 48)

    def test_lombo_east_confirma_proposta(self):
        d = self.get("/api/v1/locations/lombo-east").json["dados"]
        self.assertAlmostEqual(d["volume_mm3"], 862, delta=1)
        self.assertAlmostEqual(d["volume_mmscfd"], 83.4, delta=0.1)
        self.assertAlmostEqual(d["participacao_nacional"], 0.37, delta=0.01)
        self.assertEqual(d["operador"], "Etu Energias")

    def test_pais(self):
        d = self.get("/api/v1/country").json["dados"]
        self.assertAlmostEqual(d["variacao_queima"], 0.124, delta=0.005)
        self.assertEqual(d["serie"][-1]["ano"], 2025)

    def test_series(self):
        pts = self.get("/api/v1/locations/lombo-east/series").json["dados"]["pontos"]
        self.assertEqual([p["ano"] for p in pts], list(range(2012, 2026)))

    def test_listagem_paginacao_e_filtros(self):
        r = self.get("/api/v1/locations?limite=2&desvio=1").json
        self.assertEqual(len(r["dados"]), 2)
        self.assertEqual(r["dados"][0]["slug"], "cinguvu")
        self.assertEqual(r["meta"]["limite"], 2)
        r = self.get("/api/v1/locations?operador=azule&ordem=nome&limite=200").json["dados"]
        nomes = [x["nome"] for x in r]
        self.assertEqual(nomes, sorted(nomes))
        self.assertTrue(all("azule" in x["operador"].lower() for x in r))
        self.get("/api/v1/locations?limite=0", 400)
        self.get("/api/v1/locations?limite=100000", 400)
        self.get("/api/v1/locations?ordem=xpto", 400)

    def test_nao_encontrado(self):
        e = self.get("/api/v1/locations/nao-existe", 404).json["erro"]
        self.assertEqual(e["codigo"], "nao_encontrado")
        self.assertTrue(e["pedido_id"])
        self.get("/api/v1/rota-inexistente", 404)

    def test_pontuacao_lombo_east(self):
        d = self.get("/api/v1/locations/lombo-east/score").json["dados"]
        self.assertEqual(d["bruta"], 68.0)
        self.assertEqual(round(d["ajustada"]), 48)
        origens = {c["criterio"]: c["origem"] for c in d["criterios"]}
        self.assertIn("Proposta ANOI", origens["persistencia"])

    def test_ranking_get_e_post(self):
        r = self.get("/api/v1/prioritization?limite=5").json
        self.assertEqual(r["dados"][0]["slug"], "lombo-east")
        self.assertEqual([x["posicao"] for x in r["dados"]], [1, 2, 3, 4, 5])
        self.assertEqual(r["meta"]["soma_pesos"], 90)
        p = self.c.post("/api/v1/prioritization", json={"normalizar": True, "limite": 3}).json
        self.assertTrue(p["meta"]["pesos_renormalizados"])
        self.assertEqual(len(p["dados"]), 3)

    def test_ranking_com_avaliacao_do_pedido(self):
        corpo = {"avaliacoes": {"cinguvu": {"notas": {"infra": 5, "economico": 5, "producao": 5},
                                            "confianca": {"destino": 1, "distancia": 1, "capacidade": 1, "direitos": 1,
                                                          "bloco_operador": 1}}}}
        r = self.c.post("/api/v1/prioritization", json=corpo).json["dados"]
        self.assertEqual(r[0]["slug"], "cinguvu")
        self.assertEqual(r[0]["origens_notas"]["infra"], "pedido")

    def test_ranking_validacao(self):
        for corpo in ({"pesos": {"xpto": 1}}, {"pesos": {"magnitude": "a"}}, {"avaliacoes": {"nao-existe": {}}},
                      {"avaliacoes": {"cinguvu": {"notas": {"infra": 9}}}}, {"limite": 0}, [1, 2]):
            r = self.c.post("/api/v1/prioritization", json=corpo)
            self.assertIn(r.status_code, (400, 422), corpo)
            self.assertIn("erro", r.json)

    def test_equilibrio(self):
        d = self.get("/api/v1/breakeven/volume?investimento=100000000&preco=2").json["dados"]
        self.assertAlmostEqual(d["volume_equilibrio_mmscfd"], 27.1, delta=0.05)
        self.assertTrue(d["fecha"])
        d = self.c.post("/api/v1/breakeven/price", json={"investimento": 1e8, "fracao": 0.5}).json["dados"]
        self.assertAlmostEqual(d["preco_equilibrio_usd_mmbtu"], 1.40, delta=0.01)

    def test_equilibrio_erros(self):
        self.get("/api/v1/breakeven/volume?preco=2", 400)
        self.get("/api/v1/breakeven/volume?investimento=abc&preco=2", 400)
        self.get("/api/v1/breakeven/price?investimento=1e8&fracao=1.5", 400)
        self.get("/api/v1/breakeven/volume?investimento=1e8&preco=2&r=5", 422)
        self.get("/api/v1/breakeven/volume?investimento=1e8&preco=2&local=xpto", 404)
        r = self.c.post("/api/v1/breakeven/volume", data="não é json", content_type="application/json")
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/v1/breakeven/volume", json={"investimento": "100", "preco": 2})
        self.assertEqual(r.status_code, 400)

    def test_grelha_e_curvas(self):
        g = self.get("/api/v1/breakeven/grid").json["dados"]
        self.assertEqual(len(g["linhas"]), 4)
        self.assertEqual(g["linhas"][1]["celulas"][2]["volume_mmscfd"], 27.1)
        c = self.get("/api/v1/breakeven/curves").json["dados"]
        self.assertEqual(c["referencia_henry_hub_usd_mmbtu"], 3.52)
        self.assertEqual(len(c["series"]), 4)

    def test_ficha_formatos(self):
        j = self.get("/api/v1/locations/lombo-east/report").json["dados"]
        self.assertEqual([s["tipo"] for s in j["seccoes"]], ["observacao", "contexto", "hipotese", "cenario", "limitacao"])
        md = self.get("/api/v1/locations/lombo-east/report?formato=markdown")
        self.assertIn("text/markdown", md.content_type)
        self.assertIn("## Hipóteses a validar", md.get_data(as_text=True))
        h = self.get("/api/v1/locations/lombo-east/report?formato=html&descarregar=true")
        self.assertIn("text/html", h.content_type)
        self.assertIn("ficha_lombo-east.html", h.headers["Content-Disposition"])
        self.assertIn("ILUSTRATIVO", h.get_data(as_text=True))
        self.get("/api/v1/locations/cinguvu/report?formato=pdf", 400)

    def test_ficha_escapa_html(self):
        h = self.get("/api/v1/locations/cinguvu/report?formato=html").get_data(as_text=True)
        self.assertNotIn("<script", h.lower())

    def test_geojson(self):
        d = self.get("/api/v1/map/geojson?min_mm3=100").json["dados"]
        self.assertEqual(d["type"], "FeatureCollection")
        lon, lat = d["features"][0]["geometry"]["coordinates"]
        self.assertTrue(11 < lon < 14 and -9 < lat < -5)

    def test_verificacoes_da_proposta(self):
        r = self.get("/api/v1/checks").json
        por_id = {c["id"]: c for c in r["dados"]}
        self.assertEqual(por_id["lombo_east_volume"]["estado"], "confirmado")
        self.assertEqual(por_id["cinguvu_variacao"]["estado"], "diferente")
        self.assertEqual(por_id["pesos_somam_100"]["estado"], "diferente")
        self.assertEqual(por_id["lombo_east_pico"]["estado"], "informativo")

    def test_fontes_e_meta(self):
        self.assertGreaterEqual(len(self.get("/api/v1/sources").json["dados"]), 10)
        m = self.get("/api/v1/meta").json["dados"]
        self.assertEqual(m["soma_pesos_iniciais"], 90)
        self.assertIn("CC BY-NC", m["licencas"])

    def test_cabecalhos_e_etag(self):
        r = self.get("/api/v1/country")
        self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        self.assertTrue(r.headers["X-Request-ID"])
        self.assertIn("max-age", r.headers["Cache-Control"])
        r2 = self.c.get("/api/v1/country", headers={"If-None-Match": r.headers["ETag"]})
        self.assertEqual(r2.status_code, 304)

    def test_request_id_propagado(self):
        r = self.c.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
        self.assertEqual(r.headers["X-Request-ID"], "abc123")

    def test_corpo_demasiado_grande(self):
        r = self.c.post("/api/v1/prioritization", data="{" + " " * (300 * 1024) + "}", content_type="application/json")
        self.assertEqual(r.status_code, 413)


class SegurancaTest(unittest.TestCase):
    def test_chave_de_api(self):
        c = make_client(api_key="segredo")
        self.assertEqual(c.get("/api/v1/health").status_code, 200)       # público
        self.assertEqual(c.get("/api/v1/country").status_code, 401)
        self.assertEqual(c.get("/api/v1/country", headers={"X-API-Key": "errada"}).status_code, 401)
        self.assertEqual(c.get("/api/v1/country", headers={"X-API-Key": "segredo"}).status_code, 200)

    def test_cors(self):
        c = make_client(cors_origins=("https://anoi.exemplo.ao",))
        r = c.get("/api/v1/health", headers={"Origin": "https://anoi.exemplo.ao"})
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], "https://anoi.exemplo.ao")
        r = c.get("/api/v1/health", headers={"Origin": "https://outro.com"})
        self.assertNotIn("Access-Control-Allow-Origin", r.headers)
        c = make_client()
        r = c.get("/api/v1/health", headers={"Origin": "https://anoi.exemplo.ao"})
        self.assertNotIn("Access-Control-Allow-Origin", r.headers)


if __name__ == "__main__":
    unittest.main()

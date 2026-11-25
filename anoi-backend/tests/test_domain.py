"""Testes do núcleo de cálculo: reproduzem os números do guia e da proposta ANOI."""
import unittest

from anoi.domain import breakeven, indicators, scoring
from anoi.domain.errors import DomainError
from anoi.domain.geo import haversine_km
from anoi.domain.units import mm3_year_to_mmscfd, mmscfd_to_mm3_year

NOTAS = {"persistencia": 4, "magnitude": 5, "producao": 3, "infra": 3, "economico": 3}
CAMPOS = {"bloco_operador": 0, "destino": 0.5, "distancia": 0.5, "capacidade": 0.5, "direitos": 0, "serie": 1}


class UnitsTest(unittest.TestCase):
    def test_conversao_lombo_east(self):
        self.assertAlmostEqual(mm3_year_to_mmscfd(862), 83.4, places=1)

    def test_ida_e_volta(self):
        self.assertAlmostEqual(mmscfd_to_mm3_year(mm3_year_to_mmscfd(123.4)), 123.4, places=9)


class BreakevenTest(unittest.TestCase):
    def test_volume_100m_2usd(self):
        self.assertAlmostEqual(breakeven.breakeven_volume_mmscfd(100e6, 2), 27.1, places=1)

    def test_preco_100m_50pct(self):
        self.assertAlmostEqual(breakeven.breakeven_price(100e6, 0.5, 83.4), 1.40, places=2)

    def test_tabela_da_proposta(self):
        esperado = {50e6: [115.1, 32.9, 13.5, 8.5, 6.2], 100e6: [230.3, 65.8, 27.1, 17.1, 12.4],
                    200e6: [460.6, 131.6, 54.2, 34.1, 24.9], 300e6: [690.9, 197.4, 81.3, 51.2, 37.3]}
        g = breakeven.grid(83.4)
        for linha in g["linhas"]:
            obtido = [c["volume_mmscfd"] for c in linha["celulas"]]
            for a, b in zip(obtido, esperado[linha["investimento_usd"]]):
                self.assertAlmostEqual(a, b, delta=0.15)

    def test_percentagens_da_proposta(self):
        g = breakeven.grid(83.4)
        self.assertEqual([c["pct_do_queimado"] for c in g["linhas"][1]["celulas"]], [276, 79, 32, 20, 15])

    def test_preco_abaixo_do_custo_nunca_se_paga(self):
        self.assertIsNone(breakeven.breakeven_volume_mmscfd(100e6, 0.30))
        r = breakeven.volume_result(100e6, 0.2, 83.4)
        self.assertFalse(r["fecha"])

    def test_celula_que_nao_fecha(self):
        r = breakeven.volume_result(100e6, 0.5, 83.4)
        self.assertFalse(r["fecha"])
        self.assertGreater(r["fracao_do_queimado"], 1)

    def test_validacao(self):
        for kw in ({"inv": 0, "preco": 2}, {"inv": 1e6, "preco": 2, "r": 0}, {"inv": 1e6, "preco": 2, "n": 0},
                   {"inv": 1e6, "preco": 2, "o": -1}):
            with self.assertRaises(DomainError):
                breakeven.breakeven_volume_mmscfd(**kw)
        with self.assertRaises(DomainError):
            breakeven.breakeven_price(1e6, 1.5, 80)
        with self.assertRaises(DomainError):
            breakeven.breakeven_price(1e6, 0.5, 0)

    def test_curvas_decrescentes_com_a_fracao(self):
        s = breakeven.curves(83.4, henry_hub=3.52)["series"][0]["pontos"]
        precos = [p["preco_equilibrio_usd_mmbtu"] for p in s]
        self.assertEqual(precos, sorted(precos, reverse=True))


class ScoringTest(unittest.TestCase):
    def test_lombo_east_68_e_48(self):
        r = scoring.score(NOTAS, CAMPOS)
        self.assertEqual(r["bruta"], 68.0)
        self.assertAlmostEqual(r["confianca"], 0.417, places=3)
        self.assertEqual(round(r["ajustada"]), 48)

    def test_pesos_da_proposta_somam_90(self):
        self.assertEqual(sum(scoring.DEFAULT_WEIGHTS.values()), 90)

    def test_normalizar_pesos(self):
        r = scoring.score(NOTAS, CAMPOS, normalizar=True)
        self.assertTrue(r["pesos_renormalizados"])
        self.assertAlmostEqual(sum(r["pesos"].values()), 100, places=1)
        self.assertAlmostEqual(r["bruta"], 75.6, places=1)

    def test_confianca_maxima_nao_desconta(self):
        c = {k: 1 for k in scoring.CONFIDENCE_FIELDS}
        r = scoring.score(NOTAS, c)
        self.assertEqual(r["ajustada"], r["bruta"])

    def test_confianca_nula_desconta_metade(self):
        c = {k: 0 for k in scoring.CONFIDENCE_FIELDS}
        r = scoring.score(NOTAS, c)
        self.assertAlmostEqual(r["ajustada"], r["bruta"] / 2, places=1)

    def test_validacoes(self):
        with self.assertRaises(DomainError):
            scoring.score({**NOTAS, "magnitude": 6}, CAMPOS)
        with self.assertRaises(DomainError):
            scoring.score({**NOTAS, "xpto": 1}, CAMPOS)
        with self.assertRaises(DomainError):
            scoring.score(NOTAS, {**CAMPOS, "serie": 0.7})
        with self.assertRaises(DomainError):
            scoring.score(NOTAS, CAMPOS, pesos={"magnitude": -1})
        with self.assertRaises(DomainError):
            scoring.score(NOTAS, CAMPOS, pesos={"persistencia": True})
        with self.assertRaises(DomainError):
            scoring.score({k: v for k, v in NOTAS.items() if k != "infra"}, CAMPOS)


class IndicatorsTest(unittest.TestCase):
    S = {2021: 87.0, 2022: 103.0, 2023: 536.0, 2024: 844.0, 2025: 862.0}

    def test_persistencia_usa_anos_civis(self):
        self.assertEqual(indicators.persistence(self.S, 5), 1.0)
        self.assertEqual(indicators.persistence({2020: 5, 2025: 5}, 5), 0.2)
        self.assertEqual(indicators.persistence({}, 5), 0.0)

    def test_tendencia(self):
        self.assertAlmostEqual(indicators.trend(100, 150), 0.5)
        self.assertIsNone(indicators.trend(0, 10))
        self.assertIsNone(indicators.trend(None, 10))

    def test_notas_automaticas(self):
        self.assertEqual(indicators.auto_magnitude_note(self.S, 2025), 5)
        self.assertEqual(indicators.auto_magnitude_note({2025: 5.0, 2022: 5.0}, 2025), 0)
        self.assertEqual(indicators.auto_magnitude_note({2025: 300.0, 2022: 600.0}, 2025), 3)  # 4 - 1
        self.assertEqual(indicators.series_confidence({2025: 1, 2024: 1, 2023: 1}), 1.0)
        self.assertEqual(indicators.series_confidence({2025: 1}), 0.5)
        self.assertEqual(indicators.series_confidence({2025: 0}), 0.0)


class GeoTest(unittest.TestCase):
    def test_haversine(self):
        self.assertAlmostEqual(haversine_km(0, 0, 0, 1), 111.2, delta=0.3)
        self.assertEqual(haversine_km(-6.8, 12.3, -6.8, 12.3), 0)


if __name__ == "__main__":
    unittest.main()

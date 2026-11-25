"""Testes de integridade dos dados e do repositório."""
import shutil
import tempfile
import unittest
from pathlib import Path

from anoi.data.repository import DataError, Repository

DATA = Path(__file__).resolve().parent.parent / "data"


class RepositoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Repository.load(DATA)

    def test_contagens(self):
        self.assertEqual(len(self.repo.locations), 48)
        self.assertEqual(sum(len(l.flare_ids) for l in self.repo.locations.values()), 75)
        self.assertEqual(self.repo.years, list(range(2012, 2026)))

    def test_soma_dos_locais_igual_ao_total_do_pais(self):
        for ano in self.repo.years:
            soma = sum(l.series.get(ano, 0.0) for l in self.repo.locations.values())
            self.assertAlmostEqual(soma, self.repo.country_total_mm3(ano), delta=0.5, msg=str(ano))

    def test_infraestruturas_tem_estado_valido(self):
        self.assertTrue(all(i["estado"] in ("verificado", "aproximado", "por verificar") for i in self.repo.infra))

    def test_impressao_digital_estavel(self):
        self.assertEqual(Repository.load(DATA).fingerprint, self.repo.fingerprint)

    def test_ficheiro_em_falta(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(DataError):
                Repository.load(Path(d))

    def test_volumes_negativos_rejeitados(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d) / "data"
            shutil.copytree(DATA, dst)
            p = dst / "processed" / "angola_locais.csv"
            linhas = p.read_text(encoding="utf-8").splitlines()
            cab = linhas[0].split(",")
            i = cab.index("volume_mm3")
            campos = linhas[1].split(",")
            campos[i] = "-5"
            linhas[1] = ",".join(campos)
            p.write_text("\n".join(linhas), encoding="utf-8")
            with self.assertRaises(DataError):
                Repository.load(dst)


if __name__ == "__main__":
    unittest.main()

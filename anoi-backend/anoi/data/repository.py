"""Carregamento e validação dos dados tratados. Tudo fica em memória (os conjuntos têm milhares de linhas, não milhões)."""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

from .geo import ESTADO_NAO_INSTALADO, ProvinceLayer, load_province_layer

log = logging.getLogger("anoi.data")

LOCAIS_COLS = {"flare_id", "local", "operador", "tipo", "localizacao", "nivel_queima", "lat", "lon", "ano",
               "volume_mm3", "slug", "regime_eog"}
PAIS_COLS = {"ano", "queima_bcm", "intensidade_m3_bbl", "producao_kbbl_d"}
INFRA_COLS = {"nome", "tipo", "lat", "lon", "capacidade", "bloco", "operador", "fonte", "data_acesso", "estado"}
ESTADOS_VALIDOS = {"verificado", "aproximado", "por verificar"}


class DataError(RuntimeError):
    """Os ficheiros de dados estão em falta ou inválidos."""


@dataclass(frozen=True)
class Flare:
    """Uma tocha individual do ficheiro GFMR: coordenada de detecção (fixa ao longo dos anos) e série de volumes."""
    flare_id: str
    lat: float
    lon: float
    series: dict[int, float] = field(repr=False)          # ano -> milhões de m³


@dataclass(frozen=True)
class Location:
    slug: str
    nome: str
    operador: str
    tipo: str
    localizacao: str
    nivel_queima: str
    lat: float
    lon: float
    flare_ids: tuple[str, ...]
    series: dict[int, float] = field(repr=False)          # ano -> milhões de m³
    regime_eog: Optional[str] = None                       # regime EOG da maior tocha no último ano
    meses_detectados: Optional[int] = None
    meses_observaveis: Optional[int] = None
    flares: tuple[Flare, ...] = ()                         # tochas que compõem o local (ordenadas por flare_id)


def _read_csv(path: Path, required: set[str], **kw) -> pd.DataFrame:
    if not path.exists():
        raise DataError(f"Ficheiro de dados em falta: {path}. Execute scripts/build_dataset.py.")
    df = pd.read_csv(path, keep_default_na=False, na_values=[""], **kw)
    em_falta = required - set(df.columns)
    if em_falta:
        raise DataError(f"{path.name}: colunas em falta {sorted(em_falta)}")
    return df


def _opt_int(v) -> Optional[int]:
    return None if pd.isna(v) else int(v)


def _opt_str(v) -> Optional[str]:
    return None if pd.isna(v) else str(v)


class Repository:
    def __init__(self, locations: dict[str, Location], country: pd.DataFrame, infra: list[dict],
                 evaluations: dict, texts: dict, manifest: dict, fingerprint: str, sources: Optional[list] = None,
                 location_years: Optional[list[int]] = None, provinces: Optional[ProvinceLayer] = None,
                 provinces_state: str = ESTADO_NAO_INSTALADO):
        self.locations = locations
        self.country = country.set_index("ano").sort_index()
        self.infra = infra
        self.evaluations = evaluations
        self.texts = texts
        self.manifest = manifest
        self.fingerprint = fingerprint
        self.sources = sources or []
        self.years = sorted(int(y) for y in self.country.index)
        self.latest_year = self.years[-1]
        # anos em que há linhas por tocha (os focos); é contra esta lista que o mapa valida o parâmetro `ano`
        self.location_years = sorted(location_years) if location_years is not None else \
            sorted({a for l in locations.values() for a in l.series})
        self.provinces = provinces
        self.provinces_state = provinces_state

    # ---- carregamento -------------------------------------------------
    @classmethod
    def load(cls, data_dir: Path) -> "Repository":
        data_dir = Path(data_dir)
        proc, cur = data_dir / "processed", data_dir / "curated"
        locais = _read_csv(proc / "angola_locais.csv", LOCAIS_COLS)
        pais = _read_csv(proc / "angola_pais.csv", PAIS_COLS)
        infra_df = _read_csv(cur / "infraestruturas_blocos.csv", INFRA_COLS)

        if locais.empty or pais.empty:
            raise DataError("Os conjuntos de dados de Angola estão vazios")
        if (locais["volume_mm3"] < 0).any():
            raise DataError("angola_locais.csv: volumes negativos")
        if locais.duplicated(["flare_id", "ano"]).any():
            raise DataError("angola_locais.csv: linhas duplicadas (flare_id, ano)")
        if not locais["lat"].between(-90, 90).all() or not locais["lon"].between(-180, 180).all():
            raise DataError("angola_locais.csv: coordenadas fora do intervalo")
        mau = set(infra_df["estado"].dropna()) - ESTADOS_VALIDOS
        if mau:
            raise DataError(f"infraestruturas_blocos.csv: estados inválidos {sorted(mau)}")

        ultimo = int(locais["ano"].max())
        locations: dict[str, Location] = {}
        for slug, g in locais.groupby("slug", sort=True):
            serie = {int(a): float(v) for a, v in g.groupby("ano")["volume_mm3"].sum().items()}
            ref = g[g["ano"] == ultimo]
            ref = ref if not ref.empty else g
            dom = ref.sort_values("volume_mm3", ascending=False).iloc[0]       # tocha dominante
            pesos = ref["volume_mm3"] if ref["volume_mm3"].sum() > 0 else pd.Series(1.0, index=ref.index)
            lat = float((ref["lat"] * pesos).sum() / pesos.sum())
            lon = float((ref["lon"] * pesos).sum() / pesos.sum())
            flares = tuple(
                Flare(flare_id=str(fid), lat=float(fg["lat"].iloc[0]), lon=float(fg["lon"].iloc[0]),
                      series={int(a): float(v) for a, v in fg.groupby("ano")["volume_mm3"].sum().items()})
                for fid, fg in sorted(g.groupby("flare_id"), key=lambda kv: kv[0]))
            locations[slug] = Location(
                slug=slug, nome=str(dom["local"]), operador=str(dom["operador"]), tipo=str(dom["tipo"]),
                localizacao=str(dom["localizacao"]), nivel_queima=str(dom["nivel_queima"]),
                lat=round(lat, 6), lon=round(lon, 6), flare_ids=tuple(sorted(g["flare_id"].unique())),
                series=serie, regime_eog=_opt_str(dom.get("regime_eog")),
                meses_detectados=_opt_int(dom.get("meses_detectados")),
                meses_observaveis=_opt_int(dom.get("meses_observaveis")), flares=flares)

        infra = []
        for r in infra_df.to_dict("records"):
            infra.append({k: (None if pd.isna(v) else (float(v) if k in ("lat", "lon") else v)) for k, v in r.items()})

        def _json(name: str) -> dict:
            path = cur / name
            if not path.exists():
                raise DataError(f"Ficheiro de dados em falta: {path}")
            return json.loads(path.read_text(encoding="utf-8"))

        mpath = proc / "MANIFEST.json"
        manifest = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
        h = hashlib.sha256()
        for p in sorted(list(proc.glob("*.csv")) + list(cur.glob("*"))):
            h.update(p.name.encode()); h.update(p.read_bytes())
        fontes_path = cur / "inventario_fontes.csv"
        fontes = []
        if fontes_path.exists():
            fontes = [{k: (None if pd.isna(v) else v) for k, v in r.items()}
                      for r in pd.read_csv(fontes_path, keep_default_na=False, na_values=[""]).to_dict("records")]
        provincias, estado_prov = load_province_layer(data_dir / "geo")
        repo = cls(locations, pais, infra, _json("avaliacoes_equipa.json"), _json("fichas_texto.json"),
                   manifest, h.hexdigest()[:16], fontes, location_years=sorted(int(a) for a in locais["ano"].unique()),
                   provinces=provincias, provinces_state=estado_prov)
        log.info("dados carregados: %d locais, %d linhas tocha-ano, anos %s-%s", len(locations), len(locais),
                 repo.years[0], repo.years[-1])
        return repo

    # ---- consultas ----------------------------------------------------
    def get(self, slug: str) -> Optional[Location]:
        return self.locations.get(slug)

    def country_value(self, year: int, col: str) -> Optional[float]:
        if year not in self.country.index:
            return None
        v = self.country.loc[year, col]
        return None if pd.isna(v) else float(v)

    def country_total_mm3(self, year: int) -> Optional[float]:
        v = self.country_value(year, "queima_bcm")
        return None if v is None else v * 1000.0

    def country_records(self) -> list[dict]:
        out = []
        for ano, r in self.country.iterrows():
            out.append({"ano": int(ano), **{c: (None if pd.isna(r[c]) else round(float(r[c]), 4)) for c in r.index}})
        return out

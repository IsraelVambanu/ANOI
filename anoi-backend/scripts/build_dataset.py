#!/usr/bin/env python3
"""ETL do ANOI: transforma os ficheiros brutos (GFMR/Banco Mundial + EOG) nos CSV tratados em data/processed/.

Uso:
    python scripts/build_dataset.py \
        --locais  data/raw/Flare-Volume-Estimates-by-individual-Flare-Location-2012-2025.xlsx \
        --paises  data/raw/Flare-volume-and-intensity-estimates-2012-2025.xlsx \
        --eog     data/raw/annual_flare_site_records.csv

Saidas (data/processed/):
    angola_locais.csv   uma linha por (tocha, ano), com operador, coordenadas e persistencia EOG
    angola_pais.csv     serie anual de Angola: queima (bcm), intensidade (m3/bbl), producao (kbbl/d)
    MANIFEST.json       contagens e somas SHA-256 (rastreabilidade)

O ficheiro EOG e opcional: sem ele, as colunas de persistencia ficam vazias.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

M3_TO_SCF = 35.315


def slugify(texto: str) -> str:
    base = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def ler_locais(xlsx: Path, pais: str) -> pd.DataFrame:
    wb = load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Dashboard_file"]
    linhas = ws.iter_rows(values_only=True)
    cab = list(next(linhas))
    esperadas = {"id", "lat", "lon", "Country", "BCM", "MMSCFD", "Year", "Field type", "Operator",
                 "Field name", "Location", "Flare Level", "Flaring Vol (million m3)"}
    em_falta = esperadas - set(cab)
    if em_falta:
        sys.exit(f"Colunas em falta na folha Dashboard_file: {sorted(em_falta)}")
    i = cab.index("Country")
    df = pd.DataFrame([r for r in linhas if r[i] == pais], columns=cab)
    wb.close()
    if df.empty:
        sys.exit(f"Sem linhas para {pais!r}")
    out = pd.DataFrame({
        "flare_id": df["id"].astype(str),
        "local": df["Field name"].astype(str).str.strip(),
        "operador": df["Operator"].astype(str).str.strip(),
        "tipo": df["Field type"].astype(str).str.strip(),
        "localizacao": df["Location"].astype(str).str.strip(),
        "nivel_queima": df["Flare Level"].astype(str).str.strip(),
        "lat": df["lat"].astype(float).round(6),
        "lon": df["lon"].astype(float).round(6),
        "ano": df["Year"].astype(int),
        "volume_mm3": df["Flaring Vol (million m3)"].astype(float).round(6),
    })
    out["slug"] = out["local"].map(slugify)
    # nomes distintos que gerem o mesmo slug seriam fundidos por engano
    colisoes = out.groupby("slug")["local"].nunique()
    if (colisoes > 1).any():
        sys.exit(f"Colisao de slugs: {list(colisoes[colisoes > 1].index)}")
    return out


def ler_paises(xlsx: Path, pais: str) -> pd.DataFrame:
    folhas = {"Flare volume": "queima_bcm", "Flaring intensity": "intensidade_m3_bbl",
              "Oil production": "producao_kbbl_d"}
    partes = []
    for folha, col in folhas.items():
        df = pd.read_excel(xlsx, sheet_name=folha)
        df = df[df.iloc[:, 0] == pais]
        if df.empty:
            sys.exit(f"{pais!r} nao encontrado na folha {folha!r}")
        serie = df.iloc[0, 1:].astype(float)
        serie.index = serie.index.astype(int)
        partes.append(serie.rename(col))
    out = pd.concat(partes, axis=1).rename_axis("ano").reset_index()
    return out.round(6)


def ler_eog(csv: Path, iso: str) -> pd.DataFrame:
    partes = []
    for chunk in pd.read_csv(csv, chunksize=200_000,
                             usecols=["flare_id", "year", "country_iso", "months_detected",
                                      "months_observable", "n_clear", "regime"]):
        partes.append(chunk[chunk["country_iso"] == iso])
    df = pd.concat(partes, ignore_index=True)
    return df.rename(columns={"year": "ano", "regime": "regime_eog", "months_detected": "meses_detectados",
                              "months_observable": "meses_observaveis", "n_clear": "n_clear_eog"}
                     ).drop(columns="country_iso")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--locais", type=Path, required=True)
    ap.add_argument("--paises", type=Path, required=True)
    ap.add_argument("--eog", type=Path)
    ap.add_argument("--pais", default="Angola", help="Nome na fonte GFMR (por omissao: Angola)")
    ap.add_argument("--iso", default="AGO", help="Codigo ISO3 na fonte EOG (por omissao: AGO)")
    ap.add_argument("--saida", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "processed")
    a = ap.parse_args()
    a.saida.mkdir(parents=True, exist_ok=True)

    locais = ler_locais(a.locais, a.pais)
    if a.eog:
        eog = ler_eog(a.eog, a.iso)
        locais = locais.merge(eog, on=["flare_id", "ano"], how="left")
    else:
        for c in ("regime_eog", "meses_detectados", "meses_observaveis", "n_clear_eog"):
            locais[c] = pd.NA
    for c in ("meses_detectados", "meses_observaveis", "n_clear_eog"):
        locais[c] = pd.to_numeric(locais[c], errors="coerce").astype("Int64")
    locais["mmscfd"] = (locais["volume_mm3"] * M3_TO_SCF / 365).round(4)
    locais = locais.sort_values(["slug", "flare_id", "ano"]).reset_index(drop=True)
    if locais.duplicated(["flare_id", "ano"]).any():
        sys.exit("Linhas duplicadas (flare_id, ano)")

    paises = ler_paises(a.paises, a.pais)
    locais.to_csv(a.saida / "angola_locais.csv", index=False)
    paises.to_csv(a.saida / "angola_pais.csv", index=False)

    manifest = {
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pais": a.pais,
        "linhas_locais": int(len(locais)),
        "tochas": int(locais["flare_id"].nunique()),
        "locais_nomeados": int(locais["slug"].nunique()),
        "anos": [int(locais["ano"].min()), int(locais["ano"].max())],
        "entradas": {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)}
                     for p in (a.locais, a.paises, a.eog) if p},
        "saidas": {p.name: sha256(p) for p in sorted(a.saida.glob("*.csv"))},
    }
    (a.saida / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k not in ("entradas", "saidas")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

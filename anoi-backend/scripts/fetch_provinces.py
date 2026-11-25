#!/usr/bin/env python3
"""Instala os limites provinciais de Angola em data/geo/ (GeoJSON + metadados de fonte e licença).

Por omissão descarrega a versão simplificada do geoBoundaries (gbOpen, AGO, ADM1), que NÃO é cartografia oficial:

    python scripts/fetch_provinces.py                 # ou: make provinces
    python scripts/fetch_provinces.py --completo      # geometria completa (ficheiro bem maior)

Para usar uma fonte oficial (ou outra) já descarregada à mão, indique o ficheiro e declare a fonte e a licença:

    python scripts/fetch_provinces.py --de-ficheiro limites.geojson \\
        --fonte "Instituto Geográfico e Cadastral de Angola (IGCA)" --url https://... --licenca "..." --oficial \\
        --campo-nome NOME --campo-id COD --ano-referencia 2024

Saídas (data/geo/):
    angola_provincias.geojson     FeatureCollection com properties {id, nome, id_fonte, iso_3166_2?} e feature.id
    angola_provincias.meta.json   fonte, url, licença, atribuição, oficial/aproximado, data de acesso, SHA-256 da origem

A licença do geoBoundaries é lida da resposta da API (não está escrita no código) e o script recusa continuar sem ela.
Os ficheiros resultantes são validados com o mesmo código que a API usa ao arrancar.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from anoi.data.geo import GEOJSON_NAME, META_NAME, GeoDataError, validate_collection, validate_meta  # noqa: E402

API_GEOBOUNDARIES = "https://www.geoboundaries.org/api/current/gbOpen/AGO/ADM1/"
ATRIBUICAO_GB = ("geoBoundaries (William & Mary geoLab). Runfola, D. et al. (2020) geoBoundaries: A global database of "
                 "political administrative boundaries. PLoS ONE 15(4): e0231866.")
CASAS_DECIMAIS = 5            # ~1 m; reduz o tamanho sem efeito visível
ISO_AO = re.compile(r"^AO-[A-Z]{2,3}$")


def _get(url: str, timeout: int = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "anoi-backend/fetch_provinces"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:        # noqa: S310 (URL fixo ou dado pelo utilizador)
            return r.read()
    except (urllib.error.URLError, TimeoutError) as e:
        sys.exit(f"Falha ao descarregar {url}: {e}\nSe esta máquina não tem rede, descarregue o ficheiro noutra e use --de-ficheiro.")


def _arredondar(coords: Any, n: int = CASAS_DECIMAIS) -> Any:
    if isinstance(coords, list) and coords and isinstance(coords[0], (int, float)):
        return [round(float(v), n) for v in coords[:2]]          # descarta altitude, se existir
    return [_arredondar(c, n) for c in coords]


def normalizar_colecao(fc: dict, campo_nome: str = "shapeName", campo_id: str = "shapeISO",
                       campo_id_alt: str = "shapeID") -> dict:
    """Converte as properties da fonte para {id, nome, id_fonte, iso_3166_2?} e arredonda as coordenadas.

    Não altera a forma das geometrias nem corrige limites. Levanta GeoDataError se a fonte não tem o que é preciso.
    """
    if not isinstance(fc, dict) or fc.get("type") != "FeatureCollection" or not isinstance(fc.get("features"), list):
        raise GeoDataError("a origem não é uma FeatureCollection")
    feats = []
    for n, f in enumerate(fc["features"], 1):
        props = f.get("properties") if isinstance(f, dict) else None
        if not isinstance(props, dict):
            raise GeoDataError(f"feature {n}: sem properties")
        nome = props.get(campo_nome)
        if not isinstance(nome, str) or not nome.strip():
            raise GeoDataError(f"feature {n}: campo de nome {campo_nome!r} em falta; campos existentes: {sorted(props)}")
        id_principal = props.get(campo_id)
        id_alt = props.get(campo_id_alt)
        ident = next((str(v).strip() for v in (id_principal, id_alt) if v not in (None, "") and str(v).strip()), None)
        if not ident:
            raise GeoDataError(f"feature {n} ({nome!r}): sem identificador em {campo_id!r} nem {campo_id_alt!r}")
        novas = {"id": ident, "nome": nome.strip()}
        if id_alt not in (None, "") and str(id_alt).strip() != ident:
            novas["id_fonte"] = str(id_alt).strip()
        if isinstance(id_principal, str) and ISO_AO.match(id_principal.strip()):
            novas["iso_3166_2"] = id_principal.strip()
        g = f.get("geometry")
        if not isinstance(g, dict) or "coordinates" not in g:
            raise GeoDataError(f"feature {nome!r}: sem geometria")
        feats.append({"type": "Feature", "id": ident, "properties": novas,
                      "geometry": {"type": g.get("type"), "coordinates": _arredondar(g["coordinates"])}})
    feats.sort(key=lambda x: x["properties"]["nome"])
    return {"type": "FeatureCollection", "features": feats}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def meta_geoboundaries(info: dict, url_download: str, simplificado: bool, bruto: bytes, hoje: str) -> dict:
    licenca = info.get("boundaryLicense")
    if not licenca:
        sys.exit("A resposta da API do geoBoundaries não indica a licença (boundaryLicense). Não instalo limites sem licença "
                 f"registada. Campos recebidos: {sorted(info)}")
    return {
        "fonte": "geoBoundaries gbOpen: Angola, ADM1 (províncias)", "url": API_GEOBOUNDARIES, "url_download": url_download,
        "licenca": licenca, "detalhe_licenca": info.get("licenseDetail"), "fonte_primaria": info.get("boundarySource"),
        "atribuicao": ATRIBUICAO_GB, "oficial": False,
        "tipo_limites": "aproximados e não oficiais: compilação do geoBoundaries a partir de fontes públicas",
        "ano_referencia": info.get("boundaryYearRepresented"), "data_construcao": info.get("buildDate"),
        "data_acesso": hoje, "simplificado": simplificado, "sha256_origem": _sha(bruto),
        "crs": "EPSG:4326", "arredondamento": f"coordenadas a {CASAS_DECIMAIS} casas decimais",
    }


def escrever(colecao: dict, meta: dict, saida: Path) -> None:
    validate_collection(colecao)
    validate_meta(meta)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / GEOJSON_NAME).write_text(json.dumps(colecao, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (saida / META_NAME).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", type=Path, default=ROOT / "data" / "geo")
    ap.add_argument("--completo", action="store_true", help="geometria completa em vez da simplificada (geoBoundaries)")
    ap.add_argument("--de-ficheiro", type=Path, help="usar um GeoJSON local em vez de descarregar")
    ap.add_argument("--fonte", help="nome da fonte (com --de-ficheiro)")
    ap.add_argument("--url", help="página da fonte (com --de-ficheiro)")
    ap.add_argument("--licenca", help="licença da fonte (com --de-ficheiro)")
    ap.add_argument("--oficial", action="store_true", help="declara que a fonte é cartografia oficial")
    ap.add_argument("--ano-referencia")
    ap.add_argument("--campo-nome", default="shapeName", help="propriedade com o nome da província")
    ap.add_argument("--campo-id", default="shapeISO", help="propriedade com o identificador da província")
    a = ap.parse_args(argv)
    hoje = datetime.now(timezone.utc).date().isoformat()

    if a.de_ficheiro:
        em_falta = [n for n in ("fonte", "url", "licenca") if not getattr(a, n)]
        if em_falta:
            ap.error(f"com --de-ficheiro é obrigatório indicar {['--' + n for n in em_falta]}")
        bruto = a.de_ficheiro.read_bytes()
        meta = {"fonte": a.fonte, "url": a.url, "licenca": a.licenca, "oficial": bool(a.oficial),
                "tipo_limites": "oficiais, conforme a fonte indicada" if a.oficial else "aproximados e não oficiais",
                "ano_referencia": a.ano_referencia, "data_acesso": hoje, "sha256_origem": _sha(bruto), "crs": "EPSG:4326",
                "simplificado": None, "arredondamento": f"coordenadas a {CASAS_DECIMAIS} casas decimais"}
    else:
        info = json.loads(_get(API_GEOBOUNDARIES))
        info = info[0] if isinstance(info, list) and info else info
        chave = "gjDownloadURL" if a.completo else "simplifiedGeometryGeoJSON"
        url = info.get(chave) or info.get("gjDownloadURL")
        if not url:
            sys.exit(f"A API do geoBoundaries não devolveu {chave!r}. Campos recebidos: {sorted(info)}")
        bruto = _get(url, timeout=120)
        meta = meta_geoboundaries(info, url, simplificado=(not a.completo and chave in info), bruto=bruto, hoje=hoje)
        a.campo_nome, a.campo_id = "shapeName", "shapeISO"

    try:
        colecao = normalizar_colecao(json.loads(bruto.decode("utf-8")), a.campo_nome, a.campo_id)
        escrever(colecao, meta, a.saida)
    except (GeoDataError, ValueError) as e:
        sys.exit(f"Limites recusados: {e}")
    print(f"{len(colecao['features'])} províncias escritas em {a.saida}")
    print("Confirme o ano de referência e a divisão administrativa da fonte antes de apresentar os limites como actuais.")
    print(f"Licença registada: {meta['licenca']} | oficial: {meta['oficial']}")


if __name__ == "__main__":
    main()

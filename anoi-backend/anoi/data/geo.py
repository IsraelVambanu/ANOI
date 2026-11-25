"""Camada de limites provinciais: carregamento e validação de GeoJSON (sem dependências geoespaciais).

Ficheiros em data/geo/:
    angola_provincias.geojson     FeatureCollection de Polygon/MultiPolygon; properties.id e properties.nome obrigatórias
    angola_provincias.meta.json   fonte, url, licença, data de acesso, se é oficial ou aproximado (obrigatórios)

A camada é opcional: sem os ficheiros a API de focos funciona na mesma e /map/provinces responde 503.
Os ficheiros são produzidos por scripts/fetch_provinces.py; este módulo só os lê e valida.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

log = logging.getLogger("anoi.data.geo")

GEOJSON_NAME = "angola_provincias.geojson"
META_NAME = "angola_provincias.meta.json"
META_OBRIGATORIA = ("fonte", "url", "licenca", "data_acesso", "oficial", "tipo_limites")

# Envelope largo à volta de Angola (inclui Cabinda e águas costeiras): só apanha ficheiros de outro país
# ou com lat/lon trocados, não valida a precisão dos limites.
LON_RANGE = (8.0, 26.0)
LAT_RANGE = (-20.0, -3.0)

ESTADO_DISPONIVEL = "disponivel"
ESTADO_NAO_INSTALADO = "nao_instalado"
ESTADO_INVALIDO = "invalido"


class GeoDataError(ValueError):
    """O ficheiro de limites provinciais é inválido."""


@dataclass(frozen=True)
class ProvinceLayer:
    collection: dict
    meta: dict
    version: str


def _validar_posicao(pos: Any) -> None:
    if (not isinstance(pos, list) or len(pos) < 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in pos[:2])):
        raise GeoDataError("posição inválida")
    lon, lat = pos[0], pos[1]
    if not (LON_RANGE[0] <= lon <= LON_RANGE[1] and LAT_RANGE[0] <= lat <= LAT_RANGE[1]):
        raise GeoDataError(f"posição fora do envelope de Angola (lon={lon}, lat={lat}); confirme a ordem [lon, lat] e o país")


def _validar_poligono(poligono: Any) -> None:
    if not isinstance(poligono, list) or not poligono:
        raise GeoDataError("polígono vazio ou mal formado")
    for anel in poligono:
        if not isinstance(anel, list) or len(anel) < 4:
            raise GeoDataError("anel com menos de 4 posições")
        if anel[0] != anel[-1]:
            raise GeoDataError("anel não fechado (a primeira e a última posição devem coincidir)")
        for pos in anel:
            _validar_posicao(pos)


def _validar_geometria(g: Any) -> None:
    if not isinstance(g, dict) or g.get("type") not in ("Polygon", "MultiPolygon"):
        raise GeoDataError("a geometria deve ser Polygon ou MultiPolygon")
    coords = g.get("coordinates")
    if g["type"] == "Polygon":
        _validar_poligono(coords)
    else:
        if not isinstance(coords, list) or not coords:
            raise GeoDataError("MultiPolygon vazio ou mal formado")
        for poligono in coords:
            _validar_poligono(poligono)


def validate_collection(fc: Any) -> None:
    """Valida a FeatureCollection de províncias; levanta GeoDataError com a razão."""
    if not isinstance(fc, dict) or fc.get("type") != "FeatureCollection":
        raise GeoDataError("não é uma FeatureCollection")
    feats = fc.get("features")
    if not isinstance(feats, list) or not feats:
        raise GeoDataError("sem features")
    ids, nomes = set(), set()
    for n, f in enumerate(feats, 1):
        if not isinstance(f, dict) or f.get("type") != "Feature":
            raise GeoDataError(f"feature {n}: não é uma Feature")
        props = f.get("properties")
        if not isinstance(props, dict):
            raise GeoDataError(f"feature {n}: sem properties")
        for k in ("id", "nome"):
            if not isinstance(props.get(k), str) or not props[k].strip():
                raise GeoDataError(f"feature {n}: properties.{k} em falta")
        if props["id"] in ids or props["nome"] in nomes:
            raise GeoDataError(f"feature {n}: id ou nome repetido ({props['id']!r}, {props['nome']!r})")
        ids.add(props["id"])
        nomes.add(props["nome"])
        try:
            _validar_geometria(f.get("geometry"))
        except GeoDataError as e:
            raise GeoDataError(f"feature {props['nome']!r}: {e}")


def validate_meta(meta: Any) -> None:
    if not isinstance(meta, dict):
        raise GeoDataError("metadados: deve ser um objecto JSON")
    em_falta = [k for k in META_OBRIGATORIA if meta.get(k) in (None, "")]
    if em_falta:
        raise GeoDataError(f"metadados: campos obrigatórios em falta {em_falta}")
    if not isinstance(meta["oficial"], bool):
        raise GeoDataError("metadados: 'oficial' deve ser true ou false")


def load_province_layer(geo_dir: Path) -> tuple[Optional[ProvinceLayer], str]:
    """Devolve (camada, estado). Nunca levanta: um ficheiro inválido deixa a camada indisponível e fica nos logs."""
    gj, mt = Path(geo_dir) / GEOJSON_NAME, Path(geo_dir) / META_NAME
    if not gj.exists() and not mt.exists():
        return None, ESTADO_NAO_INSTALADO
    try:
        if not gj.exists() or not mt.exists():
            raise GeoDataError(f"instalação incompleta: são precisos {GEOJSON_NAME} e {META_NAME}")
        raw = gj.read_bytes()
        collection = json.loads(raw.decode("utf-8"))
        meta = json.loads(mt.read_text(encoding="utf-8"))
        validate_collection(collection)
        validate_meta(meta)
    except (GeoDataError, ValueError, OSError) as e:      # ValueError cobre JSON inválido e UnicodeDecodeError
        log.error("limites provinciais inválidos, camada desactivada: %s", e)
        return None, ESTADO_INVALIDO
    versao = hashlib.sha256(raw + mt.read_bytes()).hexdigest()[:16]
    log.info("limites provinciais carregados: %d unidades (%s)", len(collection["features"]), meta["fonte"])
    return ProvinceLayer(collection, meta, versao), ESTADO_DISPONIVEL

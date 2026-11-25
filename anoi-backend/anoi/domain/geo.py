from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em linha recta (círculo máximo) entre dois pontos, em km. Não é distância de gasoduto."""
    p1, p2 = radians(lat1), radians(lat2)
    dphi, dlmb = p2 - p1, radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(p1) * cos(p2) * sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


# Níveis de precisão geográfica dos pontos de focos (ver GET /map/meta).
PRECISAO_TOCHA = "tocha_unica"                  # coordenada de detecção de uma única tocha (GFMR)
PRECISAO_CENTROIDE = "centroide_multi_tocha"    # centroide ponderado de várias tochas do mesmo local


def classify_precision(n_tochas: int) -> str:
    """Um local com uma só tocha usa a coordenada dessa tocha; com várias, o ponto é um centroide derivado."""
    return PRECISAO_TOCHA if n_tochas <= 1 else PRECISAO_CENTROIDE


def max_spread_km(pontos: list[tuple[float, float]]) -> float | None:
    """Maior distância em linha recta entre dois pontos (lat, lon), em km; None com menos de dois pontos."""
    if len(pontos) < 2:
        return None
    return max(haversine_km(a[0], a[1], b[0], b[1]) for i, a in enumerate(pontos) for b in pontos[i + 1:])

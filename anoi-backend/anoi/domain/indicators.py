"""Indicadores de queima por local: persistência, tendência, participação e magnitude."""
from __future__ import annotations

from typing import Mapping, Optional

Series = Mapping[int, float]

# Limiares de magnitude em milhões de m³/ano, calibrados para a escala de Angola (2025: máximo ≈ 862).
MAGNITUDE_THRESHOLDS = ((500.0, 5), (200.0, 4), (80.0, 3), (40.0, 2), (10.0, 1))


def persistence(series: Series, years: int = 5, end_year: Optional[int] = None) -> float:
    """Fração dos últimos `years` anos civis com queima > 0 (anos em falta contam como zero)."""
    if years < 1:
        raise ValueError("years deve ser >= 1")
    if not series:
        return 0.0
    end = end_year if end_year is not None else max(series)
    janela = range(end - years + 1, end + 1)
    return sum(1 for y in janela if series.get(y, 0.0) > 0) / years


def trend(v_inicial: Optional[float], v_final: Optional[float]) -> Optional[float]:
    """Variação relativa (v_final - v_inicial) / v_inicial; None se a base for nula ou em falta."""
    if v_inicial is None or v_final is None or v_inicial <= 0:
        return None
    return (v_final - v_inicial) / v_inicial


def share(parte: float, total: float) -> Optional[float]:
    return None if not total else parte / total


def yoy(series: Series, year: int) -> Optional[float]:
    return trend(series.get(year - 1), series.get(year))


def magnitude_tier(volume_mm3: float) -> int:
    for limiar, nota in MAGNITUDE_THRESHOLDS:
        if volume_mm3 >= limiar:
            return nota
    return 0


def auto_magnitude_note(series: Series, end_year: int, trend_years: int = 3) -> int:
    """Nota 0-5 de magnitude e tendência: escala do volume final, +1 se cresce >= 50 % (ou nasce do zero), -1 se cai >= 30 %."""
    v_fin = series.get(end_year, 0.0)
    v_ini = series.get(end_year - trend_years, 0.0)
    nota = magnitude_tier(v_fin)
    if v_fin > 0 and v_ini <= 0:
        nota += 1
    else:
        t = trend(v_ini, v_fin)
        if t is not None and t >= 0.5:
            nota += 1
        elif t is not None and t <= -0.3:
            nota -= 1
    return max(0, min(5, nota))


def auto_persistence_note(series: Series, end_year: int, years: int = 5) -> int:
    return int(round(5 * persistence(series, years, end_year)))


def series_confidence(series: Series) -> float:
    """Campo de confiança «série de queima com pelo menos três anos»: 1, 0,5 ou 0."""
    anos = sum(1 for v in series.values() if v > 0)
    return 1.0 if anos >= 3 else 0.5 if anos >= 1 else 0.0

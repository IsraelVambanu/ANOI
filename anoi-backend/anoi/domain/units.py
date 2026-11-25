"""Conversões de unidades (as mesmas usadas pelo relatório do Banco Mundial: 1 m³ = 35,315 scf; 1 020 BTU/scf)."""
from __future__ import annotations

M3_TO_SCF = 35.315
BTU_PER_SCF = 1020.0
DAYS_PER_YEAR = 365


def mm3_year_to_mmscfd(mm3_por_ano: float) -> float:
    """Milhões de m³ por ano -> milhões de scf por dia."""
    return mm3_por_ano * M3_TO_SCF / DAYS_PER_YEAR


def mmscfd_to_mm3_year(mmscfd: float) -> float:
    return mmscfd * DAYS_PER_YEAR / M3_TO_SCF


def bcm_to_mm3(bcm: float) -> float:
    return bcm * 1000.0

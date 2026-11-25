"""Ponto de equilíbrio e sensibilidade (proposta, secção 5.2). TODOS os resultados são ILUSTRATIVOS.

Volume de equilíbrio (MMBtu/ano) = I × (FRC + o) ÷ (P − c),  FRC = r(1+r)^n ÷ ((1+r)^n − 1)
I = investimento (US$), r = taxa de desconto, n = horizonte (anos), o = opex fixo anual (fração de I),
c = custo variável (US$/MMBtu), P = preço de venda (US$/MMBtu).

Ignora impostos, royalties, tarifas de acesso, declínio de produção, arranque, receitas de líquidos e a diferença
entre volume queimado e volume recolhível.
"""
from __future__ import annotations

from typing import Iterable, Optional

from .errors import DomainError
from .units import BTU_PER_SCF, DAYS_PER_YEAR

DEFAULTS = {"c": 0.30, "r": 0.10, "n": 15, "o": 0.04}
DEFAULT_INVESTMENTS = (50e6, 100e6, 200e6, 300e6)
DEFAULT_PRICES = (0.5, 1.0, 2.0, 3.0, 4.0)
DEFAULT_FRACTIONS = tuple(round(0.25 + 0.05 * i, 2) for i in range(16))  # 25 % ... 100 %
LABEL = "ILUSTRATIVO"


def _check(inv: float, c: float, r: float, n: float, o: float) -> None:
    if inv <= 0:
        raise DomainError("O investimento deve ser superior a zero")
    if r <= 0 or r >= 1:
        raise DomainError("A taxa de desconto r deve estar entre 0 e 1 (exclusivo)")
    if n < 1 or n != int(n):
        raise DomainError("O horizonte n deve ser um número inteiro de anos >= 1")
    if o < 0:
        raise DomainError("O opex fixo o não pode ser negativo")
    if c < 0:
        raise DomainError("O custo variável c não pode ser negativo")


def frc(r: float, n: int) -> float:
    """Fator de recuperação de capital."""
    return r * (1 + r) ** n / ((1 + r) ** n - 1)


def breakeven_volume_mmscfd(inv: float, preco: float, c: float = DEFAULTS["c"], r: float = DEFAULTS["r"],
                            n: int = DEFAULTS["n"], o: float = DEFAULTS["o"]) -> Optional[float]:
    """Volume (MMscf/d) a vender para o projecto se pagar; None se o preço não cobre o custo variável."""
    _check(inv, c, r, n, o)
    if preco <= c:
        return None
    mmbtu_ano = inv * (frc(r, int(n)) + o) / (preco - c)
    return mmbtu_ano / DAYS_PER_YEAR / BTU_PER_SCF  # (MMBtu/d) ÷ (BTU/scf) = MMscf/d


def breakeven_price(inv: float, fracao: float, queima_mmscfd: float, c: float = DEFAULTS["c"],
                    r: float = DEFAULTS["r"], n: int = DEFAULTS["n"], o: float = DEFAULTS["o"]) -> float:
    """Preço de equilíbrio (US$/MMBtu) ao aproveitar `fracao` (0-1] do gás queimado."""
    _check(inv, c, r, n, o)
    if not 0 < fracao <= 1:
        raise DomainError("A fração aproveitada deve estar em (0, 1]")
    if queima_mmscfd <= 0:
        raise DomainError("O volume queimado deve ser superior a zero")
    mmbtu_ano = fracao * queima_mmscfd * BTU_PER_SCF * DAYS_PER_YEAR
    return c + inv * (frc(r, int(n)) + o) / mmbtu_ano


def volume_result(inv: float, preco: float, queima_mmscfd: Optional[float], **par) -> dict:
    p = {**DEFAULTS, **par}
    vol = breakeven_volume_mmscfd(inv, preco, **p)
    res = {
        "rotulo": LABEL,
        "investimento_usd": inv,
        "preco_usd_mmbtu": preco,
        "parametros": p,
        "volume_equilibrio_mmscfd": None if vol is None else round(vol, 2),
        "queima_referencia_mmscfd": queima_mmscfd,
        "fracao_do_queimado": None,
        "fecha": False,
    }
    if vol is None:
        res["mensagem"] = "O preço não cobre o custo variável: o projecto nunca se paga neste cenário."
    elif queima_mmscfd:
        fr = vol / queima_mmscfd
        res["fracao_do_queimado"] = round(fr, 3)
        res["fecha"] = fr <= 1
        res["mensagem"] = ("Exige vender cerca de {:.0%} do gás queimado.".format(fr) if fr <= 1 else
                           "Exige mais gás do que o queimado ({:.0%}): não fecha neste cenário.".format(fr))
    else:
        res["mensagem"] = "Sem volume queimado de referência: não é possível comparar."
    return res


def price_result(inv: float, fracao: float, queima_mmscfd: float, **par) -> dict:
    p = {**DEFAULTS, **par}
    preco = breakeven_price(inv, fracao, queima_mmscfd, **p)
    return {"rotulo": LABEL, "investimento_usd": inv, "fracao_aproveitada": fracao,
            "queima_referencia_mmscfd": queima_mmscfd, "parametros": p,
            "preco_equilibrio_usd_mmbtu": round(preco, 3)}


def grid(queima_mmscfd: float, investimentos: Iterable[float] = DEFAULT_INVESTMENTS,
         precos: Iterable[float] = DEFAULT_PRICES, **par) -> dict:
    """Tabela da proposta: volume de equilíbrio (MMscf/d) e % do gás queimado por investimento × preço."""
    p = {**DEFAULTS, **par}
    precos, investimentos = list(precos), list(investimentos)
    linhas = []
    for inv in investimentos:
        celulas = []
        for pr in precos:
            v = breakeven_volume_mmscfd(inv, pr, **p)
            celulas.append({"preco_usd_mmbtu": pr, "volume_mmscfd": None if v is None else round(v, 1),
                            "pct_do_queimado": None if v is None else round(100 * v / queima_mmscfd),
                            "fecha": v is not None and v <= queima_mmscfd})
        linhas.append({"investimento_usd": inv, "celulas": celulas})
    return {"rotulo": LABEL, "queima_referencia_mmscfd": queima_mmscfd, "parametros": p,
            "precos_usd_mmbtu": precos, "linhas": linhas}


def curves(queima_mmscfd: float, investimentos: Iterable[float] = DEFAULT_INVESTMENTS,
           fracoes: Iterable[float] = DEFAULT_FRACTIONS, henry_hub: Optional[float] = None, **par) -> dict:
    """Dados do gráfico: preço de equilíbrio vs fração aproveitada, uma linha por nível de investimento."""
    p = {**DEFAULTS, **par}
    series = [{"investimento_usd": inv,
               "pontos": [{"fracao": f, "preco_equilibrio_usd_mmbtu": round(breakeven_price(inv, f, queima_mmscfd, **p), 3)}
                          for f in fracoes]} for inv in investimentos]
    return {"rotulo": LABEL, "titulo": "Preço de equilíbrio vs volume aproveitado (ILUSTRATIVO)",
            "queima_referencia_mmscfd": queima_mmscfd, "parametros": p,
            "referencia_henry_hub_usd_mmbtu": henry_hub, "series": series}

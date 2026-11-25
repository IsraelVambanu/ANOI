"""Matriz de priorização com pesos ajustáveis e desconto por confiança dos dados (proposta, secção 5.1).

pontuação bruta    = Σ nota_i × peso_i / 5            (notas 0-5, pesos somam 100 -> resultado 0-100)
confiança C        = média dos seis campos de contexto (1, 0,5 ou 0)
pontuação ajustada = bruta × (0,5 + 0,5 × C)

NOTA: os pesos iniciais da proposta (20, 25, 10, 20, 15) somam 90, não 100. Para reproduzir os números do pitch
(bruta 68, ajustada 48) os pesos usam-se tal como estão; `normalizar=True` reescala-os para somarem 100.
A pontuação NÃO é uma probabilidade de sucesso nem uma recomendação de investimento.
"""
from __future__ import annotations

from typing import Mapping, Optional

from .errors import DomainError

CRITERIA = ("persistencia", "magnitude", "producao", "infra", "economico")
DEFAULT_WEIGHTS = {"persistencia": 20.0, "magnitude": 25.0, "producao": 10.0, "infra": 20.0, "economico": 15.0}
CONFIDENCE_FIELDS = ("bloco_operador", "destino", "distancia", "capacidade", "direitos", "serie")
CONFIDENCE_VALUES = (0.0, 0.5, 1.0)
# Critério sem dados: nota neutra (não favorece nem penaliza; o desconto de confiança trata a falta de informação).
NEUTRAL_NOTE = 2.5

CRITERIA_LABELS = {
    "persistencia": "Persistência da queima",
    "magnitude": "Magnitude e tendência",
    "producao": "Contexto de produção",
    "infra": "Contexto de infraestruturas",
    "economico": "Potencial económico preliminar",
}
CONFIDENCE_LABELS = {
    "bloco_operador": "Bloco e operador",
    "destino": "Destino candidato",
    "distancia": "Distância ao destino",
    "capacidade": "Capacidade do destino",
    "direitos": "Direitos sobre o gás",
    "serie": "Série de queima com pelo menos três anos",
}


def _num(valor, nome: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise DomainError(f"'{nome}' deve ser um número")
    if valor != valor or valor in (float("inf"), float("-inf")):
        raise DomainError(f"'{nome}' deve ser um número finito")
    return float(valor)


def resolve_weights(pesos: Optional[Mapping[str, float]] = None, normalizar: bool = False) -> tuple[dict[str, float], bool]:
    """Valida os pesos (parciais sobre os da proposta). Com `normalizar`, reescala-os para somarem 100.

    Devolve (pesos, foram_renormalizados).
    """
    base = dict(DEFAULT_WEIGHTS)
    if pesos:
        desconhecidos = set(pesos) - set(CRITERIA)
        if desconhecidos:
            raise DomainError(f"Critérios desconhecidos nos pesos: {sorted(desconhecidos)}. Válidos: {list(CRITERIA)}")
        for k, v in pesos.items():
            base[k] = _num(v, f"pesos.{k}")
    if any(v < 0 for v in base.values()):
        raise DomainError("Os pesos não podem ser negativos")
    soma = sum(base.values())
    if soma <= 0:
        raise DomainError("A soma dos pesos tem de ser superior a zero")
    if normalizar and abs(soma - 100.0) > 1e-9:
        return {k: v * 100.0 / soma for k, v in base.items()}, True
    return base, False


def validate_notes(notas: Mapping[str, float]) -> dict[str, float]:
    out = {}
    for k, v in notas.items():
        if k not in CRITERIA:
            raise DomainError(f"Critério desconhecido: {k!r}. Válidos: {list(CRITERIA)}")
        n = _num(v, f"notas.{k}")
        if not 0 <= n <= 5:
            raise DomainError(f"'notas.{k}' deve estar entre 0 e 5")
        out[k] = n
    return out


def validate_confidence(campos: Mapping[str, float]) -> dict[str, float]:
    out = {}
    for k, v in campos.items():
        if k not in CONFIDENCE_FIELDS:
            raise DomainError(f"Campo de confiança desconhecido: {k!r}. Válidos: {list(CONFIDENCE_FIELDS)}")
        n = _num(v, f"confianca.{k}")
        if n not in CONFIDENCE_VALUES:
            raise DomainError(f"'confianca.{k}' deve ser 0, 0.5 ou 1")
        out[k] = n
    return out


def raw_score(notas: Mapping[str, float], pesos: Mapping[str, float]) -> float:
    return sum(notas[k] * pesos[k] for k in CRITERIA) / 5.0


def confidence(campos: Mapping[str, float]) -> float:
    return sum(campos[k] for k in CONFIDENCE_FIELDS) / len(CONFIDENCE_FIELDS)


def adjusted_score(bruta: float, c: float) -> float:
    return bruta * (0.5 + 0.5 * c)


def score(notas: Mapping[str, float], campos: Mapping[str, float], pesos: Optional[Mapping[str, float]] = None,
          origens: Optional[Mapping[str, str]] = None, normalizar: bool = False) -> dict:
    """Pontuação completa e explicável. `notas` e `campos` têm de cobrir todos os critérios/campos."""
    w, renorm = resolve_weights(pesos, normalizar)
    notas = validate_notes(notas)
    campos = validate_confidence(campos)
    faltam = [k for k in CRITERIA if k not in notas]
    if faltam:
        raise DomainError(f"Faltam notas para: {faltam}")
    faltam = [k for k in CONFIDENCE_FIELDS if k not in campos]
    if faltam:
        raise DomainError(f"Faltam campos de confiança: {faltam}")
    bruta = raw_score(notas, w)
    c = confidence(campos)
    ajustada = adjusted_score(bruta, c)
    soma_pesos = sum(w.values())
    origens = origens or {}
    return {
        "bruta": round(bruta, 1),
        "confianca": round(c, 3),
        "ajustada": round(ajustada, 1),
        "desconto_confianca": round(0.5 + 0.5 * c, 3),
        "soma_pesos": round(soma_pesos, 2),
        "maximo_possivel": round(soma_pesos, 2),
        "bruta_0_100": round(100 * bruta / soma_pesos, 1),
        "ajustada_0_100": round(100 * ajustada / soma_pesos, 1),
        "pesos": {k: round(v, 2) for k, v in w.items()},
        "pesos_renormalizados": renorm,
        "criterios": [
            {"criterio": k, "rotulo": CRITERIA_LABELS[k], "nota": notas[k], "peso": round(w[k], 2),
             "contributo": round(notas[k] * w[k] / 5.0, 2), "origem": origens.get(k, "n/d")}
            for k in CRITERIA
        ],
        "campos_confianca": [
            {"campo": k, "rotulo": CONFIDENCE_LABELS[k], "valor": campos[k], "origem": origens.get(f"conf:{k}", "n/d")}
            for k in CONFIDENCE_FIELDS
        ],
        "aviso": "Pontuação de triagem: não é probabilidade de sucesso nem recomendação de investimento.",
    }

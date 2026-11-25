"""Leitura e validação de parâmetros de query e corpo JSON."""
from __future__ import annotations

from typing import Any, Mapping, Optional

from flask import request

from .errors import ApiError


def _bad(nome: str, msg: str) -> ApiError:
    return ApiError(f"Parâmetro '{nome}' inválido: {msg}", details={"parametro": nome})


def q_float(nome: str, default: Optional[float] = None, minimo: Optional[float] = None, maximo: Optional[float] = None,
            args: Optional[Mapping] = None) -> Optional[float]:
    args = request.args if args is None else args
    raw = args.get(nome)
    if raw is None or raw == "":
        return default
    try:
        v = float(raw.replace(",", ".")) if isinstance(raw, str) else float(raw)
    except ValueError:
        raise _bad(nome, "deve ser um número")
    if v != v or v in (float("inf"), float("-inf")):
        raise _bad(nome, "deve ser finito")
    if minimo is not None and v < minimo:
        raise _bad(nome, f"deve ser >= {minimo}")
    if maximo is not None and v > maximo:
        raise _bad(nome, f"deve ser <= {maximo}")
    return v


def q_int(nome: str, default: Optional[int] = None, minimo: Optional[int] = None, maximo: Optional[int] = None) -> Optional[int]:
    raw = request.args.get(nome)
    if raw is None or raw == "":
        return default
    try:
        v = int(raw)
    except ValueError:
        raise _bad(nome, "deve ser um inteiro")
    if minimo is not None and v < minimo:
        raise _bad(nome, f"deve ser >= {minimo}")
    if maximo is not None and v > maximo:
        raise _bad(nome, f"deve ser <= {maximo}")
    return v


def q_bool(nome: str, default: bool = False) -> bool:
    raw = request.args.get(nome)
    if raw is None or raw == "":
        return default
    if raw.lower() in ("1", "true", "sim", "yes"):
        return True
    if raw.lower() in ("0", "false", "nao", "não", "no"):
        return False
    raise _bad(nome, "deve ser true ou false")


def q_choice(nome: str, opcoes: tuple[str, ...], default: str) -> str:
    raw = request.args.get(nome, default)
    if raw not in opcoes:
        raise _bad(nome, f"deve ser um de {list(opcoes)}")
    return raw


def json_body(required: bool = False) -> dict:
    if request.content_length in (None, 0) and not request.data:
        if required:
            raise ApiError("O corpo do pedido deve ser JSON")
        return {}
    corpo = request.get_json(silent=True)
    if corpo is None:
        raise ApiError("Corpo inválido: envie JSON com Content-Type: application/json")
    if not isinstance(corpo, dict):
        raise ApiError("O corpo JSON deve ser um objecto")
    return corpo


def b_float(corpo: Mapping, nome: str, default: Optional[float] = None) -> Optional[float]:
    if nome not in corpo or corpo[nome] is None:
        return default
    v = corpo[nome]
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise _bad(nome, "deve ser um número")
    if v != v or v in (float("inf"), float("-inf")):
        raise _bad(nome, "deve ser finito")
    return float(v)


def b_map(corpo: Mapping, nome: str) -> Optional[dict]:
    v = corpo.get(nome)
    if v is None:
        return None
    if not isinstance(v, dict):
        raise _bad(nome, "deve ser um objecto")
    return v


def model_params(source: Mapping[str, Any], from_body: bool) -> dict:
    """Parâmetros do modelo económico (r, n, o, c) com validação de tipo; os limites finos são validados no domínio."""
    out = {}
    for k in ("r", "o", "c"):
        v = b_float(source, k) if from_body else q_float(k)
        if v is not None:
            out[k] = v
    n = source.get("n") if from_body else (q_int("n") if request.args.get("n") not in (None, "") else None)
    if n is not None:
        if isinstance(n, bool) or not isinstance(n, (int, float)) or n != int(n):
            raise _bad("n", "deve ser um inteiro")
        out["n"] = int(n)
    return out

"""Configuração por variáveis de ambiente (prefixo ANOI_)."""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _csv(valor: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in valor.split(",") if x.strip())


@dataclass(frozen=True)
class Settings:
    env: str = "production"                    # production | development | testing
    data_dir: Path = ROOT / "data"
    cors_origins: tuple[str, ...] = ()         # ex.: "http://localhost:8501,https://anoi.exemplo.ao" ou "*"
    api_key: str | None = None                 # se definida, exige o cabeçalho X-API-Key
    log_level: str = "INFO"
    cache_seconds: int = 300                   # Cache-Control dos GET de dados
    max_page_size: int = 200
    henry_hub_2025: float = 3.52               # US$/MMBtu, referência da proposta (preço de hub, não de produtor)

    @classmethod
    def from_env(cls, **overrides) -> "Settings":
        e = os.environ
        s = cls(
            env=e.get("ANOI_ENV", cls.env),
            data_dir=Path(e.get("ANOI_DATA_DIR", str(cls.data_dir))),
            cors_origins=_csv(e.get("ANOI_CORS_ORIGINS", "")),
            api_key=e.get("ANOI_API_KEY") or None,
            log_level=e.get("ANOI_LOG_LEVEL", cls.log_level).upper(),
            cache_seconds=int(e.get("ANOI_CACHE_SECONDS", cls.cache_seconds)),
            max_page_size=int(e.get("ANOI_MAX_PAGE_SIZE", cls.max_page_size)),
            henry_hub_2025=float(e.get("ANOI_HENRY_HUB_2025", cls.henry_hub_2025)),
        )
        return replace(s, **overrides) if overrides else s

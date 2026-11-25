"""Fábrica da aplicação: configuração, logging, segurança, erros JSON e registo das rotas."""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
import uuid
from typing import Optional

from flask import Flask, g, jsonify, request
from werkzeug.exceptions import HTTPException

from .. import __version__
from ..config import Settings
from ..data.repository import DataError, Repository
from ..domain.errors import DomainError
from ..services import NotFound, Service
from .errors import ApiError, UnauthorizedError
from .routes import bp

log = logging.getLogger("anoi.api")
PUBLIC_PATHS = {"/api/v1/health", "/api/v1/ready", "/api/v1/", "/api/v1"}


def create_app(settings: Optional[Settings] = None, repository: Optional[Repository] = None) -> Flask:
    settings = settings or Settings.from_env()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    app = Flask(__name__)
    app.json.ensure_ascii = False          # mantém acentos nas respostas
    app.json.sort_keys = False
    app.config["JSON_AS_ASCII"] = False
    app.config["MAX_CONTENT_LENGTH"] = 256 * 1024   # corpos JSON pequenos; protege contra abusos
    app.extensions["anoi_settings"] = settings

    repo = repository or Repository.load(settings.data_dir)
    app.extensions["anoi_repo"] = repo
    app.extensions["anoi_service"] = Service(repo, settings.henry_hub_2025)
    app.extensions["anoi_started"] = time.time()
    app.extensions["anoi_version"] = __version__

    app.register_blueprint(bp, url_prefix="/api/v1")

    # ------------------------------------------------------------ pedidos
    @app.before_request
    def _begin():
        g.t0 = time.perf_counter()
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        if request.method == "OPTIONS" or not settings.api_key or request.path in PUBLIC_PATHS:
            return None
        chave = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(chave.encode(), settings.api_key.encode()):
            raise UnauthorizedError("Chave de API em falta ou inválida (cabeçalho X-API-Key)")
        return None

    @app.after_request
    def _end(resp):
        resp.headers["X-Request-ID"] = getattr(g, "request_id", "-")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        origem = request.headers.get("Origin")
        if origem and ("*" in settings.cors_origins or origem in settings.cors_origins):
            resp.headers["Access-Control-Allow-Origin"] = "*" if "*" in settings.cors_origins else origem
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key, X-Request-ID"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers["Access-Control-Expose-Headers"] = "X-Request-ID, Content-Disposition"
        if request.method == "GET" and resp.status_code == 200 and request.path.startswith("/api/v1/") \
                and request.path not in PUBLIC_PATHS and not resp.direct_passthrough:
            resp.headers["Cache-Control"] = f"private, max-age={settings.cache_seconds}"
            resp.set_etag(hashlib.sha1(resp.get_data()).hexdigest()[:20])
            resp.make_conditional(request)
        elif "Cache-Control" not in resp.headers:
            resp.headers["Cache-Control"] = "no-store"
        ms = (time.perf_counter() - getattr(g, "t0", time.perf_counter())) * 1000
        log.info("%s %s %s %.1fms rid=%s", request.method, request.path, resp.status_code, ms, getattr(g, "request_id", "-"))
        return resp

    # -------------------------------------------------------------- erros
    def _err(status: int, code: str, message: str, details=None):
        corpo = {"erro": {"codigo": code, "mensagem": message, "pedido_id": getattr(g, "request_id", None)}}
        if details is not None:
            corpo["erro"]["detalhes"] = details
        return jsonify(corpo), status

    @app.errorhandler(ApiError)
    def _api(e: ApiError):
        return _err(e.status, e.code, e.message, e.details)

    @app.errorhandler(NotFound)
    def _nf(e: NotFound):
        return _err(404, "nao_encontrado", str(e.args[0]))

    @app.errorhandler(DomainError)
    def _dom(e: DomainError):
        return _err(422, "parametro_invalido", str(e))

    @app.errorhandler(HTTPException)
    def _http(e: HTTPException):
        codigos = {404: "nao_encontrado", 405: "metodo_nao_permitido", 413: "corpo_demasiado_grande",
                   415: "tipo_nao_suportado"}
        return _err(e.code or 500, codigos.get(e.code or 500, "erro_http"), e.description or e.name)

    @app.errorhandler(DataError)
    def _data(e: DataError):
        log.error("erro de dados: %s", e)
        return _err(503, "dados_indisponiveis", "Os dados não estão disponíveis ou são inválidos.")

    @app.errorhandler(Exception)
    def _any(e: Exception):
        log.exception("erro não tratado rid=%s", getattr(g, "request_id", "-"))
        return _err(500, "erro_interno", "Erro interno. Indique o pedido_id ao administrador.")

    @app.get("/")
    def _root():
        return jsonify({"nome": "ANOI - Angola Opportunity Intelligence", "versao": __version__, "api": "/api/v1/"})

    return app

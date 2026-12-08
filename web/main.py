"""Servidor Web do Googol (Meta 2): FastAPI + Jinja2, arquitetura MVC.

    python -m web.main                 # http://localhost:8080
    uvicorn web.main:app --port 8080

A Gateway da Meta 1 deve estar a correr: endereco em GOOGOL_GATEWAY (host:porta)
ou no config.properties.

Organizacao (MVC):
    models.py         dados (M)          templates/ + static/   paginas (V)
    routes_*.py       controllers (C)    services/              acesso a Gateway, GitHub, LLM
"""
import os
import secrets

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from web import routes_api, routes_auth, routes_pages, routes_stats
from web.env import load_env
from web.services.gateway import GatewayUnavailable
from web.services.github import GithubNotConfigured
from web.templating import BASE_DIR, render

load_env()   # le o .env (GITHUB_CLIENT_ID, ...) antes de qualquer outra coisa usar o ambiente

app = FastAPI(title="Googol")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
# Sessao em cookie assinado (guarda o token OAuth do GitHub). Sem SESSION_SECRET usa uma chave
# aleatoria: funciona, mas as sessoes perdem-se quando o servidor reinicia.
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SESSION_SECRET") or secrets.token_hex(32),
                   same_site="lax", max_age=8 * 3600)
app.include_router(routes_pages.router)
app.include_router(routes_auth.router)
app.include_router(routes_api.router)
app.include_router(routes_stats.router)     # pagina /stats + WebSocket /ws/stats


@app.exception_handler(GatewayUnavailable)
async def gateway_unavailable(request: Request, exc: GatewayUnavailable):
    """Gateway em baixo ou sem Barrels: pagina de erro 503 em vez de um traceback."""
    return render(request, "error.html", {"message": str(exc),
                                          "hint": "Verifique se a Gateway e pelo menos um Barrel estão a correr."},
                  status_code=503)


@app.exception_handler(GithubNotConfigured)
async def github_not_configured(request: Request, exc: GithubNotConfigured):
    return render(request, "error.html", {"message": str(exc)}, status_code=503)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web.main:app", host="0.0.0.0", port=8080)

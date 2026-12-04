"""Servidor Web do Googol (Meta 2): FastAPI + Jinja2, arquitetura MVC.

    python -m web.main                 # http://localhost:8080
    uvicorn web.main:app --port 8080

A Gateway da Meta 1 deve estar a correr: endereco em GOOGOL_GATEWAY (host:porta)
ou no config.properties.

Organizacao (MVC):
    models.py         dados (M)          templates/ + static/   paginas (V)
    routes_*.py       controllers (C)    services/              acesso a Gateway, GitHub, LLM
"""
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from web import routes_pages
from web.services.gateway import GatewayUnavailable
from web.templating import BASE_DIR, render

app = FastAPI(title="Googol")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(routes_pages.router)
# Dinis: app.include_router(routes_stats.router)      (pagina /stats + WebSocket /ws/stats)
# Joao:  app.include_router(routes_auth.router); app.include_router(routes_api.router)
#        + SessionMiddleware (sessao com o token OAuth do GitHub)


@app.exception_handler(GatewayUnavailable)
async def gateway_unavailable(request: Request, exc: GatewayUnavailable):
    """Gateway em baixo ou sem Barrels: pagina de erro 503 em vez de um traceback."""
    return render(request, "error.html", {"message": str(exc)}, status_code=503)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("web.main:app", host="0.0.0.0", port=8080)

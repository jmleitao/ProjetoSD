"""Controllers das paginas HTML (o "C" do MVC): indexar, pesquisar, backlinks.

Sao funcoes `def` normais (nao async): as chamadas gRPC bloqueiam, e o FastAPI corre
as funcoes `def` numa pool de threads, sem bloquear o event loop.
"""
from urllib.parse import urldefrag, urlparse

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse

from web.services.gateway import GatewayService, get_gateway
from web.templating import render

router = APIRouter()


@router.get("/")
def home(request: Request):
    return render(request, "index.html", {"message": request.query_params.get("msg")})


@router.post("/index")
def index_url(request: Request, url: str = Form(...), gateway: GatewayService = Depends(get_gateway)):
    """Indexar novo URL. So http/https; o fragmento (#...) e removido."""
    url = urldefrag(url.strip())[0]
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return render(request, "index.html",
                      {"error": "Indique um URL completo que comece por http:// ou https://"},
                      status_code=400)
    gateway.index_url(url)
    return render(request, "index.html", {"message": f"URL enviado para indexacao: {url}"})


@router.get("/search")
def search(request: Request, q: str = "", page: int = Query(0, ge=0),
           gateway: GatewayService = Depends(get_gateway)):
    """Pesquisar: resultados de 10 em 10, ordenados por numero de backlinks."""
    q = q.strip()
    if not q:
        return RedirectResponse("/", status_code=303)
    return render(request, "results.html", {"q": q, "result": gateway.search(q, page)})


@router.get("/backlinks")
def backlinks(request: Request, url: str, gateway: GatewayService = Depends(get_gateway)):
    """Paginas conhecidas com ligacao para `url`."""
    return render(request, "backlinks.html", {"url": url, "urls": gateway.backlinks(url)})

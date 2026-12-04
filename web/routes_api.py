"""Endpoints JSON chamados por AJAX (fetch) a partir das paginas de resultados.

Respondem sempre com JSON, para o JavaScript os mostrar sem recarregar a pagina.
"""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse

from web.services.gateway import GatewayService, get_gateway
from web.services.github import GithubAuthError, GithubClient, GithubError, get_github

router = APIRouter(prefix="/api")


@router.post("/github/index")
def github_index(request: Request, q: str = Form(...),
                 github: GithubClient = Depends(get_github),
                 gateway: GatewayService = Depends(get_gateway)):
    """Indexa os URLs de 5 ficheiros do GitHub que contenham os termos `q`.

    Precisa de login (token OAuth na sessao). Cada URL vai para a fila da Gateway com
    prioridade, como se o utilizador o tivesse indexado a mao.
    """
    token = request.session.get("github_token")
    if not token:
        return JSONResponse({"error": "Entre com o GitHub primeiro.", "login_url": "/auth/login"}, 401)
    try:
        files = github.search_code(token, q.strip())
    except GithubAuthError as e:
        request.session.pop("github_token", None)       # token invalido: obriga a novo login
        return JSONResponse({"error": str(e), "login_url": "/auth/login"}, 401)
    except GithubError as e:
        return JSONResponse({"error": str(e)}, 502)
    for f in files:
        gateway.index_url(f.html_url)
    return {"indexed": len(files),
            "files": [{"repo": f.repo, "path": f.path, "url": f.html_url} for f in files]}

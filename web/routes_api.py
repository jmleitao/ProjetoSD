"""Endpoints JSON chamados por AJAX (fetch) a partir das páginas de resultados.

Respondem sempre com JSON, para o JavaScript os mostrar sem recarregar a página.
"""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse

from web.services.gateway import GatewayService, get_gateway
from web.services.github import GithubAuthError, GithubClient, GithubError, get_github
from web.services.llm import LlmClient, LlmError, get_llm

router = APIRouter(prefix="/api")


@router.post("/github/index")
def github_index(request: Request, q: str = Form(...),
                 github: GithubClient = Depends(get_github),
                 gateway: GatewayService = Depends(get_gateway)):
    """Indexa os URLs de 5 ficheiros do GitHub que contenham os termos `q`.

    Precisa de login (token OAuth na sessao). Cada URL vai para a fila da Gateway com
    prioridade, como se o utilizador o tivesse indexado à mão. Enviamos o URL "raw" de cada
    ficheiro (só o texto), e não a página do GitHub.
    """
    token = request.session.get("github_token")
    if not token:
        return JSONResponse({"error": "Entre com o GitHub primeiro.", "login_url": "/auth/login"}, 401)
    try:
        files = github.search_code(token, q.strip())
    except GithubAuthError as e:
        request.session.pop("github_token", None)       # token inválido: obriga a novo login
        return JSONResponse({"error": str(e), "login_url": "/auth/login"}, 401)
    except GithubError as e:
        return JSONResponse({"error": str(e)}, 502)
    for f in files:
        gateway.index_url(f.raw_url)      # conteúdo em bruto: texto simples, sem o menu do site
    return {"indexed": len(files),
            "files": [{"repo": f.repo, "path": f.path, "url": f.html_url, "indexed_url": f.raw_url}
                       for f in files]}


@router.post("/analysis")
def analysis(q: str = Form(...), page: int = Form(0),
             gateway: GatewayService = Depends(get_gateway), llm: LlmClient = Depends(get_llm)):
    """Análise textual (LLM) dos resultados da pesquisa `q`, página `page`.

    O servidor volta a pedir os resultados à Gateway (não aceita citações vindas do browser) e
    pede ao modelo uma análise com base nelas. E chamada por AJAX depois da página carregar,
    porque o modelo pode demorar segundos.
    """
    result = gateway.search(q.strip(), max(page, 0))
    if not result.results:
        return {"analysis": None, "message": "Sem resultados para analisar."}
    try:
        text = llm.analyse(q.strip(), result.results)
    except LlmError as e:
        return JSONResponse({"error": str(e)}, 503)
    return {"analysis": text, "provider": llm.provider, "model": llm.model}

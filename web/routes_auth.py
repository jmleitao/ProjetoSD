"""Controllers do login com GitHub (OAuth 2.0, authorization code flow).

Estado na sessao (cookie assinado pelo SessionMiddleware): oauth_state (so durante o login),
github_token e github_login (depois de autenticado). O token nunca vai para o browser em claro
nem para o HTML.
"""
import secrets

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from web.services.github import GithubAuthError, GithubClient, GithubError, get_github
from web.templating import render

router = APIRouter(prefix="/auth")


@router.get("/login")
def login(request: Request, next: str = "/", github: GithubClient = Depends(get_github)):
    """Passo 1: gera o `state` anti-CSRF e envia o browser para o GitHub."""
    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = state
    # so caminhos locais: evita "open redirect" para outro site
    request.session["oauth_next"] = next if next.startswith("/") and not next.startswith("//") else "/"
    return RedirectResponse(github.authorize_url(state), status_code=302)


@router.get("/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = "",
             github: GithubClient = Depends(get_github)):
    """Passos 2-3: valida o `state`, troca o `code` pelo token e guarda-o na sessao."""
    expected = request.session.pop("oauth_state", None)
    destination = request.session.pop("oauth_next", "/")
    if error:      # ex.: access_denied, se o utilizador recusou
        return render(request, "error.html", {"message": f"O GitHub recusou o login: {error}"}, 400)
    if not expected or not secrets.compare_digest(state, expected) or not code:
        return render(request, "error.html", {"message": "Pedido de login invalido (state incorreto)."}, 400)
    try:
        token = github.exchange_code(code)
        login_name = github.user_login(token)
    except GithubAuthError as e:
        return render(request, "error.html", {"message": f"Login falhado: {e}"}, 401)
    except GithubError as e:
        return render(request, "error.html", {"message": str(e)}, 502)
    request.session["github_token"] = token
    request.session["github_login"] = login_name
    return RedirectResponse(destination, status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)

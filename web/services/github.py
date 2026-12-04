"""Integracao com o GitHub por REST + OAuth 2.0 (sem bibliotecas que escondam o protocolo).

Fluxo "authorization code" (https://docs.github.com/en/apps/oauth-apps/building-oauth-apps):

  1. authorize_url(state)   -> o browser vai a github.com/login/oauth/authorize
  2. o utilizador autoriza  -> o GitHub redireciona para /auth/callback?code=...&state=...
  3. exchange_code(code)    -> POST github.com/login/oauth/access_token troca o code por um token
  4. search_code(token, q)  -> GET api.github.com/search/code com "Authorization: Bearer <token>"

O `state` (aleatorio, guardado na sessao) protege contra CSRF. O client_secret nunca sai
do servidor. Configuracao por variaveis de ambiente (ver github_from_env).
"""
import os
from typing import List
from urllib.parse import urlencode

import httpx

from web.models import GithubFile

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
API_URL = "https://api.github.com"
API_VERSION = "2022-11-28"
FILES_TO_INDEX = 5            # o enunciado pede 5 ficheiros


class GithubError(Exception):
    """Falha ao falar com o GitHub (rede, limite de pedidos, resposta inesperada)."""


class GithubAuthError(GithubError):
    """Token ausente/invalido/expirado, ou o login OAuth falhou: o utilizador tem de voltar a entrar."""


class GithubNotConfigured(GithubError):
    """Faltam GITHUB_CLIENT_ID / GITHUB_CLIENT_SECRET."""


class GithubClient:
    def __init__(self, client_id: str, client_secret: str, redirect_uri: str,
                 http: httpx.Client | None = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.http = http or httpx.Client(timeout=10.0)

    # --- OAuth 2.0 -------------------------------------------------------------------
    def authorize_url(self, state: str) -> str:
        """Passo 1: URL para onde enviar o browser. Sem 'scope': basta para ler repositorios publicos."""
        query = urlencode({"client_id": self.client_id, "redirect_uri": self.redirect_uri,
                           "state": state})
        return f"{AUTHORIZE_URL}?{query}"

    def exchange_code(self, code: str) -> str:
        """Passo 3: troca o `code` (uso unico, curta duracao) pelo access token."""
        try:
            r = self.http.post(TOKEN_URL, headers={"Accept": "application/json"}, data={
                "client_id": self.client_id, "client_secret": self.client_secret,
                "code": code, "redirect_uri": self.redirect_uri})
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise GithubError(f"Falha a obter o token do GitHub: {e}") from e
        # Erros OAuth vem com HTTP 200 e {"error": "...", "error_description": "..."}
        if "error" in body or "access_token" not in body:
            raise GithubAuthError(body.get("error_description") or body.get("error") or "resposta invalida")
        return body["access_token"]

    # --- API REST ---------------------------------------------------------------------
    def _api_get(self, token: str, path: str, params: dict | None = None):
        try:
            r = self.http.get(API_URL + path, params=params, headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": API_VERSION})
        except httpx.HTTPError as e:
            raise GithubError(f"Falha a contactar o GitHub: {e}") from e
        if r.status_code == 401:
            raise GithubAuthError("Token do GitHub invalido ou expirado.")
        if r.status_code in (403, 429):
            raise GithubError("Limite de pedidos do GitHub atingido; tente daqui a um minuto.")
        if r.status_code == 422:
            raise GithubError("O GitHub rejeitou esta pesquisa (termos invalidos).")
        if r.status_code != 200:
            raise GithubError(f"O GitHub respondeu {r.status_code}.")
        return r.json()

    def user_login(self, token: str) -> str:
        """GET /user: nome de utilizador, para mostrar 'ligado como ...'."""
        return self._api_get(token, "/user").get("login", "")

    def search_code(self, token: str, terms: str, limit: int = FILES_TO_INDEX) -> List[GithubFile]:
        """GET /search/code: ficheiros (em qualquer repositorio) que contem os termos."""
        body = self._api_get(token, "/search/code", {"q": terms, "per_page": limit})
        return [GithubFile(repo=item["repository"]["full_name"], path=item["path"],
                           html_url=item["html_url"]) for item in body.get("items", [])[:limit]]


def github_from_env() -> GithubClient:
    """Le GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET e (opcional) GITHUB_REDIRECT_URI."""
    client_id = os.environ.get("GITHUB_CLIENT_ID")
    secret = os.environ.get("GITHUB_CLIENT_SECRET")
    if not client_id or not secret:
        raise GithubNotConfigured("Defina GITHUB_CLIENT_ID e GITHUB_CLIENT_SECRET (ver README).")
    redirect = os.environ.get("GITHUB_REDIRECT_URI", "http://localhost:8080/auth/callback")
    return GithubClient(client_id, secret, redirect)


def get_github() -> GithubClient:
    """Dependencia do FastAPI; os testes substituem-na com dependency_overrides."""
    return github_from_env()

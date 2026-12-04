"""OAuth 2.0 + /search/code do GitHub, com HTTP simulado (httpx.MockTransport): sem rede."""
import unittest
from urllib.parse import parse_qs, urlparse

try:
    import httpx
    from fastapi.testclient import TestClient
    from web.main import app
    from web.models import GithubFile
    from web.services.gateway import get_gateway
    from web.services.github import (GithubAuthError, GithubClient, GithubError, get_github)
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False


def client_with(handler):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return GithubClient("CID", "SECRET", "http://localhost:8080/auth/callback", http)


ITEMS = {"items": [{"path": f"src/f{i}.py", "html_url": f"https://github.com/o/r/blob/main/src/f{i}.py",
                    "repository": {"full_name": "o/r"}} for i in range(7)]}


@unittest.skipUnless(HAVE_WEB, "fastapi/httpx nao instalados")
class GithubClientTest(unittest.TestCase):
    def test_authorize_url(self):
        url = client_with(lambda r: None).authorize_url("abc")
        parsed = urlparse(url)
        q = parse_qs(parsed.query)
        self.assertEqual(parsed.netloc + parsed.path, "github.com/login/oauth/authorize")
        self.assertEqual(q["client_id"], ["CID"])
        self.assertEqual(q["state"], ["abc"])
        self.assertEqual(q["redirect_uri"], ["http://localhost:8080/auth/callback"])
        self.assertNotIn("client_secret", url)

    def test_exchange_code_sends_secret_and_returns_token(self):
        seen = {}

        def handler(request):
            seen["url"], seen["body"] = str(request.url), parse_qs(request.content.decode())
            seen["accept"] = request.headers["accept"]
            return httpx.Response(200, json={"access_token": "tok123", "token_type": "bearer"})

        self.assertEqual(client_with(handler).exchange_code("CODE"), "tok123")
        self.assertEqual(seen["url"], "https://github.com/login/oauth/access_token")
        self.assertEqual(seen["body"]["code"], ["CODE"])
        self.assertEqual(seen["body"]["client_secret"], ["SECRET"])
        self.assertEqual(seen["accept"], "application/json")

    def test_exchange_code_oauth_error_is_http_200(self):
        handler = lambda r: httpx.Response(200, json={"error": "bad_verification_code",
                                                       "error_description": "codigo expirado"})
        with self.assertRaises(GithubAuthError) as ctx:
            client_with(handler).exchange_code("X")
        self.assertIn("codigo expirado", str(ctx.exception))

    def test_search_code_request_and_parsing(self):
        seen = {}

        def handler(request):
            seen["url"], seen["auth"] = request.url, request.headers["authorization"]
            seen["accept"] = request.headers["accept"]
            return httpx.Response(200, json=ITEMS)

        files = client_with(handler).search_code("tok", "uc pt")
        self.assertEqual(seen["url"].path, "/search/code")
        self.assertEqual(seen["url"].params["q"], "uc pt")
        self.assertEqual(seen["url"].params["per_page"], "5")
        self.assertEqual(seen["auth"], "Bearer tok")
        self.assertEqual(seen["accept"], "application/vnd.github+json")
        self.assertEqual(len(files), 5)                    # nunca mais de 5, mesmo que a API devolva mais
        self.assertEqual(files[0], GithubFile("o/r", "src/f0.py", "https://github.com/o/r/blob/main/src/f0.py"))

    def test_raw_url(self):
        f = GithubFile("o/r", "src/a b.py", "https://github.com/o/r/blob/abc123/src/a%20b.py")
        self.assertEqual(f.raw_url, "https://raw.githubusercontent.com/o/r/abc123/src/a%20b.py")
        for odd in ("https://exemplo.pt/x", "https://github.com/o/r/tree/main/x", "https://github.com/o"):
            self.assertEqual(GithubFile("o/r", "x", odd).raw_url, odd)    # nao reconhecido: fica igual

    def test_status_codes_map_to_errors(self):
        for status, exc in ((401, GithubAuthError), (403, GithubError), (429, GithubError),
                            (422, GithubError), (500, GithubError)):
            with self.assertRaises(exc, msg=str(status)):
                client_with(lambda r, s=status: httpx.Response(s, json={})).search_code("t", "a")

    def test_network_error(self):
        def handler(request):
            raise httpx.ConnectError("sem rede")
        with self.assertRaises(GithubError):
            client_with(handler).search_code("t", "a")


class FakeGithub:
    def __init__(self):
        self.token_ok, self.auth_fail, self.searched = True, False, []

    def authorize_url(self, state):
        return f"https://github.com/login/oauth/authorize?state={state}"

    def exchange_code(self, code):
        if not self.token_ok:
            raise GithubAuthError("codigo invalido")
        return "tok-" + code

    def user_login(self, token):
        return "joao"

    def search_code(self, token, terms, limit=5):
        if self.auth_fail:
            raise GithubAuthError("Token do GitHub invalido ou expirado.")
        self.searched.append((token, terms))
        return [GithubFile("o/r", f"f{i}.py", f"https://github.com/o/r/blob/main/f{i}.py") for i in range(5)]


class FakeGateway:
    def __init__(self):
        self.indexed = []

    def index_url(self, url):
        self.indexed.append(url)


@unittest.skipUnless(HAVE_WEB, "fastapi/httpx nao instalados")
class OAuthRoutesTest(unittest.TestCase):
    def setUp(self):
        self.gh, self.gw = FakeGithub(), FakeGateway()
        app.dependency_overrides[get_github] = lambda: self.gh
        app.dependency_overrides[get_gateway] = lambda: self.gw
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def _login(self):
        r = self.client.get("/auth/login", follow_redirects=False)
        state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
        return self.client.get("/auth/callback", params={"code": "C", "state": state}, follow_redirects=False)

    def test_login_redirects_to_github_with_state(self):
        r = self.client.get("/auth/login", follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["location"].startswith("https://github.com/login/oauth/authorize?state="))

    def test_callback_ok_logs_in(self):
        r = self._login()
        self.assertEqual((r.status_code, r.headers["location"]), (303, "/"))
        self.assertIn("GitHub: joao", self.client.get("/").text)

    def test_callback_rejects_wrong_state(self):
        self.client.get("/auth/login", follow_redirects=False)
        r = self.client.get("/auth/callback", params={"code": "C", "state": "forjado"})
        self.assertEqual(r.status_code, 400)

    def test_callback_without_login_step_is_rejected(self):
        self.assertEqual(self.client.get("/auth/callback", params={"code": "C", "state": "x"}).status_code, 400)

    def test_state_is_single_use(self):
        r = self.client.get("/auth/login", follow_redirects=False)
        state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
        self.client.get("/auth/callback", params={"code": "C", "state": state})
        again = self.client.get("/auth/callback", params={"code": "C", "state": state})
        self.assertEqual(again.status_code, 400)

    def test_callback_user_denied(self):
        self.client.get("/auth/login", follow_redirects=False)
        r = self.client.get("/auth/callback", params={"error": "access_denied"})
        self.assertEqual(r.status_code, 400)

    def test_callback_bad_code(self):
        self.gh.token_ok = False
        self.assertEqual(self._login().status_code, 401)

    def test_open_redirect_is_blocked(self):
        r = self.client.get("/auth/login", params={"next": "//evil.com"}, follow_redirects=False)
        state = parse_qs(urlparse(r.headers["location"]).query)["state"][0]
        cb = self.client.get("/auth/callback", params={"code": "C", "state": state}, follow_redirects=False)
        self.assertEqual(cb.headers["location"], "/")

    def test_logout(self):
        self._login()
        self.client.get("/auth/logout")
        self.assertEqual(self.client.post("/api/github/index", data={"q": "uc"}).status_code, 401)

    def test_api_requires_login(self):
        r = self.client.post("/api/github/index", data={"q": "uc"})
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["login_url"], "/auth/login")
        self.assertEqual(self.gw.indexed, [])

    def test_api_indexes_five_files(self):
        self._login()
        r = self.client.post("/api/github/index", data={"q": "uc pt"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["indexed"], 5)
        self.assertEqual(self.gh.searched, [("tok-C", "uc pt")])
        self.assertEqual(len(self.gw.indexed), 5)
        self.assertTrue(all(u.startswith("https://raw.githubusercontent.com/o/r/") for u in self.gw.indexed))
        self.assertEqual(r.json()["files"][0]["url"], "https://github.com/o/r/blob/main/f0.py")

    def test_api_expired_token_forces_new_login(self):
        self._login()
        self.gh.auth_fail = True
        self.assertEqual(self.client.post("/api/github/index", data={"q": "a"}).status_code, 401)
        self.gh.auth_fail = False
        self.assertEqual(self.client.post("/api/github/index", data={"q": "a"}).status_code, 401)  # sessao limpa

    def test_not_configured_shows_503(self):
        app.dependency_overrides.pop(get_github)
        import os
        saved = {k: os.environ.pop(k, None) for k in ("GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET")}
        try:
            r = self.client.get("/auth/login", follow_redirects=False)
            self.assertEqual(r.status_code, 503)
            self.assertIn("GITHUB_CLIENT_ID", r.text)
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()

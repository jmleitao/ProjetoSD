"""Controllers e templates: TestClient do FastAPI com uma Gateway falsa (sem gRPC)."""
import unittest

try:
    from fastapi.testclient import TestClient
    from web.main import app
    from web.models import SearchPage, SearchResult
    from web.services.gateway import GatewayUnavailable, get_gateway
    HAVE_WEB = True
except ImportError:      # fastapi/httpx nao instalados
    HAVE_WEB = False


class FakeGateway:
    def __init__(self):
        self.indexed, self.fail = [], False

    def _check(self):
        if self.fail:
            raise GatewayUnavailable("Gateway indisponivel (teste)")

    def index_url(self, url):
        self._check(); self.indexed.append(url)

    def search(self, terms, page=0):
        self._check()
        n = 10 if page == 0 else 3
        results = [SearchResult(f"Titulo {page * 10 + i}", f"http://site/{page * 10 + i}",
                                "citacao de <b>teste</b>", 10 - i) for i in range(n)]
        return SearchPage(terms, page, results, has_more=(page == 0))

    def backlinks(self, url):
        self._check()
        return ["http://quem-liga/1", "http://quem-liga/2"]


@unittest.skipUnless(HAVE_WEB, "fastapi/httpx nao instalados")
class WebPagesTest(unittest.TestCase):
    def setUp(self):
        self.gw = FakeGateway()
        app.dependency_overrides[get_gateway] = lambda: self.gw
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_home(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Indexar um URL", r.text)

    def test_index_url_strips_fragment(self):
        r = self.client.post("/index", data={"url": "https://exemplo.pt/a#x"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.gw.indexed, ["https://exemplo.pt/a"])

    def test_index_rejects_non_http(self):
        for bad in ("ftp://a.pt", "javascript:alert(1)", "exemplo.pt"):
            r = self.client.post("/index", data={"url": bad})
            self.assertEqual(r.status_code, 400, bad)
        self.assertEqual(self.gw.indexed, [])

    def test_search_first_page(self):
        r = self.client.get("/search", params={"q": "uc pt"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("Titulo 0", r.text)
        self.assertIn("Seguinte", r.text)
        self.assertNotIn("Anterior", r.text)

    def test_search_second_page_numbering_and_pager(self):
        r = self.client.get("/search", params={"q": "uc", "page": 1})
        self.assertIn('start="11"', r.text)
        self.assertIn("Anterior", r.text)
        self.assertNotIn("Seguinte", r.text)

    def test_citation_is_escaped(self):
        r = self.client.get("/search", params={"q": "uc"})
        self.assertIn("&lt;b&gt;teste&lt;/b&gt;", r.text)
        self.assertNotIn("<b>teste</b>", r.text)

    def test_empty_query_redirects_home(self):
        r = self.client.get("/search", params={"q": "  "}, follow_redirects=False)
        self.assertEqual((r.status_code, r.headers["location"]), (303, "/"))

    def test_negative_page_is_rejected(self):
        self.assertEqual(self.client.get("/search", params={"q": "a", "page": -1}).status_code, 422)

    def test_backlinks(self):
        r = self.client.get("/backlinks", params={"url": "http://a"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("http://quem-liga/2", r.text)

    def test_gateway_down_shows_503_page(self):
        self.gw.fail = True
        for path in ("/search?q=a", "/backlinks?url=http://a"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 503, path)
            self.assertIn("Serviço indisponível", r.text)

    def test_static_css(self):
        self.assertEqual(self.client.get("/static/style.css").status_code, 200)


if __name__ == "__main__":
    unittest.main()


class EnvFileTest(unittest.TestCase):
    def test_load_env(self):
        import os, tempfile
        from pathlib import Path
        from web.env import load_env
        f = Path(tempfile.mkdtemp()) / ".env"
        f.write_text('# comentario\nTESTE_A=1\nTESTE_B = "dois"\n\nTESTE_C=ja_definida\n', encoding="utf-8")
        os.environ["TESTE_C"] = "do_ambiente"
        try:
            self.assertEqual(load_env(f), 2)
            self.assertEqual((os.environ["TESTE_A"], os.environ["TESTE_B"]), ("1", "dois"))
            self.assertEqual(os.environ["TESTE_C"], "do_ambiente")   # o ambiente tem prioridade
            self.assertEqual(load_env(f.parent / "nao_existe"), 0)
        finally:
            for k in ("TESTE_A", "TESTE_B", "TESTE_C"):
                os.environ.pop(k, None)

"""Analise com LLM: Ollama/OpenAI simulados com httpx.MockTransport (sem rede, sem modelo)."""
import json
import unittest

try:
    import httpx
    from fastapi.testclient import TestClient
    from web.main import app
    from web.models import SearchPage, SearchResult
    from web.services.gateway import get_gateway
    from web.services.llm import LlmClient, LlmError, build_prompt, get_llm
    HAVE_WEB = True
except ImportError:
    HAVE_WEB = False

RESULTS = [SearchResult("Coimbra", "http://uc.pt", "A Universidade de Coimbra foi fundada em 1290.", 5),
           SearchResult("", "http://x.pt/a", "x" * 1000, 1)]


def make(provider="ollama", handler=None, **kw):
    http = httpx.Client(transport=httpx.MockTransport(handler or (lambda r: httpx.Response(500))))
    return LlmClient(provider=provider, http=http, **kw)


@unittest.skipUnless(HAVE_WEB, "fastapi/httpx nao instalados")
class LlmClientTest(unittest.TestCase):
    def test_prompt_has_terms_sources_and_truncates(self):
        p = build_prompt("universidade", RESULTS)
        self.assertIn("universidade", p)
        self.assertIn("[1] Coimbra: A Universidade de Coimbra", p)
        self.assertIn("[2] http://x.pt/a:", p)                 # sem titulo usa o URL
        self.assertNotIn("x" * 400, p)                         # citacao cortada
        self.assertIn("DADOS", p)                              # aviso anti prompt-injection

    def test_ollama_request_and_response(self):
        seen = {}

        def handler(request):
            seen["url"], seen["body"] = str(request.url), json.loads(request.content)
            return httpx.Response(200, json={"response": "  Analise gerada.  ", "done": True})

        text = make(handler=handler, ollama_model="gemma3:270m").analyse("uc", RESULTS)
        self.assertEqual(text, "Analise gerada.")
        self.assertEqual(seen["url"], "http://localhost:11434/api/generate")
        self.assertEqual(seen["body"]["model"], "gemma3:270m")
        self.assertFalse(seen["body"]["stream"])
        self.assertIn("Coimbra", seen["body"]["prompt"])

    def test_openai_request_and_response(self):
        seen = {}

        def handler(request):
            seen["url"], seen["auth"] = str(request.url), request.headers["authorization"]
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"choices": [{"message": {"content": "Resposta."}}]})

        text = make("openai", handler, openai_key="sk-teste").analyse("uc", RESULTS)
        self.assertEqual(text, "Resposta.")
        self.assertEqual(seen["url"], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(seen["auth"], "Bearer sk-teste")
        self.assertEqual(seen["body"]["messages"][0]["role"], "user")

    def test_openai_needs_key(self):
        with self.assertRaises(LlmError):
            make("openai", lambda r: httpx.Response(200, json={})).analyse("uc", RESULTS)

    def test_unknown_provider(self):
        with self.assertRaises(LlmError):
            LlmClient(provider="outro")

    def test_ollama_offline_message(self):
        def handler(request):
            raise httpx.ConnectError("recusada")
        with self.assertRaises(LlmError) as ctx:
            make(handler=handler).analyse("uc", RESULTS)
        self.assertIn("ollama serve", str(ctx.exception))

    def test_model_not_installed(self):
        with self.assertRaises(LlmError) as ctx:
            make(handler=lambda r: httpx.Response(404, json={})).analyse("uc", RESULTS)
        self.assertIn("ollama pull", str(ctx.exception))

    def test_bad_responses(self):
        for resp in (httpx.Response(500), httpx.Response(200, text="nao e json"),
                     httpx.Response(200, json={"response": "  "})):
            with self.assertRaises(LlmError):
                make(handler=lambda r, x=resp: x).analyse("uc", RESULTS)

    def test_cache_avoids_second_call(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(200, json={"response": "ok"})

        llm = make(handler=handler)
        llm.analyse("uc", RESULTS); llm.analyse("uc", RESULTS)
        self.assertEqual(len(calls), 1)
        llm.analyse("outra", RESULTS)
        self.assertEqual(len(calls), 2)


class FakeGateway:
    def __init__(self, results):
        self.results, self.asked = results, []

    def search(self, terms, page=0):
        self.asked.append((terms, page))
        return SearchPage(terms, page, list(self.results), False)


class FakeLlm:
    provider, model = "ollama", "fake"

    def __init__(self, error=None):
        self.error, self.calls = error, []

    def analyse(self, terms, results):
        if self.error:
            raise self.error
        self.calls.append((terms, len(results)))
        return "Analise <script>x</script>"


@unittest.skipUnless(HAVE_WEB, "fastapi/httpx nao instalados")
class AnalysisRouteTest(unittest.TestCase):
    def setUp(self):
        self.gw, self.llm = FakeGateway(RESULTS), FakeLlm()
        app.dependency_overrides[get_gateway] = lambda: self.gw
        app.dependency_overrides[get_llm] = lambda: self.llm
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_analysis_uses_server_side_results(self):
        r = self.client.post("/api/analysis", data={"q": " uc ", "page": "1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["model"], "fake")
        self.assertEqual(self.gw.asked, [("uc", 1)])           # o servidor pergunta a Gateway
        self.assertEqual(self.llm.calls, [("uc", 2)])

    def test_no_results_does_not_call_llm(self):
        self.gw.results = []
        r = self.client.post("/api/analysis", data={"q": "uc"})
        self.assertIsNone(r.json()["analysis"])
        self.assertEqual(self.llm.calls, [])

    def test_llm_error_is_503_json(self):
        self.llm.error = LlmError("Ollama offline")
        r = self.client.post("/api/analysis", data={"q": "uc"})
        self.assertEqual((r.status_code, r.json()["error"]), (503, "Ollama offline"))

    def test_results_page_has_analysis_box_only_with_results(self):
        self.assertIn('id="analysis"', self.client.get("/search", params={"q": "uc"}).text)
        self.gw.results = []
        self.assertNotIn('id="analysis"', self.client.get("/search", params={"q": "uc"}).text)


if __name__ == "__main__":
    unittest.main()

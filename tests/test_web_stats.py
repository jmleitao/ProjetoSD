"""Estatisticas em tempo real (pagina /stats e WebSocket /ws/stats), com uma Gateway falsa (sem rede)"""
import threading
import unittest

import grpc

from googol import googol_pb2

try:
    from fastapi.testclient import TestClient
    from web.main import app
    from web.services.stats_hub import StatsHub, get_hub, stats_to_dict
    HAVE_WEB = True
except ImportError:      #fastapi/httpx nao instalados
    HAVE_WEB = False


def make_stats(searches, barrels):
    """barrels = [(nome, tamanho, tempo medio), ...]"""
    return googol_pb2.StatsResponse(
        top_searches=searches,
        barrels=[googol_pb2.BarrelStats(name=n, index_size=s, avg_response_time=t) for n, s, t in barrels])


class FakeRpcError(grpc.RpcError):
    def code(self): return grpc.StatusCode.UNAVAILABLE


class FakeStatsStub:
    """Imita o stream getStats: envia as mensagens dadas e depois fica aberto"""
    def __init__(self, messages, fail=False):
        self.messages, self.fail = messages, fail
        self.release = threading.Event()

    def getStats(self, request):
        for m in self.messages:
            yield m
        if self.fail:
            raise FakeRpcError()
        self.release.wait()      #o stream continua aberto


@unittest.skipUnless(HAVE_WEB, "fastapi/httpx nao instalados")
class WebStatsTest(unittest.TestCase):
    def use_stub(self, stub):
        self.stub = stub
        self.hub = StatsHub(lambda: stub, retry_delay=60)
        app.dependency_overrides[get_hub] = lambda: self.hub
        return TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        if hasattr(self, "stub"):
            self.stub.release.set()

    def test_stats_page(self):
        client = self.use_stub(FakeStatsStub([]))
        r = client.get("/stats")
        self.assertEqual(r.status_code, 200)
        self.assertIn("/static/stats.js", r.text)
        self.assertIn('href="/stats"', r.text)     #link no menu

    def test_stats_to_dict(self):
        d = stats_to_dict(make_stats(["python (3)"], [("barrel1", 42, 0.123)]))
        self.assertEqual(d, {"online": True, "top_searches": ["python (3)"],
                             "barrels": [{"name": "barrel1", "index_size": 42, "avg_response_time": 0.12}]})

    def test_websocket_receives_stats(self):
        client = self.use_stub(FakeStatsStub([make_stats(["python (1)"], [("barrel1", 10, 0.5)])]))
        with client.websocket_connect("/ws/stats") as ws:
            data = ws.receive_json()
        self.assertTrue(data["online"])
        self.assertEqual(data["top_searches"], ["python (1)"])
        self.assertEqual(data["barrels"][0]["name"], "barrel1")

    def test_only_sends_when_stats_change(self):
        a = make_stats(["a (1)"], [("barrel1", 1, 0.1)])
        b = make_stats(["a (2)"], [("barrel1", 1, 0.1)])
        client = self.use_stub(FakeStatsStub([a, a, b]))      
        with client.websocket_connect("/ws/stats") as ws:
            self.assertEqual(ws.receive_json()["top_searches"], ["a (1)"])
            self.assertEqual(ws.receive_json()["top_searches"], ["a (2)"])

    def test_new_browser_gets_latest_stats(self):
        client = self.use_stub(FakeStatsStub([make_stats(["java (1)"], [])]))
        with client.websocket_connect("/ws/stats") as ws1:
            ws1.receive_json()
            with client.websocket_connect("/ws/stats") as ws2:      #liga-se depois
                self.assertEqual(ws2.receive_json()["top_searches"], ["java (1)"])

    def test_gateway_down_sends_offline(self):
        client = self.use_stub(FakeStatsStub([], fail=True))
        with client.websocket_connect("/ws/stats") as ws:
            self.assertEqual(ws.receive_json(), {"online": False})


if __name__ == "__main__":
    unittest.main()

"""GatewayService (web) e has_more da Gateway, com stubs falsos (sem rede)."""
import os
import tempfile
import unittest

import grpc

from googol import googol_pb2
from gateway import GatewayServicer
from web.services.gateway import GatewayService, GatewayUnavailable


class FakeStub:
    def __init__(self, pages=(), urls=(), has_more=False, error=None):
        self.pages, self.urls, self.has_more, self.error = pages, urls, has_more, error
        self.put = []
        self.requests = []

    def _maybe_fail(self):
        if self.error:
            raise self.error

    def putNew(self, req, timeout=None):
        self._maybe_fail(); self.put.append(req.url)

    def searchWords(self, req, timeout=None):
        self._maybe_fail(); self.requests.append(req)
        return googol_pb2.SearchWordsResponse(pages=self.pages, has_more=self.has_more)

    def getBacklinks(self, req, timeout=None):
        self._maybe_fail()
        return googol_pb2.GetBacklinksResponse(urls=self.urls)


class FakeRpcError(grpc.RpcError):
    def code(self): return grpc.StatusCode.UNAVAILABLE
    def details(self): return "sem barrels"


class GatewayServiceTest(unittest.TestCase):
    def test_search_converts_protobuf_to_models(self):
        stub = FakeStub(pages=[googol_pb2.PageInfo(url="http://a", title="A", citation="c", backlinks=3)],
                        has_more=True)
        page = GatewayService(stub).search("  uc   pt ", page=2)
        self.assertEqual(list(stub.requests[0].words), ["uc", "pt"])
        self.assertEqual(stub.requests[0].page, 2)
        self.assertEqual((page.page, page.has_more), (2, True))
        self.assertEqual((page.results[0].title, page.results[0].backlinks), ("A", 3))

    def test_index_and_backlinks(self):
        stub = FakeStub(urls=["http://x", "http://y"])
        svc = GatewayService(stub)
        svc.index_url("http://novo")
        self.assertEqual(stub.put, ["http://novo"])
        self.assertEqual(svc.backlinks("http://a"), ["http://x", "http://y"])

    def test_rpc_error_becomes_gateway_unavailable(self):
        svc = GatewayService(FakeStub(error=FakeRpcError()))
        for call in (lambda: svc.search("a"), lambda: svc.index_url("http://a"), lambda: svc.backlinks("http://a")):
            with self.assertRaises(GatewayUnavailable):
                call()


class HasMoreTest(unittest.TestCase):
    """A Gateway tem de dizer se ha pagina seguinte (o template usa-o para o botao Seguinte)."""

    def _gateway(self, n_pages):
        pages = [googol_pb2.PageInfo(url=f"http://p{i}") for i in range(n_pages)]
        g = GatewayServicer(os.path.join(tempfile.mkdtemp(), "state.json"), timeout=1, lease=60)
        g.barrels["b"] = {"address": "x", "stub": FakeStub(pages=pages), "index_size": 0,
                          "total_time": 0.0, "searches": 0}
        return g

    def test_has_more(self):
        req = lambda p: googol_pb2.SearchWordsRequest(words=["a"], page=p)
        g = self._gateway(25)
        self.assertTrue(g.searchWords(req(0), None).has_more)
        self.assertTrue(g.searchWords(req(1), None).has_more)
        last = g.searchWords(req(2), None)
        self.assertFalse(last.has_more)
        self.assertEqual(len(last.pages), 5)

    def test_exactly_ten_has_no_more(self):
        g = self._gateway(10)
        self.assertFalse(g.searchWords(googol_pb2.SearchWordsRequest(words=["a"], page=0), None).has_more)


if __name__ == "__main__":
    unittest.main()

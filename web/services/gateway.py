"""Ponte entre o servidor Web e a Gateway da Meta 1 (gRPC).

O servidor Web e apenas mais um cliente da Gateway, tal como o client.py da consola:
usa o mesmo googol.proto, por isso web e consola veem exatamente a mesma informacao.

* O canal gRPC e criado uma so vez (get_gateway) e partilhado por todos os pedidos;
  o gRPC reconecta sozinho se a Gateway reiniciar.
* Qualquer grpc.RpcError e convertido em GatewayUnavailable, que o main.py mostra como
  pagina de erro 503 (os controllers nao tratam erros gRPC).
"""
import os
from functools import lru_cache
from typing import List

import grpc

from googol import googol_pb2, googol_pb2_grpc
from googol.config import config_defaults
from web.models import SearchPage, SearchResult

TIMEOUT = 10.0   # segundos por chamada; maior que o barrel_timeout da Gateway


class GatewayUnavailable(Exception):
    """A Gateway nao responde, ou nao tem Barrels ativos."""


def default_address() -> str:
    """GOOGOL_GATEWAY=host:porta tem prioridade; senao usa o config.properties."""
    return os.environ.get("GOOGOL_GATEWAY") or config_defaults()[0]


class GatewayService:
    """Wrapper fino sobre o stub gRPC. O stub e injetavel para os testes usarem um falso."""

    def __init__(self, stub, timeout: float = TIMEOUT):
        self.stub = stub
        self.timeout = timeout

    def _call(self, method, request):
        try:
            return method(request, timeout=self.timeout)
        except grpc.RpcError as e:
            code = e.code() if hasattr(e, "code") else None
            detail = e.details() if hasattr(e, "details") else ""
            raise GatewayUnavailable(f"Gateway indisponivel ({code}): {detail}") from e

    def index_url(self, url: str) -> None:
        """Funcionalidade 1: pede a indexacao de um URL (vai para a frente da fila)."""
        self._call(self.stub.putNew, googol_pb2.PutNewRequest(url=url))

    def search(self, terms: str, page: int = 0) -> SearchPage:
        """Funcionalidades 3 e 4: paginas com todos os termos, 10 por pagina, por relevancia."""
        words = terms.split()
        reply = self._call(self.stub.searchWords,
                           googol_pb2.SearchWordsRequest(words=words, page=page))
        results = [SearchResult(p.title, p.url, p.citation, p.backlinks) for p in reply.pages]
        return SearchPage(terms=terms, page=page, results=results, has_more=reply.has_more)

    def backlinks(self, url: str) -> List[str]:
        """Funcionalidade 5: paginas conhecidas com ligacao para url."""
        reply = self._call(self.stub.getBacklinks, googol_pb2.GetBacklinksRequest(url=url))
        return list(reply.urls)


@lru_cache(maxsize=1)
def get_gateway() -> GatewayService:
    """Dependencia do FastAPI (Depends). Os testes substituem-na com dependency_overrides."""
    channel = grpc.insecure_channel(default_address())
    return GatewayService(googol_pb2_grpc.GatewayStub(channel))

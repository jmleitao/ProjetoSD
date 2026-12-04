"""Models (o "M" do MVC): estruturas de dados que circulam entre services, controllers e views.

Sao independentes do gRPC: o service converte as mensagens protobuf nestas dataclasses,
por isso os templates e os controllers nao conhecem o googol_pb2.
"""
from dataclasses import dataclass, field
from typing import List


@dataclass(frozen=True)
class SearchResult:
    """Uma pagina devolvida pela pesquisa."""
    title: str
    url: str
    citation: str
    backlinks: int          # numero de paginas com ligacao para esta (criterio de relevancia)


@dataclass
class SearchPage:
    """Uma pagina (10 resultados) de uma pesquisa."""
    terms: str              # termos tal como o utilizador os escreveu
    page: int               # 0, 1, 2, ...
    results: List[SearchResult] = field(default_factory=list)
    has_more: bool = False  # existe uma pagina seguinte?


@dataclass(frozen=True)
class GithubFile:
    """Um ficheiro de codigo devolvido por GET /search/code do GitHub."""
    repo: str               # "dono/repositorio"
    path: str               # caminho dentro do repositorio
    html_url: str           # URL da pagina do ficheiro (e este que vai para a fila de indexacao)

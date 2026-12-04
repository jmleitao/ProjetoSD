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
    html_url: str           # pagina do ficheiro no GitHub (para o utilizador abrir)

    @property
    def raw_url(self) -> str:
        """URL do conteudo em bruto (texto simples): e este que vai para a fila de indexacao.

        github.com/<dono>/<repo>/blob/<ref>/<caminho>  ->  raw.githubusercontent.com/<dono>/<repo>/<ref>/<caminho>
        O professor aconselhou o raw: o Downloader le so o texto do ficheiro, sem o menu do site.
        """
        prefix = "https://github.com/"
        if not self.html_url.startswith(prefix):
            return self.html_url
        parts = self.html_url[len(prefix):].split("/", 3)      # dono, repo, "blob", "<ref>/<caminho>"
        if len(parts) != 4 or parts[2] != "blob":
            return self.html_url
        return f"https://raw.githubusercontent.com/{parts[0]}/{parts[1]}/{parts[3]}"

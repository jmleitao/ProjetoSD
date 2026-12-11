# Relatório Meta 2 — Googol (interface Web)

Dinis Maia - 2024237534 ; João Leitão - 2016227984

A Meta 2 acrescenta ao sistema da Meta 1 (Gateway, Barrels, Downloaders, cliente de consola, tudo por gRPC; ver `RELATORIO_META1.md`) um servidor Web FastAPI que é **mais um cliente da Gateway**, estatísticas em tempo real por WebSocket e duas integrações REST (GitHub com OAuth 2.0, e um LLM). Alterações à Meta 1: `searchWords` passou a preencher `has_more`; `putNew` coloca o URL do utilizador à frente da fila; o parser aceita `text/plain`.

## 1. Arquitetura de software

**MVC.**

| Camada | Ficheiros | Função |
|---|---|---|
| Model | `web/models.py` | `SearchResult`, `SearchPage`, `GithubFile` (com `raw_url`). Independentes de gRPC e de HTML |
| View | `web/templates/*.html` (Jinja2), `web/static/` | `index`, `results`, `backlinks`, `stats`, `error`; CSS; `results.js` (AJAX) e `stats.js` (WebSocket). O texto externo entra sempre por `textContent` ou é escapado pelo Jinja2 |
| Controller | `routes_pages.py`, `routes_auth.py`, `routes_api.py`, `routes_stats.py` | Recebem o pedido, chamam um *service* e devolvem uma vista ou JSON |
| Services | `services/gateway.py`, `stats_hub.py`, `github.py`, `llm.py` | Falam com o exterior (Gateway, GitHub, Ollama). Os controladores não conhecem gRPC nem HTTP externo |

Rotas: `GET /`, `POST /index`, `GET /search`, `GET /backlinks`, `GET /stats`, WebSocket `/ws/stats`, `GET /auth/login|callback|logout`, `POST /api/github/index`, `POST /api/analysis`. Os serviços são injetados com `Depends`, o que permite testar com Gateway, GitHub e LLM simulados.

**Processos, threads e sockets.**

| Processo | Threads | Sockets |
|---|---|---|
| Servidor Web (`python -m web.main`) | *event loop* do uvicorn (WebSockets); *pool* do FastAPI para os controladores `def`; thread `StatsListener` | HTTP e WebSocket `:8080`; canal gRPC para a Gateway; HTTPS para `github.com`/`api.github.com`; HTTP para o Ollama `:11434` |
| Gateway | *pool* gRPC (10) | `:8183` |
| Barrel | *pool* gRPC (10) + thread de registo na Gateway | `:8184`, `:8185` |
| Downloader | ciclo principal + uma thread de envio por Barrel (multicast) | gRPC para a Gateway e os Barrels |

**Organização:** `googol/` (Meta 1), `web/` (Meta 2), `tests/`. Configuração: `config.properties` (Meta 1) e `.env` (credenciais), lido por `web/env.py`.

## 2. Integração do FastAPI com a Gateway (gRPC)

O servidor Web usa o mesmo `googol.proto` do cliente de consola, por isso vê exatamente a mesma informação. `GatewayService` envolve o *stub* gRPC e converte as mensagens protobuf nos modelos; o canal é criado uma só vez (`lru_cache`) e partilhado, e o gRPC reconecta-se sozinho. Cada chamada tem *timeout* de 10 s. Os controladores são funções `def` porque o gRPC bloqueia: o FastAPI corre-as numa *pool* de threads, sem bloquear o *event loop*. Qualquer `grpc.RpcError` torna-se `GatewayUnavailable`, tratado num único *exception handler* que mostra a página de erro (HTTP 503). A Gateway devolve agora `has_more`, que a vista usa para o botão "Seguinte". As pesquisas são pedidas de 10 em 10, por ordem de ligações recebidas.

## 3. WebSockets e estatísticas em tempo real

A Gateway já oferecia `getStats` em *streaming* (só envia quando algo muda). Ligar um *stream* por browser multiplicaria as ligações à Gateway, por isso o `StatsHub` mantém **um só** *stream* numa thread (`StatsListener`, arrancada com o primeiro browser) e faz *broadcast* a todos os WebSockets do `/ws/stats`:

- a thread entrega as mensagens ao *event loop* com `asyncio.run_coroutine_threadsafe`;
- o hub guarda a última mensagem e envia-a a quem se liga, para a página nunca ficar vazia;
- só publica quando o conteúdo muda, sem *polling* nem *meta-refresh*;
- se a Gateway cair, os browsers recebem `{"online": false}` e o hub tenta de novo de 2 em 2 s; o `stats.js` reabre a ligação ao fim de 5 s se o WebSocket cair.

A página mostra as 10 pesquisas mais comuns, os Barrels ativos, o tamanho do índice e o tempo médio de resposta por Barrel (décimas de segundo). Não mostramos Downloaders ativos: a Gateway não os regista.

## 4. Integração com serviços REST

**GitHub e OAuth 2.0** (`services/github.py`, `routes_auth.py`, `routes_api.py`). Fluxo *authorization code* escrito com pedidos HTTP diretos (`httpx`), sem bibliotecas de OAuth:

1. `/auth/login` gera um `state` aleatório de uso único, guarda-o na sessão e redireciona para `github.com/login/oauth/authorize`;
2. `/auth/callback` valida o `state` (proteção contra CSRF), troca o `code` por um *token* em `POST /login/oauth/access_token` (com o `client_secret`, que nunca sai do servidor) e obtém o utilizador em `GET /user`;
3. o *token* fica num cookie de sessão assinado (`SESSION_SECRET`), nunca no HTML; o parâmetro `next` só aceita caminhos locais (sem *open redirect*).

Com o *token*, `POST /api/github/index` chama `GET /search/code` (5 resultados, cabeçalho `Authorization: Bearer`) e envia à fila da Gateway, com prioridade, o URL **raw** de cada ficheiro (`raw.githubusercontent.com`). Usámos o raw, como o docente aconselhou, porque devolve só o texto do ficheiro; para isso o Downloader passou a aceitar `text/plain` (título = nome do ficheiro; sem ligações). Um 401 limpa a sessão e pede novo login; limites de pedidos e erros de rede dão mensagens próprias. As credenciais vêm de variáveis de ambiente e não vão no ZIP (ver `README.md`); sem elas só o login do GitHub avisa.

**Análise com LLM** (`services/llm.py`). Escolhemos o **Ollama** (modelo `gemma3:270m`), por ser local e gratuito, via `POST /api/generate`; o fornecedor está isolado em `services/llm.py`, por isso trocar para outro serviço REST (por exemplo a OpenAI) só implica alterar essa classe. A página de resultados pede `POST /api/analysis` por **AJAX** depois de carregar, porque o modelo pode demorar. O servidor volta a pedir os resultados à Gateway (não confia em citações vindas do browser) e envia ao modelo até 10 citações de 300 caracteres. As citações vêm de páginas externas e são tratadas como dados não confiáveis: vão delimitadas no *prompt* e a resposta só é inserida com `textContent`. Há uma cache de 50 análises e mensagens claras para Ollama desligado ou modelo por instalar.

## 5. Testes

**Automáticos** (`python -m pytest`; 81, sem rede, Gateway nem Ollama, com simulações):

| Ficheiro | Nº | Cobre |
|---|---|---|
| `test_barrel_store`, `test_multicast` | 15 | Meta 1: índice, idempotência, *outbox*, multicast fiável |
| `test_url_queue` | 7 | Fila de URLs: ordem, prioridade do URL do utilizador, *lease*, persistência |
| `test_parser` | 6 | HTML e `text/plain`, corte de ficheiros grandes |
| `test_gateway_service` | 5 | Conversão protobuf→modelos, erros gRPC, `has_more` |
| `test_web_pages` | 12 | Páginas, validação de URL, paginação, escape de HTML, erro 503, `.env` |
| `test_web_stats` | 6 | WebSocket, só envia quando muda, Gateway em baixo |
| `test_github` | 20 | URL de autorização, troca do `code`, `state`, `raw_url`, erros, *open redirect* |
| `test_llm` | 10 | Pedido ao Ollama, erros (desligado, modelo em falta), cache, rota |

**Manuais:**

| Teste | Resultado |
|---|---|
| Pesquisar termos indexados: 10 resultados por página, "Seguinte"/"Anterior" | **[PREENCHER]** |
| "Ver páginas que ligam aqui" devolve os backlinks | **[PREENCHER]** |
| Indexar um URL na página inicial; `ftp://x` é rejeitado | **[PREENCHER]** |
| `/stats` atualiza sozinha quando se faz uma pesquisa | Pass |
| Gateway parada com `/stats` aberta: aviso "indisponível"; recupera quando volta | Pass |
| Barrel morto durante a indexação, relançado com `--peer`: fica igual ao outro (80/80 páginas) | Pass |
| Todos os Barrels parados: página de erro 503 | **[PREENCHER]** |
| Login do GitHub (autorizar e voltar com o nome no topo); logout | **[PREENCHER]** |
| "Indexar 5 ficheiros do GitHub": cinco URLs raw na fila; uma palavra de um deles já aparece na pesquisa | **[PREENCHER]** |
| Caixa "Análise" mostra o texto do Ollama; com o Ollama desligado mostra aviso e a página não parte | **[PREENCHER]** |

## 6. Distribuição de tarefas

| Elemento | Meta 2 |
|---|---|
| João Leitão | OAuth 2.0 e integração GitHub (`github.py`, `routes_auth.py`, `routes_api.py`), análise com LLM (`llm.py`), `results.js`, `env.py`, parser `text/plain`, testes respetivos |
| Dinis Maia | Servidor Web base (`main.py`, `models.py`, `routes_pages.py`, `services/gateway.py`, vistas e CSS), estatísticas em tempo real (`stats_hub.py`, `routes_stats.py`, `stats.*`), `has_more` na Gateway, testes respetivos |

A Meta 1 mantém a distribuição descrita em `RELATORIO_META1.md`.

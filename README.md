# Googol — Meta 1 e Meta 2

Motor de pesquisa distribuído (Sistemas Distribuídos 2026/27, Universidade de Coimbra).
Dinis Maia · João Leitão

- **Meta 1:** Gateway, Barrels (índice replicado), Downloaders (crawler) e cliente de consola, por gRPC.
- **Meta 2:** servidor Web (FastAPI, arquitetura MVC) que é cliente da Gateway, estatísticas em tempo
  real por WebSocket, indexação de ficheiros do GitHub (OAuth 2.0 + REST) e análise dos resultados
  com um LLM (Ollama, por REST).

O relatório está em `RELATORIO.md` (Meta 2) e `RELATORIO_META1.md` (Meta 1).

```text
 Browser ──HTTP/WebSocket──▶ Servidor Web (FastAPI, :8080) ──gRPC──▶ Gateway (:8183) ──gRPC──▶ Barrels (:8184, :8185)
                                   │                                    ▲  fila de URLs                ▲
                                   ├──REST──▶ GitHub (OAuth 2.0)        │                              │ multicast fiável
                                   └──REST──▶ Ollama (:11434)       Downloaders ───────────────────────┘
```

## 1. Requisitos

- Python 3.12 ou superior e `pip`.
- **Ollama** (só para a caixa "Análise"): <https://ollama.com/download>. Sem ele tudo o resto funciona.
- Uma conta GitHub (só para a indexação de ficheiros do GitHub, secção 5.2).

## 2. Instalação

Na raiz do projeto (recomendado: ambiente virtual):

```text
    python -m venv .venv
    .venv\Scripts\activate            (Windows)     source .venv/bin/activate   (Linux/macOS)
    python -m pip install -r requirements.txt
```

Os ficheiros gerados pelo gRPC (`googol/googol_pb2*.py`) já vêm no projeto. Só é preciso
regenerá-los (`python gen_proto.py`) se o `googol/googol.proto` for alterado.

## 3. Arranque (um terminal por linha, todos na raiz do projeto)

  ```bash
  python gateway.py
  python barrel.py --port 8184 --name barrel1
  python barrel.py --port 8185 --name barrel2 --peer 127.0.0.1:8184
  python -m googol.downloader --id d1 --seed https://pt.wikipedia.org/wiki/Coimbra
  python -m web.main
  ```

Abrir <http://localhost:8080>. A pesquisa só devolve resultados depois de o Downloader indexar
algumas páginas (cerca de 30 segundos). A consola da Meta 1 continua a funcionar: `python client.py`.

- Mais Downloaders em paralelo: `python -m googol.downloader --id d2` (cada um com um `--id` diferente
  e estável: o `outbox_<id>.jsonl` permite-lhe retomar o que ficou por entregar).
- Alguns sites recusam crawlers (por exemplo `uc.pt` pode responder 403). Nesse caso o Downloader regista
  o erro e continua; use outro URL como semente.
- Cada Barrel guarda os dados em `<nome>.db` (SQLite). Para recomeçar do zero, com tudo desligado,
  apagar `*.db*`, `outbox_*.jsonl` e `gateway_state.json`.

## 4. Servidor Web

| Página | Função |
| --- | --- |
| `/` | Pesquisar e indexar um URL |
| `/search?q=...` | Resultados (10 por página, ordenados por ligações recebidas), análise do LLM, botão do GitHub |
| `/backlinks?url=...` | Páginas com ligação para um URL (ligação em cada resultado) |
| `/stats` | Estatísticas em tempo real (WebSocket): 10 pesquisas mais comuns, Barrels ativos, tamanho do índice, tempo médio de resposta (décimas de segundo) |

O servidor lê o endereço da Gateway de `config.properties` (ou da variável `GOOGOL_GATEWAY=host:porta`).

## 5. Configuração do servidor Web

### 5.1 Análise com LLM (Ollama)

1. Instalar o Ollama e descarregar o modelo (cerca de 300 MB):
       ```bash
       ollama pull gemma3:270m
       ```

2. Confirmar que está a correr: `curl http://localhost:11434` deve responder `Ollama is running`
   (no Windows arranca sozinho depois de instalado; caso contrário, `ollama serve`).

O Ollama tem de estar instalado no computador onde corre o servidor Web. Sem ele, a caixa "Análise"
mostra um aviso e o resto da aplicação funciona.

### 5.2 Indexar ficheiros do GitHub (OAuth 2.0) — opcional

A funcionalidade usa `GET /search/code` do GitHub, que exige autenticação OAuth 2.0. As credenciais
**não vêm no ZIP**; crie a sua OAuth App (2 minutos):

1. GitHub: *Settings → Developer settings → OAuth Apps → New OAuth App*.
2. Preencher:
   - *Application name*: qualquer (por exemplo `Googol`)
   - *Homepage URL*: `http://localhost:8080`
   - *Authorization callback URL* / *Redirect URI*: `http://localhost:8080/auth/callback`
   - Desligar *Enable Device Flow* e *Expire user access tokens*.
3. *Register application*; copiar o **Client ID** e gerar um **client secret** (só é mostrado uma vez).
4. Criar na raiz do projeto um ficheiro `.env` com estas 3 linhas (sem aspas nem espaços à volta do `=`):
       ```dotenv
       GITHUB_CLIENT_ID=<o seu Client ID>
       GITHUB_CLIENT_SECRET=<o seu client secret>
       SESSION_SECRET=<qualquer frase longa>
       ```

   - `GITHUB_CLIENT_ID` identifica a aplicação perante o GitHub (não é segredo).
   - `GITHUB_CLIENT_SECRET` prova ao GitHub que o pedido vem da aplicação; **nunca** deve ir para o Git.
   - `SESSION_SECRET` assina o cookie de sessão onde fica o login; sem ele, o login perde-se sempre que o
     servidor reinicia.
5. Reiniciar o servidor Web (`python -m web.main`).

Utilização: pesquisar, clicar em **Entrar com GitHub**, autorizar a aplicação e, na página de
resultados, clicar em **Indexar 5 ficheiros do GitHub**. O servidor envia à fila os URLs *raw*
(`raw.githubusercontent.com`) de 5 ficheiros que contêm os termos; o Downloader indexa-os em
poucos segundos e passam a aparecer nas pesquisas.

Sem o `.env`, a aplicação funciona normalmente; apenas o login do GitHub mostra um aviso com as
variáveis em falta.

### 5.3 Variáveis opcionais (no `.env`)

| Variável | Para que serve | Por omissão |
| --- | --- | --- |
| `GOOGOL_GATEWAY` | Endereço da Gateway (host:porta) | o do `config.properties` |
| `GITHUB_REDIRECT_URI` | Callback do OAuth, se o servidor não estiver em `localhost:8080` | `http://localhost:8080/auth/callback` |
| `OLLAMA_MODEL`, `OLLAMA_URL` | Outro modelo ou endereço do Ollama | `gemma3:270m`, `http://localhost:11434` |

## 6. Testes

```bash
python -m pytest -q (ou: python -m unittest discover -s tests -t .)
```

81 testes automáticos, sem rede, sem Gateway e sem Ollama (usam Gateway, GitHub e LLM simulados):
lógica da Meta 1 (armazenamento do Barrel, multicast fiável, fila de URLs, parser), ponte para a Gateway,
páginas e rotas, WebSocket das estatísticas, OAuth e `/search/code`, e análise do LLM.
Os testes manuais estão descritos em `RELATORIO.md`.

## 7. Testar em 2 máquinas

Em ambas: instalação (secção 2). Descobrir o IPv4 de cada uma (`ipconfig`) e editar o
`config.properties` (exemplo: máquina A `192.168.1.10`, máquina B `192.168.1.20`):

  ```properties
  gateway_host = 192.168.1.10
  barrels = 192.168.1.10:8184,192.168.1.20:8185
  ```

Máquina A (Gateway):

  ```bash
  python gateway.py
  python barrel.py --port 8184 --name barrel1 --host 192.168.1.10
  python -m googol.downloader --id d1 --seed https://pt.wikipedia.org/wiki/Coimbra
  python -m web.main
  ```

Máquina B:

  ```bash
  python barrel.py --port 8185 --name barrel2 --host 192.168.1.20 --peer 192.168.1.10:8184
  python -m googol.downloader --id d2
  python client.py
  ```

Verificar a comunicação (na máquina B): `Test-NetConnection 192.168.1.10 -Port 8183`. Se falhar, abrir
as portas na Firewall do Windows (PowerShell como administrador, em cada máquina):

```powershell
New-NetFirewallRule -DisplayName "Googol" -Direction Inbound -Protocol TCP -LocalPort 8080,8183-8185 -Action Allow
```

## 8. Problemas frequentes

| Sintoma | Causa e solução |
| --- | --- |
| Página "Serviço indisponível" | A Gateway ou todos os Barrels estão parados. Arrancá-los (secção 3) |
| Pesquisa sem resultados | O Downloader ainda não indexou nada, ou a semente foi recusada (403). Esperar ou usar outro URL |
| "Defina GITHUB_CLIENT_ID e GITHUB_CLIENT_SECRET" | O `.env` não está na raiz do projeto, ou o servidor não foi reiniciado depois de o criar |
| GitHub: *redirect_uri is not associated with this application* | O callback da OAuth App tem de ser exatamente `http://localhost:8080/auth/callback`; abrir o site por `localhost`, não por `127.0.0.1` |
| Caixa "Análise": *Ollama não está a correr* / *modelo não instalado* | `ollama serve`; `ollama pull gemma3:270m` |
| Erro 500 ao abrir o site | Versões diferentes das do `requirements.txt` (o FastAPI, o Starlette e o `opentelemetry-api` estão fixados): `python -m pip install -r requirements.txt` |
| Um Barrel ficou atrasado depois de avariar | Reiniciá-lo com `--peer <host:porta do outro Barrel>`; deve imprimir `sincronizado ... N mensagens novas` |

## 9. Estrutura do projeto

gateway.py  barrel.py  client.py  gen_proto.py  config.properties  requirements.txt
    googol/                 googol.proto (contrato gRPC), downloader.py, parser.py, multicast.py,
                            barrel_store.py, url_queue.py, config.py, googol_pb2*.py (gerados)
    web/
      main.py               aplicação FastAPI, sessão, tratamento de erros
      models.py             modelos (M)
      routes_pages.py       controladores das páginas: /, /index, /search, /backlinks
      routes_auth.py        login OAuth 2.0 do GitHub: /auth/login, /auth/callback, /auth/logout
      routes_api.py         endpoints AJAX: /api/github/index, /api/analysis
      routes_stats.py       /stats e WebSocket /ws/stats
      services/             gateway.py (gRPC), stats_hub.py (stream→WebSocket), github.py, llm.py
      templates/, static/   vistas (V): HTML (Jinja2), CSS e JavaScript
      env.py, templating.py leitura do .env; motor de templates
    tests/                  testes automáticos

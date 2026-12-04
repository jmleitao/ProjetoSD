"""Carrega as variaveis do ficheiro .env (na raiz do projeto), sem dependencias extra.

Formato: uma linha CHAVE=valor (sem aspas; # comeca um comentario). Variaveis que ja
existam no ambiente tem prioridade sobre o .env. O .env nunca vai para o Git (.gitignore).
"""
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env(path: Path = ENV_FILE) -> int:
    """Devolve quantas variaveis novas foram carregadas."""
    if not path.is_file():
        return 0
    loaded = 0
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded

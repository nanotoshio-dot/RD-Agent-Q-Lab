"""Keys of the AI providers for the bot's research, kept only on this computer.

    python -I chaves.py gravar nvidia     asks for the key without showing it, checks it and saves it
    python -I chaves.py gravar groq
    python -I chaves.py apagar groq
    python -I chaves.py ver               which keys are saved (never the key itself)

Each key is one file in ~/.rdagent/chaves (RD_CHAVES), readable only by you. The research uses NVIDIA first when
its key is there, and Groq otherwise, or when NVIDIA stops in the middle (limit of the plan, credit, refused key).
"""

from __future__ import annotations

import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ORDER = ("nvidia", "groq")
NAMES = {"groq": "Groq", "nvidia": "NVIDIA"}
GROQ_BASE = "https://api.groq.com/openai/v1"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"
GROQ_CHAT = "openai/gpt-oss-120b"
# The NVIDIA chat models, in the order fixed in experiments/rdagent_ciclo/EMENDA_NVIDIA.md.
NVIDIA_CHAT = ("nvidia/nemotron-3-super-120b-a12b", "moonshotai/kimi-k3.1-pro", "mistralai/mistral-large-4-1t-a52b")


def folder() -> Path:
    return Path(os.environ.get("RD_CHAVES") or Path.home() / ".rdagent/chaves")


def without_keys(env) -> dict:
    """A copy of env without API keys, tokens or provider addresses, whatever project they belong to.

    The research and the factors get only the key the bot read from this folder, never one that happens to be
    in the computer's environment (another project's key, for instance).
    """
    return {name: value for name, value in env.items() if not _key_like(name)}


def _key_like(name: str) -> bool:
    upper = name.upper()
    return (
        "API_KEY" in upper
        or upper.endswith(("_KEY", "_TOKEN", "_SECRET", "_PASSWORD", "_API_BASE"))
        or upper.startswith(("LITELLM_", "OPENAI_", "GROQ_", "NVIDIA_", "ANTHROPIC_", "AZURE_", "DEEPSEEK_"))
    )


def read(name: str) -> str | None:
    try:
        key = (folder() / name).read_text().strip()
    except OSError:
        return None
    return key or None


def available() -> list[str]:
    """The providers that have a key, in the order the research tries them."""
    return [name for name in ORDER if read(name)]


def save(name: str, key: str) -> Path:
    path = folder() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    temporary = path.with_name(f".{name}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as file:
        file.write(key.strip() + "\n")
    temporary.replace(path)
    return path


def _request(url: str, key: str, body: dict | None = None, opener=urllib.request.urlopen, seconds: int = 60):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "User-Agent": "rd-bot/1.0"},
    )
    try:
        with opener(request, timeout=seconds) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, None
    except Exception:  # noqa: BLE001 - network, proxy or timeout
        return None, None


def check(name: str, key: str, opener=urllib.request.urlopen) -> tuple[bool | None, str]:
    """(True, sentence) when the provider accepts the key; False when it refuses it; None when out of reach.

    Groq is asked for its free list of models. NVIDIA is asked for one token of one chat model, in the fixed
    order, because its list of models does not check the key.
    """
    if name == "groq":
        code, data = _request(f"{GROQ_BASE}/models", key, opener=opener)
        if code == 200:
            models = {item.get("id") for item in (data or {}).get("data", [])}
            if models and GROQ_CHAT not in models:
                return False, f"o Groq aceitou a chave, mas não oferece mais o modelo {GROQ_CHAT}"
            return True, "o Groq aceitou a chave"
        return _refusal("Groq", code)
    for model in NVIDIA_CHAT:
        body = {"model": model, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1}
        code, _ = _request(f"{NVIDIA_BASE}/chat/completions", key, body, opener=opener, seconds=120)
        if code == 200:
            return True, f"a NVIDIA aceitou a chave ({model})"
        if code not in (404, 410):
            return _refusal("NVIDIA", code)
    return False, "a NVIDIA aceitou a chave, mas nenhum dos modelos de conversa da lista responde"


def _refusal(provider: str, code: int | None) -> tuple[bool | None, str]:
    if code is None:
        return None, f"não consegui falar com o {provider} (rede ou proxy)"
    if code == 401:
        return False, f"o {provider} recusou a chave (HTTP 401): ela está errada ou foi apagada"
    if code in (402, 403):
        return False, f"o {provider} recusou o pedido (HTTP {code}): crédito esgotado ou chave sem permissão"
    if code == 429:
        return True, f"o {provider} aceitou a chave, mas pediu para esperar (HTTP 429)"
    return None, f"o {provider} respondeu HTTP {code}"


def main(argv: list[str]) -> int:
    if argv[:1] == ["ver"]:
        for name in ORDER:
            print(f"{NAMES[name]}: " + ("chave gravada" if read(name) else "sem chave"))
        print("Ordem da pesquisa: " + (" e depois ".join(NAMES[n] for n in available()) or "nenhuma (sem chave)"))
        return 0
    if len(argv) != 2 or argv[0] not in ("gravar", "apagar") or argv[1] not in ORDER:
        print(__doc__)
        return 2
    action, name = argv
    if action == "apagar":
        (folder() / name).unlink(missing_ok=True)
        print(f"chave do {NAMES[name]} apagada")
        return 0
    key = getpass.getpass(f"Cole a chave do {NAMES[name]} (ela não aparece) e aperte Enter: ").strip()
    if not key or any(character.isspace() for character in key):
        print("Nada gravado: a chave está vazia ou tem espaços.")
        return 1
    ok, sentence = check(name, key)
    if ok is False:
        print(f"Nada gravado: {sentence}.")
        return 1
    path = save(name, key)
    print(f"Chave do {NAMES[name]} gravada em {path} (só o seu usuário lê). {sentence[0].upper()}{sentence[1:]}.")
    if ok is None:
        print("Ela foi gravada sem conferir; a pesquisa confere de novo antes de começar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

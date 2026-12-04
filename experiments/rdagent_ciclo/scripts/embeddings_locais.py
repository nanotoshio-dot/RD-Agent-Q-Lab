# Servidor local de embeddings, compatível com o endereço /v1/embeddings da OpenAI. Só biblioteca padrão.
#
# Para que serve: a conta do Groq não tem modelo de embeddings, e o programador de fatores do RD-Agent
# (CoSTEER) precisa de um. O ciclo.py liga este servidor em 127.0.0.1, numa porta que o sistema escolhe,
# logo antes de iniciar o ciclo, e o desliga no fim.
#
# RESSALVA: a semelhança é de escrita, não de sentido. O vetor vem de um embaralhamento (hash) das palavras,
# dos pares de palavras e de pedaços de 3 a 5 letras. Veja EMENDA_GROQ.md.
import base64
import hashlib
import json
import math
import re
import struct
import threading
import urllib.request
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DIM = 1024
NOME = "rdciclo-hash-1024-v1"
MODELO = "litellm_proxy/" + NOME          # o nome que vai em EMBEDDING_MODEL
CHAVE_LOCAL = "sem-chave-local"           # o LiteLLM exige um valor; o servidor não confere
MAX_CORPO = 64 * 1024 * 1024
PALAVRA = re.compile(r"[a-z0-9_]+")


@lru_cache(maxsize=65536)
def _posicao(traco: str) -> tuple[int, float]:
    """Posição no vetor e sinal (+1 ou -1) de um traço do texto."""
    n = int.from_bytes(hashlib.blake2b(traco.encode("utf-8"), digest_size=8).digest(), "little")
    return n % DIM, (1.0 if n >> 63 else -1.0)


def tracos(texto: str) -> list[str]:
    """Palavras, pares de palavras vizinhas e pedaços de 3, 4 e 5 letras."""
    palavras = PALAVRA.findall(texto.lower())
    saida = ["p:" + p for p in palavras]
    saida += ["d:" + a + " " + b for a, b in zip(palavras, palavras[1:])]
    junto = " " + " ".join(palavras) + " "
    for n in (3, 4, 5):
        saida += [f"c{n}:" + junto[i: i + n] for i in range(len(junto) - n + 1)]
    return saida or ["<vazio>"]


def vetor(texto: str) -> list[float]:
    """O embedding de um texto: 1.024 números, comprimento 1. O mesmo texto dá sempre o mesmo vetor."""
    v = [0.0] * DIM
    for traco in tracos(texto):
        i, s = _posicao(traco)
        v[i] += s
    norma = math.sqrt(sum(x * x for x in v))
    if norma == 0.0:                       # os traços se anularam: põe um valor fixo para não dividir por zero
        v[_posicao("<vazio>")[0]] = 1.0
        norma = 1.0
    return [x / norma for x in v]


class Pedido(BaseHTTPRequestHandler):
    # HTTP/1.0 fecha a conexão a cada resposta. Com conexão mantida aberta, uma chamada feita depois de
    # parar o servidor ficava presa por minutos.
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):          # sem registro na tela
        pass

    def _responder(self, codigo, corpo):
        dados = json.dumps(corpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if self.path.rstrip("/") in ("/v1/models", "/models"):
            return self._responder(200, {"object": "list", "data": [{"id": NOME, "object": "model", "owned_by": "local"}]})
        if self.path.rstrip("/") in ("/saude", "/health"):
            return self._responder(200, {"ok": True, "modelo": NOME, "dimensao": DIM})
        return self._responder(404, {"error": {"message": "not found"}})

    def do_POST(self):
        if self.path.rstrip("/") not in ("/v1/embeddings", "/embeddings"):
            return self._responder(404, {"error": {"message": "not found"}})
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho <= 0 or tamanho > MAX_CORPO:
            return self._responder(413, {"error": {"message": "body missing or too large"}})
        try:
            pedido = json.loads(self.rfile.read(tamanho))
            entrada = pedido["input"]
        except (ValueError, KeyError, TypeError):
            return self._responder(400, {"error": {"message": "invalid JSON or no 'input'"}})
        textos = [entrada] if isinstance(entrada, str) else entrada
        if not isinstance(textos, list) or not all(isinstance(t, str) for t in textos):
            return self._responder(400, {"error": {"message": "'input' must be a string or a list of strings"}})
        formato = pedido.get("encoding_format") or "float"
        dados = []
        for i, texto in enumerate(textos):
            v = vetor(texto)
            emb = base64.b64encode(struct.pack(f"<{DIM}f", *v)).decode() if formato == "base64" else v
            dados.append({"object": "embedding", "index": i, "embedding": emb})
        fichas = sum(len(t.split()) for t in textos)
        return self._responder(200, {"object": "list", "data": dados, "model": pedido.get("model") or NOME,
                                     "usage": {"prompt_tokens": fichas, "total_tokens": fichas}})


def iniciar(porta: int = 0):
    """Liga o servidor em 127.0.0.1 (porta 0 = o sistema escolhe). Devolve (servidor, endereço base)."""
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_address[1]}/v1"


def parar(servidor):
    servidor.shutdown()
    servidor.server_close()


def conferir(base: str, limite_s: float = 10.0):
    """Um pedido de teste, sem passar por proxy nenhum. Devolve (ok, frase)."""
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    pedido = urllib.request.Request(f"{base}/embeddings", data=json.dumps({"model": NOME, "input": ["teste"]}).encode(),
                                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {CHAVE_LOCAL}"})
    try:
        with abridor.open(pedido, timeout=limite_s) as resposta:
            dados = json.load(resposta)["data"]
    except Exception as erro:  # noqa: BLE001 - qualquer falha aqui impede a rodada
        return False, f"o servidor local de embeddings não respondeu ({type(erro).__name__})"
    if len(dados) != 1 or len(dados[0]["embedding"]) != DIM:
        return False, "o servidor local de embeddings respondeu com um vetor de tamanho errado"
    return True, f"servidor local de embeddings respondeu em {base} ({NOME}, {DIM} números)"

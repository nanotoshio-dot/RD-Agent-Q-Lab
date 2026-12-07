# Servidor local de embeddings, compatível com o endereço /v1/embeddings da OpenAI. Só biblioteca padrão.
#
# Para que serve: a conta do Groq não tem modelo de embeddings, e o programador de fatores do RD-Agent
# (CoSTEER) precisa de um. O ciclo.py liga este servidor em 127.0.0.1, numa porta que o sistema escolhe,
# logo antes de iniciar o ciclo, e o desliga no fim.
#
# Dois modos:
#   - embaralhamento local (padrão): o vetor é calculado aqui mesmo, sem rede;
#   - encaminhamento (EMENDA_NVIDIA.md): o servidor repassa os textos a um modelo de embeddings da NVIDIA,
#     em lotes pequenos, com ritmo, cache em disco e contagem de pedidos. O RD-Agent não nota a diferença.
#
# RESSALVA do modo local: a semelhança é de escrita, não de sentido. O vetor vem de um embaralhamento (hash) das palavras,
# dos pares de palavras e de pedaços de 3 a 5 letras. Veja EMENDA_GROQ.md.
import base64
import csv
import hashlib
import json
import math
import re
import sqlite3
import struct
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DIM = 1024
NOME = "rdciclo-hash-1024-v1"
MODELO = "litellm_proxy/" + NOME  # o nome que vai em EMBEDDING_MODEL
CHAVE_LOCAL = "sem-chave-local"  # o LiteLLM exige um valor; o servidor não confere
PREFIXO_NVIDIA = "litellm_proxy/rdciclo-nvidia/"  # EMBEDDING_MODEL = este prefixo + o nome do modelo na NVIDIA
BASE_NVIDIA = "https://integrate.api.nvidia.com/v1"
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
        saida += [f"c{n}:" + junto[i : i + n] for i in range(len(junto) - n + 1)]
    return saida or ["<vazio>"]


def vetor(texto: str) -> list[float]:
    """O embedding de um texto: 1.024 números, comprimento 1. O mesmo texto dá sempre o mesmo vetor."""
    v = [0.0] * DIM
    for traco in tracos(texto):
        i, s = _posicao(traco)
        v[i] += s
    norma = math.sqrt(sum(x * x for x in v))
    if norma == 0.0:  # os traços se anularam: põe um valor fixo para não dividir por zero
        v[_posicao("<vazio>")[0]] = 1.0
        norma = 1.0
    return [x / norma for x in v]


class ParadaDeAutorizacao(Exception):
    """A NVIDIA recusou a chave ou o crédito acabou (HTTP 401, 402 ou 403)."""

    def __init__(self, codigo):
        super().__init__(f"HTTP {codigo}")
        self.codigo = codigo


CORTES_MAXIMOS = 4  # metade, um quarto, um oitavo, um dezesseis avos do texto (nunca menos de 200 letras)
QUEDAS_MAXIMAS = 4  # 30 + 60 + 120 + 240 s de espera por pedido enquanto a NVIDIA está fora do ar


class Encaminhador:
    """Repassa os textos a um modelo de embeddings da NVIDIA.

    - `input_type` e `truncate` fixos, iguais para todos os textos;
    - lotes de até `lote` textos por pedido;
    - `limitador` segura os pedidos por minuto;
    - cada vetor fica guardado em disco (`cache`, um arquivo SQLite): o mesmo texto não é pedido duas vezes;
    - cada pedido vira uma linha em `registro` (CSV);
    - HTTP 429: espera o Retry-After mais 2 s e repete; 401, 402 ou 403: chama `ao_parar` e desiste;
    - HTTP 400, 413 ou 422 (o texto recusado, como em 2026-12-07): corta os textos pela metade e repete, até
      CORTES_MAXIMOS vezes; o vetor fica guardado com o texto original;
    - HTTP 5xx, tempo esgotado ou sem conexão: espera 30, 60, 120 e 240 s (cerca de 7 min) e repete; depois
      responde erro, e o RD-Agent ainda tenta o pedido de novo 10 vezes.
    Nenhuma chave é escrita no cache nem no registro.
    """

    COLUNAS = ("hora", "textos", "do_cache", "pedidos", "situacao", "espera_s", "duracao_s", "aviso")

    def __init__(
        self,
        modelo,
        chave,
        base=BASE_NVIDIA,
        input_type="passage",
        truncate="END",
        lote=8,
        cache=None,
        registro=None,
        limitador=None,
        ao_parar=None,
        abrir=urllib.request.urlopen,
        dormir=time.sleep,
        esperas_maximas=40,
    ):
        self.modelo, self.chave, self.base = modelo, chave, base.rstrip("/")
        self.input_type, self.truncate, self.lote = input_type, truncate, lote
        self.cache, self.registro, self.limitador = (Path(cache) if cache else None), registro, limitador
        self.ao_parar, self.abrir, self.dormir, self.esperas_maximas = ao_parar, abrir, dormir, esperas_maximas
        self.trava = threading.Lock()
        self.contagem = {"pedidos": 0, "textos": 0, "do_cache": 0, "esperas_429": 0}
        if self.cache is not None:
            self.cache.parent.mkdir(parents=True, exist_ok=True)
            with self._banco() as banco:
                banco.execute("CREATE TABLE IF NOT EXISTS vetores (chave TEXT PRIMARY KEY, vetor TEXT NOT NULL)")

    def _banco(self):
        return sqlite3.connect(self.cache, timeout=30)

    def _chave_do_texto(self, texto):
        return hashlib.sha256(
            "\x00".join((self.modelo, self.input_type, self.truncate, texto)).encode("utf-8")
        ).hexdigest()

    def _ler_cache(self, textos):
        if self.cache is None:
            return {}
        achados = {}
        with self._banco() as banco:
            for texto in textos:
                linha = banco.execute(
                    "SELECT vetor FROM vetores WHERE chave = ?", (self._chave_do_texto(texto),)
                ).fetchone()
                if linha:
                    achados[texto] = json.loads(linha[0])
        return achados

    def _gravar_cache(self, vetores):
        if self.cache is None:
            return
        with self._banco() as banco:
            banco.executemany(
                "INSERT OR REPLACE INTO vetores VALUES (?, ?)",
                [(self._chave_do_texto(t), json.dumps(v)) for t, v in vetores.items()],
            )

    def _anotar(self, **campos):
        if self.registro is None:
            return
        novo = not Path(self.registro).exists()
        with open(self.registro, "a", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=self.COLUNAS)
            if novo:
                escritor.writeheader()
            escritor.writerow(dict({"hora": datetime.now().isoformat(timespec="seconds")}, **campos))

    def _pedir(self, lote):
        """Um pedido à NVIDIA, com as esperas do 429. Devolve os vetores na ordem do lote."""
        campos = {
            "model": self.modelo,
            "input": [t if t.strip() else "(vazio)" for t in lote],
            "encoding_format": "float",
        }
        if self.input_type:  # vazio = o modelo não aceita o parâmetro (registrado na emenda)
            campos["input_type"] = self.input_type
        if self.truncate:
            campos["truncate"] = self.truncate
        corpo = json.dumps(campos).encode()
        esperas = quedas = cortes = 0
        while True:
            if self.limitador is not None:
                self.limitador.reservar(1)
            inicio = time.time()
            pedido = urllib.request.Request(
                f"{self.base}/embeddings",
                data=corpo,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "rdciclo/1.0",
                    "Authorization": f"Bearer {self.chave}",
                },
            )
            self.contagem["pedidos"] += 1
            try:
                with self.abrir(pedido, timeout=120) as resposta:
                    dados = sorted(json.load(resposta)["data"], key=lambda d: d["index"])
            except urllib.error.HTTPError as erro:
                if erro.code in (401, 402, 403):
                    self._anotar(
                        textos=len(lote),
                        pedidos=1,
                        situacao=f"sem_autorizacao_{erro.code}",
                        duracao_s=f"{time.time() - inicio:.1f}",
                    )
                    if self.ao_parar is not None:
                        self.ao_parar(erro.code)
                    raise ParadaDeAutorizacao(erro.code) from None
                if erro.code == 429 and esperas < self.esperas_maximas:
                    try:
                        espera = max(5.0, float(erro.headers.get("Retry-After", "")) + 2.0)
                    except (TypeError, ValueError):
                        espera = 62.0
                    esperas += 1
                    self.contagem["esperas_429"] += 1
                    self._anotar(
                        textos=len(lote),
                        pedidos=1,
                        situacao="espera_429",
                        espera_s=f"{espera:.0f}",
                        duracao_s=f"{time.time() - inicio:.1f}",
                    )
                    self.dormir(espera)
                    continue
                aviso = _aviso(erro)
                compridos = any(len(t) > 200 for t in campos["input"])
                if erro.code in (400, 413, 422) and compridos and cortes < CORTES_MAXIMOS:
                    # a NVIDIA recusou o texto em si: tamanho é a causa provável; mais curto, ele costuma passar
                    campos["input"] = [t[: max(200, len(t) // 2)] for t in campos["input"]]
                    corpo = json.dumps(campos).encode()
                    cortes += 1
                    self._anotar(
                        textos=len(lote),
                        pedidos=1,
                        situacao=f"corte_http_{erro.code}",
                        duracao_s=f"{time.time() - inicio:.1f}",
                        aviso=aviso,
                    )
                    continue
                if erro.code >= 500 and quedas < QUEDAS_MAXIMAS:
                    quedas = self._esperar_queda(lote, inicio, quedas, f"http_{erro.code}")
                    continue
                self._anotar(
                    textos=len(lote),
                    pedidos=1,
                    situacao=f"erro_http_{erro.code}",
                    duracao_s=f"{time.time() - inicio:.1f}",
                    aviso=aviso,
                )
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError) as erro:
                # a NVIDIA fora do ar ou lenta: espera, em vez de derrubar na hora o pedido do RD-Agent
                if quedas < QUEDAS_MAXIMAS:
                    quedas = self._esperar_queda(lote, inicio, quedas, type(erro).__name__)
                    continue
                raise
            if len(dados) != len(lote):
                raise ValueError("a NVIDIA devolveu um número de vetores diferente do pedido")
            self._anotar(textos=len(lote), pedidos=1, situacao="ok", duracao_s=f"{time.time() - inicio:.1f}")
            return [d["embedding"] for d in dados]

    def _esperar_queda(self, lote, inicio, quedas, motivo):
        espera = 30 * 2**quedas
        self._anotar(
            textos=len(lote),
            pedidos=1,
            situacao=f"espera_queda_{motivo}",
            espera_s=f"{espera:.0f}",
            duracao_s=f"{time.time() - inicio:.1f}",
        )
        self.dormir(espera)
        return quedas + 1

    def vetores(self, textos):
        """Os vetores dos textos, na ordem. Só vai à NVIDIA pelo que não está no cache."""
        with self.trava:  # um pedido de cada vez: o ritmo e o cache ficam simples
            guardados = self._ler_cache(textos)
            faltam = list(dict.fromkeys(t for t in textos if t not in guardados))
            self.contagem["textos"] += len(textos)
            self.contagem["do_cache"] += len(textos) - sum(1 for t in textos if t not in guardados)
            if not faltam:
                self._anotar(textos=len(textos), do_cache=len(textos), pedidos=0, situacao="so_cache", duracao_s="0.0")
            for i in range(0, len(faltam), self.lote):
                lote = faltam[i : i + self.lote]
                novos = dict(zip(lote, self._pedir(lote)))
                self._gravar_cache(novos)
                guardados.update(novos)
            return [guardados[t] for t in textos]


def _aviso(erro):
    """O começo da resposta de erro da NVIDIA (o motivo), em uma linha. Não traz a chave: é a resposta dela."""
    try:
        texto = erro.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - sem corpo legível, fica sem aviso
        return ""
    return " ".join(texto.split())[:300]


def modelo_da_nvidia(nome_no_rdagent):
    """'nvidia/...' quando EMBEDDING_MODEL pede o encaminhamento à NVIDIA; senão None."""
    if str(nome_no_rdagent or "").startswith(PREFIXO_NVIDIA):
        return nome_no_rdagent[len(PREFIXO_NVIDIA) :] or None
    return None


class Pedido(BaseHTTPRequestHandler):
    # HTTP/1.0 fecha a conexão a cada resposta. Com conexão mantida aberta, uma chamada feita depois de
    # parar o servidor ficava presa por minutos.
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):  # sem registro na tela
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
            return self._responder(
                200, {"object": "list", "data": [{"id": NOME, "object": "model", "owned_by": "local"}]}
            )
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
        encaminhador = getattr(self.server, "encaminhador", None)
        try:
            vetores = encaminhador.vetores(textos) if encaminhador is not None else [vetor(t) for t in textos]
        except ParadaDeAutorizacao as parada:
            return self._responder(
                401, {"error": {"message": f"upstream refused authorization (HTTP {parada.codigo})"}}
            )
        except Exception as erro:  # noqa: BLE001 - falha da NVIDIA ou da rede: o RD-Agent tenta de novo
            return self._responder(502, {"error": {"message": f"upstream embeddings failed ({type(erro).__name__})"}})
        dados = []
        for i, v in enumerate(vetores):
            emb = base64.b64encode(struct.pack(f"<{len(v)}f", *v)).decode() if formato == "base64" else v
            dados.append({"object": "embedding", "index": i, "embedding": emb})
        fichas = sum(len(t.split()) for t in textos)
        return self._responder(
            200,
            {
                "object": "list",
                "data": dados,
                "model": pedido.get("model") or NOME,
                "usage": {"prompt_tokens": fichas, "total_tokens": fichas},
            },
        )


def iniciar(porta: int = 0, encaminhador=None):
    """Liga o servidor em 127.0.0.1 (porta 0 = o sistema escolhe). Devolve (servidor, endereço base).

    Com `encaminhador`, os textos vão a um modelo da NVIDIA; sem ele, o vetor é o embaralhamento local.
    """
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    servidor.encaminhador = encaminhador
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_address[1]}/v1"


def parar(servidor):
    servidor.shutdown()
    servidor.server_close()


def conferir(base: str, limite_s: float = 10.0, dim=DIM, nome=NOME):
    """Um pedido de teste, sem passar por proxy nenhum. Devolve (ok, frase)."""
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    pedido = urllib.request.Request(
        f"{base}/embeddings",
        data=json.dumps({"model": NOME, "input": ["teste"]}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {CHAVE_LOCAL}"},
    )
    try:
        with abridor.open(pedido, timeout=limite_s) as resposta:
            dados = json.load(resposta)["data"]
    except Exception as erro:  # noqa: BLE001 - qualquer falha aqui impede a rodada
        return False, f"o servidor local de embeddings não respondeu ({type(erro).__name__})"
    tamanho = len(dados[0]["embedding"]) if len(dados) == 1 else 0
    if tamanho == 0 or (dim and tamanho != dim):
        return False, "o servidor local de embeddings respondeu com um vetor de tamanho errado"
    return True, f"servidor local de embeddings respondeu em {base} ({nome}, {tamanho} números)"

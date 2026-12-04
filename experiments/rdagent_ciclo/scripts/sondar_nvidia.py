# Sondagem da NVIDIA (EMENDA_NVIDIA.md): a chave já está no ambiente? O que o plano grátis aceita?
#
#   python sondar_nvidia.py
#
# Testa os modelos de conversa na ordem fixada na emenda e para no primeiro que passa nos quatro testes:
# responde com a chave; modo JSON com JSON válido; um pedido curto de código que compila e termina com
# "stop"; esse pedido em até 120 s. Depois faz o mesmo com os modelos de embeddings (2 textos, com
# input_type=passage e truncate=END). Registra HTTP, latência, cabeçalhos de limite, finish_reason e tokens.
# Não faz teste de rajada. Nenhuma chave é mostrada nem gravada.
import argparse
import ast
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb  # noqa: E402
import embeddings_locais as emb  # noqa: E402

ENV_NVIDIA = AQUI.parent / "config" / "env.nvidia.exemplo"
SAIDA = AQUI.parent / "resultados" / "sondagem_nvidia.json"
# As ordens fixadas no acréscimo de 2026-12-04 à EMENDA_NVIDIA.md. Fica o primeiro que passar.
CONVERSA = ("nvidia/nemotron-3-ultra-550b-a55b", "moonshotai/kimi-k3.1-pro", "mistralai/mistral-large-4-1t-a52b")
CANDIDATOS = ("nvidia/nemotron-3.5-embed-1b", "nvidia/llama-3.2-nv-embedqa-1b-v1", "nvidia/nv-embedqa-mistral-7b-v2")
LIMITE_DO_CODIGO_S = 120
BLOCO = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)
SEM_SEGREDO = "o proxy do ambiente recusou o endereço: falta salvar o segredo de rede ou liberar o host"
SEM_CHAVE = "a NVIDIA respondeu 401: a chave ainda não foi salva, ou está errada"
SEM_CREDITO = "a NVIDIA recusou o pedido (402 ou 403): crédito esgotado ou chave sem permissão"
SEM_REDE = "não consegui falar com a NVIDIA (rede ou proxy)"
LIMITE = "a NVIDIA respondeu 429: limite atingido agora"
SEM_MODELO = "a NVIDIA não oferece mais este modelo (404 ou 410)"


def classificar(codigo, corpo="", cabecalhos=None):
    """(passou, frase) para a resposta do pedido mínimo. `codigo` None = nem houve resposta HTTP."""
    corpo = (corpo or "").lower()
    if codigo == 200:
        return True, "a NVIDIA aceitou a chave"
    if codigo is None:
        return False, SEM_REDE
    do_proxy = "no rule allows host" in corpo or "request blocked" in corpo or "proxy" in corpo or codigo == 407
    if do_proxy:
        return False, SEM_SEGREDO
    if codigo in (404, 410):
        return False, SEM_MODELO
    if codigo == 401:
        return False, SEM_CHAVE
    if codigo in (402, 403):
        return False, SEM_CREDITO
    if codigo == 429:
        return False, LIMITE
    return False, f"a NVIDIA respondeu {codigo}"


def so_limites(cabecalhos):
    """Só os cabeçalhos que falam de limite; nada que identifique a conta."""
    return {
        k.lower(): v
        for k, v in dict(cabecalhos or {}).items()
        if any(p in k.lower() for p in ("ratelimit", "rate-limit", "retry-after"))
    }


def escolher_embeddings(respondeu):
    """A regra da emenda: o primeiro candidato que respondeu, na ordem de preferência."""
    for modelo in CANDIDATOS:
        if respondeu.get(modelo):
            return modelo
    return None


def pedir(url, chave, corpo, limite_s=180):
    """(código, json ou texto, cabeçalhos, segundos). Não levanta erro para respostas HTTP."""
    pedido = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode(),
        headers={
            "Authorization": f"Bearer {chave}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "rdciclo/1.0",
        },
    )
    inicio = time.time()
    try:
        with urllib.request.urlopen(pedido, timeout=limite_s) as resposta:
            return 200, json.load(resposta), dict(resposta.headers), time.time() - inicio
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode("utf-8", "replace")[:2000], dict(erro.headers or {}), time.time() - inicio
    except Exception as erro:  # noqa: BLE001
        return None, type(erro).__name__, {}, time.time() - inicio


def resumo_da_conversa(codigo, dados, cabecalhos, segundos):
    r = {"http": codigo, "segundos": round(segundos, 1), "cabecalhos_de_limite": so_limites(cabecalhos)}
    if codigo == 200:
        escolha, uso = dados["choices"][0], dados.get("usage") or {}
        texto = escolha["message"].get("content") or ""
        r.update(
            finish_reason=escolha.get("finish_reason"),
            tokens_entrada=uso.get("prompt_tokens"),
            tokens_saida=uso.get("completion_tokens"),
            letras_na_resposta=len(texto),
            comeco_da_resposta=texto[:160],
        )
    return r


def json_valido(texto):
    """O conteúdo inteiro é um objeto JSON, sem texto em volta."""
    try:
        return isinstance(json.loads((texto or "").strip()), (dict, list))
    except ValueError:
        return False


def python_que_compila(texto):
    """Há um bloco de código Python na resposta (ou a resposta inteira é código) e ele compila."""
    blocos = BLOCO.findall(texto or "") or [texto or ""]
    codigo = max(blocos, key=len)
    if "def " not in codigo:
        return False
    try:
        ast.parse(codigo)
    except SyntaxError:
        return False
    return True


def testar_conversa(base, chave, modelo):
    """Os quatro testes da emenda para um candidato. Devolve o registro, com `passou`."""
    url = f"{base}/chat/completions"
    r = {"modelo": modelo, "testes": {}}
    codigo, dados, cabecalhos, segundos = pedir(
        url, chave, {"model": modelo, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 16}, 120
    )
    r["a_responde"] = resumo_da_conversa(codigo, dados, cabecalhos, segundos)
    r["testes"]["a_responde_com_a_chave"] = codigo == 200
    if codigo != 200:
        r["a_responde"]["erro"] = classificar(codigo, dados if isinstance(dados, str) else "")[1]
        r["a_responde"]["aviso"] = aviso_do_erro(dados)
        r["passou"] = False
        return r
    emjson = {
        "model": modelo,
        "temperature": 0.5,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "You are a quantitative researcher. Reply in json."},
            {
                "role": "user",
                "content": 'Propose one simple price-volume factor. Reply with a json object with the keys "name", "description" and "formulation".',
            },
        ],
    }
    codigo, dados, cabecalhos, segundos = pedir(url, chave, emjson, 300)
    r["b_modo_json"] = resumo_da_conversa(codigo, dados, cabecalhos, segundos)
    conteudo = dados["choices"][0]["message"].get("content") if codigo == 200 else ""
    r["b_modo_json"]["raciocinio_em_campo_separado"] = bool(
        codigo == 200 and any(dados["choices"][0]["message"].get(k) for k in ("reasoning", "reasoning_content"))
    )
    if codigo != 200:
        r["b_modo_json"]["aviso"] = aviso_do_erro(dados)
    r["testes"]["b_json_valido_sem_raciocinio_misturado"] = codigo == 200 and json_valido(conteudo)
    decodigo = {
        "model": modelo,
        "temperature": 0.5,
        "messages": [
            {
                "role": "system",
                "content": "You are a careful quantitative developer. Answer with one Python code block.",
            },
            {
                "role": "user",
                "content": "Write a Python function momentum_20d(df) that takes a pandas DataFrame indexed by (datetime, instrument) "
                "with a $close column and returns the 20-day momentum, log(close_t / close_{t-20}), per instrument.",
            },
        ],
    }
    codigo, dados, cabecalhos, segundos = pedir(url, chave, decodigo, 300)
    r["c_codigo"] = resumo_da_conversa(codigo, dados, cabecalhos, segundos)
    conteudo = dados["choices"][0]["message"].get("content") if codigo == 200 else ""
    if codigo != 200:
        r["c_codigo"]["aviso"] = aviso_do_erro(dados)
    r["testes"]["c_python_compila_e_termina_com_stop"] = (
        codigo == 200 and python_que_compila(conteudo) and r["c_codigo"].get("finish_reason") == "stop"
    )
    r["testes"]["d_codigo_em_ate_120_s"] = codigo == 200 and segundos <= LIMITE_DO_CODIGO_S
    r["passou"] = all(r["testes"].values())
    return r


def aviso_do_erro(corpo):
    """O texto de erro do fornecedor, curto. Não traz chave: é a resposta dele, não o pedido."""
    try:
        d = json.loads(corpo)
        return str(d.get("detail") or (d.get("error") or {}).get("message") or d.get("message") or "")[:300]
    except (ValueError, AttributeError, TypeError):
        return str(corpo or "")[:200]


def testar_embeddings(base, chave, modelo):
    """2 textos com input_type=passage e truncate=END; se um parâmetro for recusado, tenta sem ele."""
    comprido = "momentum volatility liquidity factor " * 400  # bem mais de 512 tokens: testa o corte
    r = {"modelo": modelo, "tentativas": []}
    for parametros in (
        {"input_type": "passage", "truncate": "END"},
        {"input_type": "passage"},
        {"truncate": "END"},
        {},
    ):
        codigo, dados, cabecalhos, segundos = pedir(
            f"{base}/embeddings",
            chave,
            dict(
                {
                    "model": modelo,
                    "input": ["20-day momentum of the close price", comprido],
                    "encoding_format": "float",
                },
                **parametros,
            ),
        )
        t = {
            "parametros": parametros,
            "http": codigo,
            "segundos": round(segundos, 1),
            "cabecalhos_de_limite": so_limites(cabecalhos),
        }
        if codigo == 200 and len(dados.get("data", [])) == 2:
            t["dimensao"] = len(dados["data"][0]["embedding"])
            r["tentativas"].append(t)
            r.update(
                passou=True,
                parametros_aceitos=parametros,
                dimensao=t["dimensao"],
                parametros_recusados=[k for k in ("input_type", "truncate") if k not in parametros],
            )
            return r
        t["aviso"] = aviso_do_erro(dados) if isinstance(dados, str) else ""
        r["tentativas"].append(t)
        if codigo not in (400, 422):  # não é recusa de parâmetro: não adianta variar
            break
    r["passou"] = False
    return r


def primeiro_que_passa(candidatos, testar):
    """Testa na ordem e para no primeiro que passa. Devolve (escolhido ou None, registros dos testados)."""
    registros = []
    for modelo in candidatos:
        registro = testar(modelo)
        registros.append(registro)
        if registro.get("passou"):
            return modelo, registros
    return None, registros


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Sondagem da NVIDIA: testa os candidatos na ordem da emenda e para no primeiro que passa."
    )
    ap.add_argument("--env", default=str(ENV_NVIDIA))
    ap.add_argument("--saida", default=str(SAIDA))
    a = ap.parse_args(argv)
    valores, arquivo = amb.carregar(a.env)
    if not valores.get("CHAT_MODEL", "").startswith("nvidia_nim/"):
        print(f"A configuração {arquivo} não usa a NVIDIA. Nada a sondar.")
        return 2
    base = (valores.get("NVIDIA_NIM_API_BASE") or emb.BASE_NVIDIA).rstrip("/")
    chave = valores.get("NVIDIA_NIM_API_KEY", "")
    anterior = json.loads(Path(a.saida).read_text()) if Path(a.saida).is_file() else {}
    conversa, registros_c = primeiro_que_passa(CONVERSA, lambda m: testar_conversa(base, chave, m))
    for r in registros_c:
        print(f"conversa {r['modelo']}: " + ("PASSOU" if r["passou"] else "não passou") + f" {r['testes']}", flush=True)
    embeddings, registros_e = (None, [])
    if conversa:
        embeddings, registros_e = primeiro_que_passa(CANDIDATOS, lambda m: testar_embeddings(base, chave, m))
        for r in registros_e:
            print(f"embeddings {r['modelo']}: " + ("PASSOU" if r["passou"] else "não passou"), flush=True)
    resultado = {
        "o_que_e": "sondagem da NVIDIA pela regra fixa do acréscimo de 2026-12-04 à EMENDA_NVIDIA.md; sem teste de rajada",
        "data": time.strftime("%Y-%m-%d"),
        "passou": bool(conversa and embeddings),
        "conversa_escolhida": conversa,
        "embeddings_escolhido": embeddings,
        "conversa_testados": registros_c,
        "embeddings_testados": registros_e,
        "primeira_sondagem_modelo_retirado": {
            k: anterior[k] for k in ("modelo_pedido", "http", "aviso_da_nvidia", "modelos_no_catalogo") if k in anterior
        }
        or anterior.get("primeira_sondagem_modelo_retirado", {}),
    }
    Path(a.saida).parent.mkdir(parents=True, exist_ok=True)
    Path(a.saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n")
    print(
        ("SONDAGEM PASSOU" if resultado["passou"] else "SONDAGEM NÃO PASSOU")
        + f": conversa={conversa}, embeddings={embeddings}. Medidas em {a.saida}"
    )
    return 0 if resultado["passou"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

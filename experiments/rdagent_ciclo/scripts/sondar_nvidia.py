# Sondagem da NVIDIA (EMENDA_NVIDIA.md): a chave já está no ambiente? O que o plano grátis aceita?
#
#   python sondar_nvidia.py                         # uma tentativa
#   python sondar_nvidia.py --esperar-minutos 90    # tenta a cada 2 minutos até a chave aparecer
#
# Primeiro um pedido mínimo de conversa. Quando ele passa, mede: uma resposta mais longa sem limite de saída
# (para ver se o padrão corta), o modo JSON, a latência, os cabeçalhos de limite e um pedido de embeddings em
# cada modelo candidato. Não faz teste de rajada. Nenhuma chave é mostrada nem gravada.
import argparse
import json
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
CANDIDATOS = ("nvidia/llama-3.2-nv-embedqa-1b-v2", "nvidia/nv-embedqa-e5-v5")   # na ordem de preferência da emenda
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
    return {k.lower(): v for k, v in dict(cabecalhos or {}).items()
            if any(p in k.lower() for p in ("ratelimit", "rate-limit", "retry-after"))}


def escolher_embeddings(respondeu):
    """A regra da emenda: o primeiro candidato que respondeu, na ordem de preferência."""
    for modelo in CANDIDATOS:
        if respondeu.get(modelo):
            return modelo
    return None


def pedir(url, chave, corpo, limite_s=180):
    """(código, json ou texto, cabeçalhos, segundos). Não levanta erro para respostas HTTP."""
    pedido = urllib.request.Request(url, data=json.dumps(corpo).encode(), headers={
        "Authorization": f"Bearer {chave}", "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": "rdciclo/1.0"})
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
        r.update(finish_reason=escolha.get("finish_reason"), tokens_entrada=uso.get("prompt_tokens"),
                 tokens_saida=uso.get("completion_tokens"), letras_na_resposta=len(texto), comeco_da_resposta=texto[:160])
    return r


def medir(base, chave, modelo):
    """As medidas da sondagem, depois que o pedido mínimo passou."""
    url = f"{base}/chat/completions"
    r = {"modelo": modelo}
    longa = {"model": modelo, "temperature": 0.5, "messages": [
        {"role": "system", "content": "You are a careful quantitative developer."},
        {"role": "user", "content": "Write a Python function that computes a 20-day momentum factor from a pandas DataFrame "
                                    "indexed by (datetime, instrument) with a $close column, then explain each step in about 400 words."}]}
    r["resposta_longa_sem_limite_de_saida"] = resumo_da_conversa(*pedir(url, chave, longa))
    emjson = {"model": modelo, "temperature": 0.5, "response_format": {"type": "json_object"}, "messages": [
        {"role": "system", "content": "Reply in json."}, {"role": "user", "content": 'Return {"ok": true} as json.'}]}
    r["modo_json"] = resumo_da_conversa(*pedir(url, chave, emjson))
    r["embeddings"] = {}
    comprido = "momentum volatility liquidity factor " * 400            # bem mais de 512 tokens: testa o truncate=END
    for candidato in CANDIDATOS:
        codigo, dados, cabecalhos, segundos = pedir(f"{base}/embeddings", chave, {
            "model": candidato, "input": ["20-day momentum of the close price", comprido], "input_type": "passage",
            "truncate": "END", "encoding_format": "float"})
        e = {"http": codigo, "segundos": round(segundos, 1), "cabecalhos_de_limite": so_limites(cabecalhos)}
        if codigo == 200:
            e.update(vetores=len(dados["data"]), dimensao=len(dados["data"][0]["embedding"]),
                     texto_longo_aceito_com_truncate_end=len(dados["data"]) == 2)
        else:
            e["erro"] = classificar(codigo, dados if isinstance(dados, str) else "")[1]
        r["embeddings"][candidato] = e
    r["embeddings_escolhido"] = escolher_embeddings({m: e["http"] == 200 for m, e in r["embeddings"].items()})
    longa_r, json_r = r["resposta_longa_sem_limite_de_saida"], r["modo_json"]
    r["decisoes"] = {
        "modo_json": "ligado" if json_r["http"] == 200 else "desligado: a NVIDIA recusou o pedido em modo JSON",
        "limite_de_saida": ("não é preciso fixar: a resposta longa terminou sozinha" if longa_r.get("finish_reason") == "stop"
                            else f"conferir: a resposta longa terminou com finish_reason={longa_r.get('finish_reason')}"),
        "embeddings": r["embeddings_escolhido"] or "nenhum candidato respondeu"}
    return r


def modelo_ausente(base, chave, nome, codigo, corpo, saida):
    """O modelo da emenda não existe mais na NVIDIA: grava o aviso dela e a lista do que o catálogo oferece."""
    aviso = ""
    try:
        aviso = json.loads(corpo).get("detail", "")
    except (ValueError, AttributeError, TypeError):
        pass
    pedido = urllib.request.Request(f"{base}/models", headers={"Authorization": f"Bearer {chave}", "User-Agent": "rdciclo/1.0"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            catalogo = sorted(m["id"] for m in json.load(resposta).get("data", []))
    except Exception:  # noqa: BLE001
        catalogo = []
    resultado = {
        "o_que_e": "sondagem da NVIDIA, antes do ensaio de 2 ciclos (EMENDA_NVIDIA.md)", "data": time.strftime("%Y-%m-%d"),
        "passou": False, "motivo": SEM_MODELO, "modelo_pedido": nome, "http": codigo, "aviso_da_nvidia": aviso,
        "modelos_no_catalogo": catalogo, "modelo_pedido_esta_no_catalogo": nome in catalogo,
        "candidatos_de_embeddings_no_catalogo": {m: m in catalogo for m in CANDIDATOS},
        "chave": "não conferida: a recusa veio antes de a chave ser examinada, e a lista de modelos é pública",
        "o_que_nao_foi_feito": "nenhum outro modelo foi chamado; trocar de modelo é decisão do plano, não da sondagem"}
    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    Path(saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n")
    print(f"Aviso da NVIDIA: {aviso}")
    print(f"O catálogo lista {len(catalogo)} modelos; o pedido {'está' if nome in catalogo else 'não está'} entre eles. Detalhes em {saida}")
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sondagem da NVIDIA: espera a chave e mede o que o plano grátis aceita.")
    ap.add_argument("--env", default=str(ENV_NVIDIA))
    ap.add_argument("--esperar-minutos", type=float, default=0, help="tenta de novo até este tempo (0 = uma tentativa)")
    ap.add_argument("--intervalo-s", type=float, default=120)
    ap.add_argument("--saida", default=str(SAIDA))
    a = ap.parse_args(argv)
    valores, arquivo = amb.carregar(a.env)
    modelo = valores.get("CHAT_MODEL", "")
    if not modelo.startswith("nvidia_nim/"):
        print(f"A configuração {arquivo} não usa a NVIDIA (CHAT_MODEL={modelo}). Nada a sondar.")
        return 2
    base = (valores.get("NVIDIA_NIM_API_BASE") or emb.BASE_NVIDIA).rstrip("/")
    chave, nome = valores.get("NVIDIA_NIM_API_KEY", ""), modelo[len("nvidia_nim/"):]
    minimo = {"model": nome, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 16}
    fim, tentativa = time.time() + a.esperar_minutos * 60, 0
    while True:
        tentativa += 1
        codigo, dados, cabecalhos, segundos = pedir(f"{base}/chat/completions", chave, minimo, limite_s=60)
        passou, frase = classificar(codigo, dados if isinstance(dados, str) else "")
        print(f"[{time.strftime('%H:%M:%S')}] tentativa {tentativa}: {frase}", flush=True)
        if passou or frase == SEM_MODELO or time.time() + a.intervalo_s > fim:      # esperar não traz um modelo de volta
            break
        time.sleep(a.intervalo_s)
    if not passou:
        print("SONDAGEM NÃO PASSOU: " + frase)
        if frase == SEM_MODELO:
            return modelo_ausente(base, chave, nome, codigo, dados, a.saida)
        return 1
    resultado = {"o_que_e": "sondagem da NVIDIA, antes do ensaio de 2 ciclos (EMENDA_NVIDIA.md); sem teste de rajada",
                 "data": time.strftime("%Y-%m-%d"), "tentativas_ate_a_chave_responder": tentativa,
                 "pedido_minimo": resumo_da_conversa(codigo, dados, cabecalhos, segundos)}
    resultado.update(medir(base, chave, nome))
    Path(a.saida).parent.mkdir(parents=True, exist_ok=True)
    Path(a.saida).write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps(resultado["decisoes"], ensure_ascii=False, indent=1))
    print(f"SONDAGEM PASSOU. Medidas em {a.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

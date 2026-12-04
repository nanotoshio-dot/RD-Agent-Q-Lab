# Sonda do plano do Groq: o ciclo cabe nos limites?
#
#   python sondar_groq.py                               # usa as medidas de resultados/ensaio_2ciclos.json, se existirem
#   python sondar_groq.py --maior-pedido 6500 --pedidos-por-ciclo 40 --tokens-por-ciclo 150000
#   python sondar_groq.py --tokens-por-dia 200000       # o limite diário, lido por você no painel do Groq
#
# Faz uma consulta gratuita à lista de modelos e UM pedido mínimo de conversa, só para ler os cabeçalhos de
# limite. Nenhuma chave é mostrada. O limite de tokens por dia não vem nos cabeçalhos: ele está na página
# Limits do painel do Groq (console.groq.com/settings/limits).
import argparse
import json
import math
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb  # noqa: E402

ENSAIO = AQUI.parent / "resultados" / "ensaio_2ciclos.json"
CABE = "cabe no plano grátis"
NAO_CABE = "não cabe: um pedido do ciclo passa do limite por minuto"
SEM_MEDIDA = "ainda sem medida do ciclo: rode o ensaio de 2 ciclos e repita a sonda"
AVISO_DIARIO = (
    "O limite de tokens por dia não vem nos cabeçalhos. Leia-o na página Limits do painel do Groq "
    "(console.groq.com/settings/limits) e repita com --tokens-por-dia."
)


def cabe_em_dias(dias):
    return f"cabe, mas os 30 ciclos levam cerca de {dias} dias"


def _inteiro(texto):
    achado = re.match(r"\s*(\d+)", str(texto or ""))
    return int(achado.group(1)) if achado else None


def ler_limites(cabecalhos):
    """Os limites dos cabeçalhos x-ratelimit-* do Groq: pedidos por dia e tokens por minuto."""
    c = {str(k).lower(): str(v) for k, v in dict(cabecalhos).items()}
    return {
        "pedidos_por_dia": _inteiro(c.get("x-ratelimit-limit-requests")),
        "tokens_por_minuto": _inteiro(c.get("x-ratelimit-limit-tokens")),
        "pedidos_restantes_hoje": _inteiro(c.get("x-ratelimit-remaining-requests")),
        "tokens_restantes_no_minuto": _inteiro(c.get("x-ratelimit-remaining-tokens")),
    }


def veredito(
    limites,
    maior_pedido=None,
    pedidos_por_ciclo=None,
    tokens_por_ciclo=None,
    tokens_por_dia=None,
    ciclos=30,
    pedido_que_cresce=None,
    medido_no_ciclo=None,
    crescimento_por_ciclo=None,
):
    """(frase, contas). A frase é uma das quatro: cabe, cabe em N dias, não cabe, ou ainda sem medida.

    O pedido de hipótese leva o histórico de todos os ciclos anteriores, então cresce a cada ciclo. Com o
    tamanho medido num ciclo e o crescimento por ciclo, a conta diz em que ciclo ele passaria do limite.
    """
    tpm, rpd = limites.get("tokens_por_minuto"), limites.get("pedidos_por_dia")
    contas = {
        "ciclos": ciclos,
        "tokens_por_minuto": tpm,
        "pedidos_por_dia": rpd,
        "tokens_por_dia": tokens_por_dia,
        "maior_pedido_tokens": maior_pedido,
    }
    if maior_pedido is None:
        return SEM_MEDIDA, contas
    if tpm and maior_pedido > tpm:
        return NAO_CABE, contas
    if tpm and pedido_que_cresce and medido_no_ciclo and crescimento_por_ciclo:
        passa_no_ciclo = medido_no_ciclo + math.floor((tpm - pedido_que_cresce) / crescimento_por_ciclo) + 1
        contas["pedido_que_cresce_passa_do_limite_no_ciclo"] = passa_no_ciclo
        if passa_no_ciclo <= ciclos:
            return NAO_CABE, contas
    dias = []
    if pedidos_por_ciclo and rpd:
        contas["dias_pelo_limite_de_pedidos"] = pedidos_por_ciclo * ciclos / rpd
        dias.append(contas["dias_pelo_limite_de_pedidos"])
    if tokens_por_ciclo and tpm:
        contas["dias_pelo_limite_por_minuto"] = tokens_por_ciclo * ciclos / tpm / 1440
        dias.append(contas["dias_pelo_limite_por_minuto"])
    if tokens_por_ciclo and tokens_por_dia:
        contas["dias_pelo_limite_diario_de_tokens"] = tokens_por_ciclo * ciclos / tokens_por_dia
        dias.append(contas["dias_pelo_limite_diario_de_tokens"])
    if not dias:
        return SEM_MEDIDA, contas
    contas["dias"] = max(dias)
    return (CABE if contas["dias"] <= 1 else cabe_em_dias(math.ceil(contas["dias"]))), contas


def medidas_do_ensaio(arquivo=ENSAIO):
    """maior pedido, pedidos por ciclo e tokens por ciclo do relatório do ensaio; vazio quando ele não existe."""
    if not Path(arquivo).is_file():
        return {}
    r = json.loads(Path(arquivo).read_text())
    return {
        k: r[k]
        for k in (
            "maior_pedido_tokens",
            "pedidos_por_ciclo",
            "tokens_por_ciclo",
            "tokens_por_dia",
            "pedido_que_cresce_tokens",
            "medido_no_ciclo",
            "crescimento_por_ciclo_tokens",
        )
        if r.get(k)
    }


def _pedir(url, chave, corpo=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    pedido = urllib.request.Request(
        url,
        data=dados,
        headers={"Authorization": f"Bearer {chave}", "User-Agent": "rdciclo/1.0", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        return json.load(resposta), dict(resposta.headers)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Sonda do plano do Groq: lista os modelos, lê os limites e diz se o ciclo cabe."
    )
    ap.add_argument("--env", default=None)
    ap.add_argument("--maior-pedido", type=int, default=None, help="tokens do maior pedido medido no ciclo")
    ap.add_argument("--pedidos-por-ciclo", type=float, default=None)
    ap.add_argument("--tokens-por-ciclo", type=float, default=None, help="tokens de entrada mais saída por ciclo")
    ap.add_argument("--tokens-por-dia", type=int, default=None, help="limite diário de tokens, lido no painel do Groq")
    ap.add_argument("--ciclos", type=int, default=30)
    a = ap.parse_args(argv)
    valores, arquivo = amb.carregar(a.env)
    modelo = valores.get("CHAT_MODEL", "")
    if not modelo.startswith("groq/"):
        print(f"A configuração {arquivo} não usa o Groq (CHAT_MODEL={modelo}). Nada a sondar.")
        return 2
    tem_chave, frase = amb.estado_da_chave(valores)
    if not tem_chave:
        print(f"RECUSADO: {frase}.")
        return 3
    base = (valores.get("GROQ_API_BASE") or "https://api.groq.com/openai/v1").rstrip("/")
    chave, nome = valores.get("GROQ_API_KEY", ""), modelo[len("groq/") :]
    try:
        lista, _ = _pedir(f"{base}/models", chave)
        modelos = sorted(m["id"] for m in lista.get("data", []))
        print(f"Modelos da conta ({len(modelos)}): " + ", ".join(modelos))
        if nome not in modelos:
            print(f"A conta não tem o modelo {nome}.")
            return 1
        print("Modelos de embeddings na conta: " + (", ".join(m for m in modelos if "embed" in m) or "nenhum"))
        _, cabecalhos = _pedir(
            f"{base}/chat/completions",
            chave,
            {"model": nome, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1},
        )
    except urllib.error.HTTPError as erro:
        print(
            f"O Groq respondeu {erro.code}. "
            + (
                "A chave foi recusada."
                if erro.code == 401
                else "Limite atingido agora; tente mais tarde." if erro.code == 429 else ""
            )
        )
        return 1
    except Exception as erro:  # noqa: BLE001
        print(f"Não consegui falar com o Groq ({type(erro).__name__}).")
        return 1
    limites = ler_limites(cabecalhos)
    print(f"\nLimites lidos de um pedido mínimo a {nome}:")
    print(f"  pedidos por dia: {limites['pedidos_por_dia']} (restam hoje: {limites['pedidos_restantes_hoje']})")
    print(f"  tokens por minuto: {limites['tokens_por_minuto']}")
    medidas = medidas_do_ensaio()
    print(
        "  tokens por dia: "
        + (
            f"{a.tokens_por_dia} (informado por você)"
            if a.tokens_por_dia
            else (
                f"{medidas['tokens_por_dia']} (visto numa recusa do Groq durante o ensaio)"
                if medidas.get("tokens_por_dia")
                else "não vem nos cabeçalhos"
            )
        )
    )
    maior = a.maior_pedido or medidas.get("maior_pedido_tokens")
    por_ciclo = a.pedidos_por_ciclo or medidas.get("pedidos_por_ciclo")
    tokens = a.tokens_por_ciclo or medidas.get("tokens_por_ciclo")
    por_dia = a.tokens_por_dia or medidas.get("tokens_por_dia")
    print(
        "\nMedidas do ciclo: "
        + (
            f"maior pedido {maior} tokens; {por_ciclo} pedidos e {tokens} tokens por ciclo"
            if maior
            else "nenhuma ainda"
        )
    )
    frase, contas = veredito(
        limites,
        maior,
        por_ciclo,
        tokens,
        por_dia,
        a.ciclos,
        medidas.get("pedido_que_cresce_tokens"),
        medidas.get("medido_no_ciclo"),
        medidas.get("crescimento_por_ciclo_tokens"),
    )
    if "pedido_que_cresce_passa_do_limite_no_ciclo" in contas:
        print(
            f"  O pedido de hipótese cresce a cada ciclo ({medidas['pedido_que_cresce_tokens']} tokens no ciclo "
            f"{medidas['medido_no_ciclo']}, cerca de {medidas['crescimento_por_ciclo_tokens']} a mais por ciclo): "
            f"pela projeção, passa do limite por minuto no ciclo {contas['pedido_que_cresce_passa_do_limite_no_ciclo']}"
        )
    for nome_da_conta, rotulo in (
        ("dias_pelo_limite_de_pedidos", "pelo limite de pedidos por dia"),
        ("dias_pelo_limite_por_minuto", "pelo limite de tokens por minuto"),
        ("dias_pelo_limite_diario_de_tokens", "pelo limite de tokens por dia"),
    ):
        if nome_da_conta in contas:
            print(f"  {a.ciclos} ciclos {rotulo}: {contas[nome_da_conta]:.1f} dias")
    print(f"\nVEREDITO: {frase}")
    if not por_dia:
        print(AVISO_DIARIO)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

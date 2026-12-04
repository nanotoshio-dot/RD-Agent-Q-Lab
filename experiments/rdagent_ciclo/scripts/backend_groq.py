# O backend LiteLLM do RD-Agent com quatro acréscimos, feitos só na memória do processo do ciclo
# (nenhuma linha de rdagent/ muda). É escolhido por BACKEND=backend_groq.BackendDoCiclo.
#
#   1. litellm.drop_params = True: um parâmetro opcional que o provedor recuse é retirado.
#   2. HTTP 429 (limite do plano): espera o tempo que o provedor informa e repete o mesmo pedido.
#   3. HTTP 413 (um pedido maior que o limite por minuto): para a rodada com uma mensagem clara.
#   4. Cada pedido de conversa vira uma linha em chamadas.csv, na pasta da rodada.
#
# As regras de espera e de parada estão em EMENDA_GROQ.md. Nenhuma chave é lida, escrita ou mostrada aqui.
import csv
import json
import os
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import litellm
import rdagent.oai.backend.litellm as _lite
from rdagent.log import rdagent_logger as _registro
from rdagent.oai.backend.litellm import LiteLLMAPIBackend

litellm.drop_params = True

MARCA_413 = "RDCICLO_PARADA_413"          # o ciclo.py procura esta marca na saída e encerra a rodada
SAIDA_413 = 8
ARQUIVO_CSV = "chamadas.csv"
ARQUIVO_413 = "parada_413.json"
COLUNAS = ("hora", "tipo", "tokens_entrada", "tokens_saida", "situacao", "espera_s", "duracao_s",
           "limite_tokens_minuto", "limite_pedidos_dia", "limite_recusado")
FOLGA_S = 2.0
ESPERA_MINIMA_S = 5.0
_TRAVA = threading.Lock()
_ORIGINAL = _lite.completion
_GRANDE = re.compile(r"Request too large", re.I)
_NUMEROS = re.compile(r"Limit\s+(\d+).*?Requested\s+(\d+)", re.I | re.S)
_TIPO_DE_LIMITE = re.compile(r"\((TPM|TPD|RPM|RPD)\)\s*:\s*Limit\s+(\d+)", re.I)
_TENTE_EM = re.compile(r"try again in\s+(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:([\d.]+)ms)?", re.I)


class PedidoGrandeDemais(SystemExit):
    """Um pedido passa do limite de tokens por minuto. É SystemExit para atravessar as novas tentativas do RD-Agent."""


def esperas_maximas():
    return int(os.environ.get("RDCICLO_ESPERAS_429") or 40)


def espera_maxima_s():
    return float(os.environ.get("RDCICLO_ESPERA_MAXIMA_S") or 90000)


def pasta_da_rodada():
    pasta = os.environ.get("RDCICLO_PASTA_DA_RODADA")
    return Path(pasta) if pasta else None


def anotar(linha, pasta=None):
    """Acrescenta uma linha a chamadas.csv. Sem pasta de rodada, não escreve nada."""
    pasta = pasta or pasta_da_rodada()
    if pasta is None:
        return
    arquivo = Path(pasta) / ARQUIVO_CSV
    with _TRAVA:
        novo = not arquivo.exists()
        with open(arquivo, "a", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=COLUNAS)
            if novo:
                escritor.writeheader()
            escritor.writerow({c: linha.get(c, "") for c in COLUNAS})


def _texto_do_erro(erro):
    return str(getattr(erro, "message", "") or erro)


def _cabecalhos(obj):
    """Cabeçalhos da resposta ou do erro, com nomes em minúsculas."""
    brutos = {}
    for fonte in (getattr(obj, "litellm_response_headers", None), getattr(getattr(obj, "response", None), "headers", None),
                  (getattr(obj, "_hidden_params", None) or {}).get("additional_headers")):
        try:
            brutos.update({str(k).lower(): str(v) for k, v in dict(fonte or {}).items()})
        except (TypeError, ValueError):
            continue
    return brutos


def pedido_grande_demais(erro):
    """(limite, pedido) quando o erro é o HTTP 413 do provedor; senão None.

    O LiteLLM entrega o 413 do Groq como RateLimitError com código 429; por isso a mensagem também é lida.
    """
    texto = _texto_do_erro(erro)
    if getattr(erro, "status_code", None) != 413 and not _GRANDE.search(texto):
        return None
    achado = _NUMEROS.search(texto)
    return (int(achado.group(1)), int(achado.group(2))) if achado else (None, None)


def limite_recusado(erro):
    """Qual limite barrou o pedido, por exemplo 'TPD=200000'. Vazio quando a mensagem não diz."""
    achado = _TIPO_DE_LIMITE.search(_texto_do_erro(erro))
    return f"{achado.group(1).upper()}={achado.group(2)}" if achado else ""


def segundos_de_espera(erro):
    """O tempo que o provedor pede, mais a folga. Lê o cabeçalho retry-after e, na falta dele, a mensagem."""
    pedido = None
    try:
        pedido = float(_cabecalhos(erro).get("retry-after", ""))
    except ValueError:
        achado = _TENTE_EM.search(_texto_do_erro(erro))
        if achado and any(achado.groups()):
            h, m, s, ms = (float(g) if g else 0.0 for g in achado.groups())
            pedido = h * 3600 + m * 60 + s + ms / 1000
    if pedido is None:
        pedido = 60.0
    return max(ESPERA_MINIMA_S, pedido + FOLGA_S)


def mensagem_413(limite, pedido):
    tamanho = f"{pedido} tokens" if pedido else "tamanho não informado"
    teto = f"{limite} tokens por minuto" if limite else "o limite de tokens por minuto"
    return (f"{MARCA_413}: PARADA. Um pedido do ciclo tem {tamanho} e o plano do provedor só aceita {teto} "
            "(HTTP 413). Esperar não resolve: o pedido sozinho passa do limite. A rodada foi encerrada. "
            "Para continuar é preciso um plano com limite maior ou outro provedor.")


def _tokens_de_entrada(modelo, mensagens):
    try:
        return litellm.token_counter(model=modelo, messages=mensagens)
    except Exception:  # noqa: BLE001 - a contagem é só para o registro
        return ""


def _linha(inicio, **campos):
    return dict({"hora": datetime.now().isoformat(timespec="seconds"), "tipo": _registro._tag,
                 "duracao_s": f"{time.time() - inicio:.1f}"}, **campos)


def completar(*args, _dormir=time.sleep, **kwargs):
    """litellm.completion com as esperas do 429, a parada do 413 e o registro em CSV."""
    modelo, mensagens = kwargs.get("model", ""), kwargs.get("messages", [])
    esperas = 0
    while True:
        inicio = time.time()
        try:
            resposta = _ORIGINAL(*args, **kwargs)
        except litellm.RateLimitError as erro:
            entrada = _tokens_de_entrada(modelo, mensagens)
            grande = pedido_grande_demais(erro)
            if grande is not None:
                limite, pedido = grande
                anotar(_linha(inicio, tokens_entrada=pedido or entrada, situacao="grande_demais_413",
                              limite_tokens_minuto=limite or "", limite_recusado=limite_recusado(erro)))
                pasta = pasta_da_rodada()
                if pasta is not None:
                    (pasta / ARQUIVO_413).write_text(json.dumps(
                        {"limite_tokens_minuto": limite, "tokens_do_pedido": pedido, "tokens_contados_aqui": entrada,
                         "tipo": _registro._tag, "hora": datetime.now().isoformat(timespec="seconds")}, indent=1) + "\n")
                print(mensagem_413(limite, pedido), flush=True)
                raise PedidoGrandeDemais(SAIDA_413) from None
            espera = segundos_de_espera(erro)
            esperas += 1
            desiste = esperas > esperas_maximas() or espera > espera_maxima_s()
            anotar(_linha(inicio, tokens_entrada=entrada, situacao="desistiu_429" if desiste else "espera_429",
                          espera_s=f"{espera:.0f}", limite_recusado=limite_recusado(erro)))
            if desiste:
                raise
            print(f"Limite do provedor ({limite_recusado(erro) or 'HTTP 429'}): esperando {espera:.0f} s "
                  f"(espera {esperas} de até {esperas_maximas()} deste pedido).", flush=True)
            _dormir(espera)
            continue
        except Exception as erro:
            anotar(_linha(inicio, tokens_entrada=_tokens_de_entrada(modelo, mensagens), situacao=f"erro:{type(erro).__name__}"))
            raise
        uso = getattr(resposta, "usage", None)
        cab = _cabecalhos(resposta)
        anotar(_linha(inicio, tokens_entrada=getattr(uso, "prompt_tokens", "") if uso else _tokens_de_entrada(modelo, mensagens),
                      tokens_saida=getattr(uso, "completion_tokens", "") if uso else "", situacao="ok",
                      limite_tokens_minuto=cab.get("x-ratelimit-limit-tokens", ""),
                      limite_pedidos_dia=cab.get("x-ratelimit-limit-requests", "")))
        return resposta


_lite.completion = completar


class BackendDoCiclo(LiteLLMAPIBackend):
    """O mesmo backend do RD-Agent; os acréscimos entram pela troca de `completion` feita acima."""

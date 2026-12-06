# O backend LiteLLM do RD-Agent com quatro acréscimos, feitos só na memória do processo do ciclo
# (nenhuma linha de rdagent/ muda). É escolhido por BACKEND=backend_groq.BackendDoCiclo.
#
#   1. litellm.drop_params = True: um parâmetro opcional que o provedor recuse é retirado.
#   2. HTTP 429 (limite do plano): espera o tempo que o provedor informa e repete o mesmo pedido.
#   3. HTTP 413 (um pedido maior que o limite por minuto): para a rodada com uma mensagem clara.
#   4. Cada pedido de conversa vira uma linha em chamadas.csv, na pasta da rodada.
#   6. Chave recusada ou crédito esgotado (HTTP 401, 402 ou 403): para a rodada com uma mensagem clara.
#   7. NVIDIA: a ficha do modelo é copiada da do Groq, para os pedidos saírem iguais (EMENDA_NVIDIA.md), e
#      os pedidos de conversa ficam em até RDCICLO_TETO_PEDIDOS_MINUTO por minuto.
#   5. Ritmo: antes de cada envio, espera o que for preciso para a soma dos tokens dos últimos 60 segundos
#      ficar em até 7.777 (RDCICLO_TETO_TOKENS_MINUTO), abaixo do limite de 8.000 por minuto do plano.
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
from ritmo import (  # noqa: F401 - o mesmo limitador do servidor de embeddings
    JANELA_S,
    Limitador,
)

import rdagent.oai.backend.litellm as _lite
from rdagent.log import rdagent_logger as _registro
from rdagent.oai.backend.litellm import LiteLLMAPIBackend

litellm.drop_params = True

MARCA_413 = "RDCICLO_PARADA_413"  # o ciclo.py procura esta marca na saída e encerra a rodada
SAIDA_413 = 8
MARCA_TPD = "RDCICLO_PARADA_DIARIA"  # o limite de tokens por dia foi atingido e a espera pedida é longa
SAIDA_TPD = 10
ARQUIVO_TPD = "parada_diaria.json"
ARQUIVO_CSV = "chamadas.csv"
ARQUIVO_413 = "parada_413.json"
COLUNAS = (
    "hora",
    "tipo",
    "tokens_entrada",
    "tokens_saida",
    "situacao",
    "espera_s",
    "duracao_s",
    "limite_tokens_minuto",
    "limite_pedidos_dia",
    "limite_recusado",
    "ritmo_s",
)
TETO_PADRAO = 7777
FOLGA_S = 2.0
ESPERA_MINIMA_S = 5.0
_TRAVA = threading.Lock()
_ORIGINAL = _lite.completion
_GRANDE = re.compile(r"Request too large", re.I)
_NUMEROS = re.compile(r"Limit\s+(\d+).*?Requested\s+(\d+)", re.I | re.S)
_TIPO_DE_LIMITE = re.compile(r"\((TPM|TPD|RPM|RPD)\)\s*:\s*Limit\s+(\d+)", re.I)
_TENTE_EM = re.compile(r"try again in\s+(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:([\d.]+)ms)?", re.I)


def teto_por_minuto():
    valor = os.environ.get("RDCICLO_TETO_TOKENS_MINUTO")
    return int(valor) if valor not in (None, "") else TETO_PADRAO


def pedidos_por_minuto():
    return int(os.environ.get("RDCICLO_TETO_PEDIDOS_MINUTO") or 0)  # 0 = sem limite de pedidos


LIMITADOR = Limitador(teto=teto_por_minuto())
LIMITADOR_PEDIDOS = Limitador(teto=pedidos_por_minuto())
FICHA_DE_ORIGEM = "groq/openai/gpt-oss-120b"


def copiar_ficha_para_a_nvidia(modelo=None, modo_json=None, janela=None, saida=None):
    """Dá ao LiteLLM a ficha do modelo de conversa na NVIDIA, que a tabela dele não conhece.

    Sem ficha o RD-Agent deixaria de pedir o modo JSON e usaria uma janela de entrada qualquer. A janela de
    contexto e a parte reservada à saída vêm de RDCICLO_JANELA_TOKENS e RDCICLO_SAIDA_TOKENS (EMENDA_NVIDIA.md);
    sem elas, valem as do gpt-oss-120b no Groq. Custos zerados: o plano é grátis. Devolve a ficha
    registrada, ou None quando o modelo não é da NVIDIA.
    """
    modelo = modelo or _lite.LITELLM_SETTINGS.chat_model
    if not modelo.startswith("nvidia_nim/") or FICHA_DE_ORIGEM not in litellm.model_cost:
        return None
    if modo_json is None:
        modo_json = (os.environ.get("RDCICLO_MODO_JSON") or "sim").strip().lower() not in (
            "nao",
            "não",
            "n",
            "0",
            "false",
        )
    origem = litellm.model_cost[FICHA_DE_ORIGEM]
    janela = int(janela or os.environ.get("RDCICLO_JANELA_TOKENS") or origem["max_input_tokens"])
    saida = int(saida or os.environ.get("RDCICLO_SAIDA_TOKENS") or origem["max_output_tokens"])
    ficha = {
        "max_tokens": saida,
        "max_input_tokens": janela,
        "max_output_tokens": saida,
        "input_cost_per_token": 0.0,
        "output_cost_per_token": 0.0,
        "litellm_provider": "nvidia_nim",
        "mode": "chat",
        "supports_response_schema": bool(modo_json),
    }
    litellm.register_model({modelo: ficha})
    return ficha


copiar_ficha_para_a_nvidia()
MARCA_AUTORIZACAO = "RDCICLO_PARADA_AUTORIZACAO"
SAIDA_AUTORIZACAO = 11
ARQUIVO_AUTORIZACAO = "parada_autorizacao.json"
_CREDITO = re.compile(
    r"credits?\s+(?:have\s+)?(?:expired|exhausted|ran out)|out of credits|insufficient credits?|payment required", re.I
)


class SemAutorizacao(SystemExit):
    """O fornecedor recusou a chave ou o crédito acabou. Encerra a rodada de forma limpa."""


def falta_autorizacao(erro):
    """O código HTTP (401, 402 ou 403) quando o erro é de chave recusada ou de crédito esgotado; senão None."""
    codigo = getattr(erro, "status_code", None)
    if codigo in (401, 402, 403):
        return codigo
    if isinstance(erro, (litellm.AuthenticationError, litellm.PermissionDeniedError)):
        return codigo or 401
    return 402 if _CREDITO.search(_texto_do_erro(erro)) else None


def parar_sem_autorizacao(codigo, onde):
    pasta = pasta_da_rodada()
    if pasta is not None:
        (pasta / ARQUIVO_AUTORIZACAO).write_text(
            json.dumps({"http": codigo, "onde": onde, "hora": datetime.now().isoformat(timespec="seconds")}, indent=1)
            + "\n"
        )
    print(
        f"{MARCA_AUTORIZACAO}: PARADA. O fornecedor do modelo respondeu HTTP {codigo} em {onde}: a chave foi recusada "
        "ou o crédito do plano acabou. A rodada foi encerrada sem novas tentativas. Confira a chave e o saldo no "
        "painel do fornecedor.",
        flush=True,
    )
    raise SemAutorizacao(SAIDA_AUTORIZACAO)


class PedidoGrandeDemais(SystemExit):
    """Um pedido passa do limite de tokens por minuto. É SystemExit para atravessar as novas tentativas do RD-Agent."""


def esperas_maximas():
    return int(os.environ.get("RDCICLO_ESPERAS_429") or 40)


def espera_maxima_s():
    return float(os.environ.get("RDCICLO_ESPERA_MAXIMA_S") or 90000)


def espera_maxima_diaria_s():
    """Acima disto, uma recusa pelo limite de tokens por dia encerra a rodada em vez de esperar (30 minutos)."""
    return float(os.environ.get("RDCICLO_ESPERA_MAXIMA_DIARIA_S") or 1800)


def esperar_no_limite_diario():
    """Opção desligada por padrão: esperar o tempo que o provedor pedir no limite diário, em vez de encerrar."""
    return (os.environ.get("RDCICLO_ESPERAR_LIMITE_DIARIO") or "nao").strip().lower() in (
        "sim",
        "s",
        "1",
        "true",
        "yes",
    )


class LimiteDiario(SystemExit):
    """O limite de tokens por dia foi atingido e a espera pedida é longa. Encerra a rodada de forma limpa."""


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
    for fonte in (
        getattr(obj, "litellm_response_headers", None),
        getattr(getattr(obj, "response", None), "headers", None),
        (getattr(obj, "_hidden_params", None) or {}).get("additional_headers"),
    ):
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
    return (
        f"{MARCA_413}: PARADA. Um pedido do ciclo tem {tamanho} e o plano do provedor só aceita {teto} "
        "(HTTP 413). Esperar não resolve: o pedido sozinho passa do limite. A rodada foi encerrada. "
        "Para continuar é preciso um plano com limite maior ou outro provedor."
    )


def _tokens_de_entrada(modelo, mensagens):
    try:
        return litellm.token_counter(model=modelo, messages=mensagens)
    except Exception:  # noqa: BLE001 - a contagem é só para o registro
        return ""


def _linha(inicio, **campos):
    return dict(
        {
            "hora": datetime.now().isoformat(timespec="seconds"),
            "tipo": _registro._tag,
            "duracao_s": f"{time.time() - inicio:.1f}",
        },
        **campos,
    )


# Up to about 1 h of waiting per request (60, 120, 240, 480, then 600 s) while the provider is down.
QUEDAS_MAXIMAS = 9


def fora_do_ar(erro):
    """True for the errors of a provider that is down or slow, which pass with time: 5xx, timeout, no connection."""
    tipos = tuple(
        t
        for t in (
            getattr(litellm, "InternalServerError", None),
            getattr(litellm, "ServiceUnavailableError", None),
            getattr(litellm, "APIConnectionError", None),
            getattr(litellm, "Timeout", None),
        )
        if isinstance(t, type)
    )
    return isinstance(erro, tipos) or 500 <= int(getattr(erro, "status_code", 0) or 0) < 600


def completar(*args, _dormir=time.sleep, **kwargs):
    """litellm.completion com as esperas do 429, a parada do 413 e o registro em CSV."""
    modelo, mensagens = kwargs.get("model", ""), kwargs.get("messages", [])
    esperas = quedas = 0
    estimativa = _tokens_de_entrada(modelo, mensagens) or 0
    saida_pedida = int(kwargs.get("max_tokens") or kwargs.get("max_completion_tokens") or 0)
    while True:
        reserva, ritmo = LIMITADOR.reservar(estimativa + saida_pedida)
        reserva_de_pedido, ritmo_de_pedido = LIMITADOR_PEDIDOS.reservar(1)
        ritmo += ritmo_de_pedido
        if ritmo:
            print(f"Ritmo: esperei {ritmo:.0f} s para ficar abaixo de {LIMITADOR.teto} tokens por minuto.", flush=True)
        inicio = time.time()
        try:
            resposta = _ORIGINAL(*args, **kwargs)
        except litellm.RateLimitError as erro:
            LIMITADOR.soltar(reserva)
            entrada = estimativa or ""
            grande = pedido_grande_demais(erro)
            if grande is not None:
                limite, pedido = grande
                anotar(
                    _linha(
                        inicio,
                        tokens_entrada=pedido or entrada,
                        situacao="grande_demais_413",
                        limite_tokens_minuto=limite or "",
                        limite_recusado=limite_recusado(erro),
                    )
                )
                pasta = pasta_da_rodada()
                if pasta is not None:
                    (pasta / ARQUIVO_413).write_text(
                        json.dumps(
                            {
                                "limite_tokens_minuto": limite,
                                "tokens_do_pedido": pedido,
                                "tokens_contados_aqui": entrada,
                                "tipo": _registro._tag,
                                "hora": datetime.now().isoformat(timespec="seconds"),
                            },
                            indent=1,
                        )
                        + "\n"
                    )
                print(mensagem_413(limite, pedido), flush=True)
                raise PedidoGrandeDemais(SAIDA_413) from None
            espera = segundos_de_espera(erro)
            barrou = limite_recusado(erro)
            if barrou.startswith("TPD") and espera > espera_maxima_diaria_s() and not esperar_no_limite_diario():
                anotar(
                    _linha(
                        inicio,
                        tokens_entrada=entrada,
                        situacao="parada_limite_diario",
                        espera_s=f"{espera:.0f}",
                        limite_recusado=barrou,
                    )
                )
                pasta = pasta_da_rodada()
                if pasta is not None:
                    (pasta / ARQUIVO_TPD).write_text(
                        json.dumps(
                            {
                                "limite": barrou,
                                "espera_pedida_s": round(espera),
                                "tipo": _registro._tag,
                                "hora": datetime.now().isoformat(timespec="seconds"),
                            },
                            indent=1,
                        )
                        + "\n"
                    )
                print(
                    f"{MARCA_TPD}: PARADA. O limite de tokens por dia do provedor ({barrou}) foi atingido e a espera "
                    f"pedida é de {espera / 60:.0f} min, acima de {espera_maxima_diaria_s() / 60:.0f} min. A rodada foi "
                    "encerrada sem gastar tentativas. Os ciclos já feitos ficam gravados.",
                    flush=True,
                )
                raise LimiteDiario(SAIDA_TPD) from None
            esperas += 1
            desiste = esperas > esperas_maximas() or espera > espera_maxima_s()
            anotar(
                _linha(
                    inicio,
                    tokens_entrada=entrada,
                    situacao="desistiu_429" if desiste else "espera_429",
                    espera_s=f"{espera:.0f}",
                    limite_recusado=limite_recusado(erro),
                    ritmo_s=f"{ritmo:.0f}" if ritmo else "",
                )
            )
            if desiste:
                raise
            print(
                f"Limite do provedor ({limite_recusado(erro) or 'HTTP 429'}): esperando {espera:.0f} s "
                f"(espera {esperas} de até {esperas_maximas()} deste pedido).",
                flush=True,
            )
            _dormir(espera)
            continue
        except Exception as erro:
            LIMITADOR.soltar(reserva)
            codigo = falta_autorizacao(erro)
            if codigo:
                anotar(_linha(inicio, tokens_entrada=estimativa or "", situacao=f"sem_autorizacao_{codigo}"))
                parar_sem_autorizacao(codigo, "um pedido de conversa")
            if fora_do_ar(erro) and quedas < QUEDAS_MAXIMAS:
                # the provider is down or slow (5xx, timeout, no connection): wait, as for the 429, instead of
                # spending the RD-Agent's 10 short retries and ending the week's research in a few minutes
                espera = min(60 * 2**quedas, 600)
                quedas += 1
                anotar(
                    _linha(
                        inicio,
                        tokens_entrada=estimativa or "",
                        situacao=f"espera_queda:{type(erro).__name__}",
                        espera_s=f"{espera:.0f}",
                    )
                )
                print(
                    f"Provedor fora do ar ({type(erro).__name__}): esperando {espera:.0f} s "
                    f"(queda {quedas} de até {QUEDAS_MAXIMAS}).",
                    flush=True,
                )
                _dormir(espera)
                continue
            anotar(_linha(inicio, tokens_entrada=estimativa or "", situacao=f"erro:{type(erro).__name__}"))
            raise
        uso = getattr(resposta, "usage", None)
        if uso is not None:
            LIMITADOR.corrigir(
                reserva, int(getattr(uso, "prompt_tokens", 0) or 0) + int(getattr(uso, "completion_tokens", 0) or 0)
            )
        cab = _cabecalhos(resposta)
        anotar(
            _linha(
                inicio,
                tokens_entrada=getattr(uso, "prompt_tokens", "") if uso else _tokens_de_entrada(modelo, mensagens),
                tokens_saida=getattr(uso, "completion_tokens", "") if uso else "",
                situacao="ok",
                limite_tokens_minuto=cab.get("x-ratelimit-limit-tokens", ""),
                limite_pedidos_dia=cab.get("x-ratelimit-limit-requests", ""),
                ritmo_s=f"{ritmo:.0f}" if ritmo else "",
            )
        )
        return resposta


_lite.completion = completar


class BackendDoCiclo(LiteLLMAPIBackend):
    """O mesmo backend do RD-Agent; os acréscimos entram pela troca de `completion` feita acima."""

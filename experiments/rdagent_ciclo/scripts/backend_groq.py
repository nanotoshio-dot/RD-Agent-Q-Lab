# O backend LiteLLM do RD-Agent com quatro acréscimos, feitos só na memória do processo do ciclo
# (nenhuma linha de rdagent/ muda). É escolhido por BACKEND=backend_groq.BackendDoCiclo.
#
#   1. litellm.drop_params = True: um parâmetro opcional que o provedor recuse é retirado.
#   2. HTTP 429 (limite do plano): espera o tempo que o provedor informa e repete o mesmo pedido.
#   3. HTTP 413 (um pedido maior que o limite por minuto): para a rodada com uma mensagem clara.
#   4. Cada pedido de conversa vira uma linha em chamadas.csv, na pasta da rodada.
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
import rdagent.oai.backend.litellm as _lite
from rdagent.log import rdagent_logger as _registro
from rdagent.oai.backend.litellm import LiteLLMAPIBackend

litellm.drop_params = True

MARCA_413 = "RDCICLO_PARADA_413"          # o ciclo.py procura esta marca na saída e encerra a rodada
SAIDA_413 = 8
MARCA_TPD = "RDCICLO_PARADA_DIARIA"       # o limite de tokens por dia foi atingido e a espera pedida é longa
SAIDA_TPD = 10
ARQUIVO_TPD = "parada_diaria.json"
ARQUIVO_CSV = "chamadas.csv"
ARQUIVO_413 = "parada_413.json"
COLUNAS = ("hora", "tipo", "tokens_entrada", "tokens_saida", "situacao", "espera_s", "duracao_s",
           "limite_tokens_minuto", "limite_pedidos_dia", "limite_recusado", "ritmo_s")
TETO_PADRAO = 7777
JANELA_S = 60.0
FOLGA_S = 2.0
ESPERA_MINIMA_S = 5.0
_TRAVA = threading.Lock()
_ORIGINAL = _lite.completion
_GRANDE = re.compile(r"Request too large", re.I)
_NUMEROS = re.compile(r"Limit\s+(\d+).*?Requested\s+(\d+)", re.I | re.S)
_TIPO_DE_LIMITE = re.compile(r"\((TPM|TPD|RPM|RPD)\)\s*:\s*Limit\s+(\d+)", re.I)
_TENTE_EM = re.compile(r"try again in\s+(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:([\d.]+)ms)?", re.I)


class Limitador:
    """Mantém a soma dos tokens dos últimos 60 segundos em até `teto`, esperando antes de cada envio.

    Cada pedido reserva os tokens de entrada estimados mais o limite de saída pedido (se houver). Quando a
    resposta chega, a reserva é corrigida para o que o provedor contou (entrada mais saída). Um pedido que
    sozinho passa do teto não é segurado: ele segue, e o provedor responde com o HTTP 413 que para a rodada.
    """

    def __init__(self, teto=TETO_PADRAO, janela_s=JANELA_S, relogio=time.monotonic, dormir=time.sleep):
        self.teto, self.janela_s, self.relogio, self.dormir = teto, janela_s, relogio, dormir
        self.reservas = []                 # listas [instante, tokens]
        self.trava = threading.Lock()

    def soma(self):
        agora = self.relogio()
        self.reservas = [r for r in self.reservas if agora - r[0] < self.janela_s]
        return sum(r[1] for r in self.reservas)

    def reservar(self, tokens):
        """Espera até caber e devolve (reserva, segundos esperados)."""
        esperado = 0.0
        with self.trava:
            while self.teto and self.soma() + tokens > self.teto and self.reservas:
                espera = max(0.05, self.janela_s - (self.relogio() - self.reservas[0][0]))
                self.dormir(espera)
                esperado += espera
            reserva = [self.relogio(), tokens]
            self.reservas.append(reserva)
        return reserva, esperado

    def corrigir(self, reserva, tokens):
        reserva[1] = tokens

    def soltar(self, reserva):
        """O pedido foi recusado: os tokens dele não contam."""
        with self.trava:
            self.reservas = [r for r in self.reservas if r is not reserva]


def teto_por_minuto():
    valor = os.environ.get("RDCICLO_TETO_TOKENS_MINUTO")
    return int(valor) if valor not in (None, "") else TETO_PADRAO


LIMITADOR = Limitador(teto=teto_por_minuto())


class PedidoGrandeDemais(SystemExit):
    """Um pedido passa do limite de tokens por minuto. É SystemExit para atravessar as novas tentativas do RD-Agent."""


def esperas_maximas():
    return int(os.environ.get("RDCICLO_ESPERAS_429") or 40)


def espera_maxima_s():
    return float(os.environ.get("RDCICLO_ESPERA_MAXIMA_S") or 90000)


def espera_maxima_diaria_s():
    """Acima disto, uma recusa pelo limite de tokens por dia encerra a rodada em vez de esperar (30 minutos)."""
    return float(os.environ.get("RDCICLO_ESPERA_MAXIMA_DIARIA_S") or 1800)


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
    estimativa = _tokens_de_entrada(modelo, mensagens) or 0
    saida_pedida = int(kwargs.get("max_tokens") or kwargs.get("max_completion_tokens") or 0)
    while True:
        reserva, ritmo = LIMITADOR.reservar(estimativa + saida_pedida)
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
            barrou = limite_recusado(erro)
            if barrou.startswith("TPD") and espera > espera_maxima_diaria_s():
                anotar(_linha(inicio, tokens_entrada=entrada, situacao="parada_limite_diario", espera_s=f"{espera:.0f}",
                              limite_recusado=barrou))
                pasta = pasta_da_rodada()
                if pasta is not None:
                    (pasta / ARQUIVO_TPD).write_text(json.dumps(
                        {"limite": barrou, "espera_pedida_s": round(espera), "tipo": _registro._tag,
                         "hora": datetime.now().isoformat(timespec="seconds")}, indent=1) + "\n")
                print(f"{MARCA_TPD}: PARADA. O limite de tokens por dia do provedor ({barrou}) foi atingido e a espera "
                      f"pedida é de {espera / 60:.0f} min, acima de {espera_maxima_diaria_s() / 60:.0f} min. A rodada foi "
                      "encerrada sem gastar tentativas. Os ciclos já feitos ficam gravados.", flush=True)
                raise LimiteDiario(SAIDA_TPD) from None
            esperas += 1
            desiste = esperas > esperas_maximas() or espera > espera_maxima_s()
            anotar(_linha(inicio, tokens_entrada=entrada, situacao="desistiu_429" if desiste else "espera_429",
                          espera_s=f"{espera:.0f}", limite_recusado=limite_recusado(erro), ritmo_s=f"{ritmo:.0f}" if ritmo else ""))
            if desiste:
                raise
            print(f"Limite do provedor ({limite_recusado(erro) or 'HTTP 429'}): esperando {espera:.0f} s "
                  f"(espera {esperas} de até {esperas_maximas()} deste pedido).", flush=True)
            _dormir(espera)
            continue
        except Exception as erro:
            LIMITADOR.soltar(reserva)
            anotar(_linha(inicio, tokens_entrada=estimativa or "", situacao=f"erro:{type(erro).__name__}"))
            raise
        uso = getattr(resposta, "usage", None)
        if uso is not None:
            LIMITADOR.corrigir(reserva, int(getattr(uso, "prompt_tokens", 0) or 0) + int(getattr(uso, "completion_tokens", 0) or 0))
        cab = _cabecalhos(resposta)
        anotar(_linha(inicio, tokens_entrada=getattr(uso, "prompt_tokens", "") if uso else _tokens_de_entrada(modelo, mensagens),
                      tokens_saida=getattr(uso, "completion_tokens", "") if uso else "", situacao="ok",
                      limite_tokens_minuto=cab.get("x-ratelimit-limit-tokens", ""),
                      limite_pedidos_dia=cab.get("x-ratelimit-limit-requests", ""), ritmo_s=f"{ritmo:.0f}" if ritmo else ""))
        return resposta


_lite.completion = completar


class BackendDoCiclo(LiteLLMAPIBackend):
    """O mesmo backend do RD-Agent; os acréscimos entram pela troca de `completion` feita acima."""

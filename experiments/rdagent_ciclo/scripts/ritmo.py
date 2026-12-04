# Ritmo dos pedidos: mantém a soma dos últimos 60 segundos abaixo de um teto, esperando antes de cada envio.
# Serve para tokens (Groq: 7.777 por minuto) e para pedidos (NVIDIA: 20 de conversa e 15 de embeddings por
# minuto). Só biblioteca padrão; usado pelo backend do ciclo e pelo servidor local de embeddings.
import threading
import time

JANELA_S = 60.0


class Limitador:
    """Mantém a soma dos últimos 60 segundos em até `teto`, esperando antes de cada envio.

    Cada envio reserva uma quantidade (tokens estimados, ou 1 por pedido). A reserva pode ser corrigida
    depois, quando a resposta diz a contagem real, ou solta, quando o pedido é recusado. Um envio que sozinho
    passa do teto não é segurado para sempre: ele segue quando a janela esvazia. Teto 0 desliga.
    """

    def __init__(self, teto, janela_s=JANELA_S, relogio=time.monotonic, dormir=time.sleep):
        self.teto, self.janela_s, self.relogio, self.dormir = teto, janela_s, relogio, dormir
        self.reservas = []                 # listas [instante, quantidade]
        self.trava = threading.Lock()

    def soma(self):
        agora = self.relogio()
        self.reservas = [r for r in self.reservas if agora - r[0] < self.janela_s]
        return sum(r[1] for r in self.reservas)

    def reservar(self, quantidade):
        """Espera até caber e devolve (reserva, segundos esperados)."""
        esperado = 0.0
        with self.trava:
            while self.teto and self.soma() + quantidade > self.teto and self.reservas:
                espera = max(0.05, self.janela_s - (self.relogio() - self.reservas[0][0]))
                self.dormir(espera)
                esperado += espera
            reserva = [self.relogio(), quantidade]
            self.reservas.append(reserva)
        return reserva, esperado

    def corrigir(self, reserva, quantidade):
        reserva[1] = quantidade

    def soltar(self, reserva):
        with self.trava:
            self.reservas = [r for r in self.reservas if r is not reserva]

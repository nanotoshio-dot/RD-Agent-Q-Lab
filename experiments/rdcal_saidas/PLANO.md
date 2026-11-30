# Teste das formas de vender do robô dos EUA

Escrito em 30/11/2026, antes de rodar. O plano completo está em `plano.json`. É só um teste: nada no robô muda por causa dele.

**Pergunta.** Garantir o lucro, ou ficar menos tempo em cada ação, dá resultado melhor que a regra de hoje? Hoje o robô vende depois de 10 dias ou quando a ação sai da lista, e tem stop de 20% e nenhum alvo.

**As seis formas.**
1. **Atual:** como está hoje.
2. **Alvo de +20%:** igual à atual, mais um alvo de 1 para 1.
3. **Alvo de +10%:** igual à atual, mais um alvo de meio para 1.
4. **Stop que sobe:** quando a ação chega a +10%, o stop vai para o preço de compra e passa a seguir a 10% abaixo da máxima.
5. **Como o Qlib:** sem prazo, vende só quando sai da lista ou no stop.
6. **5 dias:** igual à atual, com 5 dias em vez de 10.

**Como escolher sem se enganar.** A melhor forma é escolhida pelos anos de 2016 a 2019, pelo Sharpe. Depois ela é conferida em 2020 a 2026, anos que não entram na escolha.

**Robô.** O lote, os limites, as travas e os custos são os mesmos do teste anterior, `experiments/rdcal_travas`.

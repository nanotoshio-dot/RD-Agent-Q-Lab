# Teste pré-registrado: o ranking do RD nas ações chinesas

Escrito em 30/11/2026, antes de qualquer resultado com essas ações. O plano completo está em `preregistro.json` e não muda depois de visto o resultado.

**Pergunta.** O ranking calibrado do RD escolhe bem entre as ações chinesas negociadas nos EUA que a corretora oferece? O ranking entra no teste sem nenhum ajuste.

**Ações.** São as 15 da lista da corretora de 30/11/2026:

| | | |
|---|---|---|
| Alibaba | Baidu | New Oriental |
| Futu | H World | JD |
| Li Auto | Hello Group (MOMO) | NIO |
| NetEase | PDD | Trip.com |
| Tencent Music | XPeng | Yum China |

Uma ação entra no ranking do dia quando já tem 252 pregões de história.

**Modelo.** É o mesmo modelo calibrado do RD_Demo, treinado nas ações do S&P 500 e retreinado todo ano.

**Regras do robô.**
- usa uma lista com as 5 melhores ações do ranking;
- abre até 3 posições e faz até 3 compras por dia;
- fica 10 dias em cada posição, com stop de 20%;
- vende quando a ação sai da lista.

**Custos.** 0,15% na ida e volta. Como estresse, 0,40%.

**Período.** De 2020-01-02 a 2026-11-27.

**Critérios para passar.** Valem todos ao mesmo tempo, no custo de 0,15%. A comparação é com a carteira igual das ações chinesas.
1. O t do excesso diário sobre essa carteira é pelo menos 2,0.
2. O retorno ao ano é maior que o da carteira e maior que zero.
3. A queda máxima não é pior que a da carteira.
4. O retorno ao ano supera o de pelo menos 95 de 100 carteiras aleatórias.

**Fora deste teste.**
- **Ações de Hong Kong e da China continental:** a corretora oferece Tencent, Meituan e outras só como produtos 24/7, quase todos com pouca história.
- **Índices:** China A50, Hang Seng, Hang Seng Tech e H-shares ficam para outro teste.

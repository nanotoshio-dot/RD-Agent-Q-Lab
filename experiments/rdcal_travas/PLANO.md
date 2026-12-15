# Teste do robô dos EUA com o lote e as travas de verdade

Escrito em 30/11/2026, antes de rodar. O plano completo está em `plano.json`.

**Pergunta.** O que o robô dos EUA teria feito de 2020 a 2026, operando como opera hoje? Hoje ele usa o ranking calibrado e o RD_Multi 1.05, com o lote pelo risco e as travas.

**Por quê.** O teste anterior investia o capital todo, em 5 partes iguais, sem travas e sem o custo de manter o CFD. Foi dele que saiu a queda de -66%. O robô opera diferente:
- arrisca 2% de 80% do patrimônio por compra, com stop de 20%; cada posição fica com uns 8% do capital;
- para de comprar no dia em que perde 4%;
- trava as compras quando cai 15% desde o topo.

**Nada é escolhido nem ajustado.** O modelo, o ranking e as regras são os que estão rodando.

**Cenários.**
- **A, sem travas:** só o lote e os limites.
- **B, com travas, sem destravar:** depois da primeira trava, o robô não compra mais.
- **C, com travas, destravando no dia seguinte:** como quem usa o Destravar logo depois de cada trava.

**Custos.**
- **Base:** 0,15% na ida e volta e 5% ao ano para manter o CFD.
- **Estresse:** 0,40% na ida e volta e 7,5% ao ano para manter o CFD.

**Período.** De 2020-01-02 a 2026-11-27.

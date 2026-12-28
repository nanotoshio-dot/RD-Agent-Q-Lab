# Projeto RD (RD-Agent-Q-Lab): guardar, restaurar, instalar e usar

**O que é.** Uma versão do RD-Agent (Microsoft) com o Qlib: um modelo de linguagem **local** (Ollama) propõe e
testa fatores para a China, o S&P 500 e a Nasdaq 100 em simulações com dados passados (backtests). A pasta
`tools/rd_mt5` gera todo dia um ranking de ações do S&P 500 e tem dois robôs para o MetaTrader 5, **somente em
conta demo**.

> **Aviso:** até agora **nenhuma vantagem foi demonstrada**: no S&P 500 o modelo base ficou atrás do índice depois
> dos custos, e um teste com dados não usados antes, na China, reprovou
> (`docs/research/market-validation-2026-11-26.md`). O projeto serve para estudar e testar o funcionamento. Não é
> recomendação de investimento.

## 1. O que há na cópia (pendrive)

Cada cópia fica em `<disco>:\RD_backup\<data_hora>\`:

| Item | Conteúdo |
| --- | --- |
| `linux\Ubuntu-22.04.tar.gz` | o Linux inteiro: projeto, dados, modelo local, resultados, configurações |
| `linux\rd-agent.bundle` | só o código, com todo o histórico do git (cópia leve) |
| `linux\requirements-deste-pc.txt` | os pacotes Python instalados |
| `windows\` | `.wslconfig`, tarefa agendada, arquivos do MetaTrader (robôs, gráficos, sinais) e outros relacionados |
| `INFORMACOES_DESTE_PC.txt` | usuários, caminhos e o comando da tarefa diária para este computador |
| `SHA256.txt` | somas para conferir os arquivos |
| `COMPLETO.txt` | só existe se a cópia terminou e foi conferida, com os avisos, se houver; **sem ele, a pasta está incompleta** |

⚠️ A cópia contém **dados sensíveis** (arquivo `.env`, chaves, o login do Claude Code, arquivos do MetaTrader).
Guarde o pendrive em lugar seguro. As senhas da corretora **não** são copiadas: no computador novo, entre de novo
na conta.

## 2. Fazer uma cópia nova

No **PowerShell do Windows** (não no Ubuntu), com o pendrive conectado (aqui `E:`):

```powershell
Copy-Item "\\wsl.localhost\Ubuntu-22.04\home\<usuario>\Projetos\RD-Agent-Q-Lab\tools\backup\rd_backup.ps1" "$env:TEMP\"
powershell -ExecutionPolicy Bypass -File "$env:TEMP\rd_backup.ps1" -Destino E:\
```

- Para só conferir, sem copiar nada, acrescente `-Simular` no fim.
- Para copiar também outros arquivos do Windows: `-NomesExtras "nome1|nome2"` (itens de Downloads e da Área de
  trabalho com esses nomes) ou `-Extras "C:\pasta1;C:\arquivo2"`. O comando usado fica anotado em
  `INFORMACOES_DESTE_PC.txt`.
- O Ubuntu é fechado durante a cópia: feche antes o Claude Code e as janelas do Ubuntu. Evite começar perto das
  10:00, quando roda a atualização diária.
- Reserve cerca de 1 hora, com o computador na tomada e a tampa aberta, e não retire o pendrive. No fim, retire-o
  pelo ícone “Remover hardware com segurança”.
- Cópias antigas nunca são apagadas. Se faltar espaço, apague você mesmo uma pasta antiga em `RD_backup`.
- Repita depois de mudanças importantes (por exemplo, uma vez por semana). Um pendrive pode falhar: o ideal é ter
  duas cópias em lugares diferentes. O código (sem os dados) também está no GitHub:
  <https://github.com/nanotoshio-dot/RD-Agent-Q-Lab/tree/development>

## 3. Restaurar num computador novo (a partir do pendrive)

**Requisitos:** Windows 11 (ou 10 atualizado), virtualização ativada na BIOS, 16 GB de memória recomendados
(12 GB no mínimo) e cerca de 60 GB livres no disco interno.

**3.1** No PowerShell **como administrador**, instale o WSL e reinicie o computador:

```powershell
wsl --install --no-distribution
```

Depois de reiniciar: `wsl --update`.

**3.2** Confira a cópia (troque a letra e a pasta). A soma calculada deve ser igual à de `SHA256.txt`:

```powershell
$b = "E:\RD_backup\<data_hora>"
Get-Content "$b\SHA256.txt"
Get-FileHash "$b\linux\Ubuntu-22.04.tar.gz"
```

**3.3** Copie `windows\.wslconfig` para `C:\Users\<voce>\` e ajuste `memory=` à memória do computador novo.

**3.4** Importe para o disco interno (nunca para o pendrive):

```powershell
wsl --import Ubuntu-22.04 C:\WSL\Ubuntu-22.04 "$b\linux\Ubuntu-22.04.tar.gz" --version 2
wsl -d Ubuntu-22.04 -- whoami
```

Deve aparecer o usuário do Linux (veja `INFORMACOES_DESTE_PC.txt`). Se aparecer `root`:
`wsl --manage Ubuntu-22.04 --set-default-user <usuario>` e depois `wsl --terminate Ubuntu-22.04`.

**3.5** No Ubuntu, teste:

```bash
cd ~/Projetos/RD-Agent-Q-Lab && git log --oneline -1
systemctl is-active ollama && ollama list
.venv/bin/python -c "import qlib, rdagent; print('ok')"
tools/rd_mt5/tests/teste_auto.sh
```

**3.6** MetaTrader 5: instale o da sua corretora e entre numa conta **demo**. Depois: *Arquivo → Abrir pasta de
dados*, copie **somente** a pasta `tools/rd_mt5/mql5/Experts/RD` (ou a do pendrive, em
`windows\mt5\...\MQL5\Experts\RD`) para `MQL5\Experts`, abra os arquivos no MetaEditor e compile (F7).
⚠️ Outros robôs e gráficos guardados na cópia podem operar sozinhos, **inclusive em conta real**: não os coloque em
um gráfico sem revisar (veja o aviso em `INFORMACOES_DESTE_PC.txt`).

**3.7** Atualização automática diária: no PowerShell, cole o bloco que está em `INFORMACOES_DESTE_PC.txt`
(troque o usuário se ele mudou) e rode uma vez: `Start-ScheduledTask -TaskName "RD sinais"`. Depois de uma cópia
antiga, essa primeira execução atualiza os dados (1 a 2 horas); sem isso o robô mostra “sinais vencidos”.

**3.8** Opcional: para enviar ao GitHub, instale o Git for Windows e faça login quando pedir. O Claude Code pede
login de novo (`claude`).

## 4. Instalar do zero pelo GitHub (sem o pendrive)

> Esta sequência foi montada a partir deste computador, mas **não foi testada do zero**. Com o pendrive, prefira a
> seção 3.

```powershell
wsl --install -d Ubuntu-22.04
```

Crie `C:\Users\<voce>\.wslconfig` com `[wsl2]` e, na linha seguinte, `memory=12GB` (um valor menor que a memória
do computador, deixando uns 4 GB para o Windows). Depois rode `wsl --shutdown` no PowerShell e abra o Ubuntu:

```bash
sudo apt update && sudo apt install -y git curl wget build-essential make zstd libgomp1 python3.10-dev python3.10-venv
mkdir -p ~/Projetos && git clone https://github.com/nanotoshio-dot/RD-Agent-Q-Lab.git ~/Projetos/RD-Agent-Q-Lab
cd ~/Projetos/RD-Agent-Q-Lab && git switch development
python3 -m venv .venv && .venv/bin/python -m pip install -U pip setuptools wheel
.venv/bin/python -m pip install -e ".[lint,test]" -c constraints/3.10.txt
.venv/bin/python -m pip install "pyqlib @ git+https://github.com/microsoft/qlib.git@2fb9380b342556ddb50a4b24e4fe8655d548b2b8"
.venv/bin/python -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/python -m pip install yahooquery==2.4.1
git clone https://github.com/microsoft/qlib.git ~/qlib-src
git -C ~/qlib-src checkout 54355232463878d2eebb91fe0ee5fa7fa1f5976c
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5-coder:7b
printf 'FROM qwen2.5-coder:7b\nPARAMETER num_ctx 8192\n' > ~/Modelfile.coder7b8k
ollama create qwen2.5-coder:7b-8k -f ~/Modelfile.coder7b8k
ollama pull nomic-embed-text
```

Arquivo `~/Projetos/RD-Agent-Q-Lab/.env` (sem chaves pagas; o modelo é local):

```text
BACKEND=rdagent.oai.backend.ollama_backend.OllamaAPIBackend
CHAT_MODEL=ollama_chat/qwen2.5-coder:7b-8k
EMBEDDING_MODEL=ollama/nomic-embed-text
OLLAMA_API_BASE=http://127.0.0.1:11434
CHAT_TOKEN_LIMIT=6144
STDOUT_LLM_FILTER=false
CHAT_MAX_TOKENS=2048
```

Dados (o conjunto original dos EUA pode não estar mais disponível; mais um motivo para guardar a cópia):

```bash
wget https://github.com/chenditc/investment_data/releases/latest/download/qlib_bin.tar.gz
mkdir -p ~/.qlib/qlib_data/cn_data && tar -zxf qlib_bin.tar.gz -C ~/.qlib/qlib_data/cn_data --strip-components=1
.venv/bin/python -m qlib.cli.data qlib_data --target_dir ~/.qlib/qlib_data/us_data --region us
.venv/bin/python -m rdagent.app.us_market_data build --source ~/.qlib/qlib_data/us_data \
    --target ~/.qlib/qlib_data/us_data_2026
```

A última construção leva de 1 a 2 horas. Depois siga o passo 3.6 (a pasta dos robôs vem do projeto) e agende a
tarefa com o bloco de `tools/rd_mt5/README.md`.

## 5. Usar no dia a dia

### 5.1 Robôs no MetaTrader (conta demo)

1. Abra o MetaTrader na conta demo e coloque o **RD_Demo** em um gráfico qualquer (ou o **RD_Sombra**, que só anota
   o que faria e não tem código de ordem). O robô multirregra principal é o **RD_Multi_v2** (veja
   `tools/mt5_multi/LEIA-ME.md`); ele também fica bloqueado em conta real por padrão (`InpPermitirReal=false`).
2. Para o RD_Demo enviar ordens: nas propriedades (F7), **Enviar ordens** = `true`, marque a permissão de
   negociação por algoritmo e deixe o botão **Algo Trading** verde. Esse botão vale para **todos** os robôs:
   desligue-o antes de entrar em outra conta.
3. A segunda linha do painel diz `ORDENS: LIGADAS` ou `ORDENS PARADAS: <motivo>`:

| Motivo | O que fazer |
| --- | --- |
| desligadas nos parametros | F7 → Enviar ordens = true |
| conta nao confirmada como demo / somente conta hedging / conta nao esta em USD | usar uma conta demo hedging em USD |
| aguardando sincronizacao | esperar cerca de 1 minuto |
| botao Algo Trading desligado / algo trading negado no robo / conta nao permite robos | ligar o botão e a permissão |
| arquivo PARAR presente | apagar ou renomear `Common\Files\RD\PARAR` |
| sinais vencidos | rodar a tarefa **RD sinais** (atualiza os dados e o ranking; 5.2) |
| sem sinais / problema no arquivo de sinais | gerar o ranking (5.2) |
| 3 ordens recusadas hoje | ver o diário; volta no dia seguinte |

Na tabela do painel, cada ação mostra a situação: `aguardando` (pode comprar), `aberta`, `ja usado`,
`mercado fechado`, `indisponivel` (a corretora não tem), `spread alto`, `caro demais` ou `limite de valor` (passa
dos limites), entre outras.

**Regras do RD_Demo:** lote mínimo, stop de 20%, no máximo 5 posições e até 10 entradas por dia de cada lado
(compras e vendas; `InpVender=true`), até 50% do patrimônio (*equity*: saldo mais lucros e perdas abertos) por
posição e 100% no total; fecha após 10 dias ou quando a ação sai do ranking naquele lado. Diário em
`Common\Files\RD\rd_ordens.csv`. Para parar tudo, crie o arquivo `Common\Files\RD\PARAR`: ele impede **qualquer**
ordem, inclusive fechamentos; as posições ficam só com os stops já colocados. O RD_Demo recusa contas reais e o
RD_Multi_v2 bloqueia a conta real por padrão; **outros robôs podem não recusar**. Rode o RD_Demo em um computador só.

### 5.2 Atualização automática e ranking

- A tarefa do Windows **RD sinais** roda todo dia às 10:00: atualiza os dados dos EUA, confere, troca e publica o
  ranking. Em dia sem pregão novo termina em segundos; com dados novos leva 1 a 2 horas e abre uma janela (pode
  minimizar, não feche). O computador precisa estar ligado, com o usuário logado e a tampa aberta.
- Conferir: `tail -n 8 ~/.rdagent/rd_mt5/auto_atualizar.log` (no Ubuntu). Deve terminar com `fim rc=0`. Erros da
  construção ficam em `auto_build.log`, na mesma pasta.
- Rodar agora: `Start-ScheduledTask -TaskName "RD sinais"` (PowerShell). Só o ranking, sem atualizar dados:
  `tools/rd_mt5/atualizar_sinais.sh`.
- Limite conhecido: se mais algumas ações do índice ficarem sem dados no Yahoo, as atualizações param (a janela
  mostra os nomes). Em 26/11/2026 já eram 3: KVUE, PSKY e WBD.

### 5.3 Pesquisa com o RD-Agent

Na pasta do projeto (os scripts `ciclo.sh` e `monitor.sh` estão em `~/rdagent-verificacao`, na cópia do pendrive,
não no GitHub). Use um nome novo a cada vez:

```bash
~/rdagent-verificacao/ciclo.sh meu_teste china ~/.qlib/qlib_data/cn_data 2020-01-01 2024-12-31 1
```

Essa janela fica ocupada até o fim (ela vigia o ciclo); **não a feche nem use Ctrl+C**. Para acompanhar, abra uma
segunda janela do Ubuntu e rode `~/rdagent-verificacao/monitor.sh meu_teste`.

Ou diretamente (sem `--execute` só valida a configuração):

```bash
.venv/bin/python -m rdagent.app.market_launcher --market us-sp500 --provider-uri ~/.qlib/qlib_data/us_data_2026 \
    --train-start 2010-01-01 --train-end 2017-12-31 --valid-start 2018-01-01 --valid-end 2019-12-31 \
    --test-start 2021-01-04 --test-end 2026-11-20 --model-env local --loop-n 1 --execute
```

Mercados: `china`, `us-sp500`, `us-nasdaq100`. Neste computador um ciclo levou de 23 a 59 minutos. O relatório fica
em `~/.rdagent/markets/<mercado>/reports/`. Evite rodar pesquisa durante a atualização das 10:00 (o
`pesquisa_ia.sh` espera a atualização diária terminar).

## 6. Problemas comuns

| Sintoma | O que fazer |
| --- | --- |
| O Ubuntu não abre (erro 0x80370102) | ativar a virtualização na BIOS e o recurso “Plataforma de Máquina Virtual” |
| Pesquisa não chama o modelo | `systemctl status ollama`; se preciso, `sudo systemctl restart ollama` |
| Atualizador “não deu certo” | `tail -n 20 ~/.rdagent/rd_mt5/auto_atualizar.log`; se disser que a construção falhou, ler a última linha de `auto_build.log` |
| “pouco espaco” | liberar disco: são precisos 6 GB livres no `C:` e no Linux |
| Painel “sinais vencidos” | rodar a tarefa **RD sinais** (`atualizar_sinais.sh` sozinho não atualiza os dados) |

Verificar o projeto: `tools/rd_mt5/tests/teste_auto.sh` e
`.venv/bin/python -m pytest -m offline --ignore test/scripts --ignore build --ignore git_ignore_folder`.

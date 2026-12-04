# Conferências do provedor Qlib cortado em 2019-12-31. Só leem arquivos; não importam qlib nem rdagent.
# Usadas por montar_dados.py, checar.py, ciclo.py e pelos testes.
import csv
import os
import struct
from datetime import date
from pathlib import Path

CORTE = date(2019, 12, 31)
INICIO = date(2005, 1, 3)
MERCADO = "sp500"
REFERENCIA = "SPY"
CAMPOS = ("open", "high", "low", "close", "volume", "factor")
# As nove séries do Yahoo que pertencem a outra empresa (experiments/godmode/CORRECAO.md).
NOVE = ("PARA", "BBT", "EP", "CPWR", "GENZ", "KG", "SII", "SUN", "CCU")
AQUI = Path(__file__).resolve().parent
MEMBROS_CSV = AQUI.parent / "dados" / "sp500_ticker_start_end.csv"
PROVEDOR_PADRAO = Path("~/.qlib/qlib_data/us_pit_2019")


def caminho_do_provedor(valor=None):
    return Path(valor or os.environ.get("RDCICLO_PROVEDOR") or PROVEDOR_PADRAO).expanduser().absolute()


def ler_calendario(provedor, nome="day.txt"):
    arquivo = Path(provedor) / "calendars" / nome
    return [date.fromisoformat(linha.strip()[:10]) for linha in arquivo.read_text().split("\n") if linha.strip()]


def ler_instrumentos(arquivo):
    """Linhas `CODIGO<tab>inicio<tab>fim`. Levanta ValueError em linha malformada."""
    spans = []
    for n, linha in enumerate(Path(arquivo).read_text().split("\n"), 1):
        if not linha.strip():
            continue
        partes = linha.split("\t")
        if len(partes) != 3:
            raise ValueError(f"{arquivo}, linha {n}: esperava 3 colunas separadas por tabulação")
        try:
            spans.append((partes[0], date.fromisoformat(partes[1]), date.fromisoformat(partes[2])))
        except ValueError as erro:
            raise ValueError(f"{arquivo}, linha {n}: data inválida ({erro})") from erro
    return spans


def problemas_de_corte(provedor, corte=CORTE):
    """Lista de problemas; vazia quando nada no provedor passa do corte (calendário, instrumentos e preços)."""
    provedor = Path(provedor)
    problemas = []
    if not (provedor / "calendars" / "day.txt").is_file():
        return [f"não existe o calendário {provedor / 'calendars' / 'day.txt'}"]
    for arquivo in sorted((provedor / "calendars").iterdir()):
        dias = ler_calendario(provedor, arquivo.name)
        if dias and max(dias) > corte:
            problemas.append(f"calendário {arquivo.name} vai até {max(dias)}, depois do corte {corte}")
    dias = ler_calendario(provedor)
    if not dias:
        return problemas + ["o calendário day.txt está vazio"]
    if dias != sorted(set(dias)):
        problemas.append("o calendário day.txt não está em ordem ou tem dias repetidos")
    pasta = provedor / "instruments"
    for arquivo in sorted(pasta.glob("*.txt")) if pasta.is_dir() else []:
        try:
            tarde = [s for s in ler_instrumentos(arquivo) if s[2] > corte or s[1] > corte]
        except ValueError as erro:
            problemas.append(str(erro))
            continue
        if tarde:
            problemas.append(
                f"instrumentos {arquivo.name}: {len(tarde)} linha(s) com data depois de {corte} (ex.: {tarde[0][0]})"
            )
    # Um arquivo .bin guarda o índice do primeiro dia no calendário e depois um valor por dia.
    fora = []
    for arquivo in (provedor / "features").glob("*/*.bin") if (provedor / "features").is_dir() else []:
        tamanho = arquivo.stat().st_size
        if tamanho < 4 or tamanho % 4:
            problemas.append(f"arquivo de preços com tamanho estranho: {arquivo}")
            continue
        with open(arquivo, "rb") as f:
            primeiro = int(struct.unpack("<f", f.read(4))[0])
        ultimo = primeiro + tamanho // 4 - 2
        if primeiro < 0 or ultimo >= len(dias):
            fora.append(arquivo)
    if fora:
        problemas.append(f"{len(fora)} arquivo(s) de preços passam do fim do calendário (ex.: {fora[0]})")
    return problemas


def problemas_de_spans(provedor, mercado=MERCADO, minimo_por_dia=250, maximo_por_dia=510):
    """Lista de problemas do arquivo de membros: formato, ordem das datas, sobreposição, dias fora do
    calendário, membros sem preços e número de membros por dia fora do plausível."""
    provedor = Path(provedor)
    arquivo = provedor / "instruments" / f"{mercado}.txt"
    if not arquivo.is_file():
        return [f"não existe o arquivo de membros {arquivo}"]
    try:
        spans = ler_instrumentos(arquivo)
    except ValueError as erro:
        return [str(erro)]
    if not spans:
        return [f"{arquivo} está vazio"]
    dias = ler_calendario(provedor)
    conjunto = set(dias)
    problemas = []
    por_codigo = {}
    for codigo, ini, fim in spans:
        if ini > fim:
            problemas.append(f"{codigo}: início {ini} depois do fim {fim}")
        if ini not in conjunto or fim not in conjunto:
            problemas.append(f"{codigo}: {ini} ou {fim} não é dia do calendário")
        if codigo != codigo.upper() or " " in codigo:
            problemas.append(f"código malformado: {codigo!r}")
        por_codigo.setdefault(codigo, []).append((ini, fim))
    for codigo, lista in por_codigo.items():
        lista.sort()
        for (_, fim_a), (ini_b, _) in zip(lista, lista[1:]):
            if ini_b <= fim_a:
                problemas.append(f"{codigo}: passagens sobrepostas")
        if not (provedor / "features" / codigo.lower() / "close.day.bin").is_file():
            problemas.append(f"{codigo}: é membro mas não tem preços no provedor")
    if REFERENCIA in por_codigo:
        problemas.append(f"a referência {REFERENCIA} não pode estar entre os membros")
    posicao = {d: i for i, d in enumerate(dias)}
    conta = [0] * (len(dias) + 1)
    for _, ini, fim in spans:
        if ini in posicao and fim in posicao and ini <= fim:
            conta[posicao[ini]] += 1
            conta[posicao[fim] + 1] -= 1
    total = 0
    ruins = []
    for i, d in enumerate(dias):
        total += conta[i]
        if not minimo_por_dia <= total <= maximo_por_dia:
            ruins.append((d, total))
    if ruins:
        problemas.append(
            f"{len(ruins)} dia(s) com número de membros fora de {minimo_por_dia}-{maximo_por_dia} (ex.: {ruins[0][0]} tem {ruins[0][1]})"
        )
    return problemas


def passagens_antigas(membros_csv=MEMBROS_CSV, tickers=NOVE):
    """As passagens pelo índice dos tickers dados, como estão na fonte: (ticker, início, fim ou None)."""
    saida = []
    with open(membros_csv, newline="") as f:
        for linha in csv.DictReader(f):
            if linha["ticker"] in tickers:
                fim = date.fromisoformat(linha["end_date"]) if linha["end_date"] else None
                saida.append((linha["ticker"], date.fromisoformat(linha["start_date"]), fim))
    return saida


def problemas_de_alheias(provedor, membros_csv=MEMBROS_CSV):
    """Lista de problemas; vazia quando nenhuma das nove séries alheias aparece, com esse código, dentro da
    passagem antiga da empresa pelo índice: nem como membro, nem com preços."""
    provedor = Path(provedor)
    problemas = []
    for nome in (f"{MERCADO}.txt", "all.txt"):
        arquivo = provedor / "instruments" / nome
        if not arquivo.is_file():
            problemas.append(f"não existe {arquivo}")
            continue
        try:
            spans = ler_instrumentos(arquivo)
        except ValueError as erro:
            problemas.append(str(erro))
            continue
        for ticker, ini, fim in passagens_antigas(membros_csv):
            for codigo, a, b in spans:
                if codigo.upper() == ticker and a <= (fim or date.max) and b >= ini:
                    problemas.append(
                        f"{ticker} aparece em {nome} de {a} a {b}, dentro da passagem antiga iniciada em {ini}"
                    )
    return problemas


def resumo(provedor):
    dias = ler_calendario(provedor)
    membros = ler_instrumentos(Path(provedor) / "instruments" / f"{MERCADO}.txt")
    return dict(
        primeiro_dia=str(dias[0]),
        ultimo_dia=str(dias[-1]),
        pregoes=len(dias),
        codigos_membros=len({s[0] for s in membros}),
        passagens=len(membros),
    )

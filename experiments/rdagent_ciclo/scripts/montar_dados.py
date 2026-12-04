# Monta um provedor Qlib de dados diários dos EUA, cortado em 2019-12-31, a partir do Yahoo.
#
#   python montar_dados.py                      # baixa (se faltar), monta e confere
#   python montar_dados.py --destino PASTA --refazer
#
# Reaproveita experiments/godmode (ramo claude/godmode): dl.py (download), renames.py (trocas de código e as
# nove séries alheias) e triagem.py (corte por volume). A montagem das passagens pelo índice segue o build.py
# de lá, com três diferenças:
#   1. Nada depois de 2019-12-31 entra no provedor: nem calendário, nem preços, nem membros.
#   2. Os preços são "como em 2019-12-31": o ajuste de dividendos e desdobramentos usa só eventos até o corte.
#      O Yahoo entrega os preços na unidade de hoje (a NVDA de 2019 aparece perto de US$ 6, e não de US$ 235),
#      o que diria ao ciclo quais ações se desdobraram depois. Aqui o último preço ajustado de cada ação é o
#      preço cotado no dia.
#   3. Cada ação leva o código que tinha no corte (FB, e não META).
# O binário é escrito pela ferramenta do próprio Qlib: scripts/dump_bin.py de um clone de microsoft/qlib.
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import provedor as pv  # noqa: E402
from renames import FOREIGN, FROM_REPO, FROM_SPEC, SPLIT_BEFORE, chain  # noqa: E402
from triagem import MIN_MEDIAN_DOLLAR_VOLUME, drops, screen_span, suspect  # noqa: E402

TRABALHO = Path(os.environ.get("RDCICLO_TRABALHO", "/tmp/rdagent_ciclo"))
QLIB_REPO = "https://github.com/microsoft/qlib"
QLIB_COMMIT = "54355232463878d2eebb91fe0ee5fa7fa1f5976c"  # o clone usado na primeira montagem
CORTE = pd.Timestamp(pv.CORTE)
INICIO = pd.Timestamp(pv.INICIO)
COLUNAS = ["open", "high", "low", "close", "volume", "factor"]


def ler_bruto(pasta):
    """JSON do Yahoo -> séries (open, high, low, close, volume, adjclose), desdobramentos e nomes. Como no build.py."""
    series, desdobramentos, meta = {}, {}, {}
    for arquivo in sorted(Path(pasta).glob("*.json")):
        t = arquivo.stem
        j = json.load(open(arquivo))["chart"]["result"]
        if not j or "timestamp" not in j[0]:
            continue
        j = j[0]
        gmt = j["meta"].get("gmtoffset", 0)
        idx = pd.to_datetime(np.array(j["timestamp"]) + gmt, unit="s").normalize()
        q = j["indicators"]["quote"][0]
        df = pd.DataFrame(
            {
                "open": q["open"],
                "high": q["high"],
                "low": q["low"],
                "close": q["close"],
                "volume": q["volume"],
                "adjclose": j["indicators"]["adjclose"][0]["adjclose"],
            },
            index=idx,
        )
        df = df[~df.index.duplicated(keep="last")].dropna(subset=["close", "adjclose"]).astype("float64")
        if not len(df):
            continue
        series[t] = df
        meta[t] = j["meta"].get("longName") or j["meta"].get("shortName") or ""
        sp = (j.get("events") or {}).get("splits") or {}
        desdobramentos[t] = sorted(
            (pd.to_datetime(int(v["date"]) + gmt, unit="s").normalize(), v["numerator"] / v["denominator"])
            for v in sp.values()
            if v.get("denominator")
        )
    # FOREIGN_BARS de us_market_data: as barras de UA antes de 2016-04-08 são das ações classe C
    if "UA" in series:
        series["UA"] = series["UA"][series["UA"].index >= pd.Timestamp("2016-04-08")]
    return series, desdobramentos, meta


def precos_no_corte(df, desdobramentos, corte=CORTE):
    """Preços ajustados como seriam vistos no dia do corte, no formato do Qlib.

    df: série do Yahoo (preços e volume na unidade de hoje; adjclose com dividendos).
    desdobramentos: lista de (dia, razão).
    Devolve open, high, low, close, volume e factor até o corte, com factor = ajustado / cotado e factor = 1 no
    último dia. Nada do que acontece depois do corte muda o resultado. None se não há barra até o corte.
    """
    mult = pd.Series(1.0, index=df.index)  # razão de todos os desdobramentos posteriores a cada dia
    for dia, razao in desdobramentos:
        if razao > 0:
            mult[df.index < dia] *= razao
    cotado = df[["open", "high", "low", "close"]].mul(mult, axis=0)
    volume_cotado = df["volume"] / mult
    ate = df.index <= corte
    if not ate.any():
        return None
    cotado, volume_cotado, adj = cotado[ate], volume_cotado[ate], df["adjclose"][ate]
    ajustado = adj * (cotado["close"].iloc[-1] / adj.iloc[-1])
    fator = ajustado / cotado["close"]
    saida = cotado.mul(fator, axis=0)
    saida["close"] = ajustado
    saida["volume"] = volume_cotado / fator
    saida["factor"] = fator
    return saida[COLUNAS]


def passagens(membros, calendario, fechamentos, paineis):
    """As passagens pelo índice com preços, como no build.py de godmode, com os dias cortados no calendário.

    membros: tabela ticker, start_date, end_date. fechamentos: tabela booleana dia x série (tem fechamento).
    paineis: dict com 'close', 'volume' (ajustados) e 'nominal_close', dia x série, para a triagem.
    Devolve (lista de (ticker, série, dias booleanos), relatório).
    """
    cal = calendario
    tem = lambda t: t in fechamentos.columns and t not in FOREIGN  # noqa: E731
    aplicadas, sem_dados, derrubadas, triagem, saida = [], [], [], [], []
    for r in membros.itertuples():
        ini = pd.Timestamp(r.start_date)
        fim = pd.Timestamp(r.end_date) if isinstance(r.end_date, str) else None
        if fim is not None and fim < pd.Timestamp("2005-01-01"):
            continue
        dias = (cal >= ini) & ((cal < fim) if fim is not None else True)
        partes = [(r.ticker, dias)]
        if r.ticker in SPLIT_BEFORE:
            data, outro = SPLIT_BEFORE[r.ticker]
            antes = dias & (cal < pd.Timestamp(data))
            partes = [(outro, antes), (r.ticker, dias & ~antes)]
        for t, dd in partes:
            if not dd.any():
                continue
            rotulo = dict(
                ticker=r.ticker, inicio=str(cal[dd][0].date()), fim=str(cal[dd][-1].date()), dias=int(dd.sum())
            )
            serie = t
            # sem série própria: não existe no Yahoo, ou não tem fechamento na passagem (o código hoje é de outra empresa)
            if not tem(t) or (len(chain(t)) > 1 and not (fechamentos[t].values & dd).any()):
                serie = next((c for c in chain(t)[1:] if tem(c) and (fechamentos[c].values & dd).any()), None)
                if serie is not None:
                    cobre = float((fechamentos[serie].values & dd).sum() / dd.sum())
                    if cobre >= 0.9:
                        fonte = "us_market_data" if t in FROM_REPO else "FUNDACAO.md" if t in FROM_SPEC else "extra"
                        aplicadas.append(dict(rotulo, serie=serie, fonte=fonte))
                    else:
                        sem_dados.append(dict(rotulo, nota=f"a sucessora {serie} cobre só {cobre:.0%} da passagem"))
                        continue
            if serie is None:
                nota = "série de outra empresa, retirada" if t in FOREIGN else "sem série no Yahoo"
                sem_dados.append(dict(rotulo, nota=nota))
                continue
            n = int((fechamentos[serie].values & dd).sum())
            if n == 0:
                sem_dados.append(dict(rotulo, nota=f"a série {serie} não tem fechamento na passagem"))
                continue
            if n < 0.9 * dd.sum():
                sem_dados.append(dict(rotulo, nota=f"a série {serie} cobre só parte da passagem ({n} dias); mantida"))
            st = screen_span(
                paineis["close"][serie].values,
                paineis["volume"][serie].values,
                paineis["nominal_close"][serie].values,
                dd,
            )
            triagem.append(dict(rotulo, serie=serie, suspeita=suspect(st), derrubada=drops(st), **st))
            if drops(st):
                derrubadas.append(dict(rotulo, serie=serie, volume_mediano_usd=st["median_dollar_volume"]))
                continue
            saida.append((r.ticker, serie, dd))
    relatorio = dict(
        trocas_de_codigo_aplicadas=aplicadas,
        passagens_sem_dados=sem_dados,
        derrubadas_pela_triagem=derrubadas,
        triagem=triagem,
    )
    return saida, relatorio


def nomes_no_corte(lista, calendario):
    """Código de cada série no corte: o ticker da sua passagem mais recente. Uma das nove alheias nunca vira nome."""
    ultimo = {}
    for ticker, serie, dd in lista:
        comeco = calendario[dd][0]
        if serie not in ultimo or comeco > ultimo[serie][0]:
            ultimo[serie] = (comeco, ticker)
    nomes = {serie: (serie if ticker in FOREIGN else ticker) for serie, (_, ticker) in ultimo.items()}
    usados = {}
    for serie, nome in sorted(nomes.items()):
        if nome == pv.REFERENCIA or nome in usados:  # dois nomes iguais: fica o código do Yahoo
            nomes[serie] = serie
        usados[nomes[serie]] = serie
    assert len(set(nomes.values())) == len(nomes), "dois instrumentos com o mesmo código"
    assert not set(nomes.values()) & set(FOREIGN), "uma das nove séries alheias virou código"
    return {serie: nome.replace(".", "-") for serie, nome in nomes.items()}


def trechos(dd, calendario):
    """Dias booleanos -> lista de (primeiro dia, último dia) de cada trecho contínuo."""
    v = np.asarray(dd, bool).astype(int)
    borda = np.diff(np.concatenate([[0], v, [0]]))
    return [(calendario[a], calendario[b - 1]) for a, b in zip(np.where(borda == 1)[0], np.where(borda == -1)[0])]


def clonar_qlib(pasta):
    despejo = Path(pasta) / "scripts" / "dump_bin.py"
    if not despejo.is_file():
        print(f"Clonando {QLIB_REPO} em {pasta} ...", flush=True)
        subprocess.run(["git", "clone", "--quiet", QLIB_REPO, str(pasta)], check=True)
        subprocess.run(["git", "-C", str(pasta), "checkout", "--quiet", QLIB_COMMIT], check=False)
    return despejo


def montar(destino, bruto, qlib_src, membros_csv=pv.MEMBROS_CSV):
    series, desdobramentos, meta = ler_bruto(bruto)
    if pv.REFERENCIA not in series:
        raise SystemExit(f"Falta a série {pv.REFERENCIA} em {bruto}. Rode o download de novo.")
    no_corte = {}
    for t, df in series.items():
        p = precos_no_corte(df, desdobramentos.get(t, []))
        if p is not None:
            no_corte[t] = p
    cal = no_corte[pv.REFERENCIA].index
    cal = cal[(cal >= INICIO) & (cal <= CORTE)]
    close = pd.DataFrame({t: p["close"] for t, p in no_corte.items()}).reindex(cal)
    paineis = dict(
        close=close,
        volume=pd.DataFrame({t: p["volume"] for t, p in no_corte.items()}).reindex(cal),
        nominal_close=pd.DataFrame({t: p["close"] / p["factor"] for t, p in no_corte.items()}).reindex(cal),
    )
    membros = pd.read_csv(membros_csv)
    lista, relatorio = passagens(membros, cal, close.notna(), paineis)
    nomes = nomes_no_corte(lista, cal)

    obra = Path(str(destino) + ".montando")
    shutil.rmtree(obra, ignore_errors=True)
    csvs = obra / "_csv"
    csvs.mkdir(parents=True)
    membro = {}
    for _, serie, dd in lista:
        membro[serie] = membro.get(serie, np.zeros(len(cal), bool)) | dd
    for serie in sorted(set(nomes) | {pv.REFERENCIA}):
        nome = nomes.get(serie, serie)
        tabela = no_corte[serie].reindex(cal).dropna(subset=["close"])
        tabela.insert(0, "symbol", nome)
        tabela.index.name = "date"
        tabela.to_csv(csvs / f"{nome}.csv", date_format="%Y-%m-%d")
    despejo = clonar_qlib(qlib_src)
    subprocess.run(
        [
            sys.executable,
            str(despejo),
            "dump_all",
            "--data_path",
            str(csvs),
            "--qlib_dir",
            str(obra),
            "--include_fields",
            ",".join(COLUNAS),
            "--date_field_name",
            "date",
            "--symbol_field_name",
            "symbol",
            "--max_workers",
            "4",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    shutil.rmtree(csvs)

    linhas, origem = [], []
    for serie in sorted(membro, key=lambda s: nomes[s]):
        for a, b in trechos(membro[serie], cal):
            linhas.append(f"{nomes[serie]}\t{a.date()}\t{b.date()}")
        origem.append(
            dict(
                codigo=nomes[serie],
                serie_do_yahoo=serie,
                nome_no_yahoo_hoje=meta.get(serie, ""),
                dias_de_membro=int(membro[serie].sum()),
                dias_de_membro_com_preco=int((close[serie].notna().values & membro[serie]).sum()),
            )
        )
    (obra / "instruments" / f"{pv.MERCADO}.txt").write_text("\n".join(linhas) + "\n")

    por_ano = {}
    todos = pd.DataFrame(membro, index=cal)
    for ano in range(INICIO.year, CORTE.year + 1):
        d = cal[cal <= pd.Timestamp(f"{ano}-06-30")][-1]
        ini = pd.to_datetime(membros.start_date) <= d
        fim = membros.end_date.isna() | (pd.to_datetime(membros.end_date) > d)
        por_ano[ano] = dict(
            dia=str(d.date()),
            membros_na_fonte=int((ini & fim).sum()),
            membros_no_provedor=int(todos.loc[d].sum()),
            com_preco_no_dia=int((todos.loc[d] & close.loc[d, todos.columns].notna()).sum()),
        )
    relatorio = dict(
        corte=str(pv.CORTE),
        calendario=[str(cal[0].date()), str(cal[-1].date()), len(cal)],
        referencia=pv.REFERENCIA,
        campos=COLUNAS,
        vwap="não existe: o Yahoo não dá preço médio do dia, e nenhum modelo de fator (Alpha20, generate.py) o usa",
        precos="ajustados como em 2019-12-31: factor = ajustado / cotado, igual a 1 no último dia de cada ação",
        triagem_regra=f"cai a passagem com volume diário mediano abaixo de US$ {MIN_MEDIAN_DOLLAR_VOLUME:.0f}",
        series_alheias_retiradas=dict(FOREIGN),
        por_ano_em_30_de_junho=por_ano,
        instrumentos=origem,
        **relatorio,
    )
    fontes = obra / "_sources"
    fontes.mkdir()
    (fontes / "relatorio.json").write_text(json.dumps(relatorio, indent=1, ensure_ascii=False, default=str))
    # Identidade da montagem para as chaves de cache do RD-Agent: um resumo do conteúdo, sem data.
    resumo = hashlib.sha256()
    for arquivo in sorted(p for p in obra.rglob("*") if p.is_file()):
        resumo.update(str(arquivo.relative_to(obra)).encode())
        resumo.update(arquivo.read_bytes())
    (fontes / "build_id.txt").write_text(resumo.hexdigest()[:16] + "\n")

    problemas = pv.problemas_de_corte(obra) + pv.problemas_de_spans(obra) + pv.problemas_de_alheias(obra, membros_csv)
    if problemas:
        raise SystemExit("A montagem falhou na conferência e não foi instalada:\n- " + "\n- ".join(problemas))
    shutil.rmtree(destino, ignore_errors=True)
    obra.rename(destino)
    return relatorio


def main(argv=None):
    ap = argparse.ArgumentParser(description="Monta o provedor Qlib dos EUA cortado em 2019-12-31.")
    ap.add_argument("--destino", default=None, help="pasta do provedor (padrão: ~/.qlib/qlib_data/us_pit_2019)")
    ap.add_argument("--refazer", action="store_true", help="substitui um provedor que já existe")
    ap.add_argument("--sem-download", action="store_true", help="usa só o que já está baixado")
    ap.add_argument(
        "--qlib-src", default=str(TRABALHO / "qlib-src"), help="clone de microsoft/qlib (tem scripts/dump_bin.py)"
    )
    a = ap.parse_args(argv)
    destino = pv.caminho_do_provedor(a.destino)
    if destino.exists() and not a.refazer:
        raise SystemExit(f"O provedor {destino} já existe. Use --refazer para montar de novo.")
    if not a.sem_download:
        import dl

        print("Baixando do Yahoo o que falta (pode levar alguns minutos) ...", flush=True)
        resultado = dl.main()
        if resultado.get("failed"):
            raise SystemExit(f"{resultado['failed']} download(s) falharam. Rode de novo: o que já veio fica guardado.")
    print("Montando o provedor ...", flush=True)
    r = montar(destino, TRABALHO / "raw", a.qlib_src)
    print(f"Pronto: {destino}")
    print(f"  calendário de {r['calendario'][0]} a {r['calendario'][1]} ({r['calendario'][2]} pregões)")
    print(f"  {len(r['instrumentos'])} ações que foram do S&P 500, mais a referência {pv.REFERENCIA}")
    print(
        f"  trocas de código aplicadas: {len(r['trocas_de_codigo_aplicadas'])}; passagens sem dados: "
        f"{len([s for s in r['passagens_sem_dados'] if 'mantida' not in s['nota']])}; derrubadas pela triagem: {len(r['derrubadas_pela_triagem'])}"
    )
    print(
        "  membros por ano (30 de junho): "
        + ", ".join(
            f"{a}: {v['membros_no_provedor']}/{v['membros_na_fonte']}" for a, v in r["por_ano_em_30_de_junho"].items()
        )
    )
    print("  conferência: nada depois de 2019-12-31; passagens válidas; nenhuma das nove séries alheias.")


if __name__ == "__main__":
    main()

# Testes da montagem: preços como em 2019-12-31, passagens, códigos no corte.
import sys
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import montar_dados as md


def serie_do_yahoo(dias, cotado, dividendos=(), desdobramentos=()):
    """Monta o que o Yahoo entregaria: preços na unidade de hoje e adjclose com dividendos."""
    cotado = pd.Series(cotado, index=dias, dtype=float)
    mult = pd.Series(1.0, index=dias)
    for dia, razao in desdobramentos:
        mult[dias < pd.Timestamp(dia)] *= razao
    close = cotado / mult
    fator = pd.Series(1.0, index=dias)
    for dia, valor in dividendos:                                # valor por ação cotada na véspera
        dia = pd.Timestamp(dia)
        vespera = cotado[dias < dia].iloc[-1]
        fator[dias < dia] *= 1 - valor / vespera
    return pd.DataFrame(dict(open=close, high=close * 1.01, low=close * 0.99, close=close,
                             volume=1000.0 * mult, adjclose=close * fator), index=dias)


def test_precos_no_corte_nao_dependem_do_futuro():
    dias = pd.bdate_range("2019-12-02", "2020-03-31")
    cotado = np.where(dias < pd.Timestamp("2020-02-03"), 200.0, 50.0)          # desdobra 4:1 em 2020-02-03
    cotado = np.where(dias < pd.Timestamp("2019-12-16"), 400.0, cotado)        # e 2:1 em 2019-12-16
    splits = [(pd.Timestamp("2019-12-16"), 2.0), (pd.Timestamp("2020-02-03"), 4.0)]
    div = [("2019-12-10", 4.0), ("2020-01-15", 2.0)]
    com_futuro = md.precos_no_corte(serie_do_yahoo(dias, cotado, div, splits), splits)
    ate = dias[dias <= md.CORTE]
    so_passado = md.precos_no_corte(serie_do_yahoo(ate, cotado[: len(ate)], div[:1], splits[:1]), splits[:1])
    pd.testing.assert_frame_equal(com_futuro, so_passado)
    assert com_futuro.index.max() == pd.Timestamp("2019-12-31")
    assert abs(com_futuro["factor"].iloc[-1] - 1) < 1e-12
    assert abs(com_futuro["close"].iloc[-1] - 200.0) < 1e-9                    # o preço cotado no corte, não 50
    assert np.allclose(com_futuro["close"] / com_futuro["factor"], cotado[: len(ate)])   # recupera o cotado
    antes = com_futuro.loc["2019-12-09"]
    assert abs(antes["factor"] - 0.5 * (1 - 4.0 / 400.0)) < 1e-9               # desdobramento e dividendo até o corte
    assert abs(antes["volume"] * antes["factor"] - 1000.0) < 1e-6              # volume cotado = 1000


def test_serie_que_comeca_depois_do_corte_fica_de_fora():
    dias = pd.bdate_range("2020-01-02", "2020-03-31")
    assert md.precos_no_corte(serie_do_yahoo(dias, np.full(len(dias), 10.0)), []) is None


def test_trechos():
    cal = pd.bdate_range("2019-12-02", "2019-12-13")
    dd = np.array([0, 1, 1, 0, 0, 1, 0, 1, 1, 1], bool)
    assert [(a.day, b.day) for a, b in md.trechos(dd, cal)] == [(3, 4), (9, 9), (11, 13)]
    assert md.trechos(np.zeros(10, bool), cal) == []


def painel(cal, colunas, volume=1e6):
    close = pd.DataFrame(20.0, index=cal, columns=colunas)
    return close, dict(close=close, volume=pd.DataFrame(volume, index=cal, columns=colunas), nominal_close=close)


def test_passagens_tiram_alheias_e_seguem_trocas_de_codigo():
    cal = pd.bdate_range("2019-01-02", "2019-12-31")
    close, paineis = painel(cal, ["PARA", "BBT", "TFC", "META", "AAA", "FINA"])
    paineis["volume"]["FINA"] = 100.0                                          # US$ 2 mil por dia: cai na triagem
    membros = pd.DataFrame(dict(ticker=["PARA", "BBT", "FB", "AAA", "FINA", "SUMIU", "DEPOIS"],
                                start_date=["2019-02-01", "2019-01-02", "2019-01-02", "2019-03-01", "2019-01-02", "2019-01-02", "2020-02-03"],
                                end_date=[np.nan, "2019-12-09", np.nan, np.nan, np.nan, np.nan, np.nan]))
    lista, rel = md.passagens(membros, cal, close.notna(), paineis)
    assert [(t, s) for t, s, _ in lista] == [("BBT", "TFC"), ("FB", "META"), ("AAA", "AAA")]
    bbt = lista[0][2]
    assert cal[bbt][-1] == pd.Timestamp("2019-12-06")                          # o fim na fonte é o dia em que sai
    assert {s["ticker"] for s in rel["passagens_sem_dados"]} == {"PARA", "SUMIU"}
    assert [d["ticker"] for d in rel["derrubadas_pela_triagem"]] == ["FINA"]
    nomes = md.nomes_no_corte(lista, cal)
    assert nomes == {"TFC": "TFC", "META": "FB", "AAA": "AAA"}                 # o código do corte; nunca uma das nove


def test_nomes_trocam_ponto_por_hifen():
    cal = pd.bdate_range("2019-12-02", "2019-12-31")
    dd = np.ones(len(cal), bool)
    assert md.nomes_no_corte([("BRK.B", "BRK.B", dd)], cal) == {"BRK.B": "BRK-B"}

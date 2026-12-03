# Testes do corte em 2019-12-31, das passagens pelo índice e das nove séries alheias.
# Rodar: pytest experiments/rdagent_ciclo/scripts (com o Python do ciclo).
import os, sys
from datetime import date
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import provedor as pv
from falso import escrever_bin, provedor_falso

REAL = pv.caminho_do_provedor()
precisa_do_real = pytest.mark.skipif(not REAL.is_dir(), reason="o provedor de verdade não foi montado")


def test_provedor_falso_passa(tmp_path):
    p = provedor_falso(tmp_path / "p")
    assert pv.problemas_de_corte(p) == []
    assert pv.problemas_de_spans(p) == []
    assert pv.problemas_de_alheias(p) == []


def test_corte_pega_dia_a_mais_no_calendario(tmp_path):
    p = provedor_falso(tmp_path / "p")
    with open(p / "calendars" / "day.txt", "a") as f:
        f.write("2020-01-02\n")
    assert any("day.txt" in x and "2020-01-02" in x for x in pv.problemas_de_corte(p))


def test_corte_pega_calendario_futuro(tmp_path):
    p = provedor_falso(tmp_path / "p")
    (p / "calendars" / "day_future.txt").write_text((p / "calendars" / "day.txt").read_text() + "2020-01-02\n")
    assert any("day_future.txt" in x for x in pv.problemas_de_corte(p))


def test_corte_pega_instrumento_depois_do_corte(tmp_path):
    p = provedor_falso(tmp_path / "p")
    with open(p / "instruments" / "all.txt", "a") as f:
        f.write("NOVA\t2019-12-02\t2020-03-02\n")
    assert any("all.txt" in x for x in pv.problemas_de_corte(p))
    p2 = provedor_falso(tmp_path / "p2")
    with open(p2 / "instruments" / "sp500.txt", "a") as f:
        f.write("T000\t2099-12-31\t2099-12-31\n")
    assert any("sp500.txt" in x for x in pv.problemas_de_corte(p2))


def test_corte_pega_precos_alem_do_calendario(tmp_path):
    p = provedor_falso(tmp_path / "p")
    n = len(pv.ler_calendario(p))
    escrever_bin(p / "features" / "t000" / "close.day.bin", 0, [10.0] * (n + 1))      # um dia a mais
    assert any("passam do fim do calendário" in x for x in pv.problemas_de_corte(p))
    escrever_bin(p / "features" / "t000" / "close.day.bin", 0, [10.0] * n)
    assert pv.problemas_de_corte(p) == []
    escrever_bin(p / "features" / "t000" / "close.day.bin", 5, [10.0] * n)            # começa depois e passa do fim
    assert pv.problemas_de_corte(p) != []


def test_spans_invalidos_sao_pegos(tmp_path):
    def com_linha(nome, linha):
        p = provedor_falso(tmp_path / nome)
        with open(p / "instruments" / "sp500.txt", "a") as f:
            f.write(linha + "\n")
        return pv.problemas_de_spans(p)
    assert any("início" in x for x in com_linha("a", "T001\t2019-12-20\t2019-12-10"))
    assert any("sobrepostas" in x for x in com_linha("b", "T001\t2019-12-10\t2019-12-20"))
    assert any("não é dia do calendário" in x for x in com_linha("c", "T999\t2019-12-07\t2019-12-20"))   # sábado
    assert any("não tem preços" in x for x in com_linha("d", "ZZZZ\t2019-12-10\t2019-12-20"))
    assert any("3 colunas" in x for x in com_linha("e", "T001 2019-12-10 2019-12-20"))
    assert any("data inválida" in x for x in com_linha("f", "T001\t2019-13-10\t2019-12-20"))
    assert any("referência" in x for x in com_linha("g", "SPY\t2019-12-10\t2019-12-20"))


def test_poucos_membros_sao_pegos(tmp_path):
    p = provedor_falso(tmp_path / "p", n=40)
    assert any("número de membros" in x for x in pv.problemas_de_spans(p))


def test_serie_alheia_na_passagem_antiga_e_pega(tmp_path):
    membros = tmp_path / "m.csv"
    membros.write_text("ticker,start_date,end_date\nKG,2019-12-05,2019-12-20\nSUN,2019-12-05,\nABC,2019-12-05,\n")
    p = provedor_falso(tmp_path / "p")
    assert pv.problemas_de_alheias(p, membros) == []
    with open(p / "instruments" / "sp500.txt", "a") as f:
        f.write("KG\t2019-12-10\t2019-12-13\n")
    assert any(x.startswith("KG aparece em sp500.txt") for x in pv.problemas_de_alheias(p, membros))
    p2 = provedor_falso(tmp_path / "p2")
    with open(p2 / "instruments" / "all.txt", "a") as f:
        f.write("SUN\t2019-12-30\t2019-12-31\n")                 # passagem sem fim na fonte
    assert any(x.startswith("SUN aparece em all.txt") for x in pv.problemas_de_alheias(p2, membros))
    p3 = provedor_falso(tmp_path / "p3")
    with open(p3 / "instruments" / "all.txt", "a") as f:
        f.write("KG\t2019-12-23\t2019-12-31\n")                  # fora da passagem antiga: não é problema
    assert pv.problemas_de_alheias(p3, membros) == []


def test_as_nove_estao_na_fonte_de_membros():
    assert {t for t, _, _ in pv.passagens_antigas()} == set(pv.NOVE)


@precisa_do_real
def test_real_nada_depois_do_corte():
    assert pv.problemas_de_corte(REAL) == []
    dias = pv.ler_calendario(REAL)
    assert dias[-1] == date(2019, 12, 31) and dias[0] == pv.INICIO
    assert sorted(a.name for a in (REAL / "calendars").iterdir()) == ["day.txt"]


@precisa_do_real
def test_real_spans_validos_e_referencia():
    assert pv.problemas_de_spans(REAL) == []
    assert (REAL / "features" / "spy" / "close.day.bin").is_file()
    for campo in pv.CAMPOS:
        assert (REAL / "features" / "aapl" / f"{campo}.day.bin").is_file(), campo


@precisa_do_real
def test_real_sem_as_nove_series_alheias():
    assert pv.problemas_de_alheias(REAL) == []
    membros = {s[0] for s in pv.ler_instrumentos(REAL / "instruments" / "sp500.txt")}
    todos = {s[0] for s in pv.ler_instrumentos(REAL / "instruments" / "all.txt")}
    assert not (membros | todos) & set(pv.NOVE)
    assert not [n for n in pv.NOVE if (REAL / "features" / n.lower()).exists()]
    assert "TFC" in membros                                      # a BB&T usa a série da TFC

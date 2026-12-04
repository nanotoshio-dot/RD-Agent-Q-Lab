# Um provedor Qlib mínimo, feito à mão, para os testes: 260 ações, dezembro de 2019.
import struct
from datetime import date, timedelta
from pathlib import Path


def dias_uteis(ini, fim):
    d, saida = ini, []
    while d <= fim:
        if d.weekday() < 5:
            saida.append(d)
        d += timedelta(days=1)
    return saida


def escrever_bin(arquivo, primeiro, valores):
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(struct.pack(f"<{len(valores) + 1}f", float(primeiro), *valores))


def provedor_falso(pasta, n=260, ini=date(2019, 12, 2), fim=date(2019, 12, 31)):
    pasta = Path(pasta)
    dias = dias_uteis(ini, fim)
    (pasta / "calendars").mkdir(parents=True)
    (pasta / "calendars" / "day.txt").write_text("\n".join(map(str, dias)) + "\n")
    codigos = [f"T{i:03d}" for i in range(n)]
    for c in codigos + ["SPY"]:
        for campo in ("open", "high", "low", "close", "volume", "factor"):
            escrever_bin(pasta / "features" / c.lower() / f"{campo}.day.bin", 0, [10.0] * len(dias))
    (pasta / "instruments").mkdir()
    linha = lambda c: f"{c}\t{dias[0]}\t{dias[-1]}"  # noqa: E731
    (pasta / "instruments" / "all.txt").write_text("\n".join(linha(c) for c in codigos + ["SPY"]) + "\n")
    (pasta / "instruments" / "sp500.txt").write_text("\n".join(linha(c) for c in codigos) + "\n")
    return pasta

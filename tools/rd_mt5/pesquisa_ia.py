"""The bot's AI research: once a week the bot calls the AI by itself, and the judge decides what is used.

    python -I pesquisa_ia.py              judge what is waiting, research, judge the new candidate
    python -I pesquisa_ia.py --so-juiz    only the judge
    python -I pesquisa_ia.py --simular    say what would run, without calling any provider

1. The judge looks at the candidates waiting: rule B once six months of new data exist, rule A for one that was
   frozen but not judged (juiz.py has the rules).
2. With 3 candidates already in observation, there is no research this week (it would only wait in line).
3. The provider: NVIDIA first when its key is saved (chaves.py), otherwise Groq. If NVIDIA stops in the middle
   (limit of the plan, credit, refused key, any failure), the loops left go to Groq when its key is saved.
4. The AI sees the data up to one year before the last day (corte.py), and RD-Agent runs its factor loop there,
   with the research tools of experiments/rdagent_ciclo (pacing, waits on HTTP 429, clean stops, embeddings).
5. The factors the loop accepted are frozen as a candidate and judged on the year the AI did not see.
6. resumo.txt says what happened, in plain words. Without any key, nothing is called and nothing changes.
Nothing here touches MetaTrader or the data in use: the ranking only changes through ia/aprovados.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

PROJECT = Path(os.environ.get("RD_PROJETO") or Path(__file__).resolve().parents[2])
HERE = Path(__file__).resolve().parent
RESEARCH = PROJECT / "experiments/rdagent_ciclo/scripts"
for _path in (RESEARCH, PROJECT, HERE):
    sys.path.insert(0, str(_path))

import chaves  # noqa: E402
import fatores_ia as fia  # noqa: E402
import juiz  # noqa: E402

STATE = Path(os.environ.get("RD_ESTADO", Path.home() / ".rdagent/rd_mt5"))
AI = STATE / "ia"
DATA = Path(os.environ.get("RD_DADOS", Path.home() / ".qlib/qlib_data"))
ACTIVE = DATA / "us_data_2026"
LOOPS = int(os.environ.get("RD_IA_CICLOS", "30"))
MAX_SECONDS = int(os.environ.get("RD_IA_TEMPO_MAXIMO_S", str(48 * 3600)))
MAX_USD = float(os.environ.get("RD_IA_TETO_USD", "15"))
MIN_PART_SECONDS = 1800  # with less time left, the next provider is not started
# The Windows task "RD pesquisa IA" is stopped after 72 h (PESQUISA_IA.md). pesquisa_ia.sh writes its start in
# RD_IA_INICIO, so the loop's time also counts the wait for the 10:00 update, and keeps room to freeze and judge.
TASK_SECONDS = int(os.environ.get("RD_IA_LIMITE_TAREFA_S", str(72 * 3600)))
RESERVE_SECONDS = 5400
# Free RAM/swap floors: the WSL VM is small and two Qlib runs were killed by the kernel for lack of memory.
# A run below these floors stops cleanly and leaves parada_memoria.json; the next provider is not tried.
MEMORY_MARKER = "parada_memoria.json"
MEMORY_MIN_MB = int(os.environ.get("RD_IA_MEM_MIN_MB", "512"))
SWAP_MIN_MB = int(os.environ.get("RD_IA_SWAP_MIN_MB", "128"))


def loop_budget(now: float | None = None) -> float:
    """Seconds the factor loop may use: the 48 h limit, or less when the task started long before."""
    now = time.time() if now is None else now
    try:
        start = float(os.environ.get("RD_IA_INICIO") or now)
    except ValueError:
        start = now
    return max(0.0, min(MAX_SECONDS, TASK_SECONDS - RESERVE_SECONDS - (now - start)))


KEEP_RUN_LOGS = 4
JUDGE_ATTEMPTS = 3
# Stops after which the loops left go to the next provider; time, cost, memory and a hand stop end the research.
NO_FALLBACK = ("tempo", "custo", "interrompida", "memoria")


def log(message: str) -> None:
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}", flush=True)


# ---------- providers ----------


def provider_values(
    name: str, key: str, periods: dict, chat: str, embedding: str | None, refused: tuple[str, ...] = ()
) -> dict:
    """What the research tools of experiments/rdagent_ciclo read (the same names as their config files).

    refused: the embedding parameters (input_type, truncate) the NVIDIA model did not accept in today's test;
    they are left out of the requests, as EMENDA_NVIDIA.md says.
    """
    import embeddings_locais as emb  # noqa: PLC0415

    values = {
        "BACKEND": "backend_groq.BackendDoCiclo",
        "RDCICLO_MERCADO": "us-sp500",
        "RDCICLO_TREINO_INICIO": periods["treino"][0].isoformat(),
        "RDCICLO_TREINO_FIM": periods["treino"][1].isoformat(),
        "RDCICLO_VALIDACAO_INICIO": periods["validacao"][0].isoformat(),
        "RDCICLO_VALIDACAO_FIM": periods["validacao"][1].isoformat(),
        "RDCICLO_TESTE_INICIO": periods["teste"][0].isoformat(),
        "RDCICLO_TESTE_FIM": periods["teste"][1].isoformat(),
        "QLIB_QUANT_ACTION_SELECTION": "factor",
        "RDCICLO_AMBIENTE": "local",
        "MAX_RETRY": "10",
        "RETRY_WAIT_SECONDS": "20",
        "FACTOR_CoSTEER_FILE_BASED_EXECUTION_TIMEOUT": "3600",
        "RDCICLO_ESPERAS_429": "40",
        "RDCICLO_ESPERA_MAXIMA_S": "90000",
        "CHAT_STREAM": "False",
        "RDCICLO_TETO_TOKENS_MINUTO": "0",
    }
    if name == "groq":
        values.update(
            {
                "CHAT_MODEL": f"groq/{chat}",
                "EMBEDDING_MODEL": emb.MODELO,  # Groq has no embeddings: the launcher's local server
                "GROQ_API_KEY": key,
                "RDCICLO_ESPERA_MAXIMA_DIARIA_S": "1800",  # a long wait for the daily limit ends Groq's part
                "RDCICLO_ESPERAR_LIMITE_DIARIO": "nao",
            }
        )
    else:
        window, output = ("262144", "16384") if "nemotron" in chat else ("131072", "8192")
        values.update(
            {
                "CHAT_MODEL": f"nvidia_nim/{chat}",
                "RDCICLO_JANELA_TOKENS": window,
                "RDCICLO_SAIDA_TOKENS": output,
                # asked in every request: without it the NVIDIA answers stop at 2048 tokens, cut in the middle
                "CHAT_MAX_TOKENS": output,
                "NVIDIA_NIM_API_BASE": chaves.NVIDIA_BASE,
                "EMBEDDING_MODEL": f"litellm_proxy/rdciclo-nvidia/{embedding}" if embedding else emb.MODELO,
                "NVIDIA_NIM_API_KEY": key,
                "RDCICLO_MODO_JSON": "sim",
                "RDCICLO_TETO_PEDIDOS_MINUTO": "20",
                "RDCICLO_TETO_EMBEDDINGS_MINUTO": "15",
            }
        )
        for parameter in refused:
            values[f"RDCICLO_EMB_{parameter.upper()}"] = "nenhum"
    return values


# A provider that is down or slow at the start (as the NVIDIA on 2026-12-06 at 08:00) is tried again later,
# instead of losing the week; a refused key ends at once.
PROBE_TRIES = 3
PROBE_WAIT_SECONDS = 600


def choose_models(name: str, key: str) -> tuple[str | None, str | None, tuple[str, ...], str]:
    """(chat model, embedding model, refused embedding parameters, sentence), with up to PROBE_TRIES tries.

    No chat model means the provider cannot be used now. No embedding model means the local embeddings.
    """
    for attempt in range(1, PROBE_TRIES + 1):
        chosen = _choose_models_once(name, key)
        if chosen[3].startswith(REFUSED):  # the key itself was refused: waiting does not help
            return (*chosen[:3], chosen[3][len(REFUSED) :])
        if chosen[0] is not None or attempt == PROBE_TRIES:
            return chosen
        log(f"{chaves.NAMES[name]}: {chosen[3]}; nova tentativa em {PROBE_WAIT_SECONDS // 60} min")
        time.sleep(PROBE_WAIT_SECONDS)
    return chosen


REFUSED = "recusado: "


def _probe_note(record: dict) -> str:
    """Which of the probe's tests failed, and how, in one line (no key: it is the provider's answer)."""
    failed = [t for t, ok in record.get("testes", {}).items() if not ok]
    details = []
    for step in ("a_responde", "b_modo_json", "c_codigo"):
        info = record.get(step) or {}
        if info and (info.get("http") != 200 or info.get("aviso") or info.get("erro")):
            details.append(f"{step} http {info.get('http')} {info.get('erro') or info.get('aviso') or ''}".strip())
        elif info and step == "c_codigo":
            details.append(f"{step} {info.get('segundos')} s, fim {info.get('finish_reason')}")
    return f"{record.get('modelo')}: falhou {', '.join(failed) or '?'} ({'; '.join(details)})"


def _choose_models_once(name: str, key: str) -> tuple[str | None, str | None, tuple[str, ...], str]:
    ok, sentence = chaves.check(name, key)
    if ok is False:
        return None, None, (), REFUSED + sentence
    if not ok:
        return None, None, (), sentence
    if name == "groq":
        return chaves.GROQ_CHAT, None, (), sentence
    import sondar_nvidia as sn  # noqa: PLC0415

    base = chaves.NVIDIA_BASE
    chat, records = sn.primeiro_que_passa(sn.CONVERSA, lambda model: sn.testar_conversa(base, key, model))
    if chat is None:
        for record in records:
            log(f"NVIDIA, teste do modelo {_probe_note(record)}")
        return None, None, (), "nenhum modelo de conversa da NVIDIA passou nos testes de hoje"
    embedding, records = sn.primeiro_que_passa(sn.CANDIDATOS, lambda model: sn.testar_embeddings(base, key, model))
    refused = tuple(records[-1].get("parametros_recusados", ())) if embedding else ()
    note = f"; sem {', '.join(refused)}" if refused else ""
    return chat, embedding, refused, f"{sentence}; conversa {chat}, embeddings {embedding or 'locais'}{note}"


def next_step(result: dict, requested: int, done: int) -> str:
    """After one provider's part: 'fim' when the research is over, 'proximo' to give the rest to the next."""
    if done >= requested or result.get("tipo") in NO_FALLBACK:
        return "fim"
    return "proximo"


def benchmark_reaches(provider: Path, symbol: str, day: str) -> bool:
    """True when the provider has `symbol`'s close up to `day` (ISO date) or later."""
    close = provider / "features" / symbol / "close.day.bin"
    calendar = provider / "calendars/day.txt"
    if not close.is_file() or not calendar.is_file():
        return False
    days = calendar.read_text().split()
    with close.open("rb") as file:
        head = file.read(4)
    if len(head) < 4:
        return False
    import numpy as np  # noqa: PLC0415

    # Qlib's .bin: the calendar index of the first day, then one float32 per day
    last = int(np.frombuffer(head, "<f4")[0]) + close.stat().st_size // 4 - 2
    return 0 <= last < len(days) and days[last] >= day


class _Quiet:
    def write(self, _text: str) -> None:
        return None


def read_meminfo(path: str = "/proc/meminfo") -> dict[str, int]:
    """MemAvailable and SwapFree in MiB from /proc/meminfo; {} where it is not available."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return {}
    values: dict[str, int] = {}
    for line in lines:
        key, sep, rest = line.partition(":")
        if not sep or key not in ("MemAvailable", "SwapFree"):
            continue
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[key] = int(parts[0]) // 1024
    return values


def memory_problem(values: dict[str, int] | None = None) -> str | None:
    """The reason to stop when free RAM or swap is below its floor, or None when there is room."""
    if values is None:
        values = read_meminfo()
    if not values:
        return None
    available = values.get("MemAvailable")
    swap = values.get("SwapFree")
    if available is not None and available < MEMORY_MIN_MB:
        return f"memória livre baixa: {available} MB (mínimo {MEMORY_MIN_MB} MB)"
    if swap is not None and swap < SWAP_MIN_MB:
        return f"swap livre baixo: {swap} MB (mínimo {SWAP_MIN_MB} MB)"
    return None


def _memory_stop(folder: Path, problem: str) -> str:
    reason = f"a pesquisa parou por falta de memória: {problem}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / MEMORY_MARKER).write_text(
            json.dumps({"motivo": reason, "memoria_mb": read_meminfo()}, ensure_ascii=False) + "\n"
        )
    except OSError:
        pass
    return reason


def run_part(
    name: str, values: dict, loops: int, provider: Path, root: Path, folder: Path, seconds: float = MAX_SECONDS
) -> dict:
    """One provider's part of the research: RD-Agent's factor loop for up to `loops` loops and `seconds`."""
    import ciclo  # noqa: PLC0415
    import embeddings_locais as emb  # noqa: PLC0415

    folder.mkdir(parents=True, exist_ok=True)
    problem = memory_problem()
    if problem:
        reason = _memory_stop(folder, problem)
        return {
            "fornecedor": name,
            "modelo": values.get("CHAT_MODEL"),
            "codigo": None,
            "tipo": "memoria",
            "motivo": reason,
            "custo_usd": None,
            "minutos": 0,
            "ciclos": 0,
            "log": None,
            "pasta": str(folder),
        }
    memory_state = {"motivo": None}

    def check_memory() -> str | None:
        if memory_state["motivo"] is None:
            problema = memory_problem()
            if problema:
                memory_state["motivo"] = _memory_stop(folder, problema)
        return memory_state["motivo"]

    arguments = ciclo.argumentos_do_lancador(values, loops, provider, root)
    # SPY with dividends as the benchmark, as in the research, only when its prices reach the test's last day:
    # the daily update refreshes ^GSPC, not SPY, and a benchmark with no prices fails every backtest
    if benchmark_reaches(provider, "spy", values["RDCICLO_TESTE_FIM"]):
        command = [sys.executable, str(RESEARCH / "lancador_spy.py"), *arguments]
    else:
        command = [sys.executable, "-m", "rdagent.app.market_launcher", *arguments]
    stop = {"process": None}

    def stop_for_key(code: int) -> None:
        (folder / ciclo.ARQUIVO_AUTORIZACAO).write_text(f'{{"http": {int(code)}, "onde": "embeddings"}}\n')
        if stop["process"] is not None:
            try:
                os.killpg(stop["process"].pid, 15)
            except (ProcessLookupError, PermissionError):
                pass

    forwarder = ciclo.encaminhador_da_nvidia(values, root, folder, stop_for_key)
    server = base = None
    started = time.time()
    if ciclo.usa_embeddings_locais(values) or forwarder is not None:
        server, base = emb.iniciar(encaminhador=forwarder)
        ok, sentence = (
            emb.conferir(base)
            if forwarder is None
            else emb.conferir(base, limite_s=180, dim=None, nome=forwarder.modelo)
        )
        if not ok:
            emb.parar(server)
            return {"fornecedor": name, "tipo": "embeddings", "motivo": sentence, "ciclos": 0, "log": None}
    record = folder / "saida.log"
    try:
        # the loop gets only the key read by chaves.py: no key that is in this computer's environment
        env = ciclo.acrescimos_da_rodada(ciclo.ambiente_do_filho(values, chaves.without_keys(os.environ)), folder, base)
        # unbuffered: the launcher's "Log:" line must reach saida.log even when the run is stopped by time or cost
        env["PYTHONUNBUFFERED"] = "1"
        process = subprocess.Popen(
            command,
            cwd=folder,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        stop["process"] = process
        code, cost, reason = ciclo.acompanhar(
            process, record, MAX_USD, int(seconds), eco=_Quiet(), memoria=check_memory
        )
    finally:
        if server is not None:
            emb.parar(server)
    log_dir = _log_dir(record) or _newest_log(root, started)
    kind = _stop_kind(folder, code, reason)
    return {
        "fornecedor": name,
        "modelo": values["CHAT_MODEL"],
        "codigo": code,
        "tipo": kind,
        "motivo": reason or ("" if code == 0 else f"o RD-Agent terminou com código {code}"),
        "custo_usd": round(cost, 2) if cost == cost else None,  # noqa: PLR0124
        "minutos": round((time.time() - started) / 60),
        "ciclos": finished_loops(log_dir),
        "log": str(log_dir) if log_dir else None,
        "pasta": str(folder),
    }


def _log_dir(record: Path) -> Path | None:
    if not record.is_file():
        return None
    found = re.findall(r"^Log: (.+)$", record.read_text(errors="replace"), flags=re.M)
    return Path(found[-1].strip()) if found else None


def _newest_log(root: Path, since: float) -> Path | None:
    """The run folder the launcher made (it holds run.json), if the "Log:" line did not reach saida.log."""
    runs = [p.parent for p in root.glob("**/run.json") if p.stat().st_mtime >= since - 5]
    return max(runs, key=lambda p: p.stat().st_mtime) if runs else None


def _stop_kind(folder: Path, code: int, reason: str | None) -> str:
    if (folder / MEMORY_MARKER).is_file():
        return "memoria"
    if (folder / "parada_413.json").is_file():
        return "413"
    if (folder / "parada_autorizacao.json").is_file():
        return "chave"
    if (folder / "parada_diaria.json").is_file():
        return "limite_diario"
    if reason and "tempo máximo" in reason:
        return "tempo"
    if reason and "custo" in reason:
        return "custo"
    if reason and "interrompida" in reason:
        return "interrompida"
    return "ok" if code == 0 and not reason else "falha"


def finished_loops(log_dir: Path | None) -> int:
    if not log_dir or not Path(log_dir).is_dir():
        return 0
    from rdagent.app.market_report import read_run  # noqa: PLC0415

    loops, _ = read_run(Path(log_dir))
    return sum(1 for loop in loops if loop.decision is not None)


def accepted_factors(log_dirs: list[Path]) -> list[dict]:
    """The factors of the loops accepted as the new best, newest first, without repeated code."""
    from rdagent.app.market_report import read_run  # noqa: PLC0415

    found, seen = [], set()
    for log_dir in reversed(log_dirs):
        loops, _ = read_run(Path(log_dir))
        for loop in reversed(loops):
            if not loop.decision:
                continue
            for name, source in loop.code.items():
                digest = fia.sha256(source)
                if digest not in seen:
                    seen.add(digest)
                    found.append({"nome": name, "codigo": source, "ciclo": loop.loop, "hipotese": loop.hypothesis})
    return found


# ---------- candidates ----------


def freeze(factors: list[dict], meta: dict) -> dict:
    """Save a candidate: the code of its factors and what produced them."""
    number = len(fia.candidates(AI)) + 1
    identity = f"{date.today().isoformat()}_{number:03d}"
    folder = AI / "candidatos" / identity
    folder.mkdir(parents=True, exist_ok=True)
    kept = factors[: juiz.MAX_FACTORS_PER_CANDIDATE]
    entries = []
    for factor in kept:
        column = f"IA{number}_" + re.sub(r"[^A-Za-z0-9_]", "_", factor["nome"])[:32]
        while any(entry["coluna"] == column for entry in entries):
            column += "_"
        (folder / f"{column}.py").write_text(factor["codigo"])
        entries.append(
            {
                "nome": factor["nome"],
                "coluna": column,
                "arquivo": f"{column}.py",
                "sha256": fia.sha256(factor["codigo"]),
                "ciclo": factor["ciclo"],
                "hipotese": factor["hipotese"][:400],
            }
        )
    candidate = {
        "id": identity,
        "criado": datetime.now().isoformat(timespec="seconds"),
        "status": "congelado",
        "fatores": entries,
        "fatores_deixados_de_fora": len(factors) - len(kept),
        "tentativas_do_juiz": 0,
        **meta,
    }
    fia.save_candidate(AI, candidate)
    fia.history(AI, "congelado", identity, f"{len(entries)} fator(es): {', '.join(e['nome'] for e in entries)}")
    return candidate


class Judge:
    """Everything the two rules need: Qlib on the data in use and the model in use (with the promoted factors)."""

    qlib_ready = False

    def __init__(self):
        import modelo  # noqa: PLC0415
        import qlib  # noqa: PLC0415

        from rdagent.utils.qlib import ALPHA20  # noqa: PLC0415

        if not Judge.qlib_ready:
            qlib.init(provider_uri=str(ACTIVE), region="us", kernels=1)
            Judge.qlib_ready = True
        self.features = {**ALPHA20, **modelo.EXTRA}
        self.days = juiz.trading_days(ACTIVE)
        self.work = AI / "work"
        # the model in use is the one the ranking uses today: an approved candidate that fails is left out
        promoted = fia.approved(AI)
        self.base_count = sum(len(candidate["fatores"]) for candidate in promoted)
        self.base_frame, _, self.base_notes = fia.in_use(promoted, AI, ACTIVE, self.work / "dados")

    def _parquets(self, frame):
        import pandas as pd  # noqa: PLC0415

        self.work.mkdir(parents=True, exist_ok=True)
        base = new = None
        if self.base_frame is not None:
            base = self.work / "base.parquet"
            self.base_frame.to_parquet(base, engine="pyarrow")
        combined = frame if self.base_frame is None else pd.concat([self.base_frame, frame], axis=1).sort_index()
        new = self.work / "candidato.parquet"
        combined.to_parquet(new, engine="pyarrow")
        return base, new

    def rule_a(self, candidate: dict) -> dict:
        """The verdict on the hidden year. A factor that is refused, fails or reads days after the cut is left out
        on its own (listed in "fatores_fora"); the candidate is judged with the others."""
        cut = date.fromisoformat(candidate["dados_da_ia_ate"])
        sources = fia.factor_sources(AI, candidate)
        frame, dropped = fia.compute_each(sources, ACTIVE, self.work / "dados")
        if frame is not None:
            # the same data, stopped at the cut: a factor that reads later days gives other values before the cut
            cut_data = fia.truncate_daily_pv(self.work / "dados" / fia.INPUT, cut, self.work / "dados_cortados")
            for column, source in sources.items():
                if column in dropped:
                    continue
                try:
                    values = fia.run_factor(source, cut_data, self.work)
                except fia.FactorError as error:
                    dropped[column] = f"com os dados cortados: {error}"
                else:
                    same, share = juiz.same_before_cut(frame[("feature", column)], values, cut)
                    if not same:
                        dropped[column] = f"lê dias depois do corte ({share:.1%} dos valores iguais)"
                if column in dropped:
                    frame = frame.drop(columns=[("feature", column)])
        out = [{"coluna": column, "motivo": reason[:300]} for column, reason in dropped.items()]
        kept = len(sources) - len(dropped)
        if kept == 0:
            reasons = "; ".join(f"{item['coluna']}: {item['motivo']}" for item in out)
            return {"passou": False, "motivo": f"nenhum fator utilizável ({reasons})"[:400], "fatores_fora": out}
        if self.base_count + kept > juiz.MAX_AI_FACTORS:
            return {
                "passou": False,
                "motivo": f"o robô já tem {self.base_count} fatores da IA aprovados (limite)",
                "fatores_fora": out,
            }
        base, new = self._parquets(frame)
        window = juiz.holdout_window(self.days, cut)
        result = juiz.judge(PROJECT, ACTIVE, self.features, base, new, cut - timedelta(days=juiz.GAP_DAYS), window)
        return {**result, "fatores_fora": out}

    def rule_b(self, candidate: dict) -> dict | None:
        frozen = date.fromisoformat(candidate["congelado_em_dados_ate"])
        window = juiz.observation_window(self.days, frozen)
        if window is None:
            return None
        sources = fia.factor_sources(AI, candidate)
        frame = fia.compute(sources, ACTIVE, self.work / "dados")
        base, new = self._parquets(frame)
        return juiz.judge(PROJECT, ACTIVE, self.features, base, new, frozen - timedelta(days=juiz.GAP_DAYS), window)


def judge_waiting(only: dict | None = None) -> list[str]:
    """Rule A for frozen candidates, rule B for those in observation; return one sentence per verdict."""
    waiting = [c for c in fia.candidates(AI) if c["status"] in ("congelado", "em_observacao")]
    if only is not None:
        waiting = [c for c in waiting if c["id"] == only["id"]]
    if not waiting:
        return []
    days = juiz.trading_days(ACTIVE)
    due = [
        c
        for c in waiting
        if c["status"] == "congelado" or juiz.observation_window(days, date.fromisoformat(c["congelado_em_dados_ate"]))
    ]
    if not due:
        return []
    sentences = []
    judge = None
    for candidate in due:
        rule = "A" if candidate["status"] == "congelado" else "B"
        try:
            if judge is None:
                judge = Judge()
                sentences += [f"Aviso: {note}" for note in judge.base_notes]
            result = judge.rule_a(candidate) if rule == "A" else judge.rule_b(candidate)
        except fia.FactorError as error:  # the candidate's own code: the same code fails the same way again
            result = {"passou": False, "motivo": str(error)[:400]}
        except Exception as error:  # noqa: BLE001 - one failed verdict must not stop the others
            candidate["tentativas_do_juiz"] = candidate.get("tentativas_do_juiz", 0) + 1
            reason = f"{type(error).__name__}: {error}"[:400]
            if candidate["tentativas_do_juiz"] >= JUDGE_ATTEMPTS:
                candidate["status"], candidate["motivo"] = (
                    "reprovado",
                    f"o juiz falhou {JUDGE_ATTEMPTS} vezes: {reason}",
                )
                after = "reprovado"
            else:
                after = "tenta de novo na próxima"
            fia.save_candidate(AI, candidate)
            fia.history(AI, f"juiz_falhou_{rule}", candidate["id"], reason)
            sentences.append(f"{candidate['id']}: o juiz falhou na regra {rule} ({reason}); {after}")
            continue
        if result is None:
            continue
        out = result.pop("fatores_fora", [])
        if out:  # the judged candidate is the factors that work: the ranking and rule B use only these
            gone = {item["coluna"] for item in out}
            candidate["fatores_fora"] = candidate.get("fatores_fora", []) + [
                {**factor, "motivo": next(i["motivo"] for i in out if i["coluna"] == factor["coluna"])}
                for factor in candidate["fatores"]
                if factor["coluna"] in gone
            ]
            candidate["fatores"] = [factor for factor in candidate["fatores"] if factor["coluna"] not in gone]
            sentences.append(
                f"{candidate['id']}: fora sozinhos: " + "; ".join(f"{i['coluna']} ({i['motivo']})" for i in out)[:600]
            )
        candidate[f"regra_{rule}"] = result
        if not result["passou"]:
            candidate["status"] = "reprovado"
            candidate["motivo"] = result.get("motivo") or _failed_rules(result)
        elif rule == "A":
            candidate["status"] = "em_observacao"
        else:
            candidate["status"] = "aprovado"
            fia.approve(AI, candidate["id"])
        fia.save_candidate(AI, candidate)
        fia.history(AI, f"regra_{rule}", candidate["id"], f"{candidate['status']}: {_figures(result)}")
        sentences.append(f"{candidate['id']}: regra {rule} -> {candidate['status']} ({_figures(result)})")
    return sentences


def rejudge(candidate_id: str) -> list[str]:
    """Rule A again for a candidate refused before any figures (code refused, a factor failed, the judge failed).

    A candidate refused on its figures is not judged again: trying until it passes would make the judge worthless.
    """
    found = [c for c in fia.candidates(AI) if c["id"] == candidate_id]
    if not found:
        return [f"{candidate_id}: candidato não encontrado"]
    candidate = found[0]
    if candidate["status"] != "reprovado" or "numeros" in candidate.get("regra_A", {}):
        return [f"{candidate_id}: não pode ser julgado de novo (situação {candidate['status']}, já tem números)"]
    candidate["status"] = "congelado"
    candidate.pop("regra_A", None)
    candidate.pop("motivo", None)
    candidate.pop("tentativas_do_juiz", None)
    fia.save_candidate(AI, candidate)
    fia.history(AI, "rejulgar", candidate_id, "recusado sem números: julgado de novo")
    return judge_waiting(only=candidate)


def _failed_rules(result: dict) -> str:
    names = [name for name, ok in result.get("regras", {}).items() if not ok]
    return "não passou em " + ", ".join(names) if names else "não passou"


def _figures(result: dict) -> str:
    if "numeros" not in result:
        return result.get("motivo", "")
    n = result["numeros"]
    return (
        f"IC {n['ic_em_uso']} -> {n['ic_com_candidato']}, t {n['t_da_diferenca']} em {n['blocos']} blocos, "
        f"top20 {n['top20_em_uso']} -> {n['top20_com_candidato']}"
    )


# ---------- housekeeping and summary ----------


def tidy(root: Path) -> None:
    """Free the disk: the loop's experiment folders and caches, old run logs and the cut data."""
    market = root / "mercados" / "us-sp500"
    for name in ("workspace", "cache"):
        shutil.rmtree(market / name, ignore_errors=True)
    logs = sorted((market / "log").glob("20*")) if (market / "log").is_dir() else []
    for old in logs[:-KEEP_RUN_LOGS]:
        shutil.rmtree(old, ignore_errors=True)
    runs = sorted((root / "rodadas").glob("20*")) if (root / "rodadas").is_dir() else []
    for old in runs[: -2 * KEEP_RUN_LOGS]:
        shutil.rmtree(old, ignore_errors=True)
    shutil.rmtree(AI / "dados", ignore_errors=True)  # cut again each week, at a new day


def tidy_judge() -> None:
    """The judge's copies of the factors' input and values: made again at each verdict."""
    for name in ("dados", "dados_cortados"):
        shutil.rmtree(AI / "work" / name, ignore_errors=True)
    for name in ("base.parquet", "candidato.parquet"):
        (AI / "work" / name).unlink(missing_ok=True)


def write_summary(lines: list[str]) -> None:
    promoted = fia.approved(AI)
    observing = [c for c in fia.candidates(AI) if c["status"] == "em_observacao"]
    text = [f"Pesquisa da IA, {datetime.now():%Y-%m-%d %H:%M}", *lines, ""]
    if promoted:
        names = [f["coluna"] for c in promoted for f in c["fatores"]]
        text.append(f"O ranking das 10:00 usa {len(names)} fator(es) da IA: {', '.join(names)}.")
    else:
        text.append("O ranking das 10:00 não usa nenhum fator da IA (nenhum foi aprovado ainda).")
    for candidate in observing:
        text.append(f"Em observação: {candidate['id']}, congelado com dados até {candidate['congelado_em_dados_ate']}.")
    AI.mkdir(parents=True, exist_ok=True)
    (AI / "resumo.txt").write_text("\n".join(text) + "\n")
    print("\n".join(text), flush=True)


def research(loops: int, choice: str) -> list[str]:
    """Run the AI's factor loop with the providers in order and freeze what it accepted."""
    import corte  # noqa: PLC0415

    names = chaves.available() if choice == "auto" else [n for n in (choice,) if chaves.read(n)]
    if not names:
        return [f"Sem chave de IA gravada ({chaves.folder()}): nada foi pesquisado. Veja PESQUISA_IA.md."]
    days = juiz.trading_days(ACTIVE)
    cut = juiz.cut_day(days)
    periods = juiz.research_periods(days, cut)
    provider = AI / "dados" / f"ate_{cut.isoformat()}"
    if not corte.is_current(provider, ACTIVE, cut):
        log(f"cortando os dados em {cut} para a IA")
        log(str(corte.cut_provider(ACTIVE, provider, cut)))
    root = AI / "pesquisa"
    lines, parts, done = [], [], 0
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    started, budget = time.time(), loop_budget()
    for name in names:
        left = budget - (time.time() - started)  # one time limit for the week, whatever the providers
        if left < MIN_PART_SECONDS:
            lines.append(f"{chaves.NAMES[name]} não foi usado: o tempo máximo da pesquisa acabou.")
            break
        key = chaves.read(name)
        chat, embedding, refused, sentence = choose_models(name, key)
        log(f"{chaves.NAMES[name]}: {sentence}")
        if chat is None:
            lines.append(f"{chaves.NAMES[name]} não foi usado: {sentence}.")
            continue
        values = provider_values(name, key, periods, chat, embedding, refused)
        folder = root / "rodadas" / f"{stamp}_{name}"
        log(f"{chaves.NAMES[name]}: {loops - done} ciclo(s) com {chat}; registro em {folder}")
        part = run_part(name, values, loops - done, provider, root, folder, budget - (time.time() - started))
        parts.append(part)
        done += part["ciclos"]
        lines.append(
            f"{chaves.NAMES[name]} ({chat}): {part['ciclos']} ciclo(s) em {part['minutos']} min"
            + (f"; parou: {part['motivo']}" if part["motivo"] else "")
        )
        if next_step(part, loops, done) == "fim":
            break
    logs = [Path(p["log"]) for p in parts if p.get("log")]
    memory_stop = any(p.get("tipo") == "memoria" for p in parts)
    factors = [] if memory_stop else (accepted_factors(logs) if logs else [])
    fia.history(AI, "pesquisa", "", f"{done} ciclo(s); {len(factors)} fator(es) aceito(s); " + " | ".join(lines))
    tidy(root)
    if memory_stop:
        lines.append("A pesquisa parou por falta de memória: nada foi congelado nem julgado nesta semana.")
        return lines
    if not factors:
        lines.append("Nenhum fator foi aceito pelo ciclo: nada para o juiz.")
        return lines
    candidate = freeze(
        factors,
        {
            "fornecedores": [p["fornecedor"] for p in parts],
            "modelos": [p["modelo"] for p in parts if p.get("modelo")],
            "ciclos_pedidos": loops,
            "ciclos_feitos": done,
            "dados_da_ia_ate": cut.isoformat(),
            "congelado_em_dados_ate": days[-1].isoformat(),
            "periodos_da_pesquisa": {k: [v[0].isoformat(), v[1].isoformat()] for k, v in periods.items()},
        },
    )
    lines.append(f"Candidato {candidate['id']}: {len(candidate['fatores'])} fator(es) congelado(s).")
    lines += judge_waiting(only=candidate)
    return lines


def simulate(loops: int) -> int:
    days = juiz.trading_days(ACTIVE)
    cut = juiz.cut_day(days)
    periods = juiz.research_periods(days, cut)
    print("SIMULAÇÃO: nenhum fornecedor foi chamado.")
    print(
        f"Chaves gravadas: {', '.join(chaves.NAMES[n] for n in chaves.available()) or 'nenhuma'} "
        f"(ordem: {', '.join(chaves.NAMES[n] for n in chaves.ORDER)})"
    )
    print(f"Dados em uso: {ACTIVE} ({days[0]} a {days[-1]})")
    print(
        f"A IA veria até {cut}; o juiz testaria de {juiz.holdout_window(days, cut)[0]} a {juiz.holdout_window(days, cut)[1]}"
    )
    print("Períodos da pesquisa: " + ", ".join(f"{k} {v[0]} a {v[1]}" for k, v in periods.items()))
    print(f"Ciclos: {loops}; tempo máximo {MAX_SECONDS // 3600} h; teto de custo US$ {MAX_USD:.2f}")
    for candidate in fia.candidates(AI):
        print(f"Candidato {candidate['id']}: {candidate['status']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pesquisa semanal da IA do bot.")
    parser.add_argument("--ciclos", type=int, default=LOOPS)
    parser.add_argument("--fornecedor", choices=("auto", "groq", "nvidia"), default="auto")
    parser.add_argument("--so-juiz", action="store_true")
    parser.add_argument("--simular", action="store_true")
    parser.add_argument("--rejulgar", metavar="CANDIDATO", help="julga de novo um candidato recusado sem números")
    args = parser.parse_args(argv)
    if not (ACTIVE / "calendars/day.txt").is_file():
        log(f"dados em uso não encontrados em {ACTIVE}")
        return 1
    (AI / "work").mkdir(parents=True, exist_ok=True)
    # marks every process of the research: the daily update does not build or swap data while it runs
    os.environ["RD_PESQUISA_IA"] = "1"
    os.environ["MLFLOW_ALLOW_FILE_STORE"] = "true"
    os.environ["WORKSPACE_PATH"] = str(AI / "work" / "rd_ws")
    threads = str(os.environ.get("RD_MARKET_THREADS") or "2").strip()
    if not threads.isdigit() or int(threads) < 1:
        threads = "2"
    os.environ["RD_MARKET_THREADS"] = threads
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ):
        os.environ[name] = threads
    os.chdir(AI / "work")  # Qlib's recorder writes ./mlruns
    if args.simular:
        return simulate(args.ciclos)
    if args.rejulgar:
        lines = rejudge(args.rejulgar)
        tidy_judge()
        write_summary(lines)
        return 0
    lines = judge_waiting()
    if not args.so_juiz:
        observing = sum(c["status"] == "em_observacao" for c in fia.candidates(AI))
        paused = (AI / "PAUSAR").exists()
        if paused:
            lines.append("Pesquisa pausada (arquivo PAUSAR): só o juiz rodou.")
        elif observing >= juiz.MAX_IN_OBSERVATION:
            lines.append(f"Já há {observing} candidatos em observação: sem pesquisa nesta semana.")
        else:
            lines += research(args.ciclos, args.fornecedor)
    tidy_judge()
    write_summary(lines or ["Nada a fazer hoje."])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

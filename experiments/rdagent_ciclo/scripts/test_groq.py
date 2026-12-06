# Testes do suporte ao Groq (EMENDA_GROQ.md): servidor local de embeddings, rota da chave, recusa sem chave,
# esperas do HTTP 429, parada do HTTP 413, veredito da sonda e simulação. Nenhum teste usa a rede externa
# nem chama modelo de linguagem.
import base64
import csv
import io
import json
import math
import os
import struct
import subprocess
import sys
import textwrap
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb
import ciclo
import embeddings_locais as emb
import sondar_groq as sonda
from test_ciclo import LIMPAR, SH, preparar, rodar

SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
# Uma mensagem de recusa no formato do Groq, com um nome de organização inventado.
MSG_413 = (
    "GroqException - Request too large for model `openai/gpt-oss-120b` in organization `org_inventada` service tier "
    "`on_demand` on tokens per minute (TPM): Limit 8000, Requested 15084, please reduce your message size and try again."
)
MSG_429 = (
    "GroqException - Rate limit reached for model `openai/gpt-oss-120b` in organization `org_inventada` service tier "
    "`on_demand` on tokens per day (TPD): Limit 200000, Used 199000, Requested 2500. Please try again in 14m23.5s."
)


def postar(base, corpo, caminho="/embeddings"):
    pedido = urllib.request.Request(
        base + caminho, data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json"}
    )
    with SEM_PROXY.open(pedido, timeout=10) as r:
        return json.load(r)


# ---------- servidor local de embeddings ----------
def test_embeddings_locais_respondem_no_formato_da_openai():
    servidor, base = emb.iniciar()
    try:
        assert base.startswith("http://127.0.0.1:") and base.endswith("/v1")
        r = postar(
            base,
            {"model": emb.NOME, "input": ["momentum de 20 dias", "volatilidade de 20 dias", "momentum de 20 dias"]},
        )
        vs = [d["embedding"] for d in r["data"]]
        assert [d["index"] for d in r["data"]] == [0, 1, 2] and all(len(v) == emb.DIM == 1024 for v in vs)
        assert vs[0] == vs[2] != vs[1]  # o mesmo texto dá o mesmo vetor
        assert all(abs(math.sqrt(sum(x * x for x in v)) - 1) < 1e-9 for v in vs)
        assert vs[0] == emb.vetor("momentum de 20 dias")
        um = postar(base, {"input": "texto só", "encoding_format": "base64"})["data"]  # texto único e base64
        assert len(um) == 1 and len(struct.unpack(f"<{emb.DIM}f", base64.b64decode(um[0]["embedding"]))) == emb.DIM
        assert len(postar(base, {"input": [""]})["data"][0]["embedding"]) == emb.DIM  # texto vazio não quebra
        with SEM_PROXY.open(base + "/models", timeout=10) as resposta:
            assert json.load(resposta)["data"][0]["id"] == emb.NOME
        for ruim in ({"input": [1, 2]}, {"outra": "coisa"}):
            with pytest.raises(urllib.error.HTTPError) as erro:
                postar(base, ruim)
            assert erro.value.code == 400
        with pytest.raises(urllib.error.HTTPError) as erro:
            postar(base, {"input": "x"}, caminho="/chat/completions")
        assert erro.value.code == 404
        assert emb.conferir(base)[0] is True
    finally:
        emb.parar(servidor)
    ok, frase = emb.conferir(base, limite_s=5)  # desligado: falha logo, sem ficar preso
    assert ok is False and "não respondeu" in frase


def test_embeddings_locais_sao_de_escrita_e_o_nome_bate():
    assert emb.MODELO == "litellm_proxy/rdciclo-hash-1024-v1" == amb.EMBEDDINGS_LOCAIS

    def cos(a, b):
        return sum(x * y for x, y in zip(emb.vetor(a), emb.vetor(b)))

    assert cos("20-day momentum", "20-day momentum") > 0.999  # texto idêntico: a busca exata funciona
    assert cos("20-day momentum of close price", "momentum of close price over 20 days") > cos(
        "20-day momentum of close price", "book to market ratio"
    )
    assert emb._posicao.cache_info().maxsize == 65536


# ---------- rota da chave ----------
def test_rota_da_chave_do_groq():
    base = amb.ler_arquivo_env(amb.ENV_EXEMPLO)
    assert base["CHAT_MODEL"] == "groq/openai/gpt-oss-120b" and base["EMBEDDING_MODEL"] == emb.MODELO
    assert amb.variaveis_da_chave(base) == ["GROQ_API_KEY"]  # os embeddings locais não pedem chave
    assert amb.estado_da_chave(base)[0] is False and "GROQ_API_KEY" in amb.estado_da_chave(base)[1]
    assert amb.estado_da_chave(dict(base, GROQ_API_KEY="gsk_abcdefghij0123456789"))[0] is True
    assert amb.estado_da_chave(dict(base, RDCICLO_CHAVE_NO_PROXY="sim"))[0] is True
    # sem troca escondida: a chave de outro provedor não libera a rodada do Groq
    assert amb.estado_da_chave(dict(base, OPENAI_API_KEY="sk-proj-abcdefghij0123456789"))[0] is False
    assert amb.variaveis_da_chave(dict(base, EMBEDDING_MODEL="litellm_proxy/outro")) == [
        "GROQ_API_KEY",
        "LITELLM_PROXY_API_KEY",
    ]
    assert amb.provedor_da_conversa(base) == "Groq" and "servidor local" in amb.rota_dos_embeddings(base)
    assert not {
        "USE_LITELLM_PROXY",
        "LITELLM_EMBEDDING_MODEL",
        "USE_EMBEDDING_CACHE",
        "DUMP_EMBEDDING_CACHE",
        "CHAT_TOKEN_LIMIT",
    } & set(base)


def test_consulta_da_chave_do_groq_lista_modelos_e_nao_chama_modelo():
    pedidos = []

    class Resposta(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(pedido, timeout):
        pedidos.append((pedido.full_url, pedido.get_method()))
        return Resposta(b'{"data": [{"id": "openai/gpt-oss-120b"}, {"id": "qwen/outro"}]}')

    base = dict(amb.ler_arquivo_env(amb.ENV_EXEMPLO), GROQ_API_KEY="gsk-teste")
    ok, frase = amb.lista_de_modelos_responde(base, abrir)
    assert ok is True and "Groq" in frase
    assert pedidos == [("https://api.groq.com/openai/v1/models", "GET")]
    ok, frase = amb.lista_de_modelos_responde(dict(base, CHAT_MODEL="groq/modelo-que-nao-existe"), abrir)
    assert ok is False and "modelo-que-nao-existe" in frase

    def recusa(pedido, timeout):
        raise urllib.error.HTTPError(pedido.full_url, 401, "Unauthorized", None, None)

    ok, frase = amb.lista_de_modelos_responde(base, recusa)
    assert ok is False and "recusou a chave" in frase


def test_recusa_sem_a_chave_do_groq_mesmo_com_a_de_outro_provedor(tmp_path):
    _, env = preparar(tmp_path)
    limpo = {k: v for k, v in os.environ.items() if k not in LIMPAR}
    limpo.update(RDCICLO_PYTHON=sys.executable, OPENAI_API_KEY="sk-proj-abcdefghij0123456789")
    r = subprocess.run(
        ["bash", str(SH), "--ciclos", "2", "--env", str(env)], capture_output=True, text=True, env=limpo, timeout=300
    )
    assert r.returncode == ciclo.SAIDA_CHAVE, r.stdout + r.stderr
    assert "RECUSADO" in r.stdout and "GROQ_API_KEY" in r.stdout and "não há troca para outro provedor" in r.stdout
    assert not (tmp_path / "raiz").exists()


# ---------- simulação e ambiente do ciclo ----------
def test_simulacao_com_groq(tmp_path):
    _, env = preparar(tmp_path)
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--simular")
    assert codigo == 0, saida
    for trecho in (
        "SIMULAÇÃO",
        "Provedor do modelo: Groq",
        "Modelo: groq/openai/gpt-oss-120b",
        "embeddings: litellm_proxy/rdciclo-hash-1024-v1",
        "servidor local em 127.0.0.1",
        "--loop-n 2",
        "falta a chave",
    ):
        assert trecho in saida, (trecho, saida)
    assert not (tmp_path / "raiz").exists()


def test_acrescimos_da_rodada_levam_os_embeddings_ao_servidor_local(tmp_path):
    base = {
        "NO_PROXY": "interno.exemplo",
        "USE_LITELLM_PROXY": "True",
        "LITELLM_EMBEDDING_MODEL": "x",
        "USE_EMBEDDING_CACHE": "True",
        "DUMP_EMBEDDING_CACHE": "True",
        "PYTHONPATH": "/outra",
    }
    valores = dict(amb.ler_arquivo_env(amb.ENV_EXEMPLO), GROQ_API_KEY="de-mentira")
    env = ciclo.acrescimos_da_rodada(ciclo.ambiente_do_filho(valores, base=base), tmp_path, "http://127.0.0.1:4321/v1")
    assert (
        env["LITELLM_PROXY_API_BASE"] == "http://127.0.0.1:4321/v1"
        and env["LITELLM_PROXY_API_KEY"] == "sem-chave-local"
    )
    assert env["NO_PROXY"] == "interno.exemplo,127.0.0.1,localhost" and env["no_proxy"] == "127.0.0.1,localhost"
    assert not set(ciclo.NAO_PASSAM) & set(env)
    assert env["PYTHONPATH"] == f"{AQUI}{os.pathsep}/outra" and env["RDCICLO_PASTA_DA_RODADA"] == str(tmp_path)
    assert (
        env["BACKEND"] == "backend_groq.BackendDoCiclo"
        and env["CHAT_STREAM"] == "False"
        and env["GROQ_API_KEY"] == "de-mentira"
    )
    assert env["RDCICLO_ESPERAS_429"] == "40" and env["RDCICLO_ESPERA_MAXIMA_S"] == "90000"
    sem = ciclo.acrescimos_da_rodada({"USE_LITELLM_PROXY": "True"}, tmp_path)  # sem embeddings locais: não mexe na rota
    assert "LITELLM_PROXY_API_BASE" not in sem and sem["USE_LITELLM_PROXY"] == "True"


# ---------- 429 e 413 no backend ----------
@pytest.fixture
def backend(tmp_path, monkeypatch):
    monkeypatch.setenv("RDCICLO_PASTA_DA_RODADA", str(tmp_path))
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    monkeypatch.chdir(tmp_path)
    import backend_groq

    monkeypatch.setattr(backend_groq, "LIMITADOR", backend_groq.Limitador(backend_groq.TETO_PADRAO))  # janela vazia
    monkeypatch.setattr(backend_groq, "LIMITADOR_PEDIDOS", backend_groq.Limitador(0))
    return backend_groq


def linhas(pasta):
    with open(pasta / "chamadas.csv", newline="") as f:
        return list(csv.DictReader(f))


def limite(mensagem, cabecalhos=None):
    import httpx
    import litellm

    resposta = httpx.Response(
        429, headers=cabecalhos or {}, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    )
    return litellm.RateLimitError(message=mensagem, llm_provider="groq", model="openai/gpt-oss-120b", response=resposta)


def test_pedido_grande_demais_para_a_rodada(backend, tmp_path, monkeypatch, capsys):
    chamadas = []

    def original(*a, **k):
        chamadas.append(1)
        raise limite(MSG_413, {"retry-after": "54"})

    monkeypatch.setattr(backend, "_ORIGINAL", original)
    dormidas = []
    with pytest.raises(SystemExit) as parada:
        backend.completar(
            model="groq/openai/gpt-oss-120b", messages=[{"role": "user", "content": "x"}], _dormir=dormidas.append
        )
    assert parada.value.code == backend.SAIDA_413 == ciclo.SAIDA_413 and not isinstance(parada.value, Exception)
    assert chamadas == [1] and dormidas == []  # uma tentativa só, sem espera
    saida = capsys.readouterr().out
    assert backend.MARCA_413 == ciclo.MARCA_413 and saida.startswith(backend.MARCA_413)
    assert "15084 tokens" in saida and "8000 tokens por minuto" in saida and "HTTP 413" in saida
    assert "org_inventada" not in saida  # o nome da organização não é repetido
    assert json.loads((tmp_path / "parada_413.json").read_text())["tokens_do_pedido"] == 15084
    (linha,) = linhas(tmp_path)
    assert (
        linha["situacao"] == "grande_demais_413"
        and linha["tokens_entrada"] == "15084"
        and linha["limite_tokens_minuto"] == "8000"
    )
    assert "org_inventada" not in (tmp_path / "chamadas.csv").read_text()
    assert ciclo.resumo_das_chamadas(tmp_path / "chamadas.csv")["paradas_413"] == 1


def test_limite_do_plano_espera_e_repete(backend, tmp_path, monkeypatch):
    resposta = SimpleNamespace(
        usage=SimpleNamespace(prompt_tokens=1200, completion_tokens=300),
        _hidden_params={
            "additional_headers": {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-limit-requests": "1000"}
        },
    )
    fila = [limite(MSG_429, {"retry-after": "7"}), limite(MSG_429), resposta]

    def original(*a, **k):
        item = fila.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(backend, "_ORIGINAL", original)
    dormidas = []
    assert (
        backend.completar(model="gpt-4o", messages=[{"role": "user", "content": "x"}], _dormir=dormidas.append)
        is resposta
    )
    assert dormidas == [9.0, 14 * 60 + 23.5 + 2]  # cabeçalho retry-after; depois a mensagem; mais 2 s
    a, b, c = linhas(tmp_path)
    assert (a["situacao"], a["espera_s"], a["limite_recusado"]) == ("espera_429", "9", "TPD=200000")
    assert (
        c["situacao"],
        c["tokens_entrada"],
        c["tokens_saida"],
        c["limite_tokens_minuto"],
        c["limite_pedidos_dia"],
    ) == ("ok", "1200", "300", "8000", "1000")
    r = ciclo.resumo_das_chamadas(tmp_path / "chamadas.csv")
    assert (r["pedidos_ok"], r["esperas_429"], r["maior_pedido_tokens"], r["limites_recusados"]) == (
        1,
        2,
        1200,
        ["TPD=200000"],
    )
    # desiste depois do número fixado de esperas, e também quando a espera pedida passa do máximo
    monkeypatch.setenv("RDCICLO_ESPERAS_429", "2")
    fila[:] = [limite(MSG_429, {"retry-after": "1"})] * 3
    with pytest.raises(Exception, match="Rate limit"):
        backend.completar(model="gpt-4o", messages=[], _dormir=dormidas.append)
    assert fila == [] and linhas(tmp_path)[-1]["situacao"] == "desistiu_429"
    monkeypatch.setenv("RDCICLO_ESPERA_MAXIMA_S", "60")
    monkeypatch.setenv("RDCICLO_ESPERA_MAXIMA_DIARIA_S", "99999")  # aqui o teste é o da espera máxima geral
    fila[:] = [limite(MSG_429, {"retry-after": "3600"})]
    with pytest.raises(Exception, match="Rate limit"):
        backend.completar(model="gpt-4o", messages=[], _dormir=dormidas.append)


class Relogio:
    """Relógio de mentira: dormir só adianta o tempo."""

    def __init__(self):
        self.agora, self.dormidas = 1000.0, []

    def __call__(self):
        return self.agora

    def dormir(self, s):
        self.dormidas.append(s)
        self.agora += s


def test_limitador_segura_a_soma_dos_ultimos_60_segundos(backend):
    relogio = Relogio()
    lim = backend.Limitador(teto=7777, relogio=relogio, dormir=relogio.dormir)
    assert backend.TETO_PADRAO == 7777 and backend.LIMITADOR.teto == 7777
    a, esperou = lim.reservar(3000)
    relogio.agora += 10
    b, esperou_b = lim.reservar(4000)
    assert (esperou, esperou_b, relogio.dormidas, lim.soma()) == (0.0, 0.0, [], 7000)
    relogio.agora += 5  # t=15 s: 7.000 na janela; 1.000 a mais não cabem
    c, esperou_c = lim.reservar(1000)
    assert relogio.dormidas == [45.0] == [esperou_c] and lim.soma() == 5000  # esperou a reserva de 3.000 fazer 60 s
    lim.corrigir(c, 2500)  # a resposta contou mais tokens do que a estimativa
    assert lim.soma() == 6500
    d, esperou_d = lim.reservar(2000)  # agora precisa esperar a de 4.000 sair (entrou em t=10 s)
    assert esperou_d == 10.0 and lim.soma() == 4500
    lim.soltar(d)  # pedido recusado: os tokens dele deixam de contar
    assert lim.soma() == 2500
    # nunca passa do teto, e um pedido sozinho acima do teto segue sem espera infinita (o 413 cuida dele)
    relogio2 = Relogio()
    lim2 = backend.Limitador(teto=7777, relogio=relogio2, dormir=relogio2.dormir)
    for tokens in (2500, 2600, 2400, 7100, 2300, 9000, 100):
        lim2.reservar(tokens)
        assert lim2.soma() <= 7777 or tokens > 7777
        relogio2.agora += 1.5
    assert sum(relogio2.dormidas) < 5 * 60
    livre = backend.Limitador(teto=0, relogio=relogio2, dormir=relogio2.dormir)  # teto 0 desliga
    n = len(relogio2.dormidas)
    livre.reservar(50000)
    livre.reservar(50000)
    assert len(relogio2.dormidas) == n


def test_o_ritmo_entra_antes_de_cada_envio(backend, tmp_path, monkeypatch):
    relogio = Relogio()
    monkeypatch.setattr(backend, "LIMITADOR", backend.Limitador(teto=7777, relogio=relogio, dormir=relogio.dormir))
    monkeypatch.setattr(backend, "_tokens_de_entrada", lambda modelo, mensagens: 3000)
    envios = []

    def original(*a, **k):
        envios.append(relogio.agora)
        return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=3100, completion_tokens=900), _hidden_params={})

    monkeypatch.setattr(backend, "_ORIGINAL", original)
    for _ in range(3):
        backend.completar(model="groq/openai/gpt-oss-120b", messages=[{"role": "user", "content": "x"}])
    # 1º: 3.000 reservados, corrigidos para 4.000. 2º: 4.000 + 3.000 cabem. 3º: 8.000 + 3.000 não cabem: espera 60 s.
    assert envios == [1000.0, 1000.0, 1060.0] and relogio.dormidas == [60.0]
    assert [l["ritmo_s"] for l in linhas(tmp_path)] == ["", "", "60"]
    backend.completar(model="x", messages=[], max_tokens=4000)  # o limite de saída pedido entra na reserva
    assert relogio.dormidas[-1] > 0 and len(relogio.dormidas) == 2


def test_limite_diario_com_espera_longa_encerra_a_rodada(backend, tmp_path, monkeypatch, capsys):
    fila = [limite(MSG_429, {"retry-after": "7200"})]  # duas horas: para
    monkeypatch.setattr(backend, "_ORIGINAL", lambda *a, **k: (_ for _ in ()).throw(fila.pop(0)))
    dormidas = []
    with pytest.raises(SystemExit) as parada:
        backend.completar(model="gpt-4o", messages=[], _dormir=dormidas.append)
    saida = capsys.readouterr().out
    assert parada.value.code == backend.SAIDA_TPD == ciclo.SAIDA_TPD and dormidas == []
    assert saida.startswith(backend.MARCA_TPD) and backend.MARCA_TPD == ciclo.MARCA_TPD and "TPD=200000" in saida
    assert "org_inventada" not in saida and linhas(tmp_path)[-1]["situacao"] == "parada_limite_diario"
    assert json.loads((tmp_path / "parada_diaria.json").read_text())["limite"] == "TPD=200000"
    # com a opção de esperar ligada, a espera longa é feita em vez de encerrar
    monkeypatch.setenv("RDCICLO_ESPERAR_LIMITE_DIARIO", "sim")
    fila[:] = [limite(MSG_429, {"retry-after": "7200"}), SimpleNamespace(usage=None, _hidden_params={})]
    monkeypatch.setattr(
        backend,
        "_ORIGINAL",
        lambda *a, **k: (fila.pop(0) if not isinstance(fila[0], Exception) else (_ for _ in ()).throw(fila.pop(0))),
    )
    backend.completar(model="gpt-4o", messages=[], _dormir=dormidas.append)
    assert dormidas == [7202.0]
    monkeypatch.delenv("RDCICLO_ESPERAR_LIMITE_DIARIO")
    dormidas.clear()
    # espera curta pelo limite diário (menos de 30 minutos): espera e segue
    resposta = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5), _hidden_params={})
    fila[:] = [limite(MSG_429, {"retry-after": "545"}), resposta]

    def original(*a, **k):
        item = fila.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(backend, "_ORIGINAL", original)
    assert backend.completar(model="gpt-4o", messages=[], _dormir=dormidas.append) is resposta and dormidas == [547.0]


def test_leitura_das_mensagens_do_groq(backend):
    assert backend.pedido_grande_demais(limite(MSG_413)) == (8000, 15084)
    assert backend.pedido_grande_demais(limite(MSG_429)) is None
    assert (
        backend.limite_recusado(limite(MSG_413)) == "TPM=8000" and backend.limite_recusado(limite("outra coisa")) == ""
    )
    for texto, esperado in (
        ("Please try again in 7.66s.", 9.66),
        ("try again in 952ms", 5.0),
        ("try again in 1h2m3s", 3725.0),
        ("sem tempo", 62.0),
    ):
        assert backend.segundos_de_espera(limite(texto)) == pytest.approx(esperado)


def test_o_ajuste_chega_ao_processo_do_ciclo_e_o_413_atravessa_as_tentativas(tmp_path):
    """Num processo novo, só com as variáveis que o lançador passa: o RD-Agent carrega este backend, o
    drop_params está ligado e a parada do 413 não é engolida pelas novas tentativas do RD-Agent."""
    codigo = textwrap.dedent(f"""
        import time, litellm
        from rdagent.oai.llm_utils import APIBackend
        b = APIBackend()
        import backend_groq, rdagent.oai.backend.litellm as lite
        assert type(b).__name__ == "BackendDoCiclo" and litellm.drop_params is True and lite.completion is backend_groq.completar
        def original(*a, **k):
            import httpx
            raise litellm.RateLimitError(message={MSG_413!r}, llm_provider="groq", model="x",
                                         response=httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com/")))
        backend_groq._ORIGINAL = original
        time.sleep = lambda s: (_ for _ in ()).throw(AssertionError("não era para esperar"))
        b.build_messages_and_create_chat_completion(user_prompt="oi", system_prompt="s")
        print("NAO DEVIA CHEGAR AQUI")
    """)
    valores = dict(amb.ler_arquivo_env(amb.ENV_EXEMPLO), GROQ_API_KEY="de-mentira")
    limpo = {k: v for k, v in os.environ.items() if k not in LIMPAR and k != "PYTHONPATH"}
    env = ciclo.acrescimos_da_rodada(ciclo.ambiente_do_filho(valores, base=limpo), tmp_path)
    env.update(LITELLM_LOCAL_MODEL_COST_MAP="True", LOG_TRACE_PATH=str(tmp_path / "log"))
    r = subprocess.run(
        [sys.executable, "-c", codigo], capture_output=True, text=True, env=env, cwd=tmp_path, timeout=300
    )
    assert r.returncode == ciclo.SAIDA_413, r.stdout[-2000:] + r.stderr[-2000:]
    assert ciclo.MARCA_413 in r.stdout and "15084 tokens" in r.stdout and "NAO DEVIA" not in r.stdout
    assert (tmp_path / "parada_413.json").is_file() and (tmp_path / "chamadas.csv").is_file()


def test_o_lancador_encerra_a_rodada_ao_ver_a_marca_do_413(tmp_path):
    filho = f"import time\nprint('{ciclo.MARCA_413}: PARADA. Um pedido do ciclo tem 15084 tokens', flush=True)\ntime.sleep(60)\n"
    p = subprocess.Popen(
        [sys.executable, "-c", filho],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    codigo, _, motivo = ciclo.acompanhar(
        p, tmp_path / "saida.log", teto_usd=50.0, tempo_maximo_s=600, eco=io.StringIO()
    )
    assert codigo != 0 and motivo.startswith("PARADA.") and "15084" in motivo


# ---------- veredito da sonda ----------
def test_veredito_da_sonda():
    limites = sonda.ler_limites(
        {
            "X-Ratelimit-Limit-Requests": "1000",
            "X-Ratelimit-Limit-Tokens": "8000",
            "X-Ratelimit-Remaining-Requests": "995",
            "x-ratelimit-reset-tokens": "772ms",
        }
    )
    assert (limites["pedidos_por_dia"], limites["tokens_por_minuto"], limites["pedidos_restantes_hoje"]) == (
        1000,
        8000,
        995,
    )
    assert sonda.veredito(limites)[0] == sonda.SEM_MEDIDA
    assert sonda.veredito(limites, 9000, 30, 100000)[0] == "não cabe: um pedido do ciclo passa do limite por minuto"
    assert sonda.veredito(limites, 8000, 30, 100000)[0] == "cabe no plano grátis"  # 0,9 dia de pedidos
    frase, contas = sonda.veredito(limites, 6000, 100, 300000)
    assert frase == "cabe, mas os 30 ciclos levam cerca de 3 dias" and contas["dias"] == pytest.approx(3.0)
    frase, contas = sonda.veredito(limites, 6000, 30, 100000, tokens_por_dia=200000)  # o limite diário manda
    assert (
        frase == "cabe, mas os 30 ciclos levam cerca de 15 dias" and contas["dias_pelo_limite_diario_de_tokens"] == 15
    )
    assert sonda.veredito({"pedidos_por_dia": None, "tokens_por_minuto": None}, 6000)[0] == sonda.SEM_MEDIDA
    assert "Limits" in sonda.AVISO_DIARIO
    # o pedido de hipótese cresce a cada ciclo: 4.363 tokens no ciclo 2 e 751 a mais por ciclo passam de 8.000 no ciclo 7
    frase, contas = sonda.veredito(
        limites, 7146, 13, 47000, pedido_que_cresce=4363, medido_no_ciclo=2, crescimento_por_ciclo=751
    )
    assert frase == sonda.NAO_CABE and contas["pedido_que_cresce_passa_do_limite_no_ciclo"] == 7
    frase, contas = sonda.veredito(
        limites, 7146, 13, 47000, pedido_que_cresce=4363, medido_no_ciclo=2, crescimento_por_ciclo=100
    )
    assert frase == sonda.CABE and contas["pedido_que_cresce_passa_do_limite_no_ciclo"] == 39  # só depois dos 30 ciclos


def queda(status=503):
    import httpx
    import litellm

    resposta = httpx.Response(
        status, request=httpx.Request("POST", "https://integrate.api.nvidia.com/v1/chat/completions")
    )
    return litellm.ServiceUnavailableError(
        message="servico fora do ar", llm_provider="nvidia_nim", model="nvidia/x", response=resposta
    )


def test_provedor_fora_do_ar_espera_em_vez_de_derrubar_a_pesquisa(backend, tmp_path, monkeypatch):
    fila = [queda(), queda(502), SimpleNamespace(usage=None, _hidden_params={})]

    def original(*a, **k):
        item = fila.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(backend, "_ORIGINAL", original)
    dormidas = []
    backend.completar(model="nvidia_nim/nvidia/x", messages=[], _dormir=dormidas.append)
    assert dormidas == [60, 120] and fila == []
    assert [l["situacao"] for l in linhas(tmp_path)][:2] == ["espera_queda:ServiceUnavailableError"] * 2
    # sem fim: depois de QUEDAS_MAXIMAS esperas o erro sobe para o RD-Agent
    monkeypatch.setattr(backend, "_ORIGINAL", lambda *a, **k: (_ for _ in ()).throw(queda()))
    dormidas.clear()
    with pytest.raises(Exception, match="servico fora do ar"):
        backend.completar(model="nvidia_nim/nvidia/x", messages=[], _dormir=dormidas.append)
    assert len(dormidas) == backend.QUEDAS_MAXIMAS and max(dormidas) == 600
    assert not backend.fora_do_ar(ValueError("x")) and backend.fora_do_ar(queda(504))

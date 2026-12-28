# Testes do suporte à NVIDIA (EMENDA_NVIDIA.md): encaminhamento de embeddings com lotes, cache e ritmo, rota da
# chave, parada por chave recusada, ritmo de pedidos, ficha do modelo e leitura da sondagem. Nenhum teste usa
# a rede externa: a NVIDIA é imitada por funções locais.
import csv
import io
import json
import subprocess
import sys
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
import sondar_nvidia as sonda
from ritmo import Limitador
from test_ciclo import rodar
from test_groq import (  # noqa: F401 - `backend` é uma fixture
    SEM_PROXY,
    Relogio,
    backend,
    linhas,
    postar,
)

ENV_NVIDIA = AQUI.parent / "config" / "env.nvidia.exemplo"
MODELO = "nvidia/nemotron-3.5-embed-1b"


class NvidiaDeMentira:
    """Imita o endereço de embeddings da NVIDIA. `fila` traz respostas especiais (códigos HTTP) a dar antes."""

    def __init__(self, fila=()):
        self.pedidos, self.fila = [], list(fila)

    def __call__(self, pedido, timeout):
        corpo = json.loads(pedido.data)
        self.pedidos.append(dict(corpo, url=pedido.full_url, autorizacao=pedido.get_header("Authorization")))
        if self.fila:
            codigo, cabecalhos = self.fila.pop(0)
            raise urllib.error.HTTPError(pedido.full_url, codigo, "erro", cabecalhos, io.BytesIO(b"{}"))
        dados = [{"index": i, "embedding": [float(len(t)), 1.0, 2.0]} for i, t in enumerate(corpo["input"])]

        class Resposta(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        return Resposta(json.dumps({"data": dados[::-1]}).encode())  # fora de ordem, de propósito


def test_encaminhador_manda_lotes_pequenos_com_tipo_e_corte_fixos(tmp_path):
    nvidia, relogio = NvidiaDeMentira(), Relogio()
    limitador = Limitador(15, relogio=relogio, dormir=relogio.dormir)
    e = emb.Encaminhador(
        MODELO,
        "nvapi-de-mentira",
        cache=tmp_path / "c" / "vetores.sqlite",
        registro=tmp_path / "embeddings.csv",
        limitador=limitador,
        abrir=nvidia,
    )
    textos = [f"fator {i} " + "x" * i for i in range(20)] + ["fator 3 xxx", ""]  # um repetido e um vazio
    vetores = e.vetores(textos)
    assert [v[0] for v in vetores] == [float(len(t)) if t else 7.0 for t in textos]  # na ordem; "" vira "(vazio)"
    assert [len(p["input"]) for p in nvidia.pedidos] == [8, 8, 5]  # 21 textos distintos, lotes de até 8
    for p in nvidia.pedidos:
        assert (p["model"], p["input_type"], p["truncate"]) == (MODELO, "passage", "END")
        assert (
            p["url"] == "https://integrate.api.nvidia.com/v1/embeddings"
            and p["autorizacao"] == "Bearer nvapi-de-mentira"
        )
    assert e.contagem == {"pedidos": 3, "textos": 22, "do_cache": 0, "esperas_429": 0}
    # cache em disco: a segunda vez não pede nada, nem com outro encaminhador (outra rodada)
    assert e.vetores(textos[:5]) == vetores[:5] and len(nvidia.pedidos) == 3
    outro = emb.Encaminhador(MODELO, "nvapi-de-mentira", cache=tmp_path / "c" / "vetores.sqlite", abrir=nvidia)
    assert outro.vetores(textos) == vetores and len(nvidia.pedidos) == 3 and outro.contagem["do_cache"] == 22
    # outro modelo ou outro input_type não aproveita o cache
    emb.Encaminhador("nvidia/nv-embedqa-e5-v5", "k", cache=tmp_path / "c" / "vetores.sqlite", abrir=nvidia).vetores(
        ["fator 3 xxx"]
    )
    assert len(nvidia.pedidos) == 4
    registro = list(csv.DictReader(open(tmp_path / "embeddings.csv")))
    assert [l["situacao"] for l in registro] == ["ok", "ok", "ok", "so_cache"] and [
        l["textos"] for l in registro[:3]
    ] == ["8", "8", "5"]
    texto_dos_arquivos = (tmp_path / "embeddings.csv").read_text() + (
        tmp_path / "c" / "vetores.sqlite"
    ).read_bytes().decode("latin1")
    assert "nvapi-de-mentira" not in texto_dos_arquivos  # a chave não vai para arquivo nenhum


def test_encaminhador_segura_os_pedidos_por_minuto(tmp_path):
    nvidia, relogio = NvidiaDeMentira(), Relogio()
    e = emb.Encaminhador(
        MODELO, "k", lote=1, limitador=Limitador(15, relogio=relogio, dormir=relogio.dormir), abrir=nvidia
    )
    e.vetores([f"texto {i}" for i in range(16)])
    assert len(nvidia.pedidos) == 16 and relogio.dormidas == [60.0]  # o 16º pedido esperou a janela


def test_encaminhador_espera_no_429_e_para_na_chave_recusada(tmp_path):
    nvidia = NvidiaDeMentira(fila=[(429, {"Retry-After": "7"}), (429, {})])
    dormidas, paradas = [], []
    e = emb.Encaminhador(
        MODELO, "k", registro=tmp_path / "embeddings.csv", abrir=nvidia, dormir=dormidas.append, ao_parar=paradas.append
    )
    assert len(e.vetores(["a"])) == 1 and dormidas == [9.0, 62.0] and e.contagem["esperas_429"] == 2
    for codigo in (401, 402, 403):
        nvidia.fila.append((codigo, {}))
        with pytest.raises(emb.ParadaDeAutorizacao):
            e.vetores([f"novo {codigo}"])
    assert paradas == [401, 402, 403] and len(dormidas) == 2  # parou na hora, sem esperar
    nvidia.fila.extend([(500, {})] * (emb.QUEDAS_MAXIMAS + 1))  # fora do ar além das esperas: o erro sobe
    with pytest.raises(urllib.error.HTTPError):
        e.vetores(["outro erro"])
    assert paradas == [401, 402, 403] and dormidas[2:] == [30, 60, 120, 240]


def test_encaminhador_espera_a_nvidia_voltar(tmp_path):
    """O 502 de hoje (2026-12-06) derrubou a pesquisa: agora o encaminhador espera e repete."""
    nvidia = NvidiaDeMentira(fila=[(502, {}), (503, {})])
    dormidas = []
    e = emb.Encaminhador(MODELO, "k", registro=tmp_path / "embeddings.csv", abrir=nvidia, dormir=dormidas.append)
    assert len(e.vetores(["a", "b"])) == 2 and dormidas == [30, 60]
    sem_rede = [urllib.error.URLError("sem conexão"), TimeoutError()]

    def abrir(pedido, timeout):
        if sem_rede:
            raise sem_rede.pop(0)
        return nvidia(pedido, timeout)

    e.abrir = abrir
    assert len(e.vetores(["c"])) == 1 and dormidas == [30, 60, 30, 60]
    situacoes = [l["situacao"] for l in csv.DictReader(open(tmp_path / "embeddings.csv"))]
    assert situacoes[:2] == ["espera_queda_http_502", "espera_queda_http_503"] and "ok" in situacoes


def test_servidor_local_repassa_e_responde_no_mesmo_formato(tmp_path):
    nvidia, paradas = NvidiaDeMentira(), []
    e = emb.Encaminhador(MODELO, "k", abrir=nvidia, ao_parar=paradas.append, dormir=lambda s: None)
    servidor, base = emb.iniciar(encaminhador=e)
    try:
        r = postar(base, {"model": "rdciclo-nvidia/" + MODELO, "input": ["abc", "de"]})
        assert [d["embedding"] for d in r["data"]] == [[3.0, 1.0, 2.0], [2.0, 1.0, 2.0]]
        assert emb.conferir(base, dim=None, nome=MODELO) == (
            True,
            f"servidor local de embeddings respondeu em {base} ({MODELO}, 3 números)",
        )
        nvidia.fila.append((401, {}))
        with pytest.raises(urllib.error.HTTPError) as erro:
            postar(base, {"input": ["chave recusada"]})
        assert erro.value.code == 401 and paradas == [401]
        nvidia.fila.extend([(500, {})] * (emb.QUEDAS_MAXIMAS + 1))  # fora do ar além das esperas
        with pytest.raises(urllib.error.HTTPError) as erro:
            postar(base, {"input": ["falha da nvidia"]})
        assert erro.value.code == 502  # o RD-Agent tenta de novo
    finally:
        emb.parar(servidor)
    assert emb.modelo_da_nvidia("litellm_proxy/rdciclo-nvidia/" + MODELO) == MODELO
    assert emb.modelo_da_nvidia(emb.MODELO) is None and emb.modelo_da_nvidia("text-embedding-3-small") is None


def test_configuracao_da_nvidia_bate_com_o_plano_e_pede_a_chave_certa(tmp_path):
    base = amb.ler_arquivo_env(ENV_NVIDIA)
    assert amb.variaveis_que_faltam(base) == [] and ciclo.fora_do_plano(base) == []
    assert (
        base["CHAT_MODEL"] == "nvidia_nim/nvidia/nemotron-3-super-120b-a12b"
        and base["EMBEDDING_MODEL"] == emb.PREFIXO_NVIDIA + MODELO
    )
    assert amb.variaveis_da_chave(base) == ["NVIDIA_NIM_API_KEY"] and amb.parece_de_mentira(base["NVIDIA_NIM_API_KEY"])
    assert amb.estado_da_chave(base)[0] is False  # sem chave: recusa
    assert (
        amb.estado_da_chave(
            dict(base, GROQ_API_KEY="gsk_abcdefghij0123456789", OPENAI_API_KEY="sk-proj-abcdefghij0123")
        )[0]
        is False
    )
    assert amb.estado_da_chave(dict(base, RDCICLO_CHAVE_NO_PROXY="sim"))[0] is True
    assert amb.provedor_da_conversa(base) == "NVIDIA" and "repassa à NVIDIA" in amb.rota_dos_embeddings(base)
    assert (
        base["RDCICLO_TETO_PEDIDOS_MINUTO"],
        base["RDCICLO_TETO_EMBEDDINGS_MINUTO"],
        base["RDCICLO_TETO_TOKENS_MINUTO"],
    ) == ("20", "15", "0")
    assert int(base["RDCICLO_TETO_PEDIDOS_MINUTO"]) + int(base["RDCICLO_TETO_EMBEDDINGS_MINUTO"]) < 40
    env = ciclo.acrescimos_da_rodada(
        ciclo.ambiente_do_filho(dict(base, NVIDIA_NIM_API_KEY="de-mentira"), base={}), tmp_path, "http://127.0.0.1:1/v1"
    )
    assert (
        env["NVIDIA_NIM_API_BASE"] == "https://integrate.api.nvidia.com/v1"
        and env["NVIDIA_NIM_API_KEY"] == "de-mentira"
    )
    assert (env["RDCICLO_JANELA_TOKENS"], env["RDCICLO_SAIDA_TOKENS"]) == ("262144", "16384")
    assert (
        env["RDCICLO_TETO_PEDIDOS_MINUTO"] == "20"
        and env["RDCICLO_MODO_JSON"] == "sim"
        and env["LITELLM_PROXY_API_BASE"].startswith("http://127.0.0.1")
    )
    e = ciclo.encaminhador_da_nvidia(base, tmp_path / "raiz", tmp_path)
    assert (e.modelo, e.input_type, e.truncate, e.lote, e.limitador.teto) == (MODELO, "passage", "END", 8, 15)
    assert e.cache == tmp_path / "raiz" / "cache_embeddings" / "nvidia__nemotron-3.5-embed-1b.sqlite"
    assert ciclo.encaminhador_da_nvidia(amb.ler_arquivo_env(amb.ENV_EXEMPLO), tmp_path, tmp_path) is None
    pedidos = []

    class Resposta(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(pedido, timeout):
        pedidos.append(pedido.full_url)
        return Resposta(json.dumps({"data": [{"id": "nvidia/nemotron-3-super-120b-a12b"}, {"id": MODELO}]}).encode())

    assert amb.lista_de_modelos_responde(dict(base, NVIDIA_NIM_API_KEY="k"), abrir)[0] is True
    assert pedidos == ["https://integrate.api.nvidia.com/v1/models"]


def test_simulacao_com_a_nvidia(tmp_path):
    from falso import provedor_falso

    prov = provedor_falso(tmp_path / "prov")
    texto = ENV_NVIDIA.read_text().replace("RDCICLO_PROVEDOR=~/.qlib/qlib_data/us_pit_2019", f"RDCICLO_PROVEDOR={prov}")
    env = tmp_path / "nvidia.env"
    env.write_text(texto.replace("RDCICLO_RAIZ=~/.rdagent/rdagent_ciclo", f"RDCICLO_RAIZ={tmp_path / 'raiz'}"))
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--simular")
    assert codigo == 0, saida
    for trecho in (
        "Provedor do modelo: NVIDIA",
        "Modelo: nvidia_nim/nvidia/nemotron-3-super-120b-a12b",
        "repassa à NVIDIA",
        "falta a chave",
    ):
        assert trecho in saida, (trecho, saida)
    codigo, saida = rodar("--ciclos", 2, "--env", env)  # de verdade, sem chave: recusa
    assert codigo == ciclo.SAIDA_CHAVE and "NVIDIA_NIM_API_KEY" in saida and not (tmp_path / "raiz").exists()


def test_chave_recusada_na_conversa_para_a_rodada(backend, tmp_path, monkeypatch, capsys):
    import httpx
    import litellm

    resposta = httpx.Response(
        401, request=httpx.Request("POST", "https://integrate.api.nvidia.com/v1/chat/completions")
    )
    erros = [
        litellm.AuthenticationError(
            message="Unauthorized conta-inventada", llm_provider="nvidia_nim", model="x", response=resposta
        ),
        litellm.APIError(status_code=402, message="Your credits have expired", llm_provider="nvidia_nim", model="x"),
    ]
    for erro, codigo in zip(erros, (401, 402)):
        monkeypatch.setattr(backend, "_ORIGINAL", lambda *a, _e=erro, **k: (_ for _ in ()).throw(_e))
        with pytest.raises(SystemExit) as parada:
            backend.completar(model="nvidia_nim/openai/gpt-oss-120b", messages=[{"role": "user", "content": "x"}])
        saida = capsys.readouterr().out
        assert parada.value.code == backend.SAIDA_AUTORIZACAO == ciclo.SAIDA_AUTORIZACAO
        assert saida.startswith(backend.MARCA_AUTORIZACAO) and backend.MARCA_AUTORIZACAO == ciclo.MARCA_AUTORIZACAO
        assert f"HTTP {codigo}" in saida and "conta-inventada" not in saida
        assert linhas(tmp_path)[-1]["situacao"] == f"sem_autorizacao_{codigo}"
        assert json.loads((tmp_path / backend.ARQUIVO_AUTORIZACAO).read_text())["http"] == codigo
    assert backend.falta_autorizacao(ValueError("outra coisa")) is None
    filho = f"import time\nprint('{ciclo.MARCA_AUTORIZACAO}: PARADA. O fornecedor do modelo respondeu HTTP 401', flush=True)\ntime.sleep(60)\n"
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
    assert codigo != 0 and "HTTP 401" in motivo


def test_ritmo_de_pedidos_de_conversa_e_ficha_do_modelo(backend, monkeypatch):
    relogio = Relogio()
    monkeypatch.setattr(backend, "LIMITADOR", backend.Limitador(0))  # sem ritmo por tokens, como na NVIDIA
    monkeypatch.setattr(backend, "LIMITADOR_PEDIDOS", backend.Limitador(20, relogio=relogio, dormir=relogio.dormir))
    envios = []

    def original(*a, **k):
        envios.append(relogio.agora)
        relogio.agora += 1
        return SimpleNamespace(usage=SimpleNamespace(prompt_tokens=9000, completion_tokens=3000), _hidden_params={})

    monkeypatch.setattr(backend, "_ORIGINAL", original)
    for _ in range(21):
        backend.completar(model="nvidia_nim/openai/gpt-oss-120b", messages=[{"role": "user", "content": "x"}])
    assert len(envios) == 21 and relogio.dormidas == [40.0]  # 20 em 20 s; o 21º espera o primeiro sair
    import litellm

    modelo = "nvidia_nim/openai/gpt-oss-120b"
    assert backend.copiar_ficha_para_a_nvidia("groq/openai/gpt-oss-120b") is None
    conservadora = backend.copiar_ficha_para_a_nvidia("nvidia_nim/nvidia/outro", janela=32768, saida=8192)
    assert (
        backend._lite.input_token_limit(litellm.get_model_info("nvidia_nim/nvidia/outro"), fallback=1) == 32768 - 8192
    )
    assert conservadora["supports_response_schema"] is True
    origem = litellm.model_cost[backend.FICHA_DE_ORIGEM]
    ficha = backend.copiar_ficha_para_a_nvidia(modelo, modo_json=True)
    assert (ficha["max_input_tokens"], ficha["max_output_tokens"]) == (
        origem["max_input_tokens"],
        origem["max_output_tokens"],
    ) and ficha["input_cost_per_token"] == 0
    assert (
        litellm.supports_response_schema(model=modelo)
        is True
        == litellm.supports_response_schema(model="groq/openai/gpt-oss-120b")
    )
    assert backend._lite.input_token_limit(litellm.get_model_info(modelo), fallback=1) == int(
        origem["max_input_tokens"]
    ) - int(origem["max_output_tokens"])  # a mesma janela do Groq
    backend.copiar_ficha_para_a_nvidia(modelo, modo_json=False)
    assert litellm.supports_response_schema(model=modelo) is False


def test_progresso_por_ciclo(tmp_path):
    import progresso

    with open(tmp_path / "chamadas.csv", "w", newline="") as f:
        e = csv.DictWriter(
            f, fieldnames=["hora", "tipo", "tokens_entrada", "tokens_saida", "situacao", "espera_s", "ritmo_s"]
        )
        e.writeheader()
        e.writerows(
            [
                {
                    "hora": "10:00",
                    "tipo": "Loop_0.direct_exp_gen",
                    "tokens_entrada": 2000,
                    "tokens_saida": 300,
                    "situacao": "ok",
                },
                {
                    "hora": "10:01",
                    "tipo": "Loop_0.coding.evo_loop_0",
                    "tokens_entrada": 2500,
                    "situacao": "espera_429",
                    "espera_s": 9,
                },
                {
                    "hora": "10:02",
                    "tipo": "Loop_0.coding.evo_loop_0",
                    "tokens_entrada": 2500,
                    "tokens_saida": 400,
                    "situacao": "ok",
                    "ritmo_s": 3,
                },
                {
                    "hora": "10:05",
                    "tipo": "Loop_1.direct_exp_gen",
                    "tokens_entrada": 5000,
                    "tokens_saida": 500,
                    "situacao": "ok",
                },
            ]
        )
    ciclos = [
        {
            "loop": 0,
            "last_step": "record",
            "tasks": ["a", "b"],
            "coder_accepted": [True, False],
            "coder_rounds": 2,
            "metrics": {"IC": 0.1},
            "pruning": [{"column": "a", "reason": None}, {"column": "b", "reason": "fraco"}],
            "seconds": {"coding": 90, "running": 30},
        },
        {"loop": 1, "last_step": "coding", "tasks": ["c"]},
    ]  # ainda em andamento: não entra
    (linha,) = progresso.linhas_de_progresso(ciclos, progresso.chamadas_por_ciclo(tmp_path / "chamadas.csv"))
    assert (
        linha["ciclo"],
        linha["pedidos"],
        linha["tokens_entrada"],
        linha["tokens_saida"],
        linha["maior_pedido_tokens"],
    ) == (1, 2, 4500, 700, 2500)
    assert (linha["esperas_429"], linha["segundos_de_espera"], linha["minutos"]) == (1, "12", "2.0")
    assert (
        linha["fatores_propostos"],
        linha["fatores_aceitos_pelo_avaliador"],
        linha["fatores_que_passaram_pela_poda"],
        linha["chegou_a_simulacao"],
    ) == (2, 1, 1, "sim")
    assert "IC" not in linha and not any("ic" == k for k in linha)  # nenhuma métrica de resultado no progresso


def test_leitura_da_sondagem():
    assert sonda.classificar(200) == (True, "a NVIDIA aceitou a chave")
    assert sonda.classificar(None)[1] == sonda.SEM_REDE
    assert sonda.classificar(403, "request blocked: no rule allows host")[1] == sonda.SEM_SEGREDO
    assert sonda.classificar(401, '{"detail": "Unauthorized"}')[1] == sonda.SEM_CHAVE
    assert sonda.classificar(402)[1] == sonda.SEM_CREDITO == sonda.classificar(403, "Forbidden")[1]
    assert sonda.classificar(410, "end of life")[1] == sonda.SEM_MODELO == sonda.classificar(404)[1]
    assert sonda.classificar(429)[1] == sonda.LIMITE and sonda.classificar(500)[0] is False
    # a regra da emenda: testa na ordem e para no primeiro que passa
    assert (
        sonda.CONVERSA[0] == "nvidia/nemotron-3-super-120b-a12b"
        and sonda.CANDIDATOS[0] == "nvidia/nemotron-3.5-embed-1b"
    )
    testados = []
    escolhido, registros = sonda.primeiro_que_passa(
        ("a", "b", "c"), lambda m: testados.append(m) or {"modelo": m, "passou": m == "b"}
    )
    assert escolhido == "b" and testados == ["a", "b"] and len(registros) == 2  # "c" nem é chamado
    assert sonda.primeiro_que_passa(("a",), lambda m: {"passou": False})[0] is None
    assert (
        sonda.json_valido(' {"name": "x"} ')
        and not sonda.json_valido('Thinking... {"name": "x"}')
        and not sonda.json_valido("")
    )
    assert sonda.python_que_compila("Here:\n```python\ndef f(df):\n    return df\n```\nDone.")
    assert not sonda.python_que_compila("```python\ndef f(df:\n    return\n```") and not sonda.python_que_compila(
        "no code here"
    )
    assert sonda.so_limites(
        {"X-RateLimit-Limit": "40", "Retry-After": "3", "Set-Cookie": "segredo", "NVCF-ReqId": "id"}
    ) == {"x-ratelimit-limit": "40", "retry-after": "3"}


def test_encaminhador_corta_o_texto_que_a_nvidia_recusa(tmp_path):
    """2026-12-07: a NVIDIA respondeu 422 ao código de um fator, sempre o mesmo pedido, e a pesquisa parou."""
    nvidia = NvidiaDeMentira()
    tamanhos = []

    def abrir(pedido, timeout):
        textos = json.loads(pedido.data)["input"]
        tamanhos.append(max(len(t) for t in textos))
        if max(len(t) for t in textos) > 1000:
            corpo = io.BytesIO(b'{"detail": "input too long"}')
            raise urllib.error.HTTPError(pedido.full_url, 422, "erro", {}, corpo)
        return nvidia(pedido, timeout)

    dormidas = []
    e = emb.Encaminhador(
        MODELO, "k", registro=tmp_path / "e.csv", cache=tmp_path / "c.sqlite", abrir=abrir, dormir=dormidas.append
    )
    longo = "x" * 3000
    (vetor,) = e.vetores([longo])
    assert tamanhos == [3000, 1500, 750] and dormidas == []  # cortou duas vezes, sem esperar
    assert e.vetores([longo]) == [vetor] and len(tamanhos) == 3  # guardado com o texto original
    linhas_csv = list(csv.DictReader(open(tmp_path / "e.csv")))
    assert [l["situacao"] for l in linhas_csv[:2]] == ["corte_http_422"] * 2
    assert linhas_csv[0]["aviso"] == '{"detail": "input too long"}'
    # um texto curto que a NVIDIA recusa: não há o que cortar, o erro sobe e o motivo fica no registro
    with pytest.raises(urllib.error.HTTPError):
        e.abrir = lambda p, timeout: (_ for _ in ()).throw(
            urllib.error.HTTPError(p.full_url, 422, "erro", {}, io.BytesIO(b'{"detail": "bad"}'))
        )
        e.vetores(["curto"])
    assert list(csv.DictReader(open(tmp_path / "e.csv")))[-1]["aviso"] == '{"detail": "bad"}'

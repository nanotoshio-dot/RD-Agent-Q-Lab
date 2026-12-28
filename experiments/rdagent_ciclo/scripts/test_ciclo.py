# Testes do lançador: recusa sem chave, recusa com provedor ruim, recusa número de ciclos fora do plano,
# simulação mostra o comando esperado, teto de custo. Nenhum teste chama modelo de linguagem.
import io
import os
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import ambiente as amb
import ciclo
from falso import provedor_falso

SH = AQUI / "rodar_ciclo.sh"
# Desde a emenda de 2026-12-04 o exemplo traz o Groq. Estes valores refazem a alternativa da OpenAI,
# para os testes que tratam dela.
OPENAI = {"CHAT_MODEL": "gpt-4o", "EMBEDDING_MODEL": "text-embedding-3-small", "OPENAI_API_KEY": "sk-COLOQUE-A-CHAVE"}


def exemplo_openai():
    return dict(amb.ler_arquivo_env(amb.ENV_EXEMPLO), **OPENAI)


LIMPAR = set(amb.OBRIGATORIAS) | set(amb.CHAVE_POR_PREFIXO.values()) | set(amb.OPCIONAIS) | {"RDCICLO_CHAVE_NO_PROXY"}


def preparar(tmp, chave=None, extra=""):
    """Um provedor falso bom, uma pasta de rodadas vazia e um arquivo de configuração que aponta para eles."""
    prov = provedor_falso(tmp / "prov")
    texto = amb.ENV_EXEMPLO.read_text().replace(
        "RDCICLO_PROVEDOR=~/.qlib/qlib_data/us_pit_2019", f"RDCICLO_PROVEDOR={prov}"
    )
    texto = texto.replace("RDCICLO_RAIZ=~/.rdagent/rdagent_ciclo", f"RDCICLO_RAIZ={tmp / 'raiz'}")
    if chave:
        texto = texto.replace("GROQ_API_KEY=gsk-COLOQUE-A-CHAVE", f"GROQ_API_KEY={chave}")
    env = tmp / "teste.env"
    env.write_text(texto + extra)
    return prov, env


def rodar(*args):
    limpo = {k: v for k, v in os.environ.items() if k not in LIMPAR}
    limpo["RDCICLO_PYTHON"] = sys.executable
    r = subprocess.run(["bash", str(SH), *map(str, args)], capture_output=True, text=True, env=limpo, timeout=300)
    return r.returncode, r.stdout + r.stderr


def test_recusa_sem_chave(tmp_path):
    _, env = preparar(tmp_path)
    codigo, saida = rodar("--ciclos", 2, "--env", env)
    assert codigo == ciclo.SAIDA_CHAVE, saida
    assert "RECUSADO" in saida and "falta a chave" in saida
    assert not (tmp_path / "raiz").exists()  # nada foi iniciado nem escrito


def test_recusa_provedor_com_dados_depois_do_corte(tmp_path):
    prov, env = preparar(tmp_path, chave="sk-teste-0123456789")
    with open(prov / "calendars" / "day.txt", "a") as f:
        f.write("2020-01-02\n")
    codigo, saida = rodar("--ciclos", 2, "--env", env)
    assert codigo == ciclo.SAIDA_PROVEDOR, saida
    assert "RECUSADO" in saida and "depois do corte" in saida
    assert not (tmp_path / "raiz").exists()
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--simular")  # a simulação também confere o provedor
    assert codigo == ciclo.SAIDA_PROVEDOR, saida


def test_recusa_provedor_que_nao_existe_ou_com_serie_alheia(tmp_path):
    prov, env = preparar(tmp_path, chave="sk-teste-0123456789")
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--provedor", tmp_path / "nada")
    assert codigo == ciclo.SAIDA_PROVEDOR and "não existe" in saida, saida
    with open(prov / "instruments" / "all.txt", "a") as f:
        f.write("BBT\t2019-12-02\t2019-12-05\n")  # a BB&T saiu do índice em 2019-12
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--simular")
    assert codigo == ciclo.SAIDA_PROVEDOR and "BBT aparece" in saida, saida


def test_recusa_numero_de_ciclos_fora_do_plano(tmp_path):
    _, env = preparar(tmp_path)
    for n in (1, 3, 29, 31, 100):
        codigo, saida = rodar("--ciclos", n, "--env", env, "--simular")
        assert codigo == ciclo.SAIDA_NUMERO and "RECUSADO" in saida, (n, saida)
    codigo, saida = rodar("--ciclos", 0, "--env", env, "--simular", "--forcar")
    assert codigo == ciclo.SAIDA_NUMERO, saida
    codigo, saida = rodar("--ciclos", 5, "--env", env, "--simular", "--forcar")
    assert codigo == 0 and "--loop-n 5" in saida, saida


def test_recusa_periodos_fora_do_plano(tmp_path):
    _, env = preparar(tmp_path, extra="\nRDCICLO_TESTE_FIM=2019-12-27\n")
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--simular")
    assert codigo == ciclo.SAIDA_CONFIG and "períodos" in saida, saida
    codigo, saida = rodar("--ciclos", 2, "--env", env, "--simular", "--forcar")
    assert codigo == 0 and "--test-end 2019-12-27" in saida, saida


def test_simulacao_mostra_o_comando_esperado(tmp_path):
    prov, env = preparar(tmp_path)
    for n in (2, 30):
        codigo, saida = rodar("--ciclos", n, "--env", env, "--simular")
        assert codigo == 0, saida
        esperado = (
            f"{sys.executable} {AQUI / 'lancador_spy.py'} --market us-sp500 --provider-uri {prov} "
            "--train-start 2008-12-29 --train-end 2015-12-31 --valid-start 2016-01-01 --valid-end 2017-12-31 "
            f"--test-start 2018-01-01 --test-end 2019-12-30 --root {tmp_path / 'raiz' / 'mercados'} "
            f"--loop-n {n} --model-env local --execute"
        )
        assert esperado in saida, saida
        assert f"-m rdagent.app.qlib_rd_loop.quant --loop_n {n}" in saida
        assert "SIMULAÇÃO" in saida and "falta a chave" in saida and "QLIB_QUANT_ACTION_SELECTION=factor" in saida
        assert f"{AQUI / 'checar.py'}" in saida
    assert not (tmp_path / "raiz").exists()


def test_estado_da_chave():
    base = exemplo_openai()
    assert amb.estado_da_chave(base)[0] is False and "falta a chave" in amb.estado_da_chave(base)[1]
    assert amb.estado_da_chave(dict(base, OPENAI_API_KEY=""))[0] is False
    assert amb.estado_da_chave(dict(base, OPENAI_API_KEY="sk-proj-abcdefghij0123456789"))[0] is True
    assert amb.estado_da_chave(dict(base, RDCICLO_CHAVE_NO_PROXY="sim"))[0] is True  # o proxy põe a chave
    assert amb.estado_da_chave(dict(base, RDCICLO_CHAVE_NO_PROXY="sim", OPENAI_API_KEY=""))[0] is False
    outro = dict(base, CHAT_MODEL="anthropic/claude-x", OPENAI_API_KEY="sk-proj-abcdefghij0123456789")
    assert amb.variaveis_da_chave(outro) == ["ANTHROPIC_API_KEY", "OPENAI_API_KEY"]
    assert amb.estado_da_chave(outro)[0] is False and "ANTHROPIC_API_KEY" in amb.estado_da_chave(outro)[1]


def test_modelo_local_do_ollama_nao_pede_chave():
    base = exemplo_openai()
    local = dict(
        base,
        CHAT_MODEL="ollama_chat/qwen2.5-coder:7b-8k",
        EMBEDDING_MODEL="ollama/nomic-embed-text",
        OLLAMA_API_BASE="http://localhost:11434",
    )
    assert amb.variaveis_da_chave(local) == []
    assert amb.estado_da_chave(local) == (True, "modelo local (Ollama): não precisa de chave")
    assert amb.lista_de_modelos_responde(local, abrir=None)[0] is True  # não consulta a rede
    env = ciclo.ambiente_do_filho(local, base={})
    assert env["OLLAMA_API_BASE"] == "http://localhost:11434" and env["CHAT_MODEL"].startswith("ollama_chat/")
    misto = dict(local, EMBEDDING_MODEL="text-embedding-3-small")  # embeddings na OpenAI: pede a chave
    assert amb.estado_da_chave(misto)[0] is False
    texto = amb.ENV_EXEMPLO.read_text()  # a alternativa está no exemplo, comentada
    for linha in (
        "# CHAT_MODEL=ollama_chat/qwen2.5-coder:7b-8k",
        "# EMBEDDING_MODEL=ollama/nomic-embed-text",
        "# OLLAMA_API_BASE=http://localhost:11434",
        "# CHAT_MODEL=gpt-4o",
        "# EMBEDDING_MODEL=text-embedding-3-small",
    ):
        assert linha in texto
    assert amb.ler_arquivo_env(amb.ENV_EXEMPLO)["CHAT_MODEL"] == "groq/openai/gpt-oss-120b"  # o padrão é a API do Groq


def test_exemplo_nao_tem_segredo_e_bate_com_o_plano():
    base = amb.ler_arquivo_env(amb.ENV_EXEMPLO)
    assert amb.variaveis_que_faltam(base) == []
    assert amb.parece_de_mentira(base["GROQ_API_KEY"]) and "OPENAI_API_KEY" not in base
    assert ciclo.fora_do_plano(base) == []
    assert int(base["RDCICLO_CICLOS"]) == amb.plano()["ciclo"]["ciclos"] == 30
    assert float(base["RDCICLO_TETO_USD"]) == amb.plano()["orcamento"]["limite_no_provedor_usd"] == 50
    assert base["BACKEND"] == "backend_groq.BackendDoCiclo" and base["RDCICLO_AMBIENTE"] == "local"


def test_o_filho_recebe_so_fatores():
    env = ciclo.ambiente_do_filho(
        dict(CHAT_MODEL="gpt-4o", QLIB_QUANT_ACTION_SELECTION="bandit", RDCICLO_TETO_USD="50"), base={}
    )
    assert env == {"CHAT_MODEL": "gpt-4o", "QLIB_QUANT_ACTION_SELECTION": "factor"}


def test_teto_de_custo_encerra_a_rodada(tmp_path):
    codigo_filho = (
        "import time\n"
        "for c in (1.5, 20.25, 60.0, 61.0):\n"
        "    print(f'x | Current Cost: $0.1; Accumulated Cost: ${c:.10f}; finish_reason=stop', flush=True)\n"
        "    time.sleep(0.2)\n"
        "time.sleep(60)\n"
    )
    p = subprocess.Popen(
        [sys.executable, "-c", codigo_filho],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    codigo, custo, motivo = ciclo.acompanhar(
        p, tmp_path / "saida.log", teto_usd=50.0, tempo_maximo_s=600, eco=io.StringIO()
    )
    assert custo == 60.0 and "passou do teto" in motivo and codigo != 0
    assert "Accumulated Cost: $60" in (tmp_path / "saida.log").read_text()
    p = subprocess.Popen(
        [sys.executable, "-c", "print('Accumulated Cost: $3.20')"],
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    assert ciclo.acompanhar(p, tmp_path / "b.log", 50.0, 600, eco=io.StringIO()) == (0, 3.2, None)


def test_guarda_de_memoria_encerra_a_rodada_mesmo_sem_saida(tmp_path, monkeypatch):
    p = subprocess.Popen(
        [sys.executable, "-c", "import time\ntime.sleep(60)\n"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    monkeypatch.setattr(ciclo, "INTERVALO_MEMORIA", 0.05)
    chamadas = []

    def memoria():
        chamadas.append(1)
        return None if len(chamadas) < 2 else "a pesquisa parou por falta de memória: memória livre baixa"

    codigo, custo, motivo = ciclo.acompanhar(
        p, tmp_path / "saida.log", teto_usd=50.0, tempo_maximo_s=600, eco=io.StringIO(), memoria=memoria
    )
    assert codigo != 0 and custo == 0.0 and "falta de memória" in motivo
    assert len(chamadas) >= 2


def test_consulta_da_chave_nao_chama_modelo():
    pedidos = []

    class Resposta(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(pedido, timeout):
        pedidos.append(pedido.full_url)
        return Resposta(b'{"data": [{"id": "gpt-4o"}, {"id": "text-embedding-3-small"}]}')

    base = dict(exemplo_openai(), OPENAI_API_KEY="sk-teste")
    assert amb.lista_de_modelos_responde(base, abrir)[0] is True
    assert pedidos == ["https://api.openai.com/v1/models"]  # só a lista de modelos
    assert amb.lista_de_modelos_responde(dict(base, CHAT_MODEL="modelo-que-nao-existe"), abrir)[0] is False

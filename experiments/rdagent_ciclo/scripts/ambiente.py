# Configuração da rodada: lê o arquivo de ambiente e diz se a chave do modelo de linguagem está presente.
# Não faz chamada a modelo. Só a função lista_de_modelos_responde fala com a rede, e só quando chamada.
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
EXP = AQUI.parent
ENV_EXEMPLO = EXP / "config" / "env.exemplo"
ENV_LOCAL = EXP / "config" / ".env"
PLANO = EXP / "plano.json"
# O modelo de embeddings servido pelo próprio lançador (scripts/embeddings_locais.py): não pede chave.
EMBEDDINGS_LOCAIS = "litellm_proxy/rdciclo-hash-1024-v1"
# Com este prefixo, o servidor do lançador repassa os textos a um modelo de embeddings da NVIDIA (EMENDA_NVIDIA.md).
EMBEDDINGS_NVIDIA = "litellm_proxy/rdciclo-nvidia/"

OBRIGATORIAS = (
    "BACKEND",
    "CHAT_MODEL",
    "EMBEDDING_MODEL",
    "RDCICLO_PROVEDOR",
    "RDCICLO_MERCADO",
    "RDCICLO_TREINO_INICIO",
    "RDCICLO_TREINO_FIM",
    "RDCICLO_VALIDACAO_INICIO",
    "RDCICLO_VALIDACAO_FIM",
    "RDCICLO_TESTE_INICIO",
    "RDCICLO_TESTE_FIM",
    "RDCICLO_CICLOS",
    "QLIB_QUANT_ACTION_SELECTION",
    "RDCICLO_AMBIENTE",
    "RDCICLO_RAIZ",
    "RDCICLO_TETO_USD",
    "MAX_RETRY",
    "RETRY_WAIT_SECONDS",
    "FACTOR_CoSTEER_FILE_BASED_EXECUTION_TIMEOUT",
    "RDCICLO_TEMPO_MAXIMO_S",
)
# Outras variáveis da configuração que seguem para o RD-Agent quando definidas.
OPCIONAIS = (
    "OPENAI_API_KEY",
    "OPENAI_API_BASE",
    "GROQ_API_BASE",
    "OLLAMA_API_BASE",
    "CHAT_TOKEN_LIMIT",
    "CHAT_STREAM",
    "RDCICLO_ESPERAS_429",
    "RDCICLO_ESPERA_MAXIMA_S",
    "RDCICLO_TETO_TOKENS_MINUTO",
    "RDCICLO_ESPERA_MAXIMA_DIARIA_S",
    "NVIDIA_NIM_API_BASE",
    "RDCICLO_TETO_PEDIDOS_MINUTO",
    "RDCICLO_TETO_EMBEDDINGS_MINUTO",
    "RDCICLO_MODO_JSON",
    "CHAT_MAX_TOKENS",
    "RDCICLO_JANELA_TOKENS",
    "RDCICLO_SAIDA_TOKENS",
    "RDCICLO_EMB_INPUT_TYPE",
    "RDCICLO_EMB_TRUNCATE",
    "RDCICLO_ESPERAR_LIMITE_DIARIO",
)
# Prefixo do modelo no LiteLLM -> variável da chave. Sem prefixo conhecido: OpenAI.
CHAVE_POR_PREFIXO = {
    "groq": "GROQ_API_KEY",
    "nvidia_nim": "NVIDIA_NIM_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "azure": "AZURE_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "litellm_proxy": "LITELLM_PROXY_API_KEY",
}
# Provedores cuja chave se confere com a consulta gratuita à lista de modelos:
# variável da chave -> (nome, variável do endereço, endereço padrão, prefixo que o LiteLLM põe no nome do modelo).
LISTA_DE_MODELOS = {
    "OPENAI_API_KEY": ("OpenAI", "OPENAI_API_BASE", "https://api.openai.com/v1", ""),
    "GROQ_API_KEY": ("Groq", "GROQ_API_BASE", "https://api.groq.com/openai/v1", "groq/"),
    "NVIDIA_NIM_API_KEY": ("NVIDIA", "NVIDIA_NIM_API_BASE", "https://integrate.api.nvidia.com/v1", "nvidia_nim/"),
}
# Modelos servidos no próprio computador (Ollama): não pedem chave.
SEM_CHAVE = ("ollama", "ollama_chat")
DE_MENTIRA = ("coloque", "dummy", "sk-your", "sk-chat-key", "exemplo", "changeme")


def ler_arquivo_env(caminho):
    """Linhas NOME=valor; ignora comentários e linhas vazias; tira aspas em volta do valor."""
    valores = {}
    for linha in Path(caminho).read_text().split("\n"):
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "'\"":
            valor = valor[1:-1]
        valores[nome.strip()] = valor
    return valores


def arquivo_env(escolhido=None):
    """O arquivo pedido; senão config/.env quando existe; senão o exemplo."""
    if escolhido:
        return Path(escolhido)
    return ENV_LOCAL if ENV_LOCAL.is_file() else ENV_EXEMPLO


def carregar(escolhido=None, processo=None):
    """Valores do arquivo, cobertos pelas variáveis do processo (como faz o lançador do RD-Agent)."""
    processo = os.environ if processo is None else processo
    arquivo = arquivo_env(escolhido)
    if not arquivo.is_file():
        raise SystemExit(f"Não achei o arquivo de configuração {arquivo}.")
    valores = ler_arquivo_env(arquivo)
    nomes = (
        set(valores) | set(OBRIGATORIAS) | set(CHAVE_POR_PREFIXO.values()) | set(OPCIONAIS) | {"RDCICLO_CHAVE_NO_PROXY"}
    )
    for nome in nomes:
        if processo.get(nome):
            valores[nome] = processo[nome]
    return valores, arquivo


def variaveis_que_faltam(valores):
    return [nome for nome in OBRIGATORIAS if not str(valores.get(nome, "")).strip()]


def variaveis_da_chave(valores):
    nomes = []
    for modelo in (valores.get("CHAT_MODEL", ""), valores.get("EMBEDDING_MODEL", "")):
        prefixo = modelo.split("/", 1)[0] if "/" in modelo else ""
        if prefixo in SEM_CHAVE or modelo == EMBEDDINGS_LOCAIS:
            continue
        nome = (
            "NVIDIA_NIM_API_KEY"
            if modelo.startswith(EMBEDDINGS_NVIDIA)
            else CHAVE_POR_PREFIXO.get(prefixo, "OPENAI_API_KEY")
        )
        if nome not in nomes:
            nomes.append(nome)
    return nomes


def parece_de_mentira(valor):
    v = valor.strip().lower()
    return not v or any(marca in v for marca in DE_MENTIRA)


def estado_da_chave(valores):
    """(tem chave, frase). Com RDCICLO_CHAVE_NO_PROXY=sim o valor de mentira é aceito: o proxy põe a chave."""
    if not variaveis_da_chave(valores):
        return True, "modelo local (Ollama): não precisa de chave"
    # Sem troca escondida de provedor: a chave pedida é sempre a do provedor escrito em CHAT_MODEL e
    # EMBEDDING_MODEL. Ter a chave de outro provedor no ambiente não libera a rodada.
    pelo_proxy = valores.get("RDCICLO_CHAVE_NO_PROXY", "").strip().lower() in ("sim", "s", "1", "true", "yes")
    faltam = [nome for nome in variaveis_da_chave(valores) if parece_de_mentira(valores.get(nome, ""))]
    if pelo_proxy:
        vazias = [nome for nome in variaveis_da_chave(valores) if not valores.get(nome, "").strip()]
        if vazias:
            return False, f"falta a chave: {', '.join(vazias)} precisa de um valor de mentira para o proxy substituir"
        return True, "chave declarada no proxy do ambiente (RDCICLO_CHAVE_NO_PROXY=sim)"
    if faltam:
        return False, f"falta a chave: {', '.join(faltam)} está vazia ou com o valor de exemplo"
    return True, "chave presente no ambiente local"


def provedor_da_conversa(valores):
    """Nome do provedor do modelo de conversa, para as mensagens."""
    modelo = valores.get("CHAT_MODEL", "")
    prefixo = modelo.split("/", 1)[0] if "/" in modelo else ""
    if prefixo in SEM_CHAVE:
        return "Ollama (local)"
    return LISTA_DE_MODELOS.get(CHAVE_POR_PREFIXO.get(prefixo, "OPENAI_API_KEY"), (prefixo or "OpenAI",))[0]


def rota_dos_embeddings(valores):
    """Frase curta sobre para onde vão os embeddings; vai para comando.txt e resumo.txt."""
    modelo = valores.get("EMBEDDING_MODEL", "")
    if modelo == EMBEDDINGS_LOCAIS:
        return f"{modelo}: servidor local em 127.0.0.1, ligado pelo lançador (semelhança de escrita, não de sentido)"
    if modelo.startswith(EMBEDDINGS_NVIDIA):
        return (
            f"{modelo}: servidor local em 127.0.0.1, ligado pelo lançador, que repassa à NVIDIA "
            f"({modelo[len(EMBEDDINGS_NVIDIA):]}, input_type=passage, truncate=END, com cache em disco)"
        )
    return f"{modelo}: pelo provedor do próprio modelo"


def lista_de_modelos_responde(valores, abrir=urllib.request.urlopen):
    """Consulta gratuita à lista de modelos do provedor (OpenAI ou Groq): confere a chave sem chamar modelo nenhum.

    Devolve (ok, frase). Para outros provedores não confere e devolve ok.
    """
    nomes_das_chaves = variaveis_da_chave(valores)
    if len(nomes_das_chaves) != 1 or nomes_das_chaves[0] not in LISTA_DE_MODELOS:
        return True, "chave não conferida (provedor sem consulta à lista de modelos)"
    chave = nomes_das_chaves[0]
    provedor, variavel_base, base_padrao, prefixo = LISTA_DE_MODELOS[chave]
    base = (valores.get(variavel_base) or base_padrao).rstrip("/")
    pedido = urllib.request.Request(
        f"{base}/models", headers={"Authorization": f"Bearer {valores.get(chave, '')}", "User-Agent": "rdciclo/1.0"}
    )
    try:
        with abrir(pedido, timeout=30) as resposta:
            nomes = {m.get("id") for m in json.load(resposta).get("data", [])}
    except urllib.error.HTTPError as erro:
        motivo = (
            f"o provedor ({provedor}) recusou a chave"
            if erro.code == 401
            else f"o provedor ({provedor}) respondeu {erro.code}"
        )
        return False, f"falta a chave: {motivo}"
    except Exception as erro:  # noqa: BLE001 - rede fechada, proxy, tempo esgotado
        return False, f"não consegui falar com o provedor do modelo ({type(erro).__name__})"
    pedidos = [m for m in (valores.get("CHAT_MODEL"), valores.get("EMBEDDING_MODEL")) if m and m != EMBEDDINGS_LOCAIS]
    pedidos = [m[len(EMBEDDINGS_NVIDIA) :] if m.startswith(EMBEDDINGS_NVIDIA) else m for m in pedidos]
    falta = [
        m for m in pedidos if nomes and (m[len(prefixo) :] if prefixo and m.startswith(prefixo) else m) not in nomes
    ]
    if falta:
        return False, f"a chave funciona, mas a conta não tem o(s) modelo(s): {', '.join(falta)}"
    return True, f"o provedor ({provedor}) aceitou a chave (consulta gratuita à lista de modelos)"


def periodos(valores):
    return {
        "treino": [valores["RDCICLO_TREINO_INICIO"], valores["RDCICLO_TREINO_FIM"]],
        "validacao": [valores["RDCICLO_VALIDACAO_INICIO"], valores["RDCICLO_VALIDACAO_FIM"]],
        "teste": [valores["RDCICLO_TESTE_INICIO"], valores["RDCICLO_TESTE_FIM"]],
    }


def plano():
    return json.loads(PLANO.read_text())

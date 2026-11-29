//+------------------------------------------------------------------+
//| RD_Multi.mq5                                                     |
//| Multi-mercado. Le o sinal de cada ativo da lista no fechamento   |
//| da barra, calcula o lote pelo risco e entra a mercado com stop e |
//| alvo. Limites de risco somado, margem, grupo, perda do dia e     |
//| queda desde o topo. Conta real so com permissao propria.         |
//| Rode em um unico computador.                                     |
//+------------------------------------------------------------------+
#property copyright "RD-Agent-Q-Lab"
#property version   "1.01"
#property description "Multi-mercado. Lote pelo risco, stop e alvo 1 para 1, limites de risco somado, margem, grupo, perda do dia e queda do topo."
#property description "Conta real so com 'Permitir conta REAL' ligado. Regras de entrada ainda em teste: nenhuma vantagem demonstrada."

#include <Trade\Trade.mqh>

enum ENUM_RD_REGRA
  {
   RD_REGRA_TENDENCIA = 0, // Tendencia: rompimento a favor das medias
   RD_REGRA_REVERSAO  = 1  // Reversao: RSI curto extremo a favor da media longa
  };

input group "Ordens e conta"
input bool   InpOperar            = true;                      // Enviar ordens (desligado: so registra, modo sombra)
input bool   InpPermitirReal      = false;                     // Permitir conta REAL (so depois do teste e da demo)
input string InpArquivoParar      = "RD\\PARAR_MULTI";         // Se este arquivo existir (pasta comum), nao abre nada
input string InpArquivoDiario     = "RD\\rd_multi_ordens.csv"; // Diario (pasta comum)
input long   InpMagic             = 7720262;                   // Identificador das posicoes deste robo

input group "Capital e risco"
input double InpBasePercent       = 80.0;  // Base: % do patrimonio usada no calculo do risco
input double InpRiscoPercent      = 2.0;   // Risco por operacao: % da base
input double InpRiscoTotalPercent = 10.0;  // Risco somado das posicoes abertas: % da base
input double InpMargemMaxPercent  = 30.0;  // Margem usada maxima: % do patrimonio
input double InpPerdaDiaPercent   = 4.0;   // Perda no dia que para as entradas ate amanha: %
input double InpQuedaMaxPercent   = 15.0;  // Queda desde o topo que trava o robo: %
input bool   InpZerarTopo         = false; // Destravar: recomeca a contagem do topo agora

input group "Stop e alvo"
input int    InpAtrPeriodo        = 14;    // Periodo do ATR (Wilder)
input double InpStopAtr           = 2.0;   // Stop: N x ATR
input double InpAlvoR             = 1.0;   // Alvo: N x a distancia do stop (1 = 1 para 1)

input group "Entrada"
input ENUM_RD_REGRA   InpRegra    = RD_REGRA_TENDENCIA; // Regra de entrada
input ENUM_TIMEFRAMES InpTempo    = PERIOD_D1;          // Tempo grafico dos sinais
input bool   InpVender            = true;  // Permitir vendas
input int    InpRompimento        = 20;    // Tendencia: rompimento de N barras
input int    InpMediaRapida       = 50;    // Tendencia: media rapida
input int    InpMediaLenta        = 200;   // Tendencia e reversao: media longa
input int    InpRsiPeriodo        = 2;     // Reversao: periodo do RSI
input double InpRsiBaixo          = 10.0;  // Reversao: compra com RSI abaixo de
input double InpRsiAlto           = 90.0;  // Reversao: vende com RSI acima de
input int    InpValidadeHoras     = 4;     // Sinal vale N horas de mercado aberto; depois e descartado

input group "Ativos (nomes da corretora; ATIVO@grupo define o grupo)"
input bool   InpUsarObservacao    = false; // Usar todos os ativos da Observacao do Mercado em vez das listas
input string InpMoedas            = "EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,USDCHF,NZDUSD,EURJPY,GBPJPY,EURGBP,AUDJPY,EURCHF"; // Moedas
input string InpIndices           = "US500,NAS100,US30,GER40,UK100,FRA40,EU50,JPN225,HK50,AUS200"; // Indices
input string InpOutros            = "USOIL,UKOIL,NGAS,XAGUSD,COPPER,BTCUSD,ETHUSD"; // Energia, metais e cripto
input string InpAcoes             = "AAPL,MSFT,AMZN,GOOGL,META,NVDA,TSLA,JPM,XOM,JNJ,V,WMT,KO,PG,UNH"; // Acoes
input string InpSufixo            = "";         // Sufixo dos nomes na corretora, se houver
input string InpExcluir           = "XAU;GOLD"; // Nunca opera ativos com estes trechos no nome (separe com ;)
input int    InpMaxPorGrupo       = 2;          // Maximo de posicoes por grupo
input double InpMaxSpreadStop     = 10.0;       // Nao entra se o spread passar de N% da distancia do stop
input int    InpSegundos          = 30;         // Ciclo a cada N segundos (10 a 60; no testador ate 3600)

#define MAX_ATIVOS    120
#define ARQUIVO_TRAVA "RD\\rd_multi.lock"
#define PREFIXO_GV    "RDM_"
#define PREFIXO_OBJ   "RDMULTI_"

enum ENUM_RD_ESTADO
  {
   RD_NADA       = 0, // sem sinal nesta barra
   RD_PENDENTE   = 1, // sinal esperando o mercado
   RD_FEITO      = 2, // ordem enviada (ou registrada na sombra)
   RD_DESCARTADO = 3  // sinal descartado: limite, prazo ou recusa
  };

struct Ativo
  {
   string            nome;         // nome na corretora
   string            grupo;
   int               h_rapida;     // media rapida (tendencia)
   int               h_lenta;      // media lenta
   int               h_rsi;        // RSI (reversao)
   datetime          barra;        // abertura da barra em que o sinal foi lido
   int               sinal;        // +1 compra, -1 venda, 0 nada
   double            forca;
   double            atr;          // ATR da barra fechada
   int               estado;
   string            motivo;
   datetime          aberto_desde; // primeira vez com mercado aberto depois do sinal
   datetime          espera_ate;   // nao tenta antes disso (mercado fechado na ultima ordem)
  };

Ativo    g_ativos[];
int      g_n = 0;
string   g_nao_achados = "";
int      g_linhas_painel = 0;
int      g_trava = INVALID_HANDLE;
long     g_login = 0;        // conta vista na primeira conexao, nunca impressa
string   g_servidor = "";
datetime g_conectado_desde = 0;
int      g_recusas = 0;      // ordens recusadas em seguida
string   g_dia_recusas = "";
uint     g_ultimo_codigo = 0;
bool     g_zerar = false;
CTrade   g_trade;

//+------------------------------------------------------------------+
//| Conta                                                            |
//+------------------------------------------------------------------+
bool Testador()
  {
   return MQLInfoInteger(MQL_TESTER) != 0 || MQLInfoInteger(MQL_OPTIMIZATION) != 0;
  }

// -1 sem conexao, 0 demo (ou testador), 1 real
int EstadoConta()
  {
   if(Testador())
      return 0;
   if(!TerminalInfoInteger(TERMINAL_CONNECTED) || AccountInfoInteger(ACCOUNT_LOGIN) <= 0)
      return -1;
   return AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO ? 0 : 1;
  }

bool Hedging()
  {
   return AccountInfoInteger(ACCOUNT_MARGIN_MODE) == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING;
  }

// outra conta entrou depois que o robo comecou: nao mexe em nada ate ser recolocado
bool ContaMudou()
  {
   if(Testador() || g_login == 0 || EstadoConta() < 0)
      return false;
   return AccountInfoInteger(ACCOUNT_LOGIN) != g_login || AccountInfoString(ACCOUNT_SERVER) != g_servidor;
  }

void AtualizarConexao()
  {
   int estado = EstadoConta();
   if(estado >= 0 && g_login == 0)
     {
      g_login = AccountInfoInteger(ACCOUNT_LOGIN);
      g_servidor = AccountInfoString(ACCOUNT_SERVER);
     }
   if(estado < 0 || ContaMudou())
      g_conectado_desde = 0;
   else if(g_conectado_desde == 0)
      g_conectado_desde = TimeLocal();
  }

// conectado ha pelo menos dois ciclos, para as posicoes ja estarem sincronizadas
bool Sincronizado()
  {
   if(Testador())
      return true;
   return g_conectado_desde > 0 && TimeLocal() - g_conectado_desde >= 2 * InpSegundos;
  }

string Hoje()
  {
   return TimeToString(TimeTradeServer(), TIME_DATE);
  }

// variaveis globais do terminal, separadas por conta e por robo
string Chave(const string resto)
  {
   return PREFIXO_GV + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "_" + IntegerToString(InpMagic) + "_" + resto;
  }

bool Pausado()
  {
   if(Testador())
      return false; // no testador nao ha arquivo PARAR, e checar disco a cada ciclo deixa o teste lento
   return FileIsExist(InpArquivoParar, FILE_COMMON) || FileIsExist(InpArquivoParar + ".txt", FILE_COMMON);
  }

//+------------------------------------------------------------------+
//| Diario                                                           |
//+------------------------------------------------------------------+
void Diario(const string acao, const string ativo, const string grupo, const double volume, const double preco,
            const double sl, const double tp, const double risco, const uint codigo, const string detalhe)
  {
   string texto = detalhe;
   StringReplace(texto, ",", ";");
   string g = grupo;
   StringReplace(g, ",", ";");
   int estado = EstadoConta();
   string conta = Testador() ? "TESTE" : estado == 0 ? "DEMO" : estado == 1 ? "REAL" : "-";
   string linha = StringFormat("%s,%s,%s,%s,%s,%.3f,%.5f,%.5f,%.5f,%.2f,%u,%s",
                               TimeToString(TimeLocal(), TIME_DATE | TIME_SECONDS), conta, acao, ativo, g, volume,
                               preco, sl, tp, risco, codigo, texto);
   Print("RD MULTI ", linha);
   int arquivo = FileOpen(InpArquivoDiario, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(arquivo == INVALID_HANDLE)
     {
      Print("RD MULTI: nao consegui abrir o diario, erro ", GetLastError());
      return;
     }
   FileSeek(arquivo, 0, SEEK_END);
   if(FileTell(arquivo) == 0)
      FileWriteString(arquivo, "hora,conta,acao,ativo,grupo,volume,preco,stop,alvo,risco,codigo,detalhe\r\n");
   FileWriteString(arquivo, linha + "\r\n");
   FileClose(arquivo);
  }

//+------------------------------------------------------------------+
//| Perda do dia e queda desde o topo (patrimonio da conta)          |
//+------------------------------------------------------------------+
double PatrimonioInicioDia()
  {
   string chave = Chave("DIA");
   string chave_data = Chave("DIA_DATA");
   double hoje = (double)StringToTime(Hoje());
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   bool novo = !GlobalVariableCheck(chave_data) || GlobalVariableGet(chave_data) != hoje ||
               !GlobalVariableCheck(chave) || GlobalVariableGet(chave) <= 0;
   if(novo)
     {
      if(EstadoConta() < 0 || patrimonio <= 0)
         return 0.0;
      GlobalVariableSet(chave, patrimonio);
      GlobalVariableSet(chave_data, hoje);
     }
   return GlobalVariableGet(chave);
  }

double ResultadoDiaPercent()
  {
   double inicio = PatrimonioInicioDia();
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   if(inicio <= 0 || patrimonio <= 0)
      return 0.0;
   return (patrimonio / inicio - 1.0) * 100.0;
  }

double Topo()
  {
   string chave = Chave("TOPO");
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   if(EstadoConta() >= 0 && patrimonio > 0 && (!GlobalVariableCheck(chave) || patrimonio > GlobalVariableGet(chave)))
      GlobalVariableSet(chave, patrimonio);
   return GlobalVariableCheck(chave) ? GlobalVariableGet(chave) : 0.0;
  }

double QuedaPercent()
  {
   double topo = Topo();
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   if(topo <= 0 || patrimonio <= 0)
      return 0.0;
   return (patrimonio / topo - 1.0) * 100.0;
  }

// a trava fica ate o usuario ligar 'Destravar'
bool Travado()
  {
   if(GlobalVariableCheck(Chave("TRAVA")))
      return true;
   if(EstadoConta() < 0 || !Sincronizado() || AccountInfoDouble(ACCOUNT_EQUITY) <= 0)
      return false;
   double queda = QuedaPercent();
   if(queda > -InpQuedaMaxPercent)
      return false;
   GlobalVariableSet(Chave("TRAVA"), (double)TimeTradeServer());
   GlobalVariablesFlush();
   string texto = StringFormat("RD_Multi TRAVADO: o patrimonio caiu %.1f%% desde o topo. Nenhuma entrada nova.", -queda);
   Alert(texto);
   SendNotification(texto);
   Diario("TRAVA", "-", "-", 0.0, 0.0, 0.0, 0.0, 0.0, 0, texto);
   return true;
  }

// tres recusas seguidas param as entradas ate o dia seguinte
bool Recusado()
  {
   if(g_dia_recusas != Hoje())
      g_recusas = 0;
   return g_recusas >= 3;
  }

//+------------------------------------------------------------------+
//| O que precisa estar certo para abrir. para_ordem: tambem o que   |
//| so importa para enviar ordens. temporario: o sinal espera em vez |
//| de ser descartado.                                               |
//+------------------------------------------------------------------+
bool Liberado(const bool para_ordem, string &motivo, bool &temporario)
  {
   temporario = false;
   int estado = EstadoConta();
   if(estado < 0)
     {
      motivo = "sem conexao";
      temporario = true;
      return false;
     }
   if(ContaMudou())
     {
      motivo = "a conta mudou: recoloque o robo";
      return false;
     }
   if(!Hedging())
     {
      motivo = "somente conta hedging";
      return false;
     }
   if(!Sincronizado())
     {
      motivo = "aguardando sincronizacao";
      temporario = true;
      return false;
     }
   if(para_ordem)
     {
      if(estado == 1 && !InpPermitirReal)
        {
         motivo = "conta REAL nao permitida nos parametros";
         return false;
        }
      if(!Testador() && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))
        {
         motivo = "botao Algo Trading desligado";
         return false;
        }
      if(!MQLInfoInteger(MQL_TRADE_ALLOWED))
        {
         motivo = "algo trading negado no robo";
         return false;
        }
      if(!AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_EXPERT))
        {
         motivo = "conta nao permite robos";
         return false;
        }
     }
   if(Pausado())
     {
      motivo = "arquivo PARAR presente";
      return false;
     }
   if(Travado())
     {
      motivo = StringFormat("TRAVADO: queda de %.0f%% do topo", InpQuedaMaxPercent);
      return false;
     }
   if(ResultadoDiaPercent() <= -InpPerdaDiaPercent)
     {
      motivo = "perda do dia no limite: volta amanha";
      return false;
     }
   if(para_ordem && Recusado())
     {
      motivo = "3 ordens recusadas hoje";
      return false;
     }
   motivo = "";
   return true;
  }

//+------------------------------------------------------------------+
//| Mercado                                                          |
//+------------------------------------------------------------------+
bool SessaoAberta(const string nome)
  {
   MqlDateTime agora;
   TimeToStruct(TimeTradeServer(), agora);
   long segundos = agora.hour * 3600 + agora.min * 60 + agora.sec;
   for(uint i = 0; i < 16; i++)
     {
      datetime de, ate;
      if(!SymbolInfoSessionTrade(nome, (ENUM_DAY_OF_WEEK)agora.day_of_week, i, de, ate))
         break;
      if(segundos >= (long)de && segundos < (long)ate)
         return true;
     }
   return false;
  }

// preco recente e sessao de negociacao aberta
bool Cotacao(const string nome, MqlTick &tick)
  {
   if(!SymbolInfoTick(nome, tick) || tick.ask <= 0 || tick.bid <= 0)
      return false;
   return TimeTradeServer() - tick.time <= 600 && SessaoAberta(nome);
  }

double Arredondar(const string nome, const double preco)
  {
   double passo = SymbolInfoDouble(nome, SYMBOL_TRADE_TICK_SIZE);
   int casas = (int)SymbolInfoInteger(nome, SYMBOL_DIGITS);
   if(passo > 0)
      return NormalizeDouble(MathRound(preco / passo) * passo, casas);
   return NormalizeDouble(preco, casas);
  }

int CasasVolume(const double passo)
  {
   int casas = 0;
   double x = passo;
   while(casas < 8 && MathAbs(x - MathRound(x)) > 1e-8)
     {
      x *= 10.0;
      casas++;
     }
   return casas;
  }

//+------------------------------------------------------------------+
//| Ativos                                                           |
//+------------------------------------------------------------------+
int IndiceDe(const string nome)
  {
   for(int k = 0; k < g_n; k++)
      if(g_ativos[k].nome == nome)
         return k;
   return -1;
  }

bool Excluido(const string nome)
  {
   string maiusculo = nome;
   StringToUpper(maiusculo);
   string partes[];
   int n = StringSplit(InpExcluir, ';', partes);
   for(int i = 0; i < n; i++)
     {
      string p = partes[i];
      StringTrimLeft(p);
      StringTrimRight(p);
      StringToUpper(p);
      if(StringLen(p) > 0 && StringFind(maiusculo, p) >= 0)
         return true;
     }
   return false;
  }

// grupo padrao: a pasta do ativo na corretora (ex.: Forex\Majors)
string GrupoPadrao(const string nome)
  {
   string caminho = SymbolInfoString(nome, SYMBOL_PATH);
   for(int k = StringLen(caminho) - 1; k > 0; k--)
      if(StringGetCharacter(caminho, k) == '\\')
         return StringSubstr(caminho, 0, k);
   return caminho == "" ? "geral" : caminho;
  }

string g_todos[];      // todos os ativos da corretora, para achar nomes alternativos
string g_todos_norm[];

// so letras e numeros, em maiusculas: "US500.cash" -> "US500CASH"
string Normalizar(const string nome)
  {
   string s = nome;
   StringToUpper(s);
   string limpo = "";
   for(int k = 0; k < StringLen(s); k++)
     {
      ushort c = StringGetCharacter(s, k);
      if((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))
         limpo += ShortToString(c);
     }
   return limpo;
  }

bool Existe(const string nome)
  {
   bool personalizado = false;
   return StringLen(nome) > 0 && SymbolExist(nome, personalizado) && !personalizado;
  }

void CarregarTodos()
  {
   int total = SymbolsTotal(false);
   ArrayResize(g_todos, total);
   ArrayResize(g_todos_norm, total);
   for(int k = 0; k < total; k++)
     {
      g_todos[k] = SymbolName(k, false);
      g_todos_norm[k] = Normalizar(g_todos[k]);
     }
  }

// nomes que corretoras diferentes dao ao mesmo ativo
string Apelidos(const string item)
  {
   string u = item;
   StringToUpper(u);
   if(u == "US500")
      return "SP500,SPX500,USA500,US500CASH,SP500CASH";
   if(u == "NAS100")
      return "USTEC,US100,NDX100,NAS100CASH,USTECH,NASDAQ100";
   if(u == "US30")
      return "DJ30,DOW30,WS30,USA30,US30CASH,DJI30";
   if(u == "GER40")
      return "DE40,DAX40,GER40CASH,DE30,GER30";
   if(u == "UK100")
      return "FTSE100,FT100,UK100CASH";
   if(u == "FRA40")
      return "FR40,CAC40,FRA40CASH";
   if(u == "EU50")
      return "EUSTX50,STOXX50,ESTX50,EU50CASH,EUSTOXX50";
   if(u == "JPN225")
      return "JP225,NIKKEI225,JPN225CASH,NI225,JAP225";
   if(u == "HK50")
      return "HSI50,HK50CASH,HKG50,HK50INDEX";
   if(u == "AUS200")
      return "AU200,ASX200,AUS200CASH,AUSTRALIA200";
   if(u == "USOIL")
      return "USOUSD,XTIUSD,WTI,USCRUDE,WTIUSD,CRUDEOIL,CL-OIL";
   if(u == "UKOIL")
      return "UKOUSD,XBRUSD,BRENT,UKBRENT,BRENTUSD,BRENT-C";
   if(u == "NGAS")
      return "XNGUSD,NATGAS,NGUSD,NG-C,NATURALGAS,NGASUSD";
   if(u == "COPPER")
      return "XCUUSD,COPPER-C,COPPERUSD,COPPERCASH";
   if(u == "XAGUSD")
      return "SILVER";
   if(u == "BTCUSD")
      return "BITCOIN,BTCUSDT";
   if(u == "ETHUSD")
      return "ETHEREUM,ETHUSDT";
   return "";
  }

// o nome da lista, com sufixo, um apelido, as formas comuns de acao ("#AAPL", "AAPL.US")
// ou a mesma sigla com enfeites da corretora ("US500.cash", "NAS100m")
string AcharNome(const string item)
  {
   string lista = item;
   string apelidos = Apelidos(item);
   if(apelidos != "")
      lista += "," + apelidos;
   lista += ",#" + item + "," + item + ".US," + item + ".us," + item + ".NAS," + item + ".NYSE," + item + "-US," +
            item + "_US";
   string candidatos[];
   int n = StringSplit(lista, ',', candidatos);
   for(int k = 0; k < n; k++)
     {
      if(StringLen(InpSufixo) > 0 && Existe(candidatos[k] + InpSufixo))
         return candidatos[k] + InpSufixo;
      if(Existe(candidatos[k]))
         return candidatos[k];
     }
   if(StringLen(item) < 3)
      return ""; // siglas curtas (V, KO, PG) so com nome exato, para nao pegar outro ativo
   string extras[] = {"", "CASH", "US", "M", "C", "R", "PRO", "USD"};
   int total = ArraySize(g_todos);
   for(int k = 0; k < n; k++)
     {
      string base = Normalizar(candidatos[k]);
      if(StringLen(base) < 3)
         continue;
      for(int e = 0; e < ArraySize(extras); e++)
        {
         string alvo = base + extras[e];
         for(int t = 0; t < total; t++)
            if(g_todos_norm[t] == alvo && Existe(g_todos[t]))
               return g_todos[t];
        }
     }
   return "";
  }

void Adicionar(const string entrada)
  {
   string item = entrada;
   StringTrimLeft(item);
   StringTrimRight(item);
   if(StringLen(item) == 0)
      return;
   string grupo = "";
   int arroba = StringFind(item, "@");
   if(arroba >= 0)
     {
      grupo = StringSubstr(item, arroba + 1);
      item = StringSubstr(item, 0, arroba);
      StringTrimLeft(grupo);
      StringTrimRight(grupo);
      StringTrimRight(item);
     }
   string nome = InpUsarObservacao ? item : AcharNome(item);
   if(nome == "")
     {
      g_nao_achados += (g_nao_achados == "" ? "" : ",") + item;
      return;
     }
   if(Excluido(nome) || IndiceDe(nome) >= 0 || g_n >= MAX_ATIVOS)
      return;
   if(nome != item)
      Print("RD MULTI: ", item, " -> ", nome);
   SymbolSelect(nome, true);
   ArrayResize(g_ativos, g_n + 1);
   g_ativos[g_n].nome = nome;
   g_ativos[g_n].grupo = grupo != "" ? grupo : GrupoPadrao(nome);
   g_ativos[g_n].h_rapida = InpRegra == RD_REGRA_TENDENCIA ?
                            iMA(nome, InpTempo, InpMediaRapida, 0, MODE_SMA, PRICE_CLOSE) : INVALID_HANDLE;
   g_ativos[g_n].h_lenta = iMA(nome, InpTempo, InpMediaLenta, 0, MODE_SMA, PRICE_CLOSE);
   g_ativos[g_n].h_rsi = InpRegra == RD_REGRA_REVERSAO ? iRSI(nome, InpTempo, InpRsiPeriodo, PRICE_CLOSE) : INVALID_HANDLE;
   g_ativos[g_n].barra = 0;
   g_ativos[g_n].sinal = 0;
   g_ativos[g_n].forca = 0.0;
   g_ativos[g_n].atr = 0.0;
   g_ativos[g_n].estado = RD_NADA;
   g_ativos[g_n].motivo = "";
   g_ativos[g_n].aberto_desde = 0;
   g_ativos[g_n].espera_ate = 0;
   g_n++;
  }

void CarregarLista(const string lista)
  {
   string itens[];
   int n = StringSplit(lista, ',', itens);
   for(int i = 0; i < n; i++)
      Adicionar(itens[i]);
  }

void CarregarAtivos()
  {
   ArrayFree(g_ativos);
   g_n = 0;
   g_nao_achados = "";
   if(InpUsarObservacao)
     {
      string nomes[];
      int total = SymbolsTotal(true);
      ArrayResize(nomes, total);
      for(int i = 0; i < total; i++)
         nomes[i] = SymbolName(i, true);
      for(int i = 0; i < total; i++)
         Adicionar(nomes[i]);
     }
   else
     {
      CarregarTodos();
      CarregarLista(InpMoedas);
      CarregarLista(InpIndices);
      CarregarLista(InpOutros);
      CarregarLista(InpAcoes);
     }
   Print("RD MULTI: ", g_n, " ativos", g_nao_achados == "" ? "" : "; nao achados na corretora: " + g_nao_achados);
  }

//+------------------------------------------------------------------+
//| Sinais                                                           |
//+------------------------------------------------------------------+
// ATR de Wilder na barra fechada (indice 1)
bool AtrWilder(const string nome, double &atr)
  {
   int n = 10 * InpAtrPeriodo;
   if(n < 100)
      n = 100;
   MqlRates r[];
   int copiados = CopyRates(nome, InpTempo, 1, n + 1, r); // r[0] a mais antiga, a ultima e a barra 1
   if(copiados < InpAtrPeriodo + 2)
      return false;
   double soma = 0.0, valor = 0.0;
   int k = 0;
   for(int i = 1; i < copiados; i++)
     {
      double tr = MathMax(r[i].high, r[i - 1].close) - MathMin(r[i].low, r[i - 1].close);
      if(k < InpAtrPeriodo)
        {
         soma += tr;
         k++;
         if(k == InpAtrPeriodo)
            valor = soma / InpAtrPeriodo;
        }
      else
         valor = (valor * (InpAtrPeriodo - 1) + tr) / InpAtrPeriodo;
     }
   if(k < InpAtrPeriodo || valor <= 0)
      return false;
   atr = valor;
   return true;
  }

bool Valor(const int handle, const int indice, double &valor)
  {
   double buf[];
   if(handle == INVALID_HANDLE || CopyBuffer(handle, 0, indice, 1, buf) != 1)
      return false;
   valor = buf[0];
   return valor != EMPTY_VALUE && valor > 0;
  }

// le o sinal da barra fechada; false se os dados ainda nao estao prontos
bool LerSinal(Ativo &a)
  {
   a.sinal = 0;
   a.forca = 0.0;
   if(Bars(a.nome, InpTempo) < InpMediaLenta + InpRompimento + 5)
      return false;
   double atr = 0.0;
   if(!AtrWilder(a.nome, atr))
      return false;
   double fechamento = iClose(a.nome, InpTempo, 1);
   double lenta = 0.0;
   if(fechamento <= 0 || !Valor(a.h_lenta, 1, lenta))
      return false;
   a.atr = atr;
   if(InpRegra == RD_REGRA_TENDENCIA)
     {
      double rapida = 0.0;
      if(!Valor(a.h_rapida, 1, rapida))
         return false;
      int i_max = iHighest(a.nome, InpTempo, MODE_HIGH, InpRompimento, 2);
      int i_min = iLowest(a.nome, InpTempo, MODE_LOW, InpRompimento, 2);
      if(i_max < 0 || i_min < 0)
         return false;
      double maxima = iHigh(a.nome, InpTempo, i_max);
      double minima = iLow(a.nome, InpTempo, i_min);
      if(maxima <= 0 || minima <= 0)
         return false;
      if(fechamento > maxima && rapida > lenta)
        {
         a.sinal = 1;
         a.forca = (fechamento - maxima) / atr;
        }
      else if(InpVender && fechamento < minima && rapida < lenta)
        {
         a.sinal = -1;
         a.forca = (minima - fechamento) / atr;
        }
     }
   else
     {
      double rsi = 0.0;
      if(a.h_rsi == INVALID_HANDLE)
         return false;
      double buf[];
      if(CopyBuffer(a.h_rsi, 0, 1, 1, buf) != 1 || buf[0] == EMPTY_VALUE)
         return false;
      rsi = buf[0];
      if(rsi < InpRsiBaixo && fechamento > lenta)
        {
         a.sinal = 1;
         a.forca = 50.0 - rsi;
        }
      else if(InpVender && rsi > InpRsiAlto && fechamento < lenta)
        {
         a.sinal = -1;
         a.forca = rsi - 50.0;
        }
     }
   return true;
  }

string ChaveSinal(const int i)
  {
   return Chave("S_" + g_ativos[i].nome + "_" + IntegerToString((long)(g_ativos[i].barra / 60)));
  }

// ja entrou com o sinal desta barra (inclusive em outro reinicio)
bool JaUsado(const int i)
  {
   if(GlobalVariableCheck(ChaveSinal(i)))
      return true;
   if(!HistorySelect(g_ativos[i].barra, TimeTradeServer() + 86400))
      return true; // sem historico, nao entra
   for(int k = HistoryDealsTotal() - 1; k >= 0; k--)
     {
      ulong negocio = HistoryDealGetTicket(k);
      if(negocio > 0 && HistoryDealGetInteger(negocio, DEAL_MAGIC) == InpMagic &&
         HistoryDealGetString(negocio, DEAL_SYMBOL) == g_ativos[i].nome &&
         HistoryDealGetInteger(negocio, DEAL_ENTRY) == DEAL_ENTRY_IN)
         return true;
     }
   return false;
  }

void Descartar(const int i, const string motivo)
  {
   g_ativos[i].estado = RD_DESCARTADO;
   g_ativos[i].motivo = motivo;
   Diario("DESCARTAR", g_ativos[i].nome, g_ativos[i].grupo, 0.0, 0.0, 0.0, 0.0, 0.0, 0,
          (g_ativos[i].sinal > 0 ? "compra: " : "venda: ") + motivo);
  }

// stand-by: o que esta pendente caduca; so leituras novas entram
void DescartarPendentes(const string motivo)
  {
   for(int i = 0; i < g_n; i++)
      if(g_ativos[i].estado == RD_PENDENTE)
         Descartar(i, motivo);
  }

void AtualizarSinais()
  {
   for(int i = 0; i < g_n; i++)
     {
      datetime t0 = iTime(g_ativos[i].nome, InpTempo, 0);
      if(t0 <= 0 || t0 == g_ativos[i].barra)
         continue;
      if(g_ativos[i].estado == RD_PENDENTE)
         Descartar(i, "caducou: barra nova");
      if(!LerSinal(g_ativos[i]))
        {
         g_ativos[i].estado = RD_NADA;
         continue; // dados ainda nao prontos; tenta no proximo ciclo
        }
      g_ativos[i].barra = t0;
      g_ativos[i].aberto_desde = 0;
      g_ativos[i].espera_ate = 0;
      g_ativos[i].motivo = "";
      g_ativos[i].estado = g_ativos[i].sinal != 0 ? RD_PENDENTE : RD_NADA;
      if(g_ativos[i].estado == RD_PENDENTE && JaUsado(i))
        {
         g_ativos[i].estado = RD_FEITO;
         g_ativos[i].motivo = "ja enviado";
        }
     }
  }

//+------------------------------------------------------------------+
//| Posicoes                                                         |
//+------------------------------------------------------------------+
int MinhasPosicoes()
  {
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetTicket(i) > 0 && PositionGetInteger(POSITION_MAGIC) == InpMagic)
         n++;
   return n;
  }

// minha posicao no ativo (retorno) ou de outro (outro)
bool TemPosicao(const string nome, bool &outro)
  {
   bool minha = false;
   outro = false;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0 || PositionGetString(POSITION_SYMBOL) != nome)
         continue;
      if(PositionGetInteger(POSITION_MAGIC) == InpMagic)
         minha = true;
      else
         outro = true;
     }
   return minha;
  }

int MinhasNoGrupo(const string grupo)
  {
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0 || PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      int k = IndiceDe(PositionGetString(POSITION_SYMBOL));
      if(k >= 0 && g_ativos[k].grupo == grupo)
         n++;
     }
   return n;
  }

// soma do que as posicoes do robo perdem se todos os stops forem atingidos;
// posicao sem stop conta como o risco maximo de uma operacao
double RiscoAberto(const double risco_max)
  {
   double soma = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0 || PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      double sl = PositionGetDouble(POSITION_SL);
      if(sl <= 0)
        {
         soma += risco_max;
         continue;
        }
      ENUM_ORDER_TYPE tipo = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      double resultado = 0.0;
      if(!OrderCalcProfit(tipo, PositionGetString(POSITION_SYMBOL), PositionGetDouble(POSITION_VOLUME),
                          PositionGetDouble(POSITION_PRICE_OPEN), sl, resultado))
        {
         soma += risco_max;
         continue;
        }
      if(resultado < 0)
         soma -= resultado;
     }
   return soma;
  }

// no maximo uma tentativa a cada N segundos por chave
bool PodeTentar(const string chave, const int espera)
  {
   if(GlobalVariableCheck(chave) && TimeLocal() - (datetime)GlobalVariableGet(chave) < espera)
      return false;
   return GlobalVariableSet(chave, (double)TimeLocal()) > 0;
  }

//+------------------------------------------------------------------+
//| Nenhuma posicao do robo fica sem stop                            |
//+------------------------------------------------------------------+
// proteger posicoes vale mesmo com PARAR, perda do dia ou trava; so precisa poder mexer na conta
bool PodeProteger()
  {
   int estado = EstadoConta();
   if(!InpOperar || estado < 0 || ContaMudou() || !Hedging() || !Sincronizado())
      return false;
   if(estado == 1 && !InpPermitirReal)
      return false;
   if(!Testador() && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))
      return false;
   return MQLInfoInteger(MQL_TRADE_ALLOWED) != 0;
  }

void GarantirStops()
  {
   if(!PodeProteger())
      return;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || PositionGetInteger(POSITION_MAGIC) != InpMagic || PositionGetDouble(POSITION_SL) > 0)
         continue;
      string nome = PositionGetString(POSITION_SYMBOL);
      bool compra = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY;
      double abertura = PositionGetDouble(POSITION_PRICE_OPEN);
      double volume = PositionGetDouble(POSITION_VOLUME);
      double tp = PositionGetDouble(POSITION_TP);
      MqlTick tick;
      if(!Cotacao(nome, tick) || !PodeTentar(Chave("P_" + IntegerToString((long)ticket)), 300))
         continue;
      bool feito = false;
      double atr = 0.0;
      if(AtrWilder(nome, atr))
        {
         double distancia = InpStopAtr * atr;
         double sl = Arredondar(nome, compra ? abertura - distancia : abertura + distancia);
         bool valido = compra ? sl < tick.bid : sl > tick.ask;
         if(valido && g_trade.PositionModify(ticket, sl, tp) && g_trade.ResultRetcode() == TRADE_RETCODE_DONE)
           {
            Diario("STOP", nome, "-", volume, abertura, sl, tp, 0.0, g_trade.ResultRetcode(), "stop colocado");
            feito = true;
           }
        }
      if(!feito)
        {
         g_trade.SetTypeFillingBySymbol(nome);
         g_trade.PositionClose(ticket);
         Diario("FECHAR", nome, "-", volume, compra ? tick.bid : tick.ask, 0.0, tp, 0.0, g_trade.ResultRetcode(),
                "sem stop");
        }
     }
  }

//+------------------------------------------------------------------+
//| Calcula a entrada do ativo i. Retorno vazio: pode entrar.        |
//| espera: o motivo e passageiro e o sinal continua pendente.       |
//+------------------------------------------------------------------+
string Planejar(const int i, MqlTick &tick, double &volume, double &sl, double &tp, double &risco, bool &espera)
  {
   espera = false;
   string nome = g_ativos[i].nome;
   int lado = g_ativos[i].sinal;
   bool outro = false;
   if(TemPosicao(nome, outro))
      return "ja tem posicao";
   if(outro)
      return "posicao de outro robo ou manual";
   long modo = SymbolInfoInteger(nome, SYMBOL_TRADE_MODE);
   if(modo == SYMBOL_TRADE_MODE_DISABLED || modo == SYMBOL_TRADE_MODE_CLOSEONLY ||
      (lado > 0 && modo == SYMBOL_TRADE_MODE_SHORTONLY) || (lado < 0 && modo == SYMBOL_TRADE_MODE_LONGONLY))
      return "negociacao bloqueada no ativo";
   long ordens = SymbolInfoInteger(nome, SYMBOL_ORDER_MODE);
   if((ordens & SYMBOL_ORDER_SL) == 0 || (ordens & SYMBOL_ORDER_TP) == 0)
      return "ativo sem stop ou alvo na ordem";
   if(MinhasNoGrupo(g_ativos[i].grupo) >= InpMaxPorGrupo)
      return "limite do grupo";
   if(!Cotacao(nome, tick))
     {
      espera = true;
      return "mercado fechado";
     }
   if(g_ativos[i].espera_ate > 0 && TimeLocal() < g_ativos[i].espera_ate)
     {
      espera = true;
      return "em espera";
     }
   double distancia = InpStopAtr * g_ativos[i].atr;
   if(distancia <= 0)
      return "ATR invalido";
   if(tick.ask - tick.bid > distancia * InpMaxSpreadStop / 100.0)
     {
      espera = true;
      return "spread alto";
     }
   double entrada = lado > 0 ? tick.ask : tick.bid;
   sl = Arredondar(nome, lado > 0 ? entrada - distancia : entrada + distancia);
   tp = Arredondar(nome, lado > 0 ? entrada + InpAlvoR * distancia : entrada - InpAlvoR * distancia);
   if(sl <= 0 || tp <= 0)
      return "stop invalido";
   double minimo = (double)SymbolInfoInteger(nome, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(nome, SYMBOL_POINT);
   if((lado > 0 && (tick.bid - sl < minimo || tp - tick.bid < minimo)) ||
      (lado < 0 && (sl - tick.ask < minimo || tick.ask - tp < minimo)))
      return "stop perto demais";
   // perda de 1 lote ate o stop, na moeda da conta
   ENUM_ORDER_TYPE tipo = lado > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   double resultado = 0.0;
   if(!OrderCalcProfit(tipo, nome, 1.0, entrada, sl, resultado) || resultado >= 0)
     {
      espera = true;
      return "sem calculo de risco";
     }
   double perda_lote = -resultado;
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   double base = patrimonio * InpBasePercent / 100.0;
   double risco_max = base * InpRiscoPercent / 100.0;
   double passo = SymbolInfoDouble(nome, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(nome, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(nome, SYMBOL_VOLUME_MAX);
   if(passo <= 0 || vmin <= 0 || vmax <= 0 || risco_max <= 0)
      return "volume invalido no ativo";
   volume = MathFloor(risco_max / perda_lote / passo + 1e-9) * passo;
   volume = MathMin(volume, vmax);
   double limite = SymbolInfoDouble(nome, SYMBOL_VOLUME_LIMIT);
   if(limite > 0)
      volume = MathMin(volume, limite);
   volume = NormalizeDouble(volume, CasasVolume(passo));
   if(volume < vmin)
      return "lote minimo arrisca mais que o limite";
   risco = perda_lote * volume;
   if(RiscoAberto(risco_max) + risco > base * InpRiscoTotalPercent / 100.0 + 1e-9)
      return "limite de risco somado";
   double margem = 0.0;
   if(!OrderCalcMargin(tipo, nome, volume, entrada, margem))
     {
      espera = true;
      return "sem calculo de margem";
     }
   if(AccountInfoDouble(ACCOUNT_MARGIN) + margem > patrimonio * InpMargemMaxPercent / 100.0 ||
      margem > AccountInfoDouble(ACCOUNT_MARGIN_FREE))
      return "limite de margem";
   return "";
  }

void Enviar(const int i, const MqlTick &tick, const double volume, const double sl, const double tp, const double risco)
  {
   string nome = g_ativos[i].nome;
   int lado = g_ativos[i].sinal;
   double entrada = lado > 0 ? tick.ask : tick.bid;
   // marcado antes de enviar: uma queda ou reinicio nunca envia duas vezes
   if(GlobalVariableSet(ChaveSinal(i), 1.0) == 0)
      return;
   GlobalVariablesFlush();
   g_trade.SetTypeFillingBySymbol(nome);
   string comentario = InpRegra == RD_REGRA_TENDENCIA ? "RDM tendencia" : "RDM reversao";
   if(lado > 0)
      g_trade.Buy(volume, nome, 0.0, sl, tp, comentario);
   else
      g_trade.Sell(volume, nome, 0.0, sl, tp, comentario);
   uint codigo = g_trade.ResultRetcode();
   g_ultimo_codigo = codigo;
   if(codigo == TRADE_RETCODE_MARKET_CLOSED || codigo == TRADE_RETCODE_CONNECTION)
     {
      // nada foi enviado: devolve a vez e espera 15 minutos
      GlobalVariableDel(ChaveSinal(i));
      g_ativos[i].espera_ate = TimeLocal() + 900;
      g_ativos[i].motivo = "mercado fechado na ordem";
     }
   else if(codigo == TRADE_RETCODE_DONE || codigo == TRADE_RETCODE_DONE_PARTIAL || codigo == TRADE_RETCODE_PLACED)
     {
      g_recusas = 0;
      g_ativos[i].estado = RD_FEITO;
      g_ativos[i].motivo = "ordem executada";
     }
   else
     {
      // recusada ou sem confirmacao: nao reenvia este sinal
      if(codigo != TRADE_RETCODE_TIMEOUT)
        {
         g_recusas++;
         g_dia_recusas = Hoje();
        }
      g_ativos[i].estado = codigo == TRADE_RETCODE_TIMEOUT ? RD_FEITO : RD_DESCARTADO;
      g_ativos[i].motivo = codigo == TRADE_RETCODE_TIMEOUT ? "sem confirmacao" : "recusada " + IntegerToString(codigo);
     }
   Diario(lado > 0 ? "COMPRAR" : "VENDER", nome, g_ativos[i].grupo, volume, entrada, sl, tp, risco, codigo,
          g_ativos[i].motivo);
  }

//+------------------------------------------------------------------+
//| A mais forte primeiro, no maximo uma ordem por ciclo. Na sombra, |
//| so registra o que faria.                                         |
//+------------------------------------------------------------------+
void Abrir()
  {
   string motivo;
   bool temporario;
   bool sombra = !InpOperar;
   if(!Liberado(!sombra, motivo, temporario))
     {
      if(!temporario)
         DescartarPendentes(motivo);
      return;
     }
   int ordem[];
   int n = 0;
   for(int i = 0; i < g_n; i++)
      if(g_ativos[i].estado == RD_PENDENTE)
        {
         ArrayResize(ordem, n + 1);
         ordem[n++] = i;
        }
   for(int a = 0; a < n - 1; a++)
      for(int b = a + 1; b < n; b++)
         if(g_ativos[ordem[b]].forca > g_ativos[ordem[a]].forca)
           {
            int t = ordem[a];
            ordem[a] = ordem[b];
            ordem[b] = t;
           }
   for(int k = 0; k < n; k++)
     {
      int i = ordem[k];
      MqlTick tick;
      ZeroMemory(tick);
      // o prazo conta a partir da primeira vez que o mercado abre depois do sinal
      if(g_ativos[i].aberto_desde == 0 && Cotacao(g_ativos[i].nome, tick))
         g_ativos[i].aberto_desde = TimeTradeServer();
      if(g_ativos[i].aberto_desde > 0 &&
         TimeTradeServer() - g_ativos[i].aberto_desde > (long)InpValidadeHoras * 3600)
        {
         Descartar(i, "caducou sem entrar");
         continue;
        }
      double volume = 0.0, sl = 0.0, tp = 0.0, risco = 0.0;
      bool espera = false;
      string porque = Planejar(i, tick, volume, sl, tp, risco, espera);
      if(porque != "")
        {
         if(espera)
            g_ativos[i].motivo = porque;
         else
            Descartar(i, porque);
         continue;
        }
      if(sombra)
        {
         int lado = g_ativos[i].sinal;
         g_ativos[i].estado = RD_FEITO;
         g_ativos[i].motivo = "sombra: entraria";
         Diario(lado > 0 ? "SOMBRA_COMPRA" : "SOMBRA_VENDA", g_ativos[i].nome, g_ativos[i].grupo, volume,
                lado > 0 ? tick.ask : tick.bid, sl, tp, risco, 0, "ordens desligadas; nao soma outras sombras");
         continue;
        }
      Enviar(i, tick, volume, sl, tp, risco);
      return;
     }
  }

//+------------------------------------------------------------------+
//| Painel                                                           |
//+------------------------------------------------------------------+
void Linha(const int i, const string texto, const color cor)
  {
   string nome = PREFIXO_OBJ + "L" + IntegerToString(i);
   if(ObjectFind(0, nome) < 0)
     {
      ObjectCreate(0, nome, OBJ_LABEL, 0, 0, 0);
      ObjectSetInteger(0, nome, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, nome, OBJPROP_XDISTANCE, 14);
      ObjectSetInteger(0, nome, OBJPROP_YDISTANCE, 24 + i * 16);
      ObjectSetString(0, nome, OBJPROP_FONT, "Consolas");
      ObjectSetInteger(0, nome, OBJPROP_FONTSIZE, 9);
      ObjectSetInteger(0, nome, OBJPROP_SELECTABLE, false);
     }
   ObjectSetString(0, nome, OBJPROP_TEXT, StringSubstr(texto, 0, 63)); // ate 63 caracteres
   ObjectSetInteger(0, nome, OBJPROP_COLOR, cor);
  }

void Painel()
  {
   string fundo = PREFIXO_OBJ + "FUNDO";
   if(ObjectFind(0, fundo) < 0)
     {
      ObjectCreate(0, fundo, OBJ_RECTANGLE_LABEL, 0, 0, 0);
      ObjectSetInteger(0, fundo, OBJPROP_CORNER, CORNER_LEFT_UPPER);
      ObjectSetInteger(0, fundo, OBJPROP_XDISTANCE, 6);
      ObjectSetInteger(0, fundo, OBJPROP_YDISTANCE, 18);
      ObjectSetInteger(0, fundo, OBJPROP_XSIZE, 470);
      ObjectSetInteger(0, fundo, OBJPROP_BGCOLOR, C'18,22,34');
      ObjectSetInteger(0, fundo, OBJPROP_BORDER_TYPE, BORDER_FLAT);
      ObjectSetInteger(0, fundo, OBJPROP_COLOR, clrGoldenrod);
      ObjectSetInteger(0, fundo, OBJPROP_SELECTABLE, false);
     }
   string motivo;
   bool temporario;
   bool sombra = !InpOperar;
   bool livre = Liberado(!sombra, motivo, temporario);
   int estado = EstadoConta();
   string conta = Testador() ? "TESTE" : estado == 0 ? "DEMO" : estado == 1 ? "REAL" : "sem conexao";
   int l = 0;
   Linha(l++, "RD MULTI 1.01  |  conta " + conta + "  |  regra " +
         (InpRegra == RD_REGRA_TENDENCIA ? "tendencia" : "reversao"), clrGoldenrod);
   if(!livre)
      Linha(l++, "ORDENS PARADAS: " + motivo, clrOrange);
   else if(sombra)
      Linha(l++, "SOMBRA: so registra, ordens desligadas", clrSilver);
   else
      Linha(l++, "ORDENS: LIGADAS" + (estado == 1 ? " EM CONTA REAL" : ""), estado == 1 ? clrTomato : clrLimeGreen);
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   double base = patrimonio * InpBasePercent / 100.0;
   double risco_max = base * InpRiscoPercent / 100.0;
   Linha(l++, StringFormat("Patrimonio %.2f %s | base %.2f | risco/op %.2f", patrimonio,
                           AccountInfoString(ACCOUNT_CURRENCY), base, risco_max), clrWhite);
   double margem = patrimonio > 0 ? AccountInfoDouble(ACCOUNT_MARGIN) / patrimonio * 100.0 : 0.0;
   Linha(l++, StringFormat("Risco aberto %.2f de %.2f | margem %.0f%% de %.0f%%", RiscoAberto(risco_max),
                           base * InpRiscoTotalPercent / 100.0, margem, InpMargemMaxPercent), clrWhite);
   Linha(l++, StringFormat("Hoje %+.1f%% (para em -%.0f%%) | topo %+.1f%% (trava -%.0f%%)", ResultadoDiaPercent(),
                           InpPerdaDiaPercent, QuedaPercent(), InpQuedaMaxPercent), clrWhite);
   int pendentes = 0, feitos = 0, descartados = 0;
   for(int i = 0; i < g_n; i++)
     {
      if(g_ativos[i].estado == RD_PENDENTE)
         pendentes++;
      else if(g_ativos[i].estado == RD_FEITO)
         feitos++;
      else if(g_ativos[i].estado == RD_DESCARTADO)
         descartados++;
     }
   Linha(l++, StringFormat("Ativos %d | posicoes %d | sinais: %d esperam, %d feitos, %d fora", g_n, MinhasPosicoes(),
                           pendentes, feitos, descartados), clrWhite);
   if(g_nao_achados != "")
     {
      string resto = "Nao achados: " + g_nao_achados;
      for(int k = 0; k < 3 && StringLen(resto) > 0; k++)
        {
         Linha(l++, StringSubstr(resto, 0, 63), clrOrangeRed);
         resto = StringLen(resto) > 63 ? "  " + StringSubstr(resto, 63) : "";
        }
     }
   if(g_ultimo_codigo != 0)
      Linha(l++, "Ultima ordem: codigo " + IntegerToString(g_ultimo_codigo) +
            (g_ultimo_codigo == TRADE_RETCODE_DONE ? " (executada)" : ""), clrSilver);
   Linha(l++, StringFormat("%-10s %-6s %8s %12s", "POSICAO", "LADO", "LOTE", "RESULTADO"), clrGoldenrod);
   int posicoes = 0;
   double aberto = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0 || PositionGetInteger(POSITION_MAGIC) != InpMagic)
         continue;
      double resultado = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
      aberto += resultado;
      if(posicoes < 8)
         Linha(l++, StringFormat("%-10s %-6s %8.2f %12.2f", StringSubstr(PositionGetString(POSITION_SYMBOL), 0, 10),
                                 PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? "compra" : "venda",
                                 PositionGetDouble(POSITION_VOLUME), resultado),
               resultado >= 0 ? clrLimeGreen : clrTomato);
      posicoes++;
     }
   if(posicoes == 0)
      Linha(l++, "nenhuma posicao aberta", clrGray);
   else
      Linha(l++, StringFormat("Resultado aberto: %.2f %s%s", aberto, AccountInfoString(ACCOUNT_CURRENCY),
                              posicoes > 8 ? StringFormat(" (%d posicoes)", posicoes) : ""),
            aberto >= 0 ? clrLimeGreen : clrTomato);
   Linha(l++, StringFormat("%-10s %-6s %-6s %s", "SINAL", "LADO", "ESTADO", "MOTIVO"), clrGoldenrod);
   int mostrados = 0;
   for(int i = 0; i < g_n && mostrados < 8; i++)
     {
      if(g_ativos[i].estado == RD_NADA)
         continue;
      string lado = g_ativos[i].sinal > 0 ? "compra" : "venda";
      string situacao = g_ativos[i].estado == RD_PENDENTE ? "espera" :
                        g_ativos[i].estado == RD_FEITO ? "feito" : "fora";
      color cor = g_ativos[i].estado == RD_FEITO ? clrLimeGreen :
                  g_ativos[i].estado == RD_PENDENTE ? clrWhite : clrSilver;
      Linha(l++, StringFormat("%-10s %-6s %-6s %s", StringSubstr(g_ativos[i].nome, 0, 10), lado, situacao,
                              g_ativos[i].motivo), cor);
      mostrados++;
     }
   if(mostrados == 0)
      Linha(l++, "nenhum sinal nesta barra", clrGray);
   Linha(l++, "Regras em teste na demo: sem vantagem comprovada", clrGray);
   Linha(l++, "Parar: crie o arquivo Common\\Files\\" + InpArquivoParar, clrGray);
   for(int i = l; i < g_linhas_painel; i++)
      ObjectDelete(0, PREFIXO_OBJ + "L" + IntegerToString(i));
   g_linhas_painel = l;
   ObjectSetInteger(0, fundo, OBJPROP_YSIZE, 12 + l * 16);
   ChartRedraw();
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpBasePercent < 10.0 || InpBasePercent > 100.0 || InpRiscoPercent <= 0.0 || InpRiscoPercent > 5.0 ||
      InpRiscoTotalPercent < InpRiscoPercent || InpRiscoTotalPercent > 50.0 || InpMargemMaxPercent < 1.0 ||
      InpMargemMaxPercent > 90.0 || InpPerdaDiaPercent <= 0.0 || InpPerdaDiaPercent > 50.0 ||
      InpQuedaMaxPercent <= 0.0 || InpQuedaMaxPercent > 90.0 || InpAtrPeriodo < 2 || InpAtrPeriodo > 100 ||
      InpStopAtr <= 0.0 || InpStopAtr > 20.0 || InpAlvoR <= 0.0 || InpAlvoR > 10.0 || InpRompimento < 2 ||
      InpRompimento > 250 || InpMediaRapida < 2 || InpMediaLenta <= InpMediaRapida || InpMediaLenta > 500 ||
      InpRsiPeriodo < 2 || InpRsiPeriodo > 50 || InpRsiBaixo <= 0.0 || InpRsiAlto >= 100.0 ||
      InpRsiBaixo >= InpRsiAlto || InpValidadeHoras < 1 || InpValidadeHoras > 24 || InpMaxPorGrupo < 1 ||
      InpMaxPorGrupo > 20 || InpMaxSpreadStop <= 0.0 || InpMaxSpreadStop > 100.0 || InpSegundos < 10 ||
      InpSegundos > (Testador() ? 3600 : 60) || InpMagic <= 0)
     {
      Alert("RD_Multi: parametro fora do limite.");
      return INIT_PARAMETERS_INCORRECT;
     }
   // um unico RD_Multi neste computador: o arquivo fica aberto sem compartilhar
   if(!Testador())
     {
      g_trava = FileOpen(ARQUIVO_TRAVA, FILE_WRITE | FILE_BIN | FILE_COMMON);
      if(g_trava == INVALID_HANDLE)
        {
         Alert("Ja existe um RD_Multi rodando neste computador.");
         return INIT_FAILED;
        }
     }
   g_linhas_painel = 0;
   g_login = 0;
   g_servidor = "";
   g_conectado_desde = 0;
   g_recusas = 0;
   g_dia_recusas = "";
   g_ultimo_codigo = 0;
   g_zerar = InpZerarTopo;
   g_trade.SetExpertMagicNumber((ulong)InpMagic);
   g_trade.SetDeviationInPoints(50);
   CarregarAtivos();
   if(g_n == 0)
     {
      Alert("RD_Multi: nenhum ativo da lista existe nesta corretora.");
      if(g_trava != INVALID_HANDLE)
        {
         FileClose(g_trava);
         g_trava = INVALID_HANDLE;
        }
      return INIT_FAILED;
     }
   EventSetTimer(InpSegundos);
   AtualizarConexao();
   if(EstadoConta() == 1)
     {
      if(InpOperar && InpPermitirReal)
         Alert("RD_Multi vai operar em conta REAL.");
      else
         Print("RD MULTI: conta REAL; ordens so com 'Enviar ordens' e 'Permitir conta REAL' ligados.");
     }
   Painel();
   Print("RD MULTI iniciado. ", InpOperar ? "Ordens ligadas" : "Modo sombra (ordens desligadas)", " nos parametros.");
   return INIT_SUCCEEDED;
  }

void OnTimer()
  {
   AtualizarConexao();
   if(g_zerar && EstadoConta() >= 0 && !ContaMudou() && AccountInfoDouble(ACCOUNT_EQUITY) > 0)
     {
      GlobalVariableDel(Chave("TRAVA"));
      GlobalVariableSet(Chave("TOPO"), AccountInfoDouble(ACCOUNT_EQUITY));
      g_zerar = false;
      Print("RD MULTI: topo recomecado agora e trava retirada.");
     }
   AtualizarSinais();
   GarantirStops();
   Abrir();
   if(!Testador() || MQLInfoInteger(MQL_VISUAL_MODE) != 0)
      Painel();
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   for(int i = 0; i < g_n; i++)
     {
      if(g_ativos[i].h_rapida != INVALID_HANDLE)
         IndicatorRelease(g_ativos[i].h_rapida);
      if(g_ativos[i].h_lenta != INVALID_HANDLE)
         IndicatorRelease(g_ativos[i].h_lenta);
      if(g_ativos[i].h_rsi != INVALID_HANDLE)
         IndicatorRelease(g_ativos[i].h_rsi);
     }
   ObjectsDeleteAll(0, PREFIXO_OBJ);
   if(g_trava != INVALID_HANDLE)
     {
      FileClose(g_trava);
      g_trava = INVALID_HANDLE;
     }
   ChartRedraw();
  }
//+------------------------------------------------------------------+

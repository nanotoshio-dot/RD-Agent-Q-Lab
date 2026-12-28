//+------------------------------------------------------------------+
//| RD_Multi.mq5                                                     |
//| Segura o S&P 500 sem alavancagem, a melhor estrategia nos testes,|
//| com um filtro opcional da media de 200 dias. Com as entradas     |
//| ligadas, tambem abre posicoes pela regra escolhida (ranking das  |
//| acoes dos EUA, tendencia ou reversao), com lote pelo risco, stop |
//| e limites de risco somado, margem, grupo, perda do dia e queda   |
//| desde o topo. Conta real so com permissao propria.               |
//| Rode em um unico computador.                                     |
//+------------------------------------------------------------------+
#property copyright "RD-Agent-Q-Lab"
#property version   "2.00"
#property description "v2.0 Long-Short: ranking RD com lado e peso. Segura o S&P 500 sem alavancagem, a melhor estrategia nos testes. Com as entradas ligadas, abre posicoes pela regra escolhida, com lote pelo risco e stop."
#property description "Conta real so com 'Permitir conta REAL' e o numero da conta nos parametros. Sem garantia: o indice ja caiu mais de 50% (2008)."

#include <Trade\Trade.mqh>

enum ENUM_RD_REGRA
  {
   RD_REGRA_TENDENCIA = 0, // Tendencia: rompimento a favor das medias (nao passou no teste)
   RD_REGRA_REVERSAO  = 1, // Reversao: RSI curto extremo a favor da media longa (nao passou no teste)
   RD_REGRA_RANKING   = 2  // Sinais do RD: ranking das acoes dos EUA (perto de 0% ao ano no teste corrigido)
  };

input group "Ordens e conta"
input bool   InpOperar            = true;                      // Enviar ordens (desligado: so registra, modo sombra)
input bool   InpPermitirReal      = false;                     // Permitir conta REAL (so depois do teste e da demo)
input long   InpContaReal         = 0;                         // Numero da conta REAL permitida (exigido em conta real)
input string InpArquivoParar     = "RD\\PARAR_MULTI_v2"; // Se este arquivo (ou RD\PARAR) existir na pasta comum, nao abre nada
input string InpArquivoDiario     = "RD\\rd_multi_v2_ordens.csv"; // Diario (pasta comum)
input long   InpMagic             = 7720272;                   // Identificador das posicoes deste robo

input group "Indice: segurar o S&P 500 (a melhor estrategia nos testes)"
input bool   InpIndice            = true;     // Segurar o indice
input string InpIdxSimbolo        = "US500";  // Indice: nome comum ou o da corretora (US500 acha SP500, SPX500...)
input bool   InpIdxFiltro         = false;    // Filtro: so comprado acima da media diaria (cai menos, rende menos)
input int    InpIdxMediaDias      = 200;      // Media do filtro, em dias
input double InpIdxExposicao      = 100.0;    // Valor maximo em posicoes, indice e outras: % do patrimonio (100 = sem alavancagem)
input string InpIdxHoraInicio     = "16:35";  // Ordens do indice a partir desta hora do servidor (abertura dos EUA)
input string InpIdxHoraFim        = "22:45";  // E ate esta hora do servidor
input long   InpIdxMagic          = 7720273;  // v2.0  // Identificador das posicoes do indice

input group "Capital e risco"
input double InpBasePercent       = 80.0;  // Base: % do patrimonio usada no calculo do risco
input double InpRiscoPercent      = 2.0;   // Risco por operacao: % da base
input double InpRiscoTotalPercent = 10.0;  // Risco somado das posicoes abertas: % da base
input double InpMargemMaxPercent  = 30.0;  // Margem usada maxima: % do patrimonio
input double InpPerdaDiaPercent   = 4.0;   // Perda no dia que para as entradas ate amanha: %
input double InpQuedaMaxPercent   = 15.0;  // Queda desde o topo que trava o robo: %
input int    InpDestravar         = 0;     // Destravar: troque por outro numero (1, 2, 3...) para recomecar o topo uma vez

input group "Stop e alvo"
input int    InpAtrPeriodo        = 14;    // Periodo do ATR (Wilder)
input double InpStopAtr           = 2.0;   // Stop: N x ATR
input double InpAlvoR             = 1.0;   // Alvo: N x a distancia do stop (1 = 1 para 1)

input group "Entrada"
input bool   InpEntradas          = false; // Abrir posicoes pela regra de entrada (desligado: so o indice; as abertas seguem as regras)
input ENUM_RD_REGRA   InpRegra    = RD_REGRA_RANKING;   // Regra de entrada
input ENUM_TIMEFRAMES InpTempo    = PERIOD_D1;          // Tempo grafico dos sinais
input bool   InpVender            = true;  // Permitir vendas
input int    InpRompimento        = 20;    // Tendencia: rompimento de N barras
input int    InpMediaRapida       = 50;    // Tendencia: media rapida
input int    InpMediaLenta        = 200;   // Tendencia e reversao: media longa
input int    InpRsiPeriodo        = 2;     // Reversao: periodo do RSI
input double InpRsiBaixo          = 10.0;  // Reversao: compra com RSI abaixo de
input double InpRsiAlto           = 90.0;  // Reversao: vende com RSI acima de
input int    InpValidadeHoras     = 4;     // Sinal vale N horas de mercado aberto; depois e descartado

input group "Sinais do RD (regra 'Sinais do RD'; como no teste da calibracao)"
input string InpArquivoSinais     = "RD\\rd_sinais.csv"; // Arquivo do ranking (pasta comum)
input string InpMercadoSinais     = "us-sp500";          // Mercado aceito no arquivo
input int    InpMaxIdadeSinal     = 7;     // Ignora rankings com mais de N dias
input int    InpRkMaxPosicoes     = 20;    // Maximo de posicoes, compras e vendas somadas (1 a 20)
input int    InpRkMaxComprasDia   = 10;    // Maximo de entradas por dia, por lado (o teste usou 10)
input double InpRkStopPercent     = 20.0;  // Stop a favor da entrada, em % (compra abaixo, venda acima)
input int    InpRkDias            = 5;     // Fecha a posicao depois de N dias (1 a 60)
input bool   InpRkSairDaLista     = true;  // Fecha quando a acao sai do ranking (como no teste)
input double InpRkAlvoR           = 0.0;   // Alvo em multiplos do stop; 0 = sem alvo (como no teste)
input long   InpAdotarMagic       = 7720271;  // v2.0 // Tambem fecha as posicoes deste identificador (o do RD_Demo); 0 = nenhum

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
#define ARQUIVO_TRAVA "RD\\rd_multi_v2.lock"
#define PREFIXO_GV    "RDM2_"  // v2.0
#define PREFIXO_OBJ   "RDMULTI2_"  // v2.0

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
double   g_topo = 0.0;       // maior patrimonio visto; guardado em arquivo por conta
bool     g_travado = false;  // queda maxima atingida; guardado em arquivo por conta
int      g_destravar = 0;    // ultimo codigo de destravar ja aplicado
long     g_estado_login = 0; // conta cujo estado esta carregado
CTrade   g_trade;

#define MAX_RANKING 100
struct Sinal
  {
   string            ticker;
   string            nome;   // nome na corretora; vazio se nao achado
   string            motivo; // situacao para o painel
   string            lado;   // NOVO: "compra" ou "venda" (default "compra")
   double            peso;   // NOVO: peso normalizado 0..1 (default 1.0/total)
  };
Sinal    g_rk[];             // ranking do RD (regra 'Sinais do RD')
int      g_rk_n = 0;
string   g_rk_data = "";
datetime g_rk_quando = 0;
string   g_rk_conteudo = "";
string   g_rk_erro = "";
string   g_rk_estado = "";   // por que nao abre agora, para o painel
double   g_rk_peso_soma = 0.0; // soma dos pesos do ranking, para normalizar o risco

CTrade   g_trade_idx;        // ordens do indice, com o identificador proprio
string   g_idx = "";         // nome do indice na corretora; vazio se nao achado
string   g_idx_estado = "";  // o que o indice esta esperando, para o painel
bool     g_idx_parado = false;
bool     g_idx_sinal_ok = false;
bool     g_idx_comprado = true;
double   g_idx_media = 0.0;
double   g_idx_fecho = 0.0;
double   g_idx_lotes = 0.0;
double   g_idx_lucro = 0.0;
double   g_idx_alvo = 0.0;
int      g_idx_inicio = 0;
int      g_idx_fim = 0;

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

// conta real so com o interruptor e o numero da conta digitado nos parametros
bool RealPermitida()
  {
   return InpPermitirReal && InpContaReal > 0 && AccountInfoInteger(ACCOUNT_LOGIN) == InpContaReal;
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

// o arquivo deste robo ou o RD\PARAR do RD_Demo: um so arquivo para os dois numa emergencia
bool Pausado()
  {
   if(Testador())
      return false; // no testador nao ha arquivo PARAR, e checar disco a cada ciclo deixa o teste lento
   return FileIsExist(InpArquivoParar, FILE_COMMON) || FileIsExist(InpArquivoParar + ".txt", FILE_COMMON) ||
          FileIsExist("RD\\PARAR", FILE_COMMON) || FileIsExist("RD\\PARAR.txt", FILE_COMMON);
  }

// codigo curto e fixo de um nome, para as chaves caberem em 63 caracteres
string Codigo(const string nome)
  {
   uint h = 5381;
   for(int k = 0; k < StringLen(nome); k++)
      h = ((h << 5) + h) + StringGetCharacter(nome, k);
   return StringFormat("%08X", h);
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
   if(MQLInfoInteger(MQL_OPTIMIZATION) != 0)
      return; // otimizacao: milhares de rodadas, nenhum diario
   int estado = EstadoConta();
   string conta = Testador() ? "TESTE" : estado == 0 ? "DEMO" : estado == 1 ? "REAL" : "-";
   string linha = StringFormat("%s,%s,%s,%s,%s,%.3f,%.5f,%.5f,%.5f,%.2f,%u,%s",
                               TimeToString(TimeLocal(), TIME_DATE | TIME_SECONDS), conta, acao, ativo, g, volume,
                               preco, sl, tp, risco, codigo, texto);
   Print("RD MULTI ", linha);
   // no testador o diario fica na pasta do teste, longe do diario da conta
   int arquivo = FileOpen(InpArquivoDiario, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | (Testador() ? 0 : FILE_COMMON));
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
      if(EstadoConta() < 0 || ContaMudou() || !Sincronizado() || patrimonio <= 0) // so com a conta ja sincronizada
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

// a perda do dia, uma vez atingida, vale ate o dia seguinte mesmo que o resultado melhore
bool PerdaDoDia()
  {
   string chave = Chave("DIA_PARADO");
   double hoje = (double)StringToTime(Hoje());
   if(GlobalVariableCheck(chave) && GlobalVariableGet(chave) == hoje)
      return true;
   double resultado = ResultadoDiaPercent();
   if(resultado > -InpPerdaDiaPercent)
      return false;
   GlobalVariableSet(chave, hoje);
   GlobalVariablesFlush();
   Diario("PARADO_NO_DIA", "-", "-", 0.0, 0.0, 0.0, 0.0, 0.0, 0,
          StringFormat("perda de %.1f%% no dia: sem entradas ate amanha", -resultado));
   return true;
  }

// topo e trava ficam num arquivo por conta na pasta comum: sobrevivem a reinicios e ao tempo
string ArquivoEstado()
  {
   return "RD\\rd_multi_estado_" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + "_" +
          IntegerToString(InpMagic) + ".txt";
  }

void CarregarEstado()
  {
   long login = AccountInfoInteger(ACCOUNT_LOGIN);
   if(login <= 0 || login == g_estado_login)
      return;
   g_estado_login = login;
   g_topo = 0.0;
   g_travado = false;
   g_destravar = 0;
   if(Testador())
      return; // cada teste comeca do zero
   int arquivo = FileOpen(ArquivoEstado(), FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(arquivo == INVALID_HANDLE)
      return;
   while(!FileIsEnding(arquivo))
     {
      string partes[];
      if(StringSplit(FileReadString(arquivo), '=', partes) != 2)
         continue;
      if(partes[0] == "topo")
         g_topo = StringToDouble(partes[1]);
      else if(partes[0] == "travado")
         g_travado = partes[1] == "1";
      else if(partes[0] == "destravar")
         g_destravar = (int)StringToInteger(partes[1]);
     }
   FileClose(arquivo);
  }

void GravarEstado()
  {
   if(Testador() || g_estado_login <= 0)
      return;
   int arquivo = FileOpen(ArquivoEstado(), FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(arquivo == INVALID_HANDLE)
     {
      Print("RD MULTI: nao consegui gravar o topo e a trava, erro ", GetLastError());
      return;
     }
   FileWriteString(arquivo, "topo=" + DoubleToString(g_topo, 2) + "\r\n");
   FileWriteString(arquivo, "travado=" + (g_travado ? "1" : "0") + "\r\n");
   FileWriteString(arquivo, "destravar=" + IntegerToString(g_destravar) + "\r\n");
   FileClose(arquivo);
  }

double Topo()
  {
   CarregarEstado();
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   // so depois de sincronizada: logo ao abrir ou trocar de conta, o MT5 pode mostrar um patrimonio de antes
   if(EstadoConta() >= 0 && !ContaMudou() && Sincronizado() && patrimonio > g_topo && patrimonio > 0)
     {
      bool gravar = g_topo <= 0 || patrimonio > g_topo * 1.001; // grava a cada 0,1% de topo novo
      g_topo = patrimonio;
      if(gravar)
         GravarEstado();
     }
   return g_topo;
  }

double QuedaPercent()
  {
   double topo = Topo();
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   if(topo <= 0 || patrimonio <= 0)
      return 0.0;
   return (patrimonio / topo - 1.0) * 100.0;
  }

// a trava fica ate o usuario trocar o numero de 'Destravar'
bool Travado()
  {
   CarregarEstado();
   if(g_travado)
      return true;
   if(EstadoConta() < 0 || ContaMudou() || !Sincronizado() || AccountInfoDouble(ACCOUNT_EQUITY) <= 0)
      return false;
   double queda = QuedaPercent();
   if(queda > -InpQuedaMaxPercent)
      return false;
   g_travado = true;
   GravarEstado();
   string texto = StringFormat("RD_Multi TRAVADO: o patrimonio caiu %.1f%% desde o topo. Nenhuma entrada nova.", -queda);
   Alert(texto);
   SendNotification(texto);
   Diario("TRAVA", "-", "-", 0.0, 0.0, 0.0, 0.0, 0.0, 0, texto);
   return true;
  }

// destravar so uma vez por numero novo, e so com a conta conectada e sincronizada
void AplicarDestravar()
  {
   if(InpDestravar <= 0 || EstadoConta() < 0 || ContaMudou() || !Sincronizado() || AccountInfoDouble(ACCOUNT_EQUITY) <= 0)
      return;
   CarregarEstado();
   if(g_destravar == InpDestravar)
      return;
   g_destravar = InpDestravar;
   g_travado = false;
   g_topo = AccountInfoDouble(ACCOUNT_EQUITY);
   GravarEstado();
   Print("RD MULTI: topo recomecado agora e trava retirada (codigo ", InpDestravar, ").");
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
   // a queda maxima e conferida antes de tudo, para travar mesmo com Algo Trading desligado ou PARAR
   if(Travado())
     {
      motivo = StringFormat("TRAVADO: queda de %.0f%% do topo", InpQuedaMaxPercent);
      return false;
     }
   if(para_ordem)
     {
      if(estado == 1 && !RealPermitida())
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
   if(PerdaDoDia())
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
   // no testador com "so precos de abertura" o tick e o da abertura da barra
   return (Testador() || TimeTradeServer() - tick.time <= 600) && SessaoAberta(nome);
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

// grupo padrao: a pasta do ativo na corretora (ex.: Forex\Majors); sem pasta, o tipo de calculo
string GrupoPadrao(const string nome)
  {
   string caminho = SymbolInfoString(nome, SYMBOL_PATH);
   for(int k = StringLen(caminho) - 1; k > 0; k--)
      if(StringGetCharacter(caminho, k) == '\\')
         return StringSubstr(caminho, 0, k);
   return "geral " + IntegerToString(SymbolInfoInteger(nome, SYMBOL_TRADE_CALC_MODE));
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

// existe na corretora, nao e ativo personalizado e aceita abrir posicao
bool Existe(const string nome)
  {
   bool personalizado = false;
   if(StringLen(nome) == 0 || !SymbolExist(nome, personalizado) || personalizado)
      return false;
   long modo = SymbolInfoInteger(nome, SYMBOL_TRADE_MODE);
   return modo != SYMBOL_TRADE_MODE_DISABLED && modo != SYMBOL_TRADE_MODE_CLOSEONLY;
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
   // acoes que algumas corretoras chamam pelo nome da empresa
   if(u == "AMZN")
      return "AMAZON";
   if(u == "CSCO")
      return "CISCO";
   if(u == "DIS")
      return "DISNEY";
   if(u == "INTC")
      return "INTEL";
   if(u == "NVDA")
      return "NVIDIA";
   if(u == "BABA")
      return "ALIBABA";
   if(u == "BIDU")
      return "BAIDU";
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
   string nome = InpUsarObservacao ? (Existe(item) ? item : "") : AcharNome(item);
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

// valor do indicador na barra fechada, lido pela hora da barra; false enquanto o
// indicador ainda nao calculou a barra nova (o sinal e lido de novo no proximo ciclo)
bool Valor(const string nome, const int handle, double &valor)
  {
   if(handle == INVALID_HANDLE || BarsCalculated(handle) < Bars(nome, InpTempo))
      return false;
   datetime t1 = iTime(nome, InpTempo, 1);
   double buf[];
   if(t1 <= 0 || CopyBuffer(handle, 0, t1, 1, buf) != 1)
      return false;
   valor = buf[0];
   return valor != EMPTY_VALUE;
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
   if(fechamento <= 0 || !Valor(a.nome, a.h_lenta, lenta) || lenta <= 0)
      return false;
   a.atr = atr;
   if(InpRegra == RD_REGRA_TENDENCIA)
     {
      double rapida = 0.0;
      if(!Valor(a.nome, a.h_rapida, rapida) || rapida <= 0)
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
      if(!Valor(a.nome, a.h_rsi, rsi))
         return false;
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

// marca do sinal desta barra: 1 enviado, 2 descartado, 3 registrado na sombra
#define MARCA_ENVIADO    1.0
#define MARCA_DESCARTADO 2.0
#define MARCA_SOMBRA     3.0

string ChaveSinal(const int i)
  {
   return Chave("S" + Codigo(g_ativos[i].nome) + "_" + IntegerToString((long)(g_ativos[i].barra / 60)));
  }

// o que ja foi feito com o sinal desta barra, inclusive antes de um reinicio: 0 nada, ou a marca
int Usado(const int i)
  {
   string chave = ChaveSinal(i);
   if(GlobalVariableCheck(chave))
      return (int)GlobalVariableGet(chave);
   if(!HistorySelect(g_ativos[i].barra, TimeTradeServer() + 86400))
      return (int)MARCA_ENVIADO; // sem historico, nao entra
   for(int k = HistoryDealsTotal() - 1; k >= 0; k--)
     {
      ulong negocio = HistoryDealGetTicket(k);
      if(negocio > 0 && HistoryDealGetInteger(negocio, DEAL_MAGIC) == InpMagic &&
         HistoryDealGetString(negocio, DEAL_SYMBOL) == g_ativos[i].nome &&
         HistoryDealGetInteger(negocio, DEAL_ENTRY) == DEAL_ENTRY_IN)
         return (int)MARCA_ENVIADO;
     }
   return 0;
  }

void Descartar(const int i, const string motivo)
  {
   if(g_ativos[i].barra > 0)
      GlobalVariableSet(ChaveSinal(i), MARCA_DESCARTADO); // descartado nao volta depois de um reinicio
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
      if(g_ativos[i].estado != RD_PENDENTE)
         continue;
      int marca = Usado(i);
      if(marca == (int)MARCA_ENVIADO)
        {
         g_ativos[i].estado = RD_FEITO;
         g_ativos[i].motivo = "ja enviado";
        }
      else if(marca == (int)MARCA_DESCARTADO)
        {
         g_ativos[i].estado = RD_DESCARTADO;
         g_ativos[i].motivo = "descartado antes";
        }
      else if(marca == (int)MARCA_SOMBRA)
        {
         g_ativos[i].estado = RD_FEITO;
         g_ativos[i].motivo = "sombra: ja registrado";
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
      string nome = PositionGetString(POSITION_SYMBOL);
      int k = IndiceDe(nome);
      // posicao de um ativo que saiu das listas conta pelo grupo padrao dele
      if((k >= 0 ? g_ativos[k].grupo : GrupoPadrao(nome)) == grupo)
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
   if(estado == 1 && !RealPermitida())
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
      if(!Cotacao(nome, tick) || !PodeTentar(Chave("P" + Codigo(IntegerToString((long)ticket))), 300))
         continue;
      bool feito = false;
      double atr = 0.0;
      bool por_ranking = InpRegra == RD_REGRA_RANKING; // na regra do ranking, o stop e em % da entrada, compra ou venda
      if(por_ranking || AtrWilder(nome, atr))
        {
         double distancia = por_ranking ? abertura * InpRkStopPercent / 100.0 : InpStopAtr * atr;
         double sl = Arredondar(nome, compra ? abertura - distancia : abertura + distancia);
         bool valido = compra ? sl < tick.bid : sl > tick.ask;
         if(valido && g_trade.PositionModify(ticket, sl, tp) && g_trade.ResultRetcode() == TRADE_RETCODE_DONE)
           {
            Diario("STOP", nome, "-", volume, abertura, sl, tp, 0.0, g_trade.ResultRetcode(),
                   (compra ? "compra " : "venda ") + "stop colocado");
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

string Calcular(const int i, const MqlTick &tick, double &volume, double &sl, double &tp, double &risco, bool &espera);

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
   // os limites de capital primeiro, com o ultimo preco conhecido (vale com o mercado fechado):
   // um sinal que nao cabe e descartado agora, nunca fica esperando o mercado abrir
   if(!SymbolInfoTick(nome, tick) || tick.ask <= 0 || tick.bid <= 0)
     {
      espera = true;
      return "sem cotacao";
     }
   string porque = Calcular(i, tick, volume, sl, tp, risco, espera);
   if(porque != "")
      return porque;
   // so depois o que e passageiro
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
   if(tick.ask - tick.bid > InpStopAtr * g_ativos[i].atr * InpMaxSpreadStop / 100.0)
     {
      espera = true;
      return "spread alto";
     }
   // de novo com o preco de agora, que e o da ordem
   porque = Calcular(i, tick, volume, sl, tp, risco, espera);
   if(porque != "")
      return porque;
   double minimo = (double)SymbolInfoInteger(nome, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(nome, SYMBOL_POINT);
   if((lado > 0 && (tick.bid - sl < minimo || tp - tick.bid < minimo)) ||
      (lado < 0 && (sl - tick.ask < minimo || tick.ask - tp < minimo)))
      return "stop perto demais";
   return "";
  }

//+------------------------------------------------------------------+
//| Lote, stop, alvo e risco a partir do tick; confere o lote minimo,|
//| o risco somado e a margem. Retorno vazio: cabe nos limites.      |
//+------------------------------------------------------------------+
string Calcular(const int i, const MqlTick &tick, double &volume, double &sl, double &tp, double &risco, bool &espera)
  {
   string nome = g_ativos[i].nome;
   int lado = g_ativos[i].sinal;
   double distancia = InpStopAtr * g_ativos[i].atr;
   if(distancia <= 0)
      return "ATR invalido";
   double entrada = lado > 0 ? tick.ask : tick.bid;
   sl = Arredondar(nome, lado > 0 ? entrada - distancia : entrada + distancia);
   tp = Arredondar(nome, lado > 0 ? entrada + InpAlvoR * distancia : entrada - InpAlvoR * distancia);
   if(sl <= 0 || tp <= 0)
      return "stop invalido";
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

// true se uma ordem foi enviada a corretora neste ciclo
bool Enviar(const int i, const MqlTick &tick, const double volume, const double sl, const double tp, const double risco)
  {
   string nome = g_ativos[i].nome;
   int lado = g_ativos[i].sinal;
   double entrada = lado > 0 ? tick.ask : tick.bid;
   // marcado antes de enviar: uma queda ou reinicio nunca envia duas vezes
   if(GlobalVariableSet(ChaveSinal(i), MARCA_ENVIADO) == 0)
     {
      Descartar(i, "nao consegui marcar o sinal");
      return false;
     }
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
      // nada foi executado: devolve a vez e espera 15 minutos
      GlobalVariableDel(ChaveSinal(i));
      g_ativos[i].espera_ate = TimeLocal() + 900;
      g_ativos[i].motivo = "mercado fechado na ordem";
     }
   else if(codigo == TRADE_RETCODE_REQUOTE || codigo == TRADE_RETCODE_PRICE_CHANGED ||
           codigo == TRADE_RETCODE_PRICE_OFF || codigo == TRADE_RETCODE_TOO_MANY_REQUESTS)
     {
      // preco mudou ou servidor ocupado: nada executado, tenta de novo em 1 minuto, sem contar como recusa
      GlobalVariableDel(ChaveSinal(i));
      g_ativos[i].espera_ate = TimeLocal() + 60;
      g_ativos[i].motivo = "preco mudou, tenta de novo";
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
   return true;
  }

// primeira negociacao do ativo desde a abertura da barra do sinal, pelo M1: o prazo do sinal
// conta dali, mesmo depois de um reinicio ou de o terminal ficar desligado; 0 se ainda nao houve
datetime PrimeiraNegociacao(const string nome, const datetime desde)
  {
   MqlRates m[];
   if(CopyRates(nome, PERIOD_M1, desde, TimeTradeServer(), m) <= 0)
      return 0;
   return m[0].time;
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
      // o prazo conta a partir da primeira negociacao depois do sinal
      if(g_ativos[i].aberto_desde == 0)
        {
         datetime primeira = PrimeiraNegociacao(g_ativos[i].nome, g_ativos[i].barra);
         if(primeira > 0)
            g_ativos[i].aberto_desde = primeira;
         else if(Cotacao(g_ativos[i].nome, tick))
            g_ativos[i].aberto_desde = TimeTradeServer();
        }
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
         GlobalVariableSet(ChaveSinal(i), MARCA_SOMBRA); // um reinicio nao registra de novo
         g_ativos[i].estado = RD_FEITO;
         g_ativos[i].motivo = "sombra: entraria";
         Diario(lado > 0 ? "SOMBRA_COMPRA" : "SOMBRA_VENDA", g_ativos[i].nome, g_ativos[i].grupo, volume,
                lado > 0 ? tick.ask : tick.bid, sl, tp, risco, 0, "ordens desligadas; nao soma outras sombras");
         continue;
        }
      if(Enviar(i, tick, volume, sl, tp, risco))
         return; // uma ordem por ciclo
     }
  }

//+------------------------------------------------------------------+
//| Regra 'Sinais do RD': le o ranking calibrado que o Linux grava   |
//| todo dia e opera long-short na ordem da lista: compra ou vende   |
//| cada sinal pelo lado e peso, com stop em %, fecha em N dias ou    |
//| quando o ativo sai da lista naquele lado.                         |
//| O lote e calculado pelo risco, ponderado pelo peso e limitado     |
//| pelas travas do robo.                                             |
//+------------------------------------------------------------------+
// acao cotada em USD: nunca um par de moedas
bool AcaoDosEUA(const string nome)
  {
   ENUM_SYMBOL_CALC_MODE modo = (ENUM_SYMBOL_CALC_MODE)SymbolInfoInteger(nome, SYMBOL_TRADE_CALC_MODE);
   if(modo == SYMBOL_CALC_MODE_FOREX || modo == SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE)
      return false;
   return SymbolInfoString(nome, SYMBOL_CURRENCY_PROFIT) == "USD";
  }

// segundos de negociacao no dia da semana, somando as sessoes
long SegundosDeSessao(const string nome, const ENUM_DAY_OF_WEEK dia)
  {
   long total = 0;
   for(uint i = 0; i < 16; i++)
     {
      datetime de, ate;
      if(!SymbolInfoSessionTrade(nome, dia, i, de, ate))
         break;
      if(ate > de)
         total += (long)(ate - de);
     }
   return total;
  }

// versao 24/7 ou 24h de uma acao (negocia no sabado ou mais de 20 horas por dia): o horario dela nao e o
// da bolsa e a janela de compra cairia de madrugada, entao o ranking nao a usa
bool Opera24x7(const string nome)
  {
   bool estava = (bool)SymbolInfoInteger(nome, SYMBOL_SELECT);
   if(!estava)
      SymbolSelect(nome, true);
   bool fora = SegundosDeSessao(nome, SATURDAY) > 0 || SegundosDeSessao(nome, WEDNESDAY) > 20 * 3600;
   if(!estava && fora)
      SymbolSelect(nome, false);
   return fora;
  }

void ResolverRanking()
  {
   if(ArraySize(g_todos) == 0)
      CarregarTodos();
   for(int j = 0; j < g_rk_n; j++)
     {
      if(g_rk[j].nome != "")
         continue;
      string nome = AcharNome(g_rk[j].ticker);
      bool so247 = (nome != "" && Opera24x7(nome));
      if(nome != "" && !so247 && AcaoDosEUA(nome) && !Excluido(nome))
        {
         g_rk[j].nome = nome;
         SymbolSelect(nome, true);
         g_rk[j].motivo = "";
        }
      else
         g_rk[j].motivo = so247 ? "so existe na versao 24/7" : "nao existe na corretora";
     }
  }

// so um arquivo completo, do mercado certo e nao mais antigo substitui o anterior
void CarregarRanking()
  {
   int arquivo = FileOpen(InpArquivoSinais, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ);
   if(arquivo == INVALID_HANDLE)
     {
      g_rk_erro = "arquivo do ranking nao encontrado";
      return;
     }
   string linhas[];
   int n = 0;
   string conteudo = "";
   while(!FileIsEnding(arquivo) && n <= MAX_RANKING + 1)
     {
      string linha = FileReadString(arquivo);
      if(StringLen(linha) == 0)
         continue;
      ArrayResize(linhas, n + 1);
      linhas[n++] = linha;
      conteudo += linha + ";";
     }
   FileClose(arquivo);
   if(conteudo == g_rk_conteudo)
     {
      g_rk_erro = "";
      return;
     }
   int total = n - 1;
   if(total < 1 || total > MAX_RANKING || StringFind(linhas[0], "data_sinal,mercado,") != 0)
     {
      g_rk_erro = "ranking vazio, longo ou sem cabecalho";
      return;
     }
   Sinal novos[];
   ArrayResize(novos, total);
   string data = "";
   for(int i = 1; i <= total; i++)
     {
      string campo[];
      int ncampos = StringSplit(linhas[i], ',', campo);
      if(ncampos < 7 || ncampos > 9 || StringLen(campo[0]) != 10 || StringLen(campo[3]) == 0 ||
         campo[1] != InpMercadoSinais || campo[2] != IntegerToString(i) || campo[6] != IntegerToString(total))
        {
         g_rk_erro = "ranking incompleto ou invalido";
         return;
        }
      if(data == "")
         data = campo[0];
      if(campo[0] != data)
        {
         g_rk_erro = "datas diferentes no ranking";
         return;
        }
      for(int k = 0; k < i - 1; k++)
         if(novos[k].ticker == campo[3])
           {
            g_rk_erro = "acao repetida no ranking";
            return;
           }
      string lado = "compra";
      if(ncampos >= 8 && StringLen(campo[7]) > 0)
        {
         lado = campo[7];
         StringToLower(lado);
         if(lado != "compra" && lado != "venda")
           {
            g_rk_erro = "lado invalido no ranking";
            return;
           }
        }
      double peso = 1.0 / total;
      if(ncampos >= 9 && StringLen(campo[8]) > 0)
        {
         double lido = StringToDouble(campo[8]);
         if(!MathIsValidNumber(lido) || lido <= 0.0)
           {
            g_rk_erro = "peso invalido no ranking";
            return;
           }
         peso = lido;
        }
      novos[i - 1].ticker = campo[3];
      novos[i - 1].nome = "";
      novos[i - 1].motivo = "";
      novos[i - 1].lado = lado;
      novos[i - 1].peso = peso;
     }
   double soma_pesos = 0.0;
   for(int i = 0; i < total; i++)
      soma_pesos += novos[i].peso;
   if(!MathIsValidNumber(soma_pesos) || soma_pesos <= 0.0)
     {
      soma_pesos = 1.0;
      for(int i = 0; i < total; i++)
         novos[i].peso = 1.0 / total;
     }
   string com_pontos = data;
   StringReplace(com_pontos, "-", ".");
   datetime quando = StringToTime(com_pontos);
   if(TimeToString(quando, TIME_DATE) != com_pontos || quando > TimeLocal())
     {
      g_rk_erro = "data invalida no ranking";
      return;
     }
   if(g_rk_quando > 0 && quando < g_rk_quando)
     {
      g_rk_erro = "ranking mais antigo que o atual";
      return;
     }
   ArrayResize(g_rk, total);
   for(int i = 0; i < total; i++)
      g_rk[i] = novos[i];
   g_rk_n = total;
   g_rk_data = data;
   g_rk_quando = quando;
   g_rk_conteudo = conteudo;
   g_rk_erro = "";
   g_rk_peso_soma = soma_pesos;
   ResolverRanking();
   Print("RD MULTI: ranking de ", data, " com ", total, " acoes carregado");
  }

int IdadeRanking()
  {
   return g_rk_quando <= 0 ? 9999 : (int)((TimeLocal() - g_rk_quando) / 86400);
  }

bool RankingValido(string &motivo)
  {
   if(g_rk_erro != "")
      motivo = g_rk_erro;
   else if(g_rk_n == 0)
      motivo = "sem ranking";
   else if(IdadeRanking() > InpMaxIdadeSinal)
      motivo = "ranking vencido: o Linux nao atualizou";
   else
     {
      motivo = "";
      return true;
     }
   return false;
  }

bool EhVendaRanking(const int j)
  {
   return g_rk[j].lado == "venda";
  }

// a acao da posicao (nome na corretora) esta no ranking atual, naquele lado?
bool NaLista(const string nome, const bool compra)
  {
   string n = Normalizar(nome);
   bool venda = !compra;
   for(int j = 0; j < g_rk_n; j++)
     {
      if(EhVendaRanking(j) != venda)
         continue;
      if(g_rk[j].nome == nome)
         return true;
      string t = Normalizar(g_rk[j].ticker);
      if(n == t || n == t + "US" || n == t + "NAS" || n == t + "NYSE")
         return true;
     }
   return false;
  }

// posicao deste robo ou adotada (as do RD_Demo, que este robo substitui)
bool MinhaOuAdotada(const long magic)
  {
   return magic == InpMagic || (InpAdotarMagic > 0 && magic == InpAdotarMagic);
  }

// posicao no ativo daquele lado (compra/venda), deste robo ou adotada; outro robo no mesmo lado conta como outro
bool TemPosicaoNoLado(const string nome, const bool compra, bool &outro)
  {
   bool minha = false;
   outro = false;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0 || PositionGetString(POSITION_SYMBOL) != nome)
         continue;
      bool pos_compra = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY;
      if(pos_compra != compra)
         continue;
      if(MinhaOuAdotada(PositionGetInteger(POSITION_MAGIC)))
         minha = true;
      else
         outro = true;
     }
   return minha;
  }

// posicoes em acoes deste robo e as adotadas (contam no maximo de posicoes)
int PosicoesRanking()
  {
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
      if(PositionGetTicket(i) > 0 && MinhaOuAdotada(PositionGetInteger(POSITION_MAGIC)) &&
         AcaoDosEUA(PositionGetString(POSITION_SYMBOL)))
         n++;
   return n;
  }

string ChaveCompras(const string lado)
  {
   return Chave("C" + (lado == "venda" ? "V" : "C") + IntegerToString((long)(StringToTime(Hoje()) / 86400)));
  }

// entradas de hoje naquele lado (compra ou venda): o maior entre o contador e o historico da conta
int ComprasHoje(const string lado)
  {
   bool venda = lado == "venda";
   string chave = ChaveCompras(lado);
   int contador = GlobalVariableCheck(chave) ? (int)GlobalVariableGet(chave) : 0;
   int historico = 0;
   if(HistorySelect(StringToTime(Hoje()), TimeTradeServer() + 86400))
      for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
        {
         ulong negocio = HistoryDealGetTicket(i);
         if(negocio <= 0 || !MinhaOuAdotada(HistoryDealGetInteger(negocio, DEAL_MAGIC)) ||
            HistoryDealGetInteger(negocio, DEAL_ENTRY) != DEAL_ENTRY_IN)
            continue;
         ENUM_DEAL_TYPE tipo = (ENUM_DEAL_TYPE)HistoryDealGetInteger(negocio, DEAL_TYPE);
         if((venda && tipo == DEAL_TYPE_SELL) || (!venda && tipo == DEAL_TYPE_BUY))
            historico++;
        }
   return contador > historico ? contador : historico;
  }

string ChaveRanking(const int j)
  {
   string lado = EhVendaRanking(j) ? "V" : "C";
   return Chave("R" + Codigo(g_rk[j].ticker) + lado + "_" + IntegerToString((long)(g_rk_quando / 86400)));
  }

// ja usada com este ranking e lado (inclusive antes de um reinicio): depois de um stop nao reabre
bool UsadaNoRanking(const int j)
  {
   if(GlobalVariableCheck(ChaveRanking(j)))
      return true;
   if(!HistorySelect(g_rk_quando, TimeTradeServer() + 86400))
      return true; // sem historico, nao entra
   bool venda = EhVendaRanking(j);
   for(int k = HistoryDealsTotal() - 1; k >= 0; k--)
     {
      ulong negocio = HistoryDealGetTicket(k);
      if(negocio <= 0 || !MinhaOuAdotada(HistoryDealGetInteger(negocio, DEAL_MAGIC)) ||
         HistoryDealGetString(negocio, DEAL_SYMBOL) != g_rk[j].nome ||
         HistoryDealGetInteger(negocio, DEAL_ENTRY) != DEAL_ENTRY_IN)
         continue;
      ENUM_DEAL_TYPE tipo = (ENUM_DEAL_TYPE)HistoryDealGetInteger(negocio, DEAL_TYPE);
      if((venda && tipo == DEAL_TYPE_SELL) || (!venda && tipo == DEAL_TYPE_BUY))
         return true;
     }
   return false;
  }

// fecha por prazo sempre; por sair da lista so com um ranking valido
void FecharRanking()
  {
   if(!PodeProteger() || Pausado())
      return;
   string porque;
   bool lista = RankingValido(porque);
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !MinhaOuAdotada(PositionGetInteger(POSITION_MAGIC)))
         continue;
      string nome = PositionGetString(POSITION_SYMBOL);
      if(!AcaoDosEUA(nome))
         continue; // posicoes de outras regras ficam com o stop e o alvo delas
      bool compra = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY;
      long dias = (long)(TimeTradeServer() - (datetime)PositionGetInteger(POSITION_TIME)) / 86400;
      bool venceu = dias >= InpRkDias;
      bool saiu = InpRkSairDaLista && lista && !NaLista(nome, compra);
      if(!venceu && !saiu)
         continue;
      MqlTick tick;
      if(!Cotacao(nome, tick) || !PodeTentar(Chave("F" + Codigo(IntegerToString((long)ticket))), 300))
         continue;
      double volume = PositionGetDouble(POSITION_VOLUME);
      g_trade.SetTypeFillingBySymbol(nome);
      g_trade.PositionClose(ticket);
      Diario("FECHAR", nome, "ranking", volume, compra ? tick.bid : tick.ask, 0.0, 0.0, 0.0, g_trade.ResultRetcode(),
             (compra ? "compra " : "venda ") +
             (venceu ? StringFormat("prazo de %d dias", InpRkDias) : "saiu do ranking"));
     }
  }

// stop, alvo e lote de uma entrada pelo ranking (compra ou venda), ponderado pelo peso; vazio se cabe nos limites
string PlanejarRanking(const int j, const MqlTick &tick, double &volume, double &sl, double &tp, double &risco)
  {
   string nome = g_rk[j].nome;
   bool venda = EhVendaRanking(j);
   if(venda && !InpVender)
      return "venda desligada";
   long modo = SymbolInfoInteger(nome, SYMBOL_TRADE_MODE);
   if(modo == SYMBOL_TRADE_MODE_DISABLED || modo == SYMBOL_TRADE_MODE_CLOSEONLY ||
      (venda && modo == SYMBOL_TRADE_MODE_LONGONLY) || (!venda && modo == SYMBOL_TRADE_MODE_SHORTONLY))
      return venda ? "venda bloqueada no ativo" : "compra bloqueada no ativo";
   if((SymbolInfoInteger(nome, SYMBOL_ORDER_MODE) & SYMBOL_ORDER_SL) == 0)
      return "ativo sem stop na ordem";
   double entrada = venda ? tick.bid : tick.ask;
   double distancia = entrada * InpRkStopPercent / 100.0;
   if(tick.ask - tick.bid > distancia * InpMaxSpreadStop / 100.0)
      return "spread alto";
   sl = Arredondar(nome, venda ? entrada + distancia : entrada - distancia);
   tp = InpRkAlvoR > 0 ? Arredondar(nome, venda ? entrada - InpRkAlvoR * distancia : entrada + InpRkAlvoR * distancia) : 0.0;
   double minimo = (double)SymbolInfoInteger(nome, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(nome, SYMBOL_POINT);
   bool sl_ok = venda ? sl > tick.ask + minimo : sl < tick.bid - minimo;
   bool tp_ok = tp <= 0 || (venda ? tp < tick.ask - minimo : tp > tick.bid + minimo);
   if(sl <= 0 || !sl_ok || !tp_ok)
      return "stop invalido";
   ENUM_ORDER_TYPE tipo = venda ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
   double resultado = 0.0;
   if(!OrderCalcProfit(tipo, nome, 1.0, entrada, sl, resultado) || resultado >= 0)
      return "sem calculo de risco";
   double perda_lote = -resultado;
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   double base = patrimonio * InpBasePercent / 100.0;
   double risco_max = base * InpRiscoPercent / 100.0;
   double risco_total = base * InpRiscoTotalPercent / 100.0;
   double soma = g_rk_peso_soma > 0.0 ? g_rk_peso_soma : 1.0;
   double fracao = g_rk[j].peso / soma;
   if(!MathIsValidNumber(fracao) || fracao <= 0.0)
      fracao = g_rk_n > 0 ? 1.0 / g_rk_n : 0.0;
   // o peso do ranking reparte o risco total; cada entrada ainda respeita o risco maximo por operacao
   double risco_alvo = MathMin(risco_max, risco_total * fracao);
   double passo = SymbolInfoDouble(nome, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(nome, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(nome, SYMBOL_VOLUME_MAX);
   if(passo <= 0 || vmin <= 0 || vmax <= 0 || risco_alvo <= 0)
      return "volume invalido no ativo";
   volume = MathFloor(risco_alvo / perda_lote / passo + 1e-9) * passo;
   volume = MathMin(volume, vmax);
   double limite = SymbolInfoDouble(nome, SYMBOL_VOLUME_LIMIT);
   if(limite > 0)
      volume = MathMin(volume, limite);
   volume = NormalizeDouble(volume, CasasVolume(passo));
   if(volume < vmin)
      return "lote minimo arrisca mais que o limite";
   risco = perda_lote * volume;
   if(RiscoAberto(risco_max) + risco > risco_total + 1e-9)
      return "limite de risco somado";
   double margem = 0.0;
   if(!OrderCalcMargin(tipo, nome, volume, entrada, margem))
      return "sem calculo de margem";
   if(AccountInfoDouble(ACCOUNT_MARGIN) + margem > patrimonio * InpMargemMaxPercent / 100.0 ||
      margem > AccountInfoDouble(ACCOUNT_MARGIN_FREE))
      return "limite de margem";
   return "";
  }

void EnviarRanking(const int j, const MqlTick &tick, const double volume, const double sl, const double tp,
                   const double risco)
  {
   string nome = g_rk[j].nome;
   bool venda = EhVendaRanking(j);
   string chave_hoje = ChaveCompras(g_rk[j].lado);
   int antes = ComprasHoje(g_rk[j].lado);
   // marcado antes de enviar: uma queda ou reinicio nunca abre duas vezes
   if(GlobalVariableSet(ChaveRanking(j), 1.0) == 0)
     {
      g_rk[j].motivo = venda ? "nao consegui marcar a venda" : "nao consegui marcar a compra";
      return;
     }
   if(GlobalVariableSet(chave_hoje, antes + 1) == 0)
     {
      GlobalVariableDel(ChaveRanking(j));
      g_rk[j].motivo = venda ? "nao consegui marcar a venda" : "nao consegui marcar a compra";
      return;
     }
   GlobalVariablesFlush();
   g_trade.SetTypeFillingBySymbol(nome);
   if(venda)
      g_trade.Sell(volume, nome, 0.0, sl, tp, "RDM ranking " + g_rk_data);
   else
      g_trade.Buy(volume, nome, 0.0, sl, tp, "RDM ranking " + g_rk_data);
   uint codigo = g_trade.ResultRetcode();
   g_ultimo_codigo = codigo;
   if(codigo == TRADE_RETCODE_MARKET_CLOSED || codigo == TRADE_RETCODE_CONNECTION || codigo == TRADE_RETCODE_REQUOTE ||
      codigo == TRADE_RETCODE_PRICE_CHANGED || codigo == TRADE_RETCODE_PRICE_OFF ||
      codigo == TRADE_RETCODE_TOO_MANY_REQUESTS)
     {
      // nada executado: devolve a vez e tenta no proximo ciclo
      GlobalVariableDel(ChaveRanking(j));
      GlobalVariableSet(chave_hoje, antes);
      g_rk[j].motivo = "tenta de novo";
     }
   else if(codigo == TRADE_RETCODE_DONE || codigo == TRADE_RETCODE_DONE_PARTIAL || codigo == TRADE_RETCODE_PLACED)
     {
      g_recusas = 0;
      g_rk[j].motivo = venda ? "vendida" : "comprada";
     }
   else
     {
      if(codigo != TRADE_RETCODE_TIMEOUT)
        {
         g_recusas++;
         g_dia_recusas = Hoje();
        }
      g_rk[j].motivo = codigo == TRADE_RETCODE_TIMEOUT ? "sem confirmacao" : "recusada " + IntegerToString(codigo);
     }
   Diario(venda ? "VENDER" : "COMPRAR", nome, "ranking " + g_rk_data, volume, venda ? tick.bid : tick.ask, sl, tp,
          risco, codigo, g_rk[j].lado + " peso " + DoubleToString(g_rk[j].peso, 6) + " " + g_rk[j].motivo);
  }

// compra ou vende na ordem do ranking, no maximo uma por ciclo, so nas primeiras horas do pregao (como no teste)
void AbrirRanking()
  {
   string motivo;
   bool temporario;
   bool sombra = !InpOperar;
   if(!Liberado(!sombra, motivo, temporario) || !RankingValido(motivo))
     {
      g_rk_estado = motivo;
      return;
     }
   if(PosicoesRanking() >= InpRkMaxPosicoes)
     {
      g_rk_estado = "limite de posicoes atingido";
      return;
     }
   int hoje_compra = ComprasHoje("compra");
   int hoje_venda = ComprasHoje("venda");
   bool pode_compra = hoje_compra < InpRkMaxComprasDia;
   bool pode_venda = InpVender && hoje_venda < InpRkMaxComprasDia;
   if(!pode_compra && !pode_venda)
     {
      g_rk_estado = "limite de entradas do dia atingido";
      return;
     }
   g_rk_estado = "";
   for(int j = 0; j < g_rk_n; j++)
     {
      string nome = g_rk[j].nome;
      if(nome == "")
         continue;
      bool venda = EhVendaRanking(j);
      if(venda && !InpVender)
        {
         g_rk[j].motivo = "venda desligada";
         continue;
        }
      if((venda ? hoje_venda : hoje_compra) >= InpRkMaxComprasDia)
        {
         g_rk[j].motivo = venda ? "limite de vendas do dia atingido" : "limite de compras do dia atingido";
         continue;
        }
      bool outro = false;
      if(TemPosicaoNoLado(nome, !venda, outro))
        {
         g_rk[j].motivo = "aberta";
         continue;
        }
      if(outro)
        {
         g_rk[j].motivo = "posicao de outro robo";
         continue;
        }
      if(UsadaNoRanking(j))
        {
         if(g_rk[j].motivo == "" || g_rk[j].motivo == "aberta")
            g_rk[j].motivo = "ja usada neste ranking";
         continue;
        }
      MqlTick tick;
      if(!Cotacao(nome, tick))
        {
         g_rk[j].motivo = "mercado fechado";
         continue;
        }
      datetime primeira = PrimeiraNegociacao(nome, iTime(nome, PERIOD_D1, 0));
      if(primeira > 0 && TimeTradeServer() - primeira > (long)InpValidadeHoras * 3600)
        {
         g_rk[j].motivo = "fora da janela da abertura";
         continue;
        }
      double volume = 0.0, sl = 0.0, tp = 0.0, risco = 0.0;
      string porque = PlanejarRanking(j, tick, volume, sl, tp, risco);
      if(porque != "")
        {
         g_rk[j].motivo = porque;
         continue;
        }
      if(sombra)
        {
         GlobalVariableSet(ChaveRanking(j), MARCA_SOMBRA);
         g_rk[j].motivo = venda ? "sombra: venderia" : "sombra: compraria";
         Diario(venda ? "SOMBRA_VENDA" : "SOMBRA_COMPRA", nome, "ranking " + g_rk_data, volume,
                venda ? tick.bid : tick.ask, sl, tp, risco, 0,
                "ordens desligadas; " + g_rk[j].lado + " peso " + DoubleToString(g_rk[j].peso, 6));
         continue;
        }
      EnviarRanking(j, tick, volume, sl, tp, risco);
      return;
     }
  }

//+------------------------------------------------------------------+
//| Indice: segura o S&P 500 sem alavancagem, como no teste. Com o   |
//| filtro, so fica comprado com o fechamento diario acima da media. |
//| As posicoes tem identificador proprio: as regras acima, o stop   |
//| obrigatorio e as saidas do ranking nao mexem nelas. Nunca vende  |
//| por queda: so o filtro vende. As travas impedem compras novas,   |
//| menos a recompra do filtro, que segue a regra testada.           |
//+------------------------------------------------------------------+
#define IDX_SPREAD_MAX 0.10 // nao envia ordem do indice com spread acima deste % do preco

// "HH:MM" em segundos desde a meia-noite; -1 se invalido
int SegundosDoDia(const string hora)
  {
   string partes[];
   if(StringSplit(hora, ':', partes) != 2 || StringLen(partes[0]) < 1 || StringLen(partes[1]) != 2)
      return -1;
   int h = (int)StringToInteger(partes[0]);
   int m = (int)StringToInteger(partes[1]);
   if(h < 0 || h > 23 || m < 0 || m > 59)
      return -1;
   return h * 3600 + m * 60;
  }

bool IdxNoHorario()
  {
   MqlDateTime agora;
   TimeToStruct(TimeTradeServer(), agora);
   int s = agora.hour * 3600 + agora.min * 60 + agora.sec;
   return s >= g_idx_inicio && s <= g_idx_fim;
  }

// valor de 1 lote na moeda da conta
double ValorLote(const string nome, const double preco)
  {
   double tick = SymbolInfoDouble(nome, SYMBOL_TRADE_TICK_SIZE);
   double valor = SymbolInfoDouble(nome, SYMBOL_TRADE_TICK_VALUE);
   if(tick <= 0 || valor <= 0 || preco <= 0)
      return 0.0;
   return preco / tick * valor;
  }

// custo de segurar 1 lote comprado por uma noite, na moeda da conta (positivo: paga); false se o modo for outro
bool CustoNoite(const string nome, const double preco, double &custo)
  {
   custo = 0.0;
   double swap = SymbolInfoDouble(nome, SYMBOL_SWAP_LONG);
   ENUM_SYMBOL_SWAP_MODE modo = (ENUM_SYMBOL_SWAP_MODE)SymbolInfoInteger(nome, SYMBOL_SWAP_MODE);
   double tick = SymbolInfoDouble(nome, SYMBOL_TRADE_TICK_SIZE);
   double valor = SymbolInfoDouble(nome, SYMBOL_TRADE_TICK_VALUE);
   string moeda = AccountInfoString(ACCOUNT_CURRENCY);
   if(modo == SYMBOL_SWAP_MODE_DISABLED)
      return true;
   if(modo == SYMBOL_SWAP_MODE_POINTS && tick > 0)
     {
      custo = -swap * SymbolInfoDouble(nome, SYMBOL_POINT) / tick * valor;
      return true;
     }
   if(modo == SYMBOL_SWAP_MODE_CURRENCY_DEPOSIT ||
      (modo == SYMBOL_SWAP_MODE_CURRENCY_SYMBOL && SymbolInfoString(nome, SYMBOL_CURRENCY_BASE) == moeda) ||
      (modo == SYMBOL_SWAP_MODE_CURRENCY_MARGIN && SymbolInfoString(nome, SYMBOL_CURRENCY_MARGIN) == moeda))
     {
      custo = -swap;
      return true;
     }
   if(modo == SYMBOL_SWAP_MODE_INTEREST_CURRENT || modo == SYMBOL_SWAP_MODE_INTEREST_OPEN)
     {
      custo = -swap / 100.0 / 360.0 * ValorLote(nome, preco);
      return true;
     }
   return false;
  }

// lotes do indice abertos por este robo e o resultado deles, com o swap
double IdxLotes(double &lucro)
  {
   double lotes = 0.0;
   lucro = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0 || PositionGetInteger(POSITION_MAGIC) != InpIdxMagic ||
         PositionGetString(POSITION_SYMBOL) != g_idx || PositionGetInteger(POSITION_TYPE) != POSITION_TYPE_BUY)
         continue;
      lotes += PositionGetDouble(POSITION_VOLUME);
      lucro += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
     }
   return lotes;
  }

// valor das outras posicoes da conta (deste robo, de outro ou manuais), na moeda da conta
double ExposicaoOutras()
  {
   double soma = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0)
         continue;
      string nome = PositionGetString(POSITION_SYMBOL);
      if(PositionGetInteger(POSITION_MAGIC) == InpIdxMagic && nome == g_idx)
         continue;
      double volume = PositionGetDouble(POSITION_VOLUME);
      double preco = PositionGetDouble(POSITION_PRICE_CURRENT);
      soma += volume * ValorLote(nome, preco);
     }
   return soma;
  }

// lotes do indice que cabem no limite, descontadas as outras posicoes; 0 se nem o lote minimo cabe
double IdxAlvo(const double preco)
  {
   double valor = ValorLote(g_idx, preco);
   double passo = SymbolInfoDouble(g_idx, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(g_idx, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(g_idx, SYMBOL_VOLUME_MAX);
   double livre = AccountInfoDouble(ACCOUNT_EQUITY) * InpIdxExposicao / 100.0 - ExposicaoOutras();
   if(valor <= 0 || passo <= 0 || vmin <= 0 || livre <= 0)
      return 0.0;
   double lotes = MathFloor(livre / valor / passo + 1e-9) * passo;
   if(vmax > 0)
      lotes = MathMin(lotes, vmax);
   double limite = SymbolInfoDouble(g_idx, SYMBOL_VOLUME_LIMIT);
   if(limite > 0)
      lotes = MathMin(lotes, limite);
   lotes = NormalizeDouble(lotes, CasasVolume(passo));
   if(lotes < vmin - 1e-9)
      return 0.0;
   return lotes;
  }

// filtro desligado: sempre comprado. Ligado: o fechamento do ultimo dia completo acima da media dos ultimos
// N dias. false sem historico suficiente: o indice nao compra nem vende
bool IdxSinal(string &motivo)
  {
   g_idx_comprado = true;
   g_idx_media = 0.0;
   g_idx_fecho = 0.0;
   motivo = "";
   if(!InpIdxFiltro)
      return true;
   double c[];
   ArraySetAsSeries(c, true);
   int n = CopyClose(g_idx, PERIOD_D1, 1, InpIdxMediaDias, c);
   if(n < InpIdxMediaDias)
     {
      motivo = StringFormat("sem historico diario (%d de %d dias)", n < 0 ? 0 : n, InpIdxMediaDias);
      return false;
     }
   double soma = 0.0;
   for(int k = 0; k < n; k++)
      soma += c[k];
   g_idx_media = soma / n;
   g_idx_fecho = c[0];
   g_idx_comprado = g_idx_fecho > g_idx_media;
   return true;
  }

// o que precisa estar certo para uma ordem do indice; as travas so impedem compras, nunca a venda do filtro.
// Com o filtro ligado, a trava da queda desde o topo tambem nao impede a recompra: no teste o filtro volta a
// comprar quando o fechamento passa da media, e travado o robo ficaria de fora da recuperacao
bool IdxLiberado(const bool compra, string &motivo)
  {
   int estado = EstadoConta();
   motivo = "";
   if(estado < 0)
      motivo = "sem conexao";
   else if(ContaMudou())
      motivo = "a conta mudou: recoloque o robo";
   else if(!Hedging())
      motivo = "somente conta hedging";
   else if(!Sincronizado())
      motivo = "aguardando sincronizacao";
   else if(compra && !InpIdxFiltro && Travado())
      motivo = StringFormat("TRAVADO: queda de %.0f%% do topo", InpQuedaMaxPercent);
   else if(estado == 1 && !RealPermitida())
      motivo = "conta REAL nao permitida nos parametros";
   else if(!InpOperar)
      motivo = "ordens desligadas nos parametros";
   else if(!Testador() && !TerminalInfoInteger(TERMINAL_TRADE_ALLOWED))
      motivo = "botao Algo Trading desligado";
   else if(!MQLInfoInteger(MQL_TRADE_ALLOWED))
      motivo = "algo trading negado no robo";
   else if(!AccountInfoInteger(ACCOUNT_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_EXPERT))
      motivo = "conta nao permite robos";
   else if(Pausado())
      motivo = "arquivo PARAR presente";
   else if(compra && PerdaDoDia())
      motivo = "perda do dia no limite: volta amanha";
   else if(Recusado())
      motivo = "3 ordens recusadas hoje";
   return motivo == "";
  }

// depois de uma ordem sem confirmacao, nenhuma outra ate o prazo: ela pode ter sido executada
bool IdxEsperando()
  {
   string chave = Chave("IDX_ATE");
   return GlobalVariableCheck(chave) && TimeLocal() < (datetime)GlobalVariableGet(chave);
  }

void IdxResultado(const string acao, const double volume, const double preco)
  {
   uint codigo = g_trade_idx.ResultRetcode();
   g_ultimo_codigo = codigo;
   string detalhe;
   if(codigo == TRADE_RETCODE_DONE || codigo == TRADE_RETCODE_DONE_PARTIAL || codigo == TRADE_RETCODE_PLACED)
     {
      g_recusas = 0;
      detalhe = "executada";
     }
   else if(codigo == TRADE_RETCODE_TIMEOUT)
     {
      GlobalVariableSet(Chave("IDX_ATE"), (double)(TimeLocal() + 600));
      detalhe = "sem confirmacao";
     }
   else if(codigo == TRADE_RETCODE_MARKET_CLOSED || codigo == TRADE_RETCODE_CONNECTION || codigo == TRADE_RETCODE_REQUOTE ||
           codigo == TRADE_RETCODE_PRICE_CHANGED || codigo == TRADE_RETCODE_PRICE_OFF ||
           codigo == TRADE_RETCODE_TOO_MANY_REQUESTS)
      detalhe = "nao executada: tenta de novo";
   else
     {
      g_recusas++;
      g_dia_recusas = Hoje();
      detalhe = "recusada " + IntegerToString(codigo);
     }
   g_idx_estado = (acao == "COMPRAR" ? "compra " : "venda ") + detalhe;
   Diario(acao, g_idx, "indice", volume, preco, 0.0, 0.0, 0.0, codigo, (InpIdxFiltro ? "filtro: " : "segurar: ") + detalhe);
  }

void IdxComprar(const double volume, const MqlTick &tick)
  {
   double margem = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, g_idx, volume, tick.ask, margem) ||
      margem > AccountInfoDouble(ACCOUNT_MARGIN_FREE) * 0.9)
     {
      g_idx_estado = "margem livre insuficiente";
      return;
     }
   if(!PodeTentar(Chave("IDX"), 60))
     {
      g_idx_estado = "aguardando 1 minuto entre ordens";
      return;
     }
   g_trade_idx.SetTypeFillingBySymbol(g_idx);
   g_trade_idx.Buy(volume, g_idx, 0.0, 0.0, 0.0, InpIdxFiltro ? "RDM indice filtro" : "RDM indice");
   IdxResultado("COMPRAR", volume, tick.ask);
  }

// o filtro mandou sair: vende tudo
void IdxVenderTudo(const MqlTick &tick)
  {
   if(!PodeTentar(Chave("IDX"), 60))
     {
      g_idx_estado = "aguardando 1 minuto entre ordens";
      return;
     }
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || PositionGetInteger(POSITION_MAGIC) != InpIdxMagic || PositionGetString(POSITION_SYMBOL) != g_idx ||
         PositionGetInteger(POSITION_TYPE) != POSITION_TYPE_BUY)
         continue;
      double volume = PositionGetDouble(POSITION_VOLUME);
      g_trade_idx.SetTypeFillingBySymbol(g_idx);
      g_trade_idx.PositionClose(ticket);
      IdxResultado("FECHAR", volume, tick.bid);
     }
  }

// uma vez por ciclo: compra o que falta para o alvo (nunca vende por queda) ou, com o filtro, vende abaixo da media
void IdxExecutar()
  {
   g_idx_parado = false;
   if(g_idx == "")
     {
      g_idx_estado = "nao achado ou na lista 'Nunca opera'";
      g_idx_parado = true;
      return;
     }
   string motivo;
   g_idx_sinal_ok = IdxSinal(motivo);
   g_idx_lotes = IdxLotes(g_idx_lucro);
   MqlTick tick;
   ZeroMemory(tick);
   bool cotado = Cotacao(g_idx, tick);
   double preco = cotado ? tick.ask : SymbolInfoDouble(g_idx, SYMBOL_ASK);
   g_idx_alvo = (g_idx_sinal_ok && g_idx_comprado && preco > 0) ? IdxAlvo(preco) : 0.0;
   if(!g_idx_sinal_ok)
     {
      g_idx_estado = motivo; // sem historico para a media: nao compra nem vende
      return;
     }
   double passo = SymbolInfoDouble(g_idx, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(g_idx, SYMBOL_VOLUME_MIN);
   double falta = g_idx_alvo - g_idx_lotes;
   bool vender = InpIdxFiltro && !g_idx_comprado && g_idx_lotes > 0;
   // a ordem precisa de pelo menos um passo de lote e do lote minimo da corretora
   bool comprar = !vender && passo > 0 && falta >= passo - 1e-9 && falta >= vmin - 1e-9;
   if(!vender && !comprar)
     {
      bool cabe = AccountInfoDouble(ACCOUNT_EQUITY) * InpIdxExposicao / 100.0 >= vmin * ValorLote(g_idx, preco);
      if(!g_idx_comprado)
         g_idx_estado = "abaixo da media: fora do mercado";
      else if(g_idx_lotes > 0)
         g_idx_estado = "posicao completa";
      else if(preco <= 0)
         g_idx_estado = "sem cotacao";
      else if(cabe)
         g_idx_estado = "espera espaco: outras posicoes abertas";
      else
         g_idx_estado = "patrimonio nao cobre o lote minimo";
      return;
     }
   if(!IdxLiberado(comprar, motivo))
     {
      g_idx_estado = motivo;
      g_idx_parado = true;
      return;
     }
   if(IdxEsperando())
     {
      g_idx_estado = "ordem sem confirmacao: espera 10 min";
      return;
     }
   if(!IdxNoHorario())
     {
      g_idx_estado = "fora do horario (" + InpIdxHoraInicio + "-" + InpIdxHoraFim + " servidor)";
      return;
     }
   if(!cotado)
     {
      g_idx_estado = "mercado fechado";
      return;
     }
   if((tick.ask - tick.bid) / tick.ask * 100.0 > IDX_SPREAD_MAX)
     {
      g_idx_estado = "spread alto: espera";
      return;
     }
   if(vender)
      IdxVenderTudo(tick);
   else
      IdxComprar(NormalizeDouble(falta, CasasVolume(passo)), tick);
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
      ObjectSetInteger(0, fundo, OBJPROP_XSIZE, 580);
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
   string moeda = AccountInfoString(ACCOUNT_CURRENCY);
   double patrimonio = AccountInfoDouble(ACCOUNT_EQUITY);
   bool ranking = InpRegra == RD_REGRA_RANKING;
   string regra = ranking ? "ranking" : InpRegra == RD_REGRA_TENDENCIA ? "tendencia" : "reversao";
   int l = 0;
   Linha(l++, "RD MULTI 2.00  |  conta " + conta + (estado == 1 ? "  |  ATENCAO: CONTA REAL" : ""),
         estado == 1 ? clrTomato : clrGoldenrod);
   // o indice
   if(InpIndice)
     {
      string nome_idx = g_idx;
      if(nome_idx == "")
         nome_idx = InpIdxSimbolo;
      string modo = InpIdxFiltro ? "filtro " + IntegerToString(InpIdxMediaDias) + "d" : "segurar";
      Linha(l++, "INDICE " + nome_idx + " (" + modo + "): " + g_idx_estado,
            g_idx_parado ? clrOrange : g_idx_lotes > 0 ? clrLimeGreen : clrWhite);
      if(g_idx != "")
        {
         double preco = SymbolInfoDouble(g_idx, SYMBOL_BID);
         double valor = ValorLote(g_idx, preco);
         int casas = (int)SymbolInfoInteger(g_idx, SYMBOL_DIGITS);
         int casas_lote = CasasVolume(SymbolInfoDouble(g_idx, SYMBOL_VOLUME_STEP));
         double parte = (patrimonio > 0 && valor > 0) ? g_idx_lotes * valor / patrimonio * 100.0 : 0.0;
         Linha(l++, StringFormat("Posicao %s lote (%.0f%% da conta) | alvo %s | %+.2f %s",
                                 DoubleToString(g_idx_lotes, casas_lote), parte,
                                 DoubleToString(g_idx_alvo, casas_lote), g_idx_lucro, moeda),
               g_idx_lucro >= 0 ? clrLimeGreen : clrTomato);
         Linha(l++, StringFormat("Preco %s | 1 lote vale %.0f %s", DoubleToString(preco, casas), valor, moeda), clrWhite);
         if(InpIdxFiltro)
           {
            if(g_idx_sinal_ok)
               Linha(l++, StringFormat("Media %dd %s | fechamento %s | %s", InpIdxMediaDias,
                                       DoubleToString(g_idx_media, casas), DoubleToString(g_idx_fecho, casas),
                                       g_idx_comprado ? "COMPRADO" : "FORA"), g_idx_comprado ? clrLimeGreen : clrOrange);
            else
               Linha(l++, "Media: aguardando o historico diario", clrSilver);
           }
         double custo = 0.0;
         double lotes = g_idx_lotes > 0 ? g_idx_lotes : g_idx_alvo;
         if(valor > 0 && CustoNoite(g_idx, preco, custo))
            Linha(l++, StringFormat("Custo por noite: %.2f %s (%.1f%% ao ano do valor)", custo * lotes, moeda,
                                    custo * 365.0 / valor * 100.0), clrSilver);
         else
            Linha(l++, "Custo por noite: veja o swap na especificacao do ativo", clrSilver);
         datetime vence = (datetime)SymbolInfoInteger(g_idx, SYMBOL_EXPIRATION_TIME);
         if(vence > 0)
            Linha(l++, "Este CFD vence em " + TimeToString(vence, TIME_DATE) + ": confira a rolagem", clrOrange);
        }
     }
   else
     {
      double lucro = 0.0;
      bool ficou = g_idx != "" && IdxLotes(lucro) > 0;
      Linha(l++, ficou ? "INDICE desligado: a posicao aberta fica, o robo nao mexe" : "INDICE: desligado nos parametros",
            clrSilver);
     }
   // as entradas pela regra
   if(!InpEntradas)
      Linha(l++, "Entradas (" + regra + "): desligadas; as abertas seguem as regras", clrSilver);
   else if(!livre)
      Linha(l++, "ENTRADAS PARADAS: " + motivo, clrOrange);
   else if(sombra)
      Linha(l++, "ENTRADAS: sombra, so registra (" + regra + ")", clrSilver);
   else
      Linha(l++, "ENTRADAS: LIGADAS (" + regra + ")" + (ranking && g_rk_estado != "" ? " " + g_rk_estado : ""),
            clrLimeGreen);
   double margem = patrimonio > 0 ? AccountInfoDouble(ACCOUNT_MARGIN) / patrimonio * 100.0 : 0.0;
   if(InpEntradas)
     {
      double base = patrimonio * InpBasePercent / 100.0;
      double risco_max = base * InpRiscoPercent / 100.0;
      Linha(l++, StringFormat("Patrimonio %.2f %s | base %.2f | risco/op %.2f", patrimonio, moeda, base, risco_max),
            clrWhite);
      Linha(l++, StringFormat("Risco aberto %.2f de %.2f | margem %.0f%% de %.0f%%", RiscoAberto(risco_max),
                              base * InpRiscoTotalPercent / 100.0, margem, InpMargemMaxPercent), clrWhite);
     }
   else
      Linha(l++, StringFormat("Patrimonio %.2f %s | margem usada %.0f%%", patrimonio, moeda, margem), clrWhite);
   Linha(l++, StringFormat("Hoje %+.1f%% (para em -%.0f%%) | topo %+.1f%% (trava -%.0f%%)", ResultadoDiaPercent(),
                           InpPerdaDiaPercent, QuedaPercent(), InpQuedaMaxPercent), clrWhite);
   if(ranking && (InpEntradas || PosicoesRanking() > 0))
     {
      Linha(l++, StringFormat("Ranking %s (%dd) | posicoes %d/%d | compras %d/%d | vendas %d/%d",
                              g_rk_data == "" ? "-" : g_rk_data, g_rk_data == "" ? 0 : IdadeRanking(),
                              PosicoesRanking(), InpRkMaxPosicoes, ComprasHoje("compra"), InpRkMaxComprasDia,
                              ComprasHoje("venda"), InpRkMaxComprasDia), clrWhite);
      if(g_rk_erro != "")
         Linha(l++, "Atencao: " + g_rk_erro, clrOrangeRed);
     }
   else if(!ranking && InpEntradas)
     {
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
      Linha(l++, StringFormat("Ativos %d | posicoes %d | sinais: %d esperam, %d feitos, %d fora", g_n,
                              MinhasPosicoes(), pendentes, feitos, descartados), clrWhite);
      if(g_nao_achados != "")
        {
         string resto = "Nao achados: " + g_nao_achados;
         for(int k = 0; k < 3 && StringLen(resto) > 0; k++)
           {
            Linha(l++, StringSubstr(resto, 0, 63), clrOrangeRed);
            resto = StringLen(resto) > 63 ? "  " + StringSubstr(resto, 63) : "";
           }
        }
     }
   if(g_ultimo_codigo != 0)
      Linha(l++, "Ultima ordem: codigo " + IntegerToString(g_ultimo_codigo) +
            (g_ultimo_codigo == TRADE_RETCODE_DONE ? " (executada)" : ""), clrSilver);
   // posicoes do robo: as das regras e as do indice
   Linha(l++, StringFormat("%-10s %-6s %8s %12s", "POSICAO", "LADO", "LOTE", "RESULTADO"), clrGoldenrod);
   int posicoes = 0;
   double aberto = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      if(PositionGetTicket(i) == 0)
         continue;
      long magic = PositionGetInteger(POSITION_MAGIC);
      if(magic != InpMagic && magic != InpIdxMagic)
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
      Linha(l++, StringFormat("Resultado aberto: %.2f %s%s", aberto, moeda,
                              posicoes > 8 ? StringFormat(" (%d posicoes)", posicoes) : ""),
            aberto >= 0 ? clrLimeGreen : clrTomato);
   if(ranking && InpEntradas)
     {
      Linha(l++, StringFormat("%-3s %-7s %-6s %7s %-12s %s", "POS", "ACAO", "LADO", "PESO", "CORRETORA", "SITUACAO"),
            clrGoldenrod);
      for(int j = 0; j < g_rk_n && j < 20; j++)
        {
         string situacao = g_rk[j].motivo == "" ? "aguardando" : g_rk[j].motivo;
         color cor = g_rk[j].nome == "" ? clrGray : g_rk[j].motivo == "comprada" || g_rk[j].motivo == "vendida" ||
                     g_rk[j].motivo == "aberta" ? clrLimeGreen : clrSilver;
         Linha(l++, StringFormat("%-3d %-7s %-6s %7.4f %-12s %s", j + 1, StringSubstr(g_rk[j].ticker, 0, 7),
                                 g_rk[j].lado, g_rk[j].peso,
                                 g_rk[j].nome == "" ? "-" : StringSubstr(g_rk[j].nome, 0, 12), situacao), cor);
        }
      if(g_rk_n == 0)
         Linha(l++, "sem ranking: o Linux grava um novo todo dia as 10:00", clrGray);
     }
   else if(!ranking && InpEntradas)
     {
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
     }
   if(InpIndice)
      Linha(l++, "Indice sem garantia: ja caiu mais de 50% (2008)", clrGray);
   if(InpEntradas)
      Linha(l++, ranking ? "Ranking no teste corrigido: perto de 0% ao ano (2020-26)" :
            "Regras em teste na demo: sem vantagem comprovada", clrGray);
   Linha(l++, "Parar: crie Common\\Files\\RD\\PARAR", clrGray);
   for(int i = l; i < g_linhas_painel; i++)
      ObjectDelete(0, PREFIXO_OBJ + "L" + IntegerToString(i));
   g_linhas_painel = l;
   ObjectSetInteger(0, fundo, OBJPROP_YSIZE, 12 + l * 16);
   ChartRedraw();
  }

//+------------------------------------------------------------------+
void SoltarTrava()
  {
   if(g_trava != INVALID_HANDLE)
     {
      FileClose(g_trava);
      g_trava = INVALID_HANDLE;
     }
   if(!Testador())
      FileDelete(ARQUIVO_TRAVA, FILE_COMMON);
  }

int OnInit()
  {
   g_idx_inicio = SegundosDoDia(InpIdxHoraInicio);
   g_idx_fim = SegundosDoDia(InpIdxHoraFim);
   if(InpBasePercent < 10.0 || InpBasePercent > 100.0 || InpRiscoPercent <= 0.0 || InpRiscoPercent > 5.0 ||
      InpRiscoTotalPercent < InpRiscoPercent || InpRiscoTotalPercent > 50.0 || InpMargemMaxPercent < 1.0 ||
      InpMargemMaxPercent > 90.0 || InpPerdaDiaPercent <= 0.0 || InpPerdaDiaPercent > 50.0 ||
      InpQuedaMaxPercent <= 0.0 || InpQuedaMaxPercent > 90.0 || InpAtrPeriodo < 2 || InpAtrPeriodo > 100 ||
      InpStopAtr <= 0.0 || InpStopAtr > 20.0 || InpAlvoR <= 0.0 || InpAlvoR > 10.0 || InpRompimento < 2 ||
      InpRompimento > 250 || InpMediaRapida < 2 || InpMediaLenta <= InpMediaRapida || InpMediaLenta > 500 ||
      InpRsiPeriodo < 2 || InpRsiPeriodo > 50 || InpRsiBaixo <= 0.0 || InpRsiAlto >= 100.0 ||
      InpRsiBaixo >= InpRsiAlto || InpValidadeHoras < 1 || InpValidadeHoras > 24 || InpMaxPorGrupo < 1 ||
      InpMaxPorGrupo > 20 || InpMaxSpreadStop <= 0.0 || InpMaxSpreadStop > 100.0 || InpSegundos < 10 ||
      InpSegundos > (Testador() ? 3600 : 60) || InpMagic <= 0 || InpContaReal < 0 || InpDestravar < 0 ||
      InpMaxIdadeSinal < 1 || InpMaxIdadeSinal > 10 || InpRkMaxPosicoes < 1 || InpRkMaxPosicoes > 20 ||
      InpRkMaxComprasDia < 1 || InpRkMaxComprasDia > 50 || InpRkStopPercent < 1.0 || InpRkStopPercent > 50.0 ||
      InpRkDias < 1 || InpRkDias > 60 || InpRkAlvoR < 0.0 || InpRkAlvoR > 10.0 || InpAdotarMagic < 0 ||
      InpAdotarMagic == InpMagic || InpIdxMediaDias < 20 || InpIdxMediaDias > 400 || InpIdxExposicao < 10.0 ||
      InpIdxExposicao > 100.0 || g_idx_inicio < 0 || g_idx_fim <= g_idx_inicio || InpIdxMagic <= 0 ||
      InpIdxMagic == InpMagic || InpIdxMagic == InpAdotarMagic)
     {
      Alert("RD_Multi: parametro fora do limite.");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpEntradas && InpRegra == RD_REGRA_RANKING && Testador())
     {
      Alert("RD_Multi: a regra 'Sinais do RD' nao roda no testador: o ranking e um arquivo do dia.");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpEntradas && InpUsarObservacao && Testador())
     {
      Alert("RD_Multi: no testador use as listas de ativos, nao a Observacao do Mercado.");
      return INIT_PARAMETERS_INCORRECT;
     }
   // um unico RD_Multi neste computador: o arquivo fica aberto sem compartilhar e e apagado ao sair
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
   g_estado_login = 0;
   ArrayFree(g_rk);
   g_rk_n = 0;
   g_rk_data = "";
   g_rk_quando = 0;
   g_rk_conteudo = "";
   g_rk_erro = "";
   g_rk_estado = "";
   g_rk_peso_soma = 0.0;
   g_idx = "";
   g_idx_estado = "iniciando";
   g_idx_parado = false;
   g_idx_sinal_ok = false;
   g_idx_comprado = true;
   g_idx_media = 0.0;
   g_idx_fecho = 0.0;
   g_idx_lotes = 0.0;
   g_idx_lucro = 0.0;
   g_idx_alvo = 0.0;
   g_trade.SetExpertMagicNumber((ulong)InpMagic);
   g_trade.SetDeviationInPoints(50);
   g_trade_idx.SetExpertMagicNumber((ulong)InpIdxMagic);
   g_trade_idx.SetDeviationInPoints(50);
   // o nome do indice na corretora, tambem com ele desligado: o painel mostra uma posicao que ficou
   CarregarTodos();
   string pedido = InpIdxSimbolo;
   StringTrimLeft(pedido);
   StringTrimRight(pedido);
   g_idx = AcharNome(pedido);
   // o indice tambem respeita a lista 'Nunca opera': o ouro fica de fora
   if(g_idx != "" && Excluido(g_idx))
     {
      Print("RD MULTI: ", g_idx, " esta na lista 'Nunca opera' e nao serve de indice.");
      g_idx = "";
     }
   if(g_idx != "")
     {
      SymbolSelect(g_idx, true);
      if(g_idx != pedido)
         Print("RD MULTI: indice ", pedido, " -> ", g_idx);
     }
   else if(InpIndice)
      Alert("RD_Multi: o indice ", pedido, " nao existe nesta corretora ou esta na lista 'Nunca opera'. Confira os parametros.");
   if(InpRegra == RD_REGRA_RANKING)
     {
      if(!Testador())
         CarregarRanking(); // tambem com as entradas desligadas: as acoes abertas saem quando deixam o ranking
     }
   else if(InpEntradas)
     {
      CarregarAtivos();
      if(g_n == 0)
        {
         Alert("RD_Multi: nenhum ativo da lista existe nesta corretora.");
         SoltarTrava();
         return INIT_FAILED;
        }
     }
   EventSetTimer(InpSegundos);
   AtualizarConexao();
   if(EstadoConta() == 1)
     {
      if(InpOperar && RealPermitida())
         Alert("RD_Multi vai operar em conta REAL.");
      else
         Print("RD MULTI: conta REAL; ordens so com 'Permitir conta REAL' ligado e o numero desta conta nos parametros.");
     }
   // o primeiro painel ja mostra a posicao do indice, sem esperar o primeiro ciclo
   if(g_idx != "")
      g_idx_lotes = IdxLotes(g_idx_lucro);
   Painel();
   Print("RD MULTI iniciado. ", InpOperar ? "Ordens ligadas" : "Modo sombra (ordens desligadas)", " nos parametros; indice ",
         InpIndice ? "ligado" : "desligado", "; entradas ", InpEntradas ? "ligadas." : "desligadas.");
   return INIT_SUCCEEDED;
  }

void OnTimer()
  {
   AtualizarConexao();
   AplicarDestravar();
   if(InpRegra == RD_REGRA_RANKING)
     {
      if(!Testador())
        {
         CarregarRanking();
         GarantirStops();
         FecharRanking(); // as acoes abertas saem pelas regras, tambem com as entradas desligadas
         if(InpEntradas)
            AbrirRanking();
        }
     }
   else
     {
      if(InpEntradas)
         AtualizarSinais();
      GarantirStops();
      if(InpEntradas)
         Abrir();
     }
   if(InpIndice)
      IdxExecutar();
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
   SoltarTrava();
   ChartRedraw();
  }
//+------------------------------------------------------------------+

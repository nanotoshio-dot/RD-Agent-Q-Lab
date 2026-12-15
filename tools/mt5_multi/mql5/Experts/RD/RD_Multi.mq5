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
#property version   "1.11"
#property description "Segura o S&P 500 sem alavancagem, a melhor estrategia nos testes. Com as entradas ligadas, abre posicoes pela regra escolhida, com lote pelo risco e stop."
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
input string InpArquivoParar      = "RD\\PARAR_MULTI";         // Se este arquivo (ou RD\PARAR) existir na pasta comum, nao abre nada
input string InpArquivoDiario     = "RD\\rd_multi_ordens.csv"; // Diario (pasta comum)
input long   InpMagic             = 7720262;                   // Identificador das posicoes deste robo

input group "Indice: segurar o S&P 500 (a melhor estrategia nos testes)"
input bool   InpIndice            = true;     // Segurar o indice
input string InpIdxSimbolo        = "US500";  // Indice: nome comum ou o da corretora (US500 acha SP500, SPX500...)
input bool   InpIdxFiltro         = false;    // Filtro: so comprado acima da media diaria (cai menos, rende menos)
input int    InpIdxMediaDias      = 200;      // Media do filtro, em dias
input double InpIdxExposicao      = 100.0;    // Valor maximo em posicoes, indice e outras: % do patrimonio (100 = sem alavancagem)
input string InpIdxHoraInicio     = "16:35";  // Ordens do indice a partir desta hora do servidor (abertura dos EUA)
input string InpIdxHoraFim        = "22:45";  // E ate esta hora do servidor
input long   InpIdxMagic          = 7720263;  // Identificador das posicoes do indice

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
input int    InpRkMaxPosicoes     = 5;     // Maximo de posicoes (o teste usou 5)
input int    InpRkMaxComprasDia   = 10;    // Maximo de compras por dia (o teste usou 10)
input double InpRkStopPercent     = 20.0;  // Stop abaixo da compra, em % (o teste usou 20)
input int    InpRkDias            = 10;    // Fecha a posicao depois de N dias (o teste usou 10)
input bool   InpRkSairDaLista     = true;  // Fecha quando a acao sai do ranking (como no teste)
input double InpRkAlvoR           = 0.0;   // Alvo em multiplos do stop; 0 = sem alvo (como no teste)
input long   InpAdotarMagic       = 7720261; // Tambem fecha as posicoes deste identificador (o do RD_Demo); 0 = nenhum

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
double   g_topo = 0.0;       // maior patrimonio visto; guardado em arquivo por conta
bool     g_travado = false;  // queda maxima atingida; guardado em arquivo por conta
int      g_destravar = 0;    // ultimo codigo de destravar ja aplicado
long     g_estado_login = 0; // conta cujo estado esta carregado
CTrade   g_trade;

#define MAX_RANKING 100

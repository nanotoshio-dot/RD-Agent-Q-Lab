//+------------------------------------------------------------------+
//| RD_ListarAtivos.mq5                                              |
//| Grava todos os ativos da corretora em                            |
//| Common\Files\RD\ativos_corretora.csv, para montar universos de   |
//| teste (por exemplo, as acoes chinesas que a corretora oferece).  |
//| So le: nao abre ordem e nao muda nada na conta.                  |
//+------------------------------------------------------------------+
#property copyright "RD-Agent-Q-Lab"
#property version   "1.00"
#property description "Grava a lista de ativos da corretora em Common\\Files\\RD\\ativos_corretora.csv. So le."

string Limpo(const string texto)
  {
   string t = texto;
   StringReplace(t, ",", ";");
   StringReplace(t, "\"", "");
   StringReplace(t, "\r", " ");
   StringReplace(t, "\n", " ");
   return t;
  }

void OnStart()
  {
   string arquivo = "RD\\ativos_corretora.csv";
   int f = FileOpen(arquivo, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON, 0, CP_UTF8);
   if(f == INVALID_HANDLE)
     {
      Alert("RD_ListarAtivos: nao consegui criar ", arquivo, " (erro ", GetLastError(), ")");
      return;
     }
   FileWriteString(f, "simbolo,descricao,pasta,bolsa,isin,moeda_lucro,modo_calculo,modo_negociacao,casas,contrato," +
                      "lote_min,lote_passo\r\n");
   int total = SymbolsTotal(false);
   for(int i = 0; i < total; i++)
     {
      string s = SymbolName(i, false);
      string linha = StringFormat("%s,%s,%s,%s,%s,%s,%d,%d,%d,%.4f,%.4f,%.4f", Limpo(s),
                                  Limpo(SymbolInfoString(s, SYMBOL_DESCRIPTION)),
                                  Limpo(SymbolInfoString(s, SYMBOL_PATH)),
                                  Limpo(SymbolInfoString(s, SYMBOL_EXCHANGE)),
                                  Limpo(SymbolInfoString(s, SYMBOL_ISIN)),
                                  SymbolInfoString(s, SYMBOL_CURRENCY_PROFIT),
                                  (int)SymbolInfoInteger(s, SYMBOL_TRADE_CALC_MODE),
                                  (int)SymbolInfoInteger(s, SYMBOL_TRADE_MODE),
                                  (int)SymbolInfoInteger(s, SYMBOL_DIGITS),
                                  SymbolInfoDouble(s, SYMBOL_TRADE_CONTRACT_SIZE),
                                  SymbolInfoDouble(s, SYMBOL_VOLUME_MIN),
                                  SymbolInfoDouble(s, SYMBOL_VOLUME_STEP));
      FileWriteString(f, linha + "\r\n");
     }
   FileClose(f);
   Alert(StringFormat("RD_ListarAtivos: %d ativos gravados em Common\\Files\\%s", total, arquivo));
  }
//+------------------------------------------------------------------+

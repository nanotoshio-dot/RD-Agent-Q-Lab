import json,urllib.request,urllib.parse,time,sys,os
G={'moedas_usd':'EURUSD=X GBPUSD=X USDJPY=X AUDUSD=X USDCAD=X USDCHF=X NZDUSD=X','moedas_cruzadas':'EURJPY=X GBPJPY=X EURGBP=X AUDJPY=X EURCHF=X','indices_eua':'^GSPC ^NDX ^DJI ^RUT','indices_europa':'^GDAXI ^FTSE ^FCHI ^STOXX50E','indices_asia':'^N225 ^HSI ^AXJO','energia':'CL=F BZ=F NG=F','metais':'SI=F HG=F','cripto':'BTC-USD ETH-USD','acoes_tec':'AAPL MSFT AMZN GOOGL META NVDA TSLA','acoes_outras':'JPM XOM JNJ V WMT KO PG UNH','ref':'SPY'}
p1=1262304000; p2=1796342400  # 2010-01-01 .. 2026-12-03
out='/tmp/rdmulti/data'
for g,s in G.items():
  for t in s.split():
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(t)}?period1={p1}&period2={p2}&interval=1d&events=div,split"
    for k in range(4):
      try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read()
        open(f"{out}/{t.replace('^','_').replace('=','_')}.json",'wb').write(r); print(t,len(r)); break
      except Exception as e: print(t,'err',e); time.sleep(2*(k+1))
    time.sleep(0.3)

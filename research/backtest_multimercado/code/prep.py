import json,glob,os,numpy as np,pandas as pd
G={'moedas_usd':'EURUSD=X GBPUSD=X USDJPY=X AUDUSD=X USDCAD=X USDCHF=X NZDUSD=X','moedas_cruzadas':'EURJPY=X GBPJPY=X EURGBP=X AUDJPY=X EURCHF=X','indices_eua':'^GSPC ^NDX ^DJI ^RUT','indices_europa':'^GDAXI ^FTSE ^FCHI ^STOXX50E','indices_asia':'^N225 ^HSI ^AXJO','energia':'CL=F BZ=F NG=F','metais':'SI=F HG=F','cripto':'BTC-USD ETH-USD','acoes_tec':'AAPL MSFT AMZN GOOGL META NVDA TSLA','acoes_outras':'JPM XOM JNJ V WMT KO PG UNH','ref':'SPY'}
D='/tmp/rdmulti/data'; log=[]
def load(t):
  j=json.load(open(f"{D}/{t.replace('^','_').replace('=','_')}.json"))['chart']['result'][0]
  off=j['meta'].get('gmtoffset',0); q=j['indicators']['quote'][0]
  df=pd.DataFrame({k:q[k] for k in ['open','high','low','close']},dtype=float)
  if 'adjclose' in j['indicators']: df['adj']=j['indicators']['adjclose'][0]['adjclose']
  df.index=pd.to_datetime(np.array(j['timestamp'])+off,unit='s').normalize()
  return df
out={}
for g,s in G.items():
  for t in s.split():
    df=load(t); n0=len(df); c={}
    df=df[(df.index>='2010-01-01')&(df.index<='2026-11-27')]
    d=df.index.duplicated(keep='last'); c['dup_data']=int(d.sum()); df=df[~d]
    m=df[['open','high','low','close']].isna().any(axis=1); c['nan']=int(m.sum()); df=df[~m]
    m=(df[['open','high','low','close']]<=0).any(axis=1); c['nao_positivo']=int(m.sum())
    if m.any(): log.append(f"{t}: removidos preco<=0 em {list(df.index[m].date)}")
    df=df[~m]
    # sem negocio: OHLC todos iguais ao fechamento anterior
    flat=(df.open==df.high)&(df.high==df.low)&(df.low==df.close)&(df.close==df.close.shift())
    c['parado']=int(flat.sum()); df=df[~flat]
    # fechamento fora do proprio range da barra por margem grande (ex.: EURGBP 2022-10-09) -> remove
    rng=(df.high-df.low); sp=((df.close>df.high+rng)|(df.close<df.low-rng))&(rng>0)
    c['spike']=int(sp.sum())
    if sp.any(): log.append(f"{t}: barra com fechamento fora do range removida {list(df.index[sp].date)}")
    df=df[~sp]
    # open fora do range -> ajusta high/low
    bad=(df.open>df.high)|(df.open<df.low)|(df.close>df.high)|(df.close<df.low); c['ohlc_incoerente']=int(bad.sum())
    df['high']=df[['open','high','close']].max(axis=1); df['low']=df[['open','low','close']].min(axis=1)
    # pavios absurdos -> corta
    r=np.log(df.close).diff(); sig=(r.abs().rolling(60,min_periods=20).median()*1.4826).bfill().values
    bo=np.maximum(df.open,df.close); lo=np.minimum(df.open,df.close)
    wh=(np.log(df.high/bo)>np.maximum(10*sig,0.02)); wl=(np.log(lo/df.low)>np.maximum(10*sig,0.02))
    idx=df.index; hol=((idx.month==12)&idx.day.isin([24,25,26,31]))|((idx.month==1)&idx.day.isin([1,2]))|((idx.dayofweek>=5)&(g!='cripto'))
    wh=wh&hol; wl=wl&hol
    c['pavio_cortado']=int(wh.sum()+wl.sum())
    if wh.sum()+wl.sum(): log.append(f"{t}: pavios cortados {list(df.index[wh|wl].date)[:8]}")
    df.loc[wh,'high']=bo[wh]; df.loc[wl,'low']=lo[wl]
    c['linhas']=len(df); c['inicio']=str(df.index[0].date()); out[t]=(g,df,c)
pd.to_pickle(out,'/tmp/rdmulti/data/clean.pkl')
rep=pd.DataFrame({t:v[2] for t,v in out.items()}).T; print(rep.to_string()); print('\n'.join(log))
rep.to_csv('/tmp/rdmulti/limpeza.csv'); open('/tmp/rdmulti/limpeza_log.txt','w').write('\n'.join(log))

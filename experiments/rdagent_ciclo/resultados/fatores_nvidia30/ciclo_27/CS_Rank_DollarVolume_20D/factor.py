import pandas as pd
import numpy as np

def calculate_cs_rank_dollarvolume_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily dollar volume per instrument
    # Dollar Volume = $close * $volume
    dv = df["$close"] * df["$volume"]
    
    # Calculate 20-day rolling average of dollar volume per instrument
    dv_20d = dv.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).mean()
    )
    
    # Calculate cross-sectional rank for each day across instruments
    # Rank across instruments (level="instrument") for each datetime
    cs_rank = dv_20d.groupby(level="datetime").transform(
        lambda s: s.rank(method="average", na_option="keep")
    )
    
    # Save to result.h5
    cs_rank.to_frame("CS_Rank_DollarVolume_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_cs_rank_dollarvolume_20d()

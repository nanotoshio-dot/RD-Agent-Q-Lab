import pandas as pd
import numpy as np

def calculate_dollarvolume_volatility_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily dollar volume per instrument
    # Dollar Volume = $close * $volume
    dv = df["$close"] * df["$volume"]
    
    # Calculate 20-day rolling standard deviation of dollar volume per instrument
    # Using sample standard deviation (ddof=1) which matches the formulation with 1/19
    dv_vol_20d = dv.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).std(ddof=1)
    )
    
    # Save to result.h5
    dv_vol_20d.to_frame("DollarVolume_Volatility_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_dollarvolume_volatility_20d()

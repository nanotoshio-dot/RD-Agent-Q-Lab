import pandas as pd
import numpy as np

def calculate_volume_return_corr_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily simple returns per instrument
    # r_t = P_t / P_{t-1} - 1
    returns = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Create a DataFrame with volume and returns for groupby operation
    data = pd.DataFrame({
        "volume": df["$volume"],
        "returns": returns
    })
    
    # Calculate 20-day rolling correlation between volume and returns per instrument
    def rolling_corr_per_instrument(group):
        return group["volume"].rolling(window=20, min_periods=20).corr(group["returns"])
    
    corr_20d = data.groupby(level="instrument").apply(rolling_corr_per_instrument)
    
    # Handle potential extra index level from groupby.apply
    if isinstance(corr_20d.index, pd.MultiIndex) and corr_20d.index.nlevels == 3:
        corr_20d = corr_20d.droplevel(0)
    
    # Save to result.h5
    corr_20d.to_frame("Volume_Return_Corr_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_return_corr_20d()

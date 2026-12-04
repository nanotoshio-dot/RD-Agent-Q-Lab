import pandas as pd
import numpy as np
from scipy.stats import spearmanr

def calculate_volume_price_rank_corr_20d():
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
    
    # Calculate 20-day rolling Spearman rank correlation between volume and returns per instrument
    def rolling_spearman_per_instrument(group):
        n = len(group)
        if n < 20:
            return pd.Series(np.nan, index=group.index)
        
        result = pd.Series(index=group.index, dtype=float)
        vol = group["volume"].values
        ret = group["returns"].values
        
        for i in range(19, n):
            vol_window = vol[i-19:i+1]
            ret_window = ret[i-19:i+1]
            if np.isnan(vol_window).any() or np.isnan(ret_window).any():
                result.iloc[i] = np.nan
            else:
                rho, _ = spearmanr(vol_window, ret_window)
                result.iloc[i] = rho
        return result
    
    corr_20d = data.groupby(level="instrument").apply(rolling_spearman_per_instrument)
    
    # Handle potential extra index level from groupby.apply
    if isinstance(corr_20d.index, pd.MultiIndex) and corr_20d.index.nlevels == 3:
        corr_20d = corr_20d.droplevel(0)
    
    # Save to result.h5
    corr_20d.to_frame("Volume_Price_Rank_Corr_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_price_rank_corr_20d()

import pandas as pd
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

def calculate_volume_regime_return_spread_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily simple returns per instrument
    # r_t = P_t / P_{t-1} - 1
    returns = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Get volume per instrument
    volume = df["$volume"]
    
    # Combine returns and volume for per-instrument processing
    factor_data = pd.DataFrame({
        'returns': returns,
        'volume': volume
    }, index=df.index)
    
    def compute_factor(group):
        """Compute Volume Regime Return Spread for a single instrument."""
        vol = group['volume'].values
        ret = group['returns'].values
        n = len(vol)
        if n < 20:
            # Return Series indexed by datetime only (single-level DatetimeIndex)
            return pd.Series(np.nan, index=group.index.get_level_values('datetime'), name='factor')
        
        # Create sliding windows of size 20
        vol_windows = sliding_window_view(vol, 20)   # shape (n-19, 20)
        ret_windows = sliding_window_view(ret, 20)   # shape (n-19, 20)
        
        result = np.full(n, np.nan)
        for i in range(vol_windows.shape[0]):
            v = vol_windows[i]
            r = ret_windows[i]
            # If any volume or return in window is NaN, result is NaN
            if np.any(np.isnan(v)) or np.any(np.isnan(r)):
                result[i+19] = np.nan
            else:
                # Sort indices by volume
                sorted_idx = np.argsort(v)
                # Top 30% (6 days) highest volume
                top_idx = sorted_idx[-6:]
                # Bottom 30% (6 days) lowest volume
                bottom_idx = sorted_idx[:6]
                # Spread = mean return of high-volume days - mean return of low-volume days
                result[i+19] = np.mean(r[top_idx]) - np.mean(r[bottom_idx])
        
        # Return Series indexed by datetime only (single-level DatetimeIndex)
        return pd.Series(result, index=group.index.get_level_values('datetime'), name='factor')
    
    # Apply per instrument
    factor_series = factor_data.groupby(level='instrument').apply(compute_factor)
    
    # After apply, index is (instrument, datetime). Swap to (datetime, instrument)
    factor_series = factor_series.swaplevel().sort_index()
    factor_series.name = "Volume_Regime_Return_Spread_20D"
    
    # Save to result.h5
    factor_series.to_frame("Volume_Regime_Return_Spread_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_regime_return_spread_20d()

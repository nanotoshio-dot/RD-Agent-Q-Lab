import pandas as pd
import numpy as np

def calculate_volume_weighted_momentum_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily simple returns per instrument
    df['$return'] = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Function to compute Volume-Weighted Momentum for a single instrument group
    def vwm_for_instrument(group):
        # group is a DataFrame with DatetimeIndex (instrument level removed)
        # Ensure sorted by datetime
        group = group.sort_index()
        vols = group['$volume'].values
        rets = group['$return'].values
        n = len(vols)
        result = np.full(n, np.nan)
        
        # Need at least 20 days of data
        for i in range(19, n):
            window_vols = vols[i-19:i+1]
            window_rets = rets[i-19:i+1]
            # Skip if any NaN in the window
            if np.any(np.isnan(window_vols)) or np.any(np.isnan(window_rets)):
                result[i] = np.nan
            else:
                # Rank volumes within the 20-day window (1 = lowest, 20 = highest)
                ranks = pd.Series(window_vols).rank().values  # average rank for ties
                # Weighted average of returns using volume ranks as weights
                result[i] = np.sum(ranks * window_rets) / np.sum(ranks)
        
        return pd.Series(result, index=group.index)
    
    # Apply per instrument (groupby level="instrument")
    # Use group_keys=False to avoid adding instrument as index level
    vwm_series = df.groupby(level="instrument", group_keys=False).apply(vwm_for_instrument)
    
    # The result from apply with group_keys=False should preserve the original index order (datetime, instrument)
    # But to be absolutely sure, reorder levels explicitly
    if vwm_series.index.names != ['datetime', 'instrument']:
        vwm_series = vwm_series.reorder_levels(['datetime', 'instrument'])
    vwm_series = vwm_series.sort_index()
    
    # Save result to HDF5 file
    vwm_series.to_frame("Volume_Weighted_Momentum_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_weighted_momentum_20d()

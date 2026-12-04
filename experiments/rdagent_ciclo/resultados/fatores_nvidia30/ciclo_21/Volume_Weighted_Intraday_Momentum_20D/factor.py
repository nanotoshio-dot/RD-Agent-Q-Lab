import pandas as pd
import numpy as np

def calculate_volume_weighted_intraday_momentum_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate intraday returns per instrument: (close / open) - 1
    df['$intraday_return'] = df.groupby(level="instrument").apply(
        lambda g: g['$close'] / g['$open'] - 1
    ).reset_index(level=0, drop=True)
    
    # Function to compute Volume-Weighted Intraday Momentum for a single instrument group
    def vwim_for_instrument(group):
        # group is a DataFrame with DatetimeIndex (instrument level removed)
        # Ensure sorted by datetime
        group = group.sort_index()
        vols = group['$volume'].values
        intraday_rets = group['$intraday_return'].values
        n = len(vols)
        result = np.full(n, np.nan)
        
        # Need at least 20 days of data
        for i in range(19, n):
            window_vols = vols[i-19:i+1]
            window_rets = intraday_rets[i-19:i+1]
            # Skip if any NaN in the window
            if np.any(np.isnan(window_vols)) or np.any(np.isnan(window_rets)):
                result[i] = np.nan
            else:
                # Rank volumes within the 20-day window (1 = lowest, 20 = highest)
                ranks = pd.Series(window_vols).rank().values  # average rank for ties
                # Weighted average of intraday returns using volume ranks as weights
                result[i] = np.sum(ranks * window_rets) / np.sum(ranks)
        
        return pd.Series(result, index=group.index)
    
    # Apply per instrument (groupby level="instrument")
    # Use group_keys=False to avoid adding instrument as index level
    vwim_series = df.groupby(level="instrument", group_keys=False).apply(vwim_for_instrument)
    
    # The result from apply with group_keys=False should preserve the original index order (datetime, instrument)
    # But to be absolutely sure, reorder levels explicitly
    if vwim_series.index.names != ['datetime', 'instrument']:
        vwim_series = vwim_series.reorder_levels(['datetime', 'instrument'])
    vwim_series = vwim_series.sort_index()
    
    # Save result to HDF5 file
    vwim_series.to_frame("Volume_Weighted_Intraday_Momentum_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_weighted_intraday_momentum_20d()

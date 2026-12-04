import pandas as pd
import numpy as np
from scipy.stats import rankdata

def calculate_intraday_overnight_divergence_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Function to compute intraday and overnight returns per instrument
    def compute_returns(group):
        group = group.sort_index()
        intraday = group['$close'] / group['$open'] - 1
        overnight = group['$open'] / group['$close'].shift(1) - 1
        return pd.DataFrame({'$intraday_ret': intraday, '$overnight_ret': overnight}, index=group.index)
    
    # Apply per instrument and join back
    returns_df = df.groupby(level="instrument", group_keys=False).apply(compute_returns)
    df = df.join(returns_df)
    
    # Function to compute IOD for a single instrument group
    def iod_for_instrument(group):
        group = group.sort_index()
        vols = group['$volume'].values
        intraday_rets = group['$intraday_ret'].values
        overnight_rets = group['$overnight_ret'].values
        n = len(vols)
        result = np.full(n, np.nan)
        
        # Need at least 20 days of data
        for i in range(19, n):
            window_vols = vols[i-19:i+1]
            window_intraday = intraday_rets[i-19:i+1]
            window_overnight = overnight_rets[i-19:i+1]
            # Skip if any NaN in the window
            if np.any(np.isnan(window_vols)) or np.any(np.isnan(window_intraday)) or np.any(np.isnan(window_overnight)):
                result[i] = np.nan
            else:
                # Compute cross-sectional ranks of volume within the 20-day window
                # rankdata returns 1-based ranks by default
                weights = rankdata(window_vols, method='average')
                # Volume-weighted intraday momentum
                vwim = np.sum(weights * window_intraday) / np.sum(weights)
                # Volume-weighted overnight momentum
                vwom = np.sum(weights * window_overnight) / np.sum(weights)
                # Difference
                result[i] = vwim - vwom
        
        return pd.Series(result, index=group.index)
    
    # Apply per instrument
    iod_series = df.groupby(level="instrument", group_keys=False).apply(iod_for_instrument)
    
    # Ensure correct index order and names
    if iod_series.index.names != ['datetime', 'instrument']:
        iod_series = iod_series.reorder_levels(['datetime', 'instrument'])
    iod_series = iod_series.sort_index()
    
    # Save result to HDF5 file
    iod_series.to_frame("Intraday_Overnight_Divergence_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_intraday_overnight_divergence_20d()

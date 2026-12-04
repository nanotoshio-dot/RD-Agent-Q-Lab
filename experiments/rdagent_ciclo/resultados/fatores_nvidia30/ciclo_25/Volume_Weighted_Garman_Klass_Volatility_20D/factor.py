import pandas as pd
import numpy as np

def calculate_volume_weighted_garman_klass_volatility_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily Garman-Klass variance per instrument
    # σ²_GK = 0.5 * (ln(H/L))² - (2*ln(2)-1) * (ln(C/O))²
    def gk_variance(group):
        group = group.sort_index()
        H = group['$high'].values
        L = group['$low'].values
        C = group['$close'].values
        O = group['$open'].values
        
        # Avoid division by zero and log of zero/negative
        with np.errstate(divide='ignore', invalid='ignore'):
            hl_ratio = H / L
            co_ratio = C / O
            
            # Garman-Klass variance
            term1 = 0.5 * (np.log(hl_ratio)) ** 2
            term2 = (2 * np.log(2) - 1) * (np.log(co_ratio)) ** 2
            gk_var = term1 - term2
            
        # Replace invalid values with NaN
        gk_var = np.where((H > 0) & (L > 0) & (C > 0) & (O > 0) & (hl_ratio > 0) & (co_ratio > 0), gk_var, np.nan)
        
        return pd.Series(gk_var, index=group.index)
    
    # Compute daily GK variance for each instrument
    gk_var_series = df.groupby(level="instrument", group_keys=False).apply(gk_variance)
    df['$gk_var'] = gk_var_series
    
    # Function to compute Volume-Weighted Garman-Klass Volatility for a single instrument group
    def vw_gk_vol_for_instrument(group):
        group = group.sort_index()
        vols = group['$volume'].values
        gk_vars = group['$gk_var'].values
        n = len(vols)
        result = np.full(n, np.nan)
        
        # Need at least 20 days of data
        for i in range(19, n):
            window_vols = vols[i-19:i+1]
            window_gk_vars = gk_vars[i-19:i+1]
            # Skip if any NaN in the window
            if np.any(np.isnan(window_vols)) or np.any(np.isnan(window_gk_vars)):
                result[i] = np.nan
            else:
                # Rank volumes within the 20-day window (1 = lowest, 20 = highest)
                ranks = pd.Series(window_vols).rank().values  # average rank for ties
                # Weighted mean of GK variances using volume ranks as weights
                weighted_var = np.sum(ranks * window_gk_vars) / np.sum(ranks)
                # Volume-weighted Garman-Klass volatility (square root)
                result[i] = np.sqrt(max(weighted_var, 0))  # Ensure non-negative
        
        return pd.Series(result, index=group.index)
    
    # Apply per instrument
    vw_gk_vol_series = df.groupby(level="instrument", group_keys=False).apply(vw_gk_vol_for_instrument)
    
    # Ensure correct index order
    if vw_gk_vol_series.index.names != ['datetime', 'instrument']:
        vw_gk_vol_series = vw_gk_vol_series.reorder_levels(['datetime', 'instrument'])
    vw_gk_vol_series = vw_gk_vol_series.sort_index()
    
    # Save result to HDF5 file
    vw_gk_vol_series.to_frame("Volume_Weighted_Garman_Klass_Volatility_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_weighted_garman_klass_volatility_20d()

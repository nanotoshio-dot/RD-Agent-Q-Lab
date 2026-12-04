import pandas as pd
import numpy as np

def calculate_garman_klass_volatility_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Extract price series per instrument
    high = df["$high"]
    low = df["$low"]
    close = df["$close"]
    open_ = df["$open"]
    
    # Calculate daily Garman-Klass variance estimator
    # σ²_GK,s = (1/(4*ln(2))) * (ln(H_s/L_s))² - ((2*ln(2)-1)/(4*ln(2))) * (ln(C_s/O_s))²
    ln2 = np.log(2)
    coeff1 = 1.0 / (4.0 * ln2)
    coeff2 = (2.0 * ln2 - 1.0) / (4.0 * ln2)
    
    # Compute log ratios per instrument
    hl_ratio = high / low
    co_ratio = close / open_
    
    log_hl = np.log(hl_ratio)
    log_co = np.log(co_ratio)
    
    # Daily GK variance
    gk_var_daily = coeff1 * (log_hl ** 2) - coeff2 * (log_co ** 2)
    
    # Ensure non-negative variance (numerical precision)
    gk_var_daily = gk_var_daily.clip(lower=0)
    
    # 20-day rolling average of daily variances, then square root
    # Group by instrument to avoid cross-contamination
    gk_var_20d_avg = gk_var_daily.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).mean()
    )
    
    gk_vol_20d = np.sqrt(gk_var_20d_avg)
    
    # Save to result.h5
    gk_vol_20d.to_frame("Garman_Klass_Volatility_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_garman_klass_volatility_20d()

import pandas as pd
import numpy as np

def calculate_volume_weighted_efficiency_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily absolute price changes: |P_t - P_{t-1}|
    abs_daily_change = df.groupby(level="instrument")["$close"].transform(
        lambda s: (s - s.shift(1)).abs()
    )
    
    # Calculate volume * absolute daily change for each day
    vol_abs_change = df["$volume"] * abs_daily_change
    
    # Calculate 20-day rolling sum of volume * absolute daily change per instrument
    # This is Σ_{i=0}^{19} V_{t-i} * |P_{t-i} - P_{t-i-1}|
    sum_vol_abs_change_20d = vol_abs_change.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).sum()
    )
    
    # Calculate 20-day average volume at current day t (AvgVol_t)
    # This is (1/20) * Σ_{j=0}^{19} V_{t-j}
    avg_volume_20d = df.groupby(level="instrument")["$volume"].transform(
        lambda s: s.rolling(window=20, min_periods=20).mean()
    )
    
    # Calculate conviction-weighted path length: (1/AvgVol_t) * Σ V_{t-i} * |ΔP_{t-i}|
    weighted_path_length_20d = sum_vol_abs_change_20d / avg_volume_20d
    
    # Calculate 20-day absolute net price displacement: |P_t - P_{t-20}|
    abs_net_change_20d = df.groupby(level="instrument")["$close"].transform(
        lambda s: (s - s.shift(20)).abs()
    )
    
    # Calculate Volume-Weighted Efficiency Ratio
    # VWE = |P_t - P_{t-20}| / weighted_path_length_20d
    vwe_20d = abs_net_change_20d / weighted_path_length_20d
    
    # Save to result.h5
    vwe_20d.to_frame("Volume_Weighted_Efficiency_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_volume_weighted_efficiency_20d()

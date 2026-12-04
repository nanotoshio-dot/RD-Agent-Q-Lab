import pandas as pd

def calculate_fractal_efficiency_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Get close prices
    close = df["$close"]
    
    # Calculate numerator: |P_t - P_{t-20}|
    # Group by instrument to avoid mixing different stocks
    numerator = close.groupby(level="instrument").transform(
        lambda s: (s - s.shift(20)).abs()
    )
    
    # Calculate denominator: sum of absolute daily price changes over past 20 days
    # Daily price change: P_t - P_{t-1}
    daily_change = close.groupby(level="instrument").transform(lambda s: s.diff())
    abs_daily_change = daily_change.abs()
    
    # Rolling sum of absolute daily changes over 20 days
    denominator = abs_daily_change.groupby(level="instrument").transform(
        lambda s: s.rolling(20, min_periods=20).sum()
    )
    
    # Calculate Fractal Efficiency Ratio
    fe_20d = numerator / denominator
    
    # Save result to HDF5 file
    fe_20d.to_frame("Fractal_Efficiency_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_fractal_efficiency_20d()

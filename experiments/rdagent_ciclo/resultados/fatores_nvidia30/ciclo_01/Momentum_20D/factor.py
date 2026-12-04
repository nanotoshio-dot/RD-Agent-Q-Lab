import pandas as pd

def calculate_momentum_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate 20-day momentum: P_t / P_{t-20} - 1
    # Group by instrument to avoid mixing different stocks
    momentum_20d = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(20) - 1
    )
    
    # Save result to HDF5 file
    momentum_20d.to_frame("Momentum_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_momentum_20d()

import pandas as pd
import numpy as np

def calculate_close_position_volatility_interaction_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily close position within daily range
    # (C_t - L_t) / (H_t - L_t) - vectorized operation preserving MultiIndex
    close_position = (df["$close"] - df["$low"]) / (df["$high"] - df["$low"])
    
    # Calculate 20-day average of close position using transform to preserve index
    avg_close_position_20d = close_position.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).mean()
    )
    
    # Calculate daily simple returns per instrument
    # r_t = P_t / P_{t-1} - 1
    daily_returns = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Calculate 20-day rolling standard deviation of daily returns
    # Using ddof=1 for sample standard deviation (dividing by n-1 = 19)
    vol_20d = daily_returns.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).std(ddof=1)
    )
    
    # Calculate Close Position Volatility Interaction: avg_close_position * volatility
    cpvi_20d = avg_close_position_20d * vol_20d
    
    # Save to result.h5
    cpvi_20d.to_frame("Close_Position_Volatility_Interaction_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_close_position_volatility_interaction_20d()

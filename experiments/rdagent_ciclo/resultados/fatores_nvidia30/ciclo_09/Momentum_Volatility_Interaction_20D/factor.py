import pandas as pd
import numpy as np

def calculate_momentum_volatility_interaction_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily simple returns per instrument
    # r_t = P_t / P_{t-1} - 1
    daily_returns = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Calculate 20-day simple return (momentum)
    # r_t^{(20)} = P_t / P_{t-20} - 1
    momentum_20d = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(20) - 1
    )
    
    # Calculate 20-day rolling standard deviation of daily returns
    # Using ddof=1 for sample standard deviation (dividing by n-1 = 19)
    vol_20d = daily_returns.groupby(level="instrument").transform(
        lambda s: s.rolling(window=20, min_periods=20).std(ddof=1)
    )
    
    # Calculate sign of 20-day momentum
    momentum_sign = np.sign(momentum_20d)
    
    # Calculate Momentum-Volatility Interaction: sign(momentum) * volatility
    mvi_20d = momentum_sign * vol_20d
    
    # Save to result.h5
    mvi_20d.to_frame("Momentum_Volatility_Interaction_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_momentum_volatility_interaction_20d()

import pandas as pd

def calculate_momentum_12m_1m_252d_21d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate 252-day momentum: P_t / P_{t-252} - 1
    momentum_252d = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(252) - 1
    )
    
    # Calculate 21-day momentum: P_t / P_{t-21} - 1
    momentum_21d = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(21) - 1
    )
    
    # Calculate the difference: 252-day momentum minus 21-day momentum
    momentum_12m_1m = momentum_252d - momentum_21d
    
    # Save result to HDF5 file
    momentum_12m_1m.to_frame("Momentum_12M_1M_252D_21D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_momentum_12m_1m_252d_21d()

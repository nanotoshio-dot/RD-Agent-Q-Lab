import pandas as pd

def calculate_momentum_5d():
    df = pd.read_hdf("daily_pv.h5", key="data")
    # Calculate 5-day simple return: P_t / P_{t-5} - 1
    momentum_5d = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(5) - 1
    )
    momentum_5d.to_frame("Momentum_5D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_momentum_5d()

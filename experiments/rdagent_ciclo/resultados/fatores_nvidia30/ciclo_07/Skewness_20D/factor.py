import pandas as pd
import numpy as np

def calculate_skewness_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Calculate daily simple returns per instrument
    # r_t = P_t / P_{t-1} - 1
    returns = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Calculate 20-day rolling skewness of returns (population skewness, denominator n=20)
    # Compute rolling moments per instrument
    def rolling_skew_population(s):
        # Rolling mean (m1)
        m1 = s.rolling(window=20, min_periods=20).mean()
        # Rolling mean of squares (m2)
        m2 = (s ** 2).rolling(window=20, min_periods=20).mean()
        # Rolling mean of cubes (m3)
        m3 = (s ** 3).rolling(window=20, min_periods=20).mean()
        # Second central moment: m2 - m1^2
        second_moment = m2 - m1 ** 2
        # Third central moment: m3 - 3*m1*m2 + 2*m1^3
        third_moment = m3 - 3 * m1 * m2 + 2 * m1 ** 3
        # Skewness = third_moment / (second_moment ** 1.5)
        # Avoid division by zero
        skew = third_moment / (second_moment ** 1.5)
        return skew
    
    skew_20d = returns.groupby(level="instrument").transform(rolling_skew_population)
    
    # Save to result.h5
    skew_20d.to_frame("Skewness_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_skewness_20d()

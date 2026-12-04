import pandas as pd
import numpy as np

def calculate_momentum_consistency_20d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Get close prices grouped by instrument
    close = df.groupby(level="instrument")["$close"]
    
    # Calculate 20-day momentum: P_t / P_{t-20} - 1
    momentum_20d = close.transform(lambda s: s / s.shift(20) - 1)
    
    # Sign of 20-day momentum
    sign_20d = np.sign(momentum_20d)
    
    # Calculate 5-day momentum for each of the 4 non-overlapping sub-periods
    # k=0: days t to t-4 -> P_t / P_{t-5} - 1
    mom_5d_k0 = close.transform(lambda s: s / s.shift(5) - 1)
    sign_k0 = np.sign(mom_5d_k0)
    
    # k=1: days t-5 to t-9 -> P_{t-5} / P_{t-10} - 1
    mom_5d_k1 = close.transform(lambda s: s.shift(5) / s.shift(10) - 1)
    sign_k1 = np.sign(mom_5d_k1)
    
    # k=2: days t-10 to t-14 -> P_{t-10} / P_{t-15} - 1
    mom_5d_k2 = close.transform(lambda s: s.shift(10) / s.shift(15) - 1)
    sign_k2 = np.sign(mom_5d_k2)
    
    # k=3: days t-15 to t-19 -> P_{t-15} / P_{t-20} - 1
    mom_5d_k3 = close.transform(lambda s: s.shift(15) / s.shift(20) - 1)
    sign_k3 = np.sign(mom_5d_k3)
    
    # Count matches: indicator(s_{t,k} == S_t^{(20)})
    match_k0 = (sign_k0 == sign_20d).astype(float)
    match_k1 = (sign_k1 == sign_20d).astype(float)
    match_k2 = (sign_k2 == sign_20d).astype(float)
    match_k3 = (sign_k3 == sign_20d).astype(float)
    
    # Fraction of matching signs (average of 4 indicators)
    momentum_consistency = (match_k0 + match_k1 + match_k2 + match_k3) / 4.0
    
    # Mask with NaN where 20-day momentum is not computable (insufficient history)
    # This ensures the factor is NaN for the first 20 days of each instrument
    momentum_consistency = momentum_consistency.where(momentum_20d.notna())
    
    # Save result to HDF5 file
    momentum_consistency.to_frame("Momentum_Consistency_20D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_momentum_consistency_20d()

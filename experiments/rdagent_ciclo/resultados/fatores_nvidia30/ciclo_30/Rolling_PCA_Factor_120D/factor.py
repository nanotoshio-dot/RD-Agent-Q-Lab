import pandas as pd
import numpy as np
from scipy.linalg import eigh

def calculate_rolling_pca_factor_120d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # CRITICAL: Sort by datetime within each instrument to guarantee chronological order
    df = df.sort_index()
    
    # Calculate daily simple returns for each stock
    # r_t = P_t / P_{t-1} - 1
    daily_returns = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Calculate the 12 features
    # 1. 5-day momentum: P_t / P_{t-5} - 1
    mom_5 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(5) - 1
    )
    
    # 2. 20-day momentum: P_t / P_{t-20} - 1
    mom_20 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(20) - 1
    )
    
    # 3. 60-day momentum: P_t / P_{t-60} - 1
    mom_60 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(60) - 1
    )
    
    # 4. 120-day momentum: P_t / P_{t-120} - 1
    mom_120 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(120) - 1
    )
    
    # 5. 5-day volatility: rolling std of daily returns over 5 days
    vol_5 = daily_returns.groupby(level="instrument").transform(
        lambda s: s.rolling(5, min_periods=5).std(ddof=1)
    )
    
    # 6. 20-day volatility: rolling std of daily returns over 20 days
    vol_20 = daily_returns.groupby(level="instrument").transform(
        lambda s: s.rolling(20, min_periods=20).std(ddof=1)
    )
    
    # 7. 60-day volatility: rolling std of daily returns over 60 days
    vol_60 = daily_returns.groupby(level="instrument").transform(
        lambda s: s.rolling(60, min_periods=60).std(ddof=1)
    )
    
    # 8. 120-day volatility: rolling std of daily returns over 120 days
    vol_120 = daily_returns.groupby(level="instrument").transform(
        lambda s: s.rolling(120, min_periods=120).std(ddof=1)
    )
    
    # 9. 5-day average volume
    vol_avg_5 = df.groupby(level="instrument")["$volume"].transform(
        lambda s: s.rolling(5, min_periods=5).mean()
    )
    
    # 10. 20-day average volume
    vol_avg_20 = df.groupby(level="instrument")["$volume"].transform(
        lambda s: s.rolling(20, min_periods=20).mean()
    )
    
    # 11. Interaction feature 1: 20-day momentum * 20-day volatility (risk-adjusted momentum)
    interaction_1 = mom_20 * vol_20
    
    # 12. Interaction feature 2: 20-day average volume * 20-day momentum (volume-weighted momentum)
    interaction_2 = vol_avg_20 * mom_20
    
    # Combine all features into a DataFrame
    features = pd.DataFrame({
        "mom_5": mom_5,
        "mom_20": mom_20,
        "mom_60": mom_60,
        "mom_120": mom_120,
        "vol_5": vol_5,
        "vol_20": vol_20,
        "vol_60": vol_60,
        "vol_120": vol_120,
        "vol_avg_5": vol_avg_5,
        "vol_avg_20": vol_avg_20,
        "interaction_1": interaction_1,
        "interaction_2": interaction_2
    }, index=df.index)
    
    # Function to compute rolling PCA factor for one instrument
    def compute_pca_for_instrument(feat_df):
        """Compute rolling PCA factor for a single instrument's feature DataFrame."""
        n = len(feat_df)
        result = pd.Series(index=feat_df.index, dtype=float)
        
        # Need at least 120 days of history (window) + current day
        # Window is t-120 to t-1, so first valid t is at index 120
        for i in range(120, n):
            # Training window: rows i-120 to i-1 (120 rows)
            train_window = feat_df.iloc[i-120:i].values
            
            # Check for NaN in training window
            if np.any(np.isnan(train_window)):
                continue
            
            # Standardize training window
            train_mean = train_window.mean(axis=0)
            train_std = train_window.std(axis=0, ddof=1)
            
            # Avoid division by zero
            if np.any(train_std == 0):
                continue
            
            train_standardized = (train_window - train_mean) / train_std
            
            # Compute covariance matrix (12x12)
            # cov = X^T X / (n-1) where X is standardized (120x12)
            cov_matrix = train_standardized.T @ train_standardized / 119.0
            
            # Compute eigenvalues and eigenvectors
            # eigh returns eigenvalues in ascending order
            try:
                eigvals, eigvecs = eigh(cov_matrix)
                # First principal component is eigenvector corresponding to largest eigenvalue
                v1 = eigvecs[:, -1]  # Last column = largest eigenvalue
                
                # Current day's features (row i)
                current = feat_df.iloc[i].values
                
                # Check for NaN in current features
                if np.any(np.isnan(current)):
                    continue
                
                # Standardize current features using training window stats
                current_standardized = (current - train_mean) / train_std
                
                # Project onto first PC
                pc1_score = np.dot(current_standardized, v1)
                
                result.iloc[i] = pc1_score
            except np.linalg.LinAlgError:
                continue
        
        return result
    
    # Apply PCA computation per instrument - use group_keys=False to avoid extra index level
    pca_factor = features.groupby(level="instrument", group_keys=False).apply(compute_pca_for_instrument)
    
    # The result now has the correct MultiIndex (datetime, instrument)
    # Ensure it's sorted properly
    pca_factor = pca_factor.sort_index()
    
    # Name the series
    pca_factor.name = "Rolling_PCA_Factor_120D"
    
    # Save result to HDF5 file
    pca_factor.to_frame("Rolling_PCA_Factor_120D").to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_rolling_pca_factor_120d()

import pandas as pd
import numpy as np
from scipy.optimize import linprog

def calculate_rolling_quantile_prediction_1d_120d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # CRITICAL: Sort by datetime within each instrument to guarantee chronological order
    # for all subsequent time-series operations (returns, volatilities, rolling windows)
    df = df.sort_index()
    
    # Compute daily simple returns per instrument: r_t = P_t / P_{t-1} - 1
    r1 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Compute multi-horizon returns (4 horizons: 5, 20, 60, 120 days)
    r5 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(5) - 1
    )
    r20 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(20) - 1
    )
    r60 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(60) - 1
    )
    r120 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(120) - 1
    )
    
    # Compute volatilities (std of daily returns) at 4 horizons
    vol5 = r1.groupby(level="instrument").transform(
        lambda s: s.rolling(5, min_periods=5).std()
    )
    vol20 = r1.groupby(level="instrument").transform(
        lambda s: s.rolling(20, min_periods=20).std()
    )
    vol60 = r1.groupby(level="instrument").transform(
        lambda s: s.rolling(60, min_periods=60).std()
    )
    vol120 = r1.groupby(level="instrument").transform(
        lambda s: s.rolling(120, min_periods=120).std()
    )
    
    # Compute average volumes at 2 horizons
    vol_avg5 = df.groupby(level="instrument")["$volume"].transform(
        lambda s: s.rolling(5, min_periods=5).mean()
    )
    vol_avg20 = df.groupby(level="instrument")["$volume"].transform(
        lambda s: s.rolling(20, min_periods=20).mean()
    )
    
    # Interaction features
    # Interaction 1: 20-day momentum * 20-day volatility
    inter_1 = r20 * vol20
    # Interaction 2: 20-day momentum * 20-day average volume
    inter_2 = r20 * vol_avg20
    
    # Target: next day's 1-day return (r_{t+1})
    target = r1.groupby(level="instrument").shift(-1)
    
    # Combine into a single DataFrame for grouped processing
    features_df = pd.DataFrame({
        'r_5d': r5,
        'r_20d': r20,
        'r_60d': r60,
        'r_120d': r120,
        'vol_5d': vol5,
        'vol_20d': vol20,
        'vol_60d': vol60,
        'vol_120d': vol120,
        'vol_avg_5d': vol_avg5,
        'vol_avg_20d': vol_avg20,
        'inter_1': inter_1,
        'inter_2': inter_2,
        'target': target
    }, index=df.index)
    
    # Quantile level (tau=0.5 for median)
    tau = 0.5
    
    # Define the per-instrument rolling Quantile Regression prediction function
    def compute_predictions(group):
        # group is a DataFrame indexed by datetime for a single instrument
        group = group.sort_index()
        n = len(group)
        preds = np.full(n, np.nan)
        
        # Need at least 120 training days + 1 prediction day
        if n < 121:
            return pd.Series(preds, index=group.index, name='Rolling_Quantile_Prediction_1D_120D')
        
        # Extract numpy arrays for speed
        feat_names = ['r_5d', 'r_20d', 'r_60d', 'r_120d',
                      'vol_5d', 'vol_20d', 'vol_60d', 'vol_120d',
                      'vol_avg_5d', 'vol_avg_20d',
                      'inter_1', 'inter_2']
        feat_arr = group[feat_names].values  # shape (n, 12)
        target_arr = group['target'].values
        
        # Loop over each day starting from day 120 (0-indexed)
        for i in range(120, n):
            w_start = i - 120
            w_end = i  # exclusive, so indices w_start ... w_end-1 (120 days)
            
            # Training window data
            X_train_raw = feat_arr[w_start:w_end]  # (120, 12)
            y_train = target_arr[w_start:w_end]
            
            # Skip if any NaN in training features or target
            if np.isnan(X_train_raw).any() or np.isnan(y_train).any():
                continue
            
            # Compute training window mean and std for each feature
            feat_mean = X_train_raw.mean(axis=0)  # (12,)
            feat_std = X_train_raw.std(axis=0)    # (12,)
            
            # Avoid division by zero
            feat_std_safe = np.where(feat_std == 0, 1.0, feat_std)
            
            # Standardize training features
            X_train_std = (X_train_raw - feat_mean) / feat_std_safe
            
            # Add intercept column
            X_train = np.column_stack([np.ones(120), X_train_std])  # (120, 13)
            
            # Current day features
            x_cur_raw = feat_arr[i]  # (12,)
            if np.isnan(x_cur_raw).any():
                continue
            
            # Standardize current features using training window statistics
            x_cur_std = (x_cur_raw - feat_mean) / feat_std_safe
            x_cur = np.concatenate([[1], x_cur_std])  # (13,)
            
            # Quantile Regression via Linear Programming
            # Minimize sum(tau * u_i + (1-tau) * v_i) subject to y - X*beta = u - v, u,v >= 0
            # Variables: [beta (13), u (120), v (120)] = 253 variables
            n_samples = 120
            n_features = 13
            
            # Objective coefficients: [0 for beta, tau for u, (1-tau) for v]
            c = np.zeros(n_features + 2 * n_samples)
            c[n_features:n_features + n_samples] = tau
            c[n_features + n_samples:] = 1 - tau
            
            # Equality constraints: X*beta + u - v = y
            # [X, I, -I] * [beta, u, v]^T = y
            A_eq = np.zeros((n_samples, n_features + 2 * n_samples))
            A_eq[:, :n_features] = X_train
            A_eq[:, n_features:n_features + n_samples] = np.eye(n_samples)
            A_eq[:, n_features + n_samples:] = -np.eye(n_samples)
            b_eq = y_train
            
            # Bounds: beta unbounded, u >= 0, v >= 0
            bounds = [(None, None)] * n_features + [(0, None)] * (2 * n_samples)
            
            try:
                # Solve linear program
                result = linprog(c, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method='highs')
                
                if result.success:
                    beta = result.x[:n_features]
                    # Predict next day's return (conditional median)
                    preds[i] = x_cur @ beta
                else:
                    # Optimization failed, leave as NaN
                    pass
            except Exception:
                # Any error, leave as NaN
                pass
        
        return pd.Series(preds, index=group.index, name='Rolling_Quantile_Prediction_1D_120D')
    
    # Apply per instrument - use group_keys=False to avoid extra index level
    predictions = features_df.groupby(level="instrument", group_keys=False).apply(compute_predictions)
    
    # The result now has the correct MultiIndex (datetime, instrument)
    # Ensure it's sorted properly
    predictions = predictions.sort_index()
    
    # Ensure the series has the correct name
    predictions.name = "Rolling_Quantile_Prediction_1D_120D"
    
    # Save to HDF5
    predictions.to_frame().to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_rolling_quantile_prediction_1d_120d()

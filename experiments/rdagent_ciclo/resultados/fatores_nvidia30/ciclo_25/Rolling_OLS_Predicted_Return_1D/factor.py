import pandas as pd
import numpy as np

def calculate_rolling_ols_predicted_return_1d():
    # Read the daily price and volume data
    df = pd.read_hdf("daily_pv.h5", key="data")
    
    # Compute daily simple returns per instrument: r_t = P_t / P_{t-1} - 1
    r1 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(1) - 1
    )
    
    # Compute 5-day simple returns: r_t^{(5)} = P_t / P_{t-5} - 1
    r5 = df.groupby(level="instrument")["$close"].transform(
        lambda s: s / s.shift(5) - 1
    )
    
    # Compute 20-day standard deviation of daily returns (volatility)
    vol20 = r1.groupby(level="instrument").transform(
        lambda s: s.rolling(20, min_periods=20).std()
    )
    
    # Volume series
    volume = df["$volume"]
    
    # Target: next day's 1-day return (r_{t+1})
    target = r1.groupby(level="instrument").shift(-1)
    
    # Combine into a single DataFrame for grouped processing
    features_df = pd.DataFrame({
        'r_1d': r1,
        'r_5d': r5,
        'vol_20d': vol20,
        'volume': volume,
        'target': target
    }, index=df.index)
    
    # Define the per-instrument rolling OLS prediction function
    def compute_predictions(group):
        # group is a DataFrame indexed by datetime for a single instrument
        group = group.sort_index()
        n = len(group)
        preds = np.full(n, np.nan)
        
        # Need at least 60 training days + 1 prediction day
        if n < 61:
            return pd.Series(preds, index=group.index, name='Rolling_OLS_Predicted_Return_1D')
        
        # Extract numpy arrays for speed
        r1_arr = group['r_1d'].values
        r5_arr = group['r_5d'].values
        vol20_arr = group['vol_20d'].values
        vol_arr = group['volume'].values
        target_arr = group['target'].values
        
        # Loop over each day starting from day 60 (0-indexed)
        for i in range(60, n):
            w_start = i - 60
            w_end = i  # exclusive, so indices w_start ... w_end-1 (60 days)
            
            # Training window data
            train_r1 = r1_arr[w_start:w_end]
            train_r5 = r5_arr[w_start:w_end]
            train_vol20 = vol20_arr[w_start:w_end]
            train_vol = vol_arr[w_start:w_end]
            train_target = target_arr[w_start:w_end]
            
            # Skip if any NaN in training features or target
            if (np.isnan(train_r1).any() or np.isnan(train_r5).any() or
                np.isnan(train_vol20).any() or np.isnan(train_vol).any() or
                np.isnan(train_target).any()):
                continue
            
            # Standardize volume within the training window
            vol_mean = train_vol.mean()
            vol_std = train_vol.std()
            if vol_std == 0:
                train_vol_std = np.zeros(60)
            else:
                train_vol_std = (train_vol - vol_mean) / vol_std
            
            # Current day features (for prediction)
            cur_r1 = r1_arr[i]
            cur_r5 = r5_arr[i]
            cur_vol20 = vol20_arr[i]
            cur_vol = vol_arr[i]
            if np.isnan(cur_r1) or np.isnan(cur_r5) or np.isnan(cur_vol20) or np.isnan(cur_vol):
                continue
            
            # Standardize current volume using training window statistics
            cur_vol_std = (cur_vol - vol_mean) / vol_std if vol_std != 0 else 0
            
            # Build design matrix with intercept
            X_train = np.column_stack([
                np.ones(60),
                train_r1,
                train_r5,
                train_vol20,
                train_vol_std
            ])
            y_train = train_target
            
            # Solve OLS using least squares
            try:
                beta, _, _, _ = np.linalg.lstsq(X_train, y_train, rcond=None)
                # Predict next day's return
                x_cur = np.array([1, cur_r1, cur_r5, cur_vol20, cur_vol_std])
                preds[i] = x_cur @ beta
            except np.linalg.LinAlgError:
                # Singular matrix, leave as NaN
                pass
        
        return pd.Series(preds, index=group.index, name='Rolling_OLS_Predicted_Return_1D')
    
    # Apply per instrument - use group_keys=False to avoid extra index level
    predictions = features_df.groupby(level="instrument", group_keys=False).apply(compute_predictions)
    
    # The result now has the correct MultiIndex (datetime, instrument)
    # Ensure it's sorted properly
    predictions = predictions.sort_index()
    
    # Ensure the series has the correct name
    predictions.name = "Rolling_OLS_Predicted_Return_1D"
    
    # Save to HDF5
    predictions.to_frame().to_hdf("result.h5", key="data")

if __name__ == "__main__":
    calculate_rolling_ols_predicted_return_1d()

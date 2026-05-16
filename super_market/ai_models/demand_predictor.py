# ai_models/demand_predictor.py
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import LabelEncoder
import joblib
import os


class DemandPredictor:
  def __init__(self, model_path=None):
    self.model = None
    self.label_encoders = {}
    self.model_path = model_path or "ai_models/demand_model.pkl"
    self.load_model()

  def load_model(self):
    """Load pre-trained model or create new one"""
    if os.path.exists(self.model_path):
      try:
        self.model = joblib.load(self.model_path)
        print(f"Loaded model from {self.model_path}")
      except:
        self.model = RandomForestRegressor(n_estimators=100, random_state=42)
    else:
      self.model = RandomForestRegressor(n_estimators=100, random_state=42)

  def save_model(self):
    """Save trained model"""
    joblib.dump(self.model, self.model_path)
    print(f"Model saved to {self.model_path}")

  def preprocess_data(self, historical_data, product_category=None):
    """Prepare data for training/prediction"""
    df = pd.DataFrame(list(historical_data.items()), columns=['date', 'demand'])
    df['date'] = pd.to_datetime(df['date'])

    # Extract features
    df['day_of_week'] = df['date'].dt.dayofweek
    df['month'] = df['date'].dt.month
    df['day_of_month'] = df['date'].dt.day
    df['is_weekend'] = df['day_of_week'].isin([5, 6]).astype(int)

    # Add lag features
    df['demand_lag1'] = df['demand'].shift(1)
    df['demand_lag7'] = df['demand'].shift(7)

    # Add rolling statistics
    df['demand_rolling_mean_7'] = df['demand'].rolling(window=7, min_periods=1).mean()
    df['demand_rolling_std_7'] = df['demand'].rolling(window=7, min_periods=1).std()

    # Handle categorical features
    if product_category and 'category' not in df.columns:
      df['category'] = product_category

    if 'category' in df.columns:
      if 'category' not in self.label_encoders:
        self.label_encoders['category'] = LabelEncoder()
      df['category_encoded'] = self.label_encoders['category'].fit_transform(df['category'])

    # Drop NaN values
    df = df.dropna()

    return df

  def predict(self, historical_data, days_ahead=7, product_category=None):
    """Predict demand for next days"""
    try:
      # Preprocess data
      df = self.preprocess_data(historical_data, product_category)

      if len(df) < 14:  # Not enough data
        return self._get_baseline_prediction(historical_data, days_ahead)

      # Prepare features
      feature_cols = ['day_of_week', 'month', 'day_of_month', 'is_weekend',
                      'demand_lag1', 'demand_lag7', 'demand_rolling_mean_7',
                      'demand_rolling_std_7']

      if 'category_encoded' in df.columns:
        feature_cols.append('category_encoded')

      X = df[feature_cols]
      y = df['demand']

      # Train model if needed
      if len(df) >= 30:
        self.model.fit(X, y)
        self.save_model()

      # Generate predictions for future dates
      predictions = []
      last_date = pd.to_datetime(list(historical_data.keys())[-1])

      for i in range(1, days_ahead + 1):
        future_date = last_date + timedelta(days=i)

        # Create feature vector for future date
        future_features = {
          'day_of_week': future_date.weekday(),
          'month': future_date.month,
          'day_of_month': future_date.day,
          'is_weekend': 1 if future_date.weekday() in [5, 6] else 0
        }

        # Use recent data for lag features
        recent_demand = list(historical_data.values())[-7:]
        future_features['demand_lag1'] = recent_demand[-1] if recent_demand else np.mean(list(historical_data.values()))
        future_features['demand_lag7'] = recent_demand[-7] if len(recent_demand) >= 7 else np.mean(
          list(historical_data.values()))

        # Rolling statistics
        future_features['demand_rolling_mean_7'] = np.mean(recent_demand[-7:]) if recent_demand else np.mean(
          list(historical_data.values()))
        future_features['demand_rolling_std_7'] = np.std(recent_demand[-7:]) if len(recent_demand) >= 2 else 1.0

        if product_category:
          future_features['category_encoded'] = self.label_encoders['category'].transform([product_category])[0]

        # Make prediction
        pred = self.model.predict([list(future_features.values())])[0]
        predictions.append({
          'date': future_date.date().isoformat(),
          'predicted_demand': max(0, pred)
        })

      return predictions

    except Exception as e:
      print(f"Prediction error: {e}")
      return self._get_baseline_prediction(historical_data, days_ahead)

  def _get_baseline_prediction(self, historical_data, days_ahead):
    """Fallback prediction using simple average"""
    avg_demand = np.mean(list(historical_data.values())) if historical_data else 1
    predictions = []

    last_date = datetime.strptime(list(historical_data.keys())[-1], '%Y-%m-%d') if historical_data else datetime.now()

    for i in range(1, days_ahead + 1):
      future_date = last_date + timedelta(days=i)
      predictions.append({
        'date': future_date.date().isoformat(),
        'predicted_demand': avg_demand
      })

    return predictions

  def identify_peak_hours(self, sales_df):
    """Identify peak shopping hours"""
    if 'hour' not in sales_df.columns:
      return []

    hour_counts = sales_df['hour'].value_counts().sort_index()
    peak_hours = hour_counts.nlargest(3).index.tolist()

    return [
      {
        'hour': int(hour),
        'transactions': int(hour_counts.get(hour, 0)),
        'is_peak': hour in peak_hours
      }
      for hour in range(24)
    ]

  def analyze_weekly_patterns(self, sales_df):
    """Analyze sales patterns by day of week"""
    if 'day_of_week' not in sales_df.columns:
      return []

    day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    day_stats = []

    for day in range(7):
      day_sales = sales_df[sales_df['day_of_week'] == day]
      day_stats.append({
        'day': day_names[day],
        'transactions': len(day_sales),
        'total_sales': day_sales['amount'].sum() if len(day_sales) > 0 else 0,
        'average_sale': day_sales['amount'].mean() if len(day_sales) > 0 else 0
      })

    return day_stats
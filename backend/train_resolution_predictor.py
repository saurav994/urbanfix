"""
train_resolution_predictor.py — MongoDB version
Fetches resolved complaints from MongoDB instead of MySQL.
"""

import os
import joblib
import pandas as pd
from datetime import datetime
from pymongo import MongoClient
from dotenv import load_dotenv

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))

# ── MongoDB connection ──────────────────────────────────────
MONGO_URI     = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/')
MONGO_DB_NAME = os.environ.get('MONGO_DB', 'smartcity_db')

# ── Model output path ───────────────────────────────────────
MODEL_DIR  = os.path.join(os.path.dirname(__file__), 'models')
os.makedirs(MODEL_DIR, exist_ok=True)
MODEL_PATH = os.path.join(MODEL_DIR, 'resolution_predictor.pkl')


def load_training_data() -> pd.DataFrame:
    """
    Pull resolved complaints from MongoDB and compute resolution_hours.
    Equivalent to the old MySQL TIMESTAMPDIFF query.
    """
    client = MongoClient(MONGO_URI)
    db     = client[MONGO_DB_NAME]

    # Fetch resolved complaints that have both timestamps
    cursor = db['complaints'].find(
        {
            'resolved_at': {'$ne': None},
            'status':      {'$in': ['resolved', 'closed']},
            'submitted_at': {'$ne': None},
        },
        {
            '_id':          0,
            'cat_id':       1,
            'location_id':  1,
            'priority_id':  1,
            'dept_id':      1,
            'submitted_at': 1,
            'resolved_at':  1,
        }
    ).limit(5000)

    rows = []
    for doc in cursor:
        try:
            submitted = doc['submitted_at']
            resolved  = doc['resolved_at']

            # Ensure both are datetime objects
            if not isinstance(submitted, datetime) or not isinstance(resolved, datetime):
                continue

            resolution_hours = (resolved - submitted).total_seconds() / 3600

            if resolution_hours <= 0:
                continue

            rows.append({
                'cat_id':        int(doc.get('cat_id')      or 0),
                'location_id':   int(doc.get('location_id') or 0),
                'priority_id':   int(doc.get('priority_id') or 3),
                'dept_id':       int(doc.get('dept_id')     or 0),
                'day_of_week':   submitted.isoweekday(),   # 1=Mon … 7=Sun
                'month_of_year': submitted.month,
                'hour_of_day':   submitted.hour,
                'resolution_hours': resolution_hours,
            })
        except Exception:
            continue

    client.close()

    if not rows:
        raise RuntimeError('No resolved complaints found in MongoDB for training.')

    return pd.DataFrame(rows)


def train_model(df: pd.DataFrame) -> dict:
    if len(df) < 50:
        raise RuntimeError(f'Not enough resolved complaints for training: {len(df)}')

    feature_cols = [
        'cat_id', 'location_id', 'priority_id', 'dept_id',
        'day_of_week', 'month_of_year', 'hour_of_day'
    ]
    target_col = 'resolution_hours'

    X = df[feature_cols]
    y = df[target_col]

    categorical_features = [
        'cat_id', 'location_id', 'priority_id', 'dept_id',
        'day_of_week', 'month_of_year'
    ]
    numeric_features = ['hour_of_day']

    preprocessor = ColumnTransformer(transformers=[
        ('cat', OneHotEncoder(handle_unknown='ignore'), categorical_features),
        ('num', 'passthrough', numeric_features),
    ])

    model = RandomForestRegressor(
        n_estimators=250,
        max_depth=14,
        min_samples_split=4,
        random_state=42,
        n_jobs=-1,
    )

    pipeline = Pipeline([
        ('prep',  preprocessor),
        ('model', model),
    ])

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    pipeline.fit(X_train, y_train)
    pred = pipeline.predict(X_test)

    mae = mean_absolute_error(y_test, pred)
    r2  = r2_score(y_test, pred)

    metadata = {
        'mae_hours':    float(mae),
        'r2_score':     float(r2),
        'trained_rows': int(len(df)),
        'features':     feature_cols,
        'trained_at':   datetime.now().isoformat(),
    }

    joblib.dump({'pipeline': pipeline, 'metadata': metadata}, MODEL_PATH)
    return metadata


if __name__ == '__main__':
    print('Loading training data from MongoDB...')
    frame   = load_training_data()
    print(f'Loaded {len(frame)} resolved complaints.')
    metrics = train_model(frame)
    print('Model saved to:', MODEL_PATH)
    print(f'MAE (hours): {round(metrics["mae_hours"], 2)}')
    print(f'R²:          {round(metrics["r2_score"], 3)}')
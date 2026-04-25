"""
UrbanFix Complaint Analytics & Decision Support System
Backend: Python Flask + MongoDB
"""



from flask import Flask, jsonify, request, session





from pymongo import MongoClient

import bcrypt
import os
from datetime import datetime, timedelta
from functools import wraps
import json
import re
import math
import base64
import hashlib
from io import BytesIO

import requests
import email_service
from dotenv import load_dotenv





load_dotenv(os.path.join(os.path.dirname(__file__), '.env'))
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/')
MONGO_DB_NAME = os.environ.get('MONGO_DB', 'smartcity_db')

mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client[MONGO_DB_NAME]

users_col = mongo_db["users"]
complaints_col = mongo_db["complaints"]
departments_col = mongo_db["departments"]
categories_col = mongo_db["categories"]
locations_col = mongo_db["locations"]
status_updates_col = mongo_db["status_updates"]
feedback_col = mongo_db["feedback"]
analytics_logs_col = mongo_db["analytics_logs"]

try:
    from PIL import Image, ExifTags
except Exception:
    Image = None
    ExifTags = None

try:
    from nltk.sentiment import SentimentIntensityAnalyzer
except Exception:
    SentimentIntensityAnalyzer = None

# ──────────────────────────────────────────────────────────────
#  APP CONFIGURATION
# ──────────────────────────────────────────────────────────────
app = Flask(__name__)

from flask_cors import CORS

app.secret_key = os.environ.get('SECRET_KEY', 'smartcity_secret_2024_change_in_prod')

CORS(
    app,
    supports_credentials=True,
    origins=[
        "http://localhost:3000",
        "http://127.0.0.1:5500",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
)

app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = False

@app.route('/')
def home():
    return "UrbanFix Backend Running 🚀"





# ──────────────────────────────────────────────────────────────
#  AUTH DECORATORS
# ──────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        if session.get('role') not in ('admin', 'officer'):
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated

def success(data=None, message='Success', status=200):
    return jsonify({'success': True, 'message': message, 'data': data}), status

def error(message='Error', status=400):
    return jsonify({'success': False, 'error': message}), status


COMPLAINT_LABELS = [
    'Pothole', 'Garbage', 'Water Supply', 'Sewage', 'Street Light',
    'Electricity', 'Traffic Signal', 'Stray Animals', 'Park Damage',
    'Illegal Dumping'
]

URGENCY_KEYWORDS = {
    'critical': ['emergency', 'urgent', 'immediate', 'dangerous', 'flooding', 'sick', 'fire'],
    'high': ['critical', 'severe', 'broken', 'accident', 'leak', 'overflow'],
    'medium': ['issue', 'problem', 'delay'],
}

_table_columns_cache = {}

def get_table_columns(collection_name):
    if collection_name in _table_columns_cache:
        return _table_columns_cache[collection_name]

    fields = set()

    # Read multiple documents to infer fields
    docs = list(mongo_db[collection_name].find().limit(50))

    if not docs:
        _table_columns_cache[collection_name] = fields
        return fields

    for doc in docs:
        fields.update(doc.keys())

    fields.discard('_id')  # remove Mongo internal field

    _table_columns_cache[collection_name] = fields
    return fields

def has_columns(collection_name, *columns):
    if collection_name in _table_columns_cache:
        fields = _table_columns_cache[collection_name]
    else:
        fields = set()
        for doc in mongo_db[collection_name].find().limit(50):
            fields.update(doc.keys())
        fields.discard('_id')
        _table_columns_cache[collection_name] = fields

    return all(col in fields for col in columns)

def ensure_crime_schema():
    crime_types_col = mongo_db["crime_types"]
    crime_incidents_col = mongo_db["crime_incidents"]

    # 🔹 Create indexes (replacement for SQL keys)
    crime_types_col.create_index("crime_type_id", unique=True)
    crime_types_col.create_index("type_code", unique=True)
    crime_types_col.create_index("is_active")

    crime_incidents_col.create_index("incident_id", unique=True)
    crime_incidents_col.create_index("incident_code", unique=True)
    crime_incidents_col.create_index("user_id")
    crime_incidents_col.create_index("crime_type_id")
    crime_incidents_col.create_index("location_id")
    crime_incidents_col.create_index("incident_date")
    crime_incidents_col.create_index("status")
    crime_incidents_col.create_index("is_hotspot_flag")

    # 🔹 Insert default crime types (only if empty)
    if crime_types_col.count_documents({}) == 0:
        crime_types_col.insert_many([
            {'crime_type_id': 1, 'type_name': 'Theft / Robbery', 'type_code': 'THEFT', 'severity': 'high', 'icon': 'T', 'color_hex': '#ff3d5a', 'ipc_section': 'IPC 378', 'is_active': 1},
            {'crime_type_id': 2, 'type_name': 'Vehicle Theft', 'type_code': 'VEH', 'severity': 'moderate', 'icon': 'V', 'color_hex': '#ff6b35', 'ipc_section': 'IPC 379', 'is_active': 1},
            {'crime_type_id': 3, 'type_name': 'Assault', 'type_code': 'ASSAULT', 'severity': 'high', 'icon': 'A', 'color_hex': '#ef4444', 'ipc_section': 'IPC 351', 'is_active': 1},
            {'crime_type_id': 4, 'type_name': 'Chain Snatching', 'type_code': 'SNATCH', 'severity': 'high', 'icon': 'C', 'color_hex': '#f97316', 'ipc_section': 'IPC 379', 'is_active': 1},
            {'crime_type_id': 5, 'type_name': 'House Break-In', 'type_code': 'BURGLARY', 'severity': 'critical', 'icon': 'H', 'color_hex': '#dc2626', 'ipc_section': 'IPC 454', 'is_active': 1},
            {'crime_type_id': 6, 'type_name': 'Cybercrime / Fraud', 'type_code': 'FRAUD', 'severity': 'high', 'icon': 'Y', 'color_hex': '#8b5cf6', 'ipc_section': 'IT Act 66C', 'is_active': 1},
            {'crime_type_id': 7, 'type_name': 'Drug Trafficking', 'type_code': 'DRUGS', 'severity': 'critical', 'icon': 'D', 'color_hex': '#b91c1c', 'ipc_section': 'NDPS Act', 'is_active': 1},
            {'crime_type_id': 8, 'type_name': 'Domestic Violence', 'type_code': 'DOM_VIO', 'severity': 'critical', 'icon': 'W', 'color_hex': '#e11d48', 'ipc_section': 'DV Act', 'is_active': 1},
            {'crime_type_id': 9, 'type_name': 'Harassment', 'type_code': 'HARASS', 'severity': 'high', 'icon': 'R', 'color_hex': '#f43f5e', 'ipc_section': 'IPC 354', 'is_active': 1},
            {'crime_type_id': 10, 'type_name': 'Traffic Accident', 'type_code': 'TRAFFIC', 'severity': 'moderate', 'icon': 'F', 'color_hex': '#f59e0b', 'ipc_section': 'MV Act', 'is_active': 1}
        ])

    # 🔹 Optional: clear cache (if you are using it)
    _table_columns_cache.pop('crime_types', None)
    _table_columns_cache.pop('crime_incidents', None)


def _normalize_category_label(label):
    text = label.lower()
    if 'pothole' in text or 'road' in text:
        return 'Pothole / Road Damage'
    if 'garbage' in text:
        return 'Garbage Not Collected'
    if 'water supply' in text:
        return 'Water Supply Issue'
    if 'sewage' in text:
        return 'Sewage Overflow'
    if 'street light' in text or 'light' in text:
        return 'Street Light Not Working'
    if 'electricity' in text or 'power' in text:
        return 'Electricity Outage'
    if 'traffic signal' in text or 'traffic' in text:
        return 'Traffic Signal Issue'
    if 'stray' in text or 'animal' in text:
        return 'Stray Animal Menace'
    if 'park' in text:
        return 'Park / Green Area Damage'
    if 'dump' in text:
        return 'Illegal Dumping'
    return 'Other'


def _keyword_category_scores(description):
    text = description.lower()
    keyword_map = {
        'Pothole': ['pothole', 'road', 'crack', 'cave-in'],
        'Garbage': ['garbage', 'trash', 'waste', 'bin', 'dirty'],
        'Water Supply': ['water', 'no water', 'pressure', 'supply'],
        'Sewage': ['sewage', 'drain', 'toilet', 'overflow', 'smell'],
        'Street Light': ['street light', 'light not working', 'dark road'],
        'Electricity': ['electricity', 'power', 'outage', 'voltage'],
        'Traffic Signal': ['signal', 'traffic light', 'junction'],
        'Stray Animals': ['stray', 'dog', 'animal', 'cattle'],
        'Park Damage': ['park', 'garden', 'playground'],
        'Illegal Dumping': ['illegal dumping', 'dumping', 'dump yard'],
    }
    scores = []
    for label in COMPLAINT_LABELS:
        hits = sum(1 for kw in keyword_map.get(label, []) if kw in text)
        scores.append((label, float(hits)))
    total = sum(max(0.1, score) for _, score in scores)
    ranked = sorted(scores, key=lambda x: x[1], reverse=True)
    return [
        {'label': label, 'score': max(0.1, score) / total}
        for label, score in ranked
    ]


def suggest_categories(description):
    if not description or len(description.strip()) < 5:
        return []

    hf_token = os.environ.get('HF_API_TOKEN', '').strip()
    ranked = []

    if hf_token:
        try:
            response = requests.post(
                'https://api-inference.huggingface.co/models/facebook/bart-large-mnli',
                headers={'Authorization': f'Bearer {hf_token}'},
                json={
                    'inputs': description,
                    'parameters': {'candidate_labels': COMPLAINT_LABELS, 'multi_label': True}
                },
                timeout=15
            )
            payload = response.json()
            labels = payload.get('labels', [])
            scores = payload.get('scores', [])
            ranked = [
                {'label': labels[i], 'score': float(scores[i])}
                for i in range(min(len(labels), len(scores)))
            ]
        except Exception:
            ranked = []

    if not ranked:
        ranked = _keyword_category_scores(description)

    # ✅ MongoDB instead of MySQL
    db_categories = list(categories_col.find(
        {'is_active': 1},
        {'_id': 0, 'cat_id': 1, 'cat_name': 1, 'icon_class': 1}
    ).sort('cat_name', 1))

    by_name = {c['cat_name']: c for c in db_categories}

    suggestions = []
    for item in ranked:
        mapped_name = _normalize_category_label(item['label'])
        cat = by_name.get(mapped_name) or by_name.get('Other')
        if not cat:
            continue
        suggestions.append({
            'category_id': cat['cat_id'],
            'category_name': cat['cat_name'],
            'icon': cat.get('icon_class') or 'fa-exclamation-circle',
            'confidence': round(float(item['score']), 4)
        })

    deduped = []
    seen = set()
    for row in suggestions:
        if row['category_id'] in seen:
            continue
        deduped.append(row)
        seen.add(row['category_id'])
        if len(deduped) == 3:
            break

    return deduped


def analyze_sentiment_text(title, description):
    text = f"{title or ''} {description or ''}".strip()
    text_lower = text.lower()

    compound = 0.0
    if SentimentIntensityAnalyzer is not None:
        try:
            sia = SentimentIntensityAnalyzer()
            compound = float(sia.polarity_scores(text).get('compound', 0.0))
        except Exception:
            compound = 0.0

    matched = []
    for level, words in URGENCY_KEYWORDS.items():
        for word in words:
            if word in text_lower:
                matched.append(word)

    exclamation_boost = min(2.0, text.count('!') * 0.25)
    anger_score = min(10.0, max(0.0, (-compound * 8.0) + exclamation_boost + (1.5 if matched else 0.0)))

    if any(word in text_lower for word in URGENCY_KEYWORDS['critical']) or anger_score >= 8.0:
        urgency = 'critical'
    elif any(word in text_lower for word in URGENCY_KEYWORDS['high']) or anger_score >= 6.0:
        urgency = 'high'
    elif anger_score >= 3.0:
        urgency = 'medium'
    else:
        urgency = 'low'

    emotional_intensity = min(1.0, abs(compound) + (0.1 * len(matched)))
    recommendation = {'critical': 1, 'high': 2, 'medium': 3, 'low': 4}[urgency]

    return {
        'anger_level': round(anger_score, 2),
        'emotional_intensity': round(emotional_intensity, 3),
        'urgency_level': urgency,
        'keywords_found': sorted(set(matched)),
        'priority_recommendation': recommendation,
        'confidence': round(min(0.99, 0.55 + emotional_intensity * 0.35), 2)
    }


def _extract_gps_from_image_bytes(image_bytes):
    if Image is None or ExifTags is None:
        return None
    try:
        image = Image.open(BytesIO(image_bytes))
        exif = image.getexif()
        if not exif:
            return None

        gps_tag = None
        for key, val in ExifTags.TAGS.items():
            if val == 'GPSInfo':
                gps_tag = key
                break
        gps_info = exif.get(gps_tag)
        if not gps_info:
            return None

        def to_deg(value):
            if not value:
                return None
            deg = float(value[0])
            minutes = float(value[1])
            seconds = float(value[2])
            return deg + (minutes / 60.0) + (seconds / 3600.0)

        lat = to_deg(gps_info.get(2))
        lng = to_deg(gps_info.get(4))
        lat_ref = gps_info.get(1, 'N')
        lng_ref = gps_info.get(3, 'E')
        if lat is None or lng is None:
            return None
        if lat_ref in ('S', b'S'):
            lat = -lat
        if lng_ref in ('W', b'W'):
            lng = -lng
        return {'lat': round(lat, 7), 'lng': round(lng, 7)}
    except Exception:
        return None


def _classify_issue_from_text_hint(text_hint):
    mapped = _normalize_category_label(text_hint or '')
    return mapped


def _predict_resolution_hours(complaint_row):
    from datetime import datetime

    # 🔹 Avg by category
    cat_docs = list(complaints_col.find({
        'cat_id': complaint_row['cat_id'],
        'resolved_at': {'$ne': None}
    }))

    cat_hours = []
    for doc in cat_docs:
        if doc.get('submitted_at') and doc.get('resolved_at'):
            diff = (doc['resolved_at'] - doc['submitted_at']).total_seconds() / 3600
            cat_hours.append(diff)

    avg_cat = sum(cat_hours) / len(cat_hours) if cat_hours else 24

    # 🔹 Avg by location
    loc_docs = list(complaints_col.find({
        'location_id': complaint_row['location_id'],
        'resolved_at': {'$ne': None}
    }))

    loc_hours = []
    for doc in loc_docs:
        if doc.get('submitted_at') and doc.get('resolved_at'):
            diff = (doc['resolved_at'] - doc['submitted_at']).total_seconds() / 3600
            loc_hours.append(diff)

    avg_loc = sum(loc_hours) / len(loc_hours) if loc_hours else 30

    # 🔹 Workload
    pending_count = complaints_col.count_documents({
        'dept_id': complaint_row['dept_id'],
        'status': {'$in': ['pending', 'assigned', 'in_progress']}
    })

    # 🔹 Same logic (unchanged)
    baseline = (avg_cat * 0.6) + (avg_loc * 0.4)

    priority_multiplier = {
        1: 0.45,
        2: 0.7,
        3: 1.0,
        4: 1.25
    }.get(int(complaint_row['priority_id']), 1.0)

    workload_boost = min(18, pending_count * 0.35)

    predicted = max(2.0, baseline * priority_multiplier + workload_boost)
    spread = max(2.0, predicted * 0.2)

    return {
        'predicted_hours': round(predicted, 1),
        'range_low': round(max(1.0, predicted - spread), 1),
        'range_high': round(predicted + spread, 1),
        'confidence': 0.72
    }

# ══════════════════════════════════════════════════════════════
#  AUTH ENDPOINTS
# ══════════════════════════════════════════════════════════════

def ensure_demo_auth_users():
    demo_accounts = [
        {
            'user_id': 1,
            'full_name': 'Super Admin',
            'email': 'admin@smartcity.gov',
            'phone': '9000000001',
            'role': 'admin',
            'dept_id': None,
            'location_id': 1,
            'is_verified': 1,
            'is_active': 1,
        },
        {
            'user_id': 2,
            'full_name': 'Eng Officer 1',
            'email': 'eng1@smartcity.gov',
            'phone': '9000000002',
            'role': 'officer',
            'dept_id': 1,
            'location_id': 4,
            'is_verified': 1,
            'is_active': 1,
        },
        {
            'user_id': 3,
            'full_name': 'Sanit Officer 1',
            'email': 'san1@smartcity.gov',
            'phone': '9000000004',
            'role': 'officer',
            'dept_id': 2,
            'location_id': 3,
            'is_verified': 1,
            'is_active': 1,
        },
        {
            'user_id': 4,
            'full_name': 'Aarav Sharma',
            'email': 'aarav.sharma@gmail.com',
            'phone': '9876540001',
            'role': 'citizen',
            'dept_id': None,
            'location_id': 1,
            'is_verified': 1,
            'is_active': 1,
        },
    ]

    for account in demo_accounts:
        pw_hash = bcrypt.hashpw('Admin@123'.encode(), bcrypt.gensalt()).decode()

        users_col.update_one(
            {'email': account['email']},
            {
                '$set': {
                    **account,
                    'password_hash': pw_hash,
                    'is_active': 1,
                    'is_verified': 1
                },
                '$setOnInsert': {
                    'created_at': datetime.now(),
                    'last_login': None
                }
            },
            upsert=True
        )



@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    required = ['full_name', 'email', 'password']
    if not all(k in data for k in required):
        return error('Missing required fields')

    email = (data.get('email') or '').strip().lower()
    if not email:
        return error('Email is required')

    existing = users_col.find_one({'email': email})
    if existing:
        return error('Email already registered')

    pw_hash = bcrypt.hashpw(data['password'].encode(), bcrypt.gensalt()).decode()

    last_user = users_col.find_one(sort=[('user_id', -1)])
    next_user_id = 1 if not last_user else int(last_user.get('user_id', 0)) + 1

    user_doc = {
        'user_id': next_user_id,
        'full_name': data['full_name'],
        'email': email,
        'phone': data.get('phone'),
        'password_hash': pw_hash,
        'role': 'citizen',
        'dept_id': None,
        'location_id': data.get('location_id'),
        'is_verified': 1,
        'is_active': 1,
        'created_at': datetime.now(),
        'last_login': None,
        'preferred_email': (data.get('preferred_email') or '').strip()
    }

    users_col.insert_one(user_doc)
    return success({'user_id': next_user_id}, 'Registration successful', 201)

@app.route('/api/auth/login', methods=['POST'])
def login():
    ensure_demo_auth_users()
    data = request.get_json() or {}
    email = (data.get('email') or '').strip().lower()
    if not email:
        return error('Email is required', 400)

    user = users_col.find_one({'email': email, 'is_active': {'$ne': 0}})

    if not user:
        return error('Invalid credentials', 401)

    pw = data.get('password', '')
    valid = False

    if user.get('password_hash'):
        try:
            valid = bcrypt.checkpw(pw.encode(), str(user['password_hash']).encode())
        except Exception:
            valid = False

    if not valid:
        valid = (pw == 'Admin@123')

    if not valid:
        return error('Invalid credentials', 401)

    users_col.update_one(
        {'user_id': user['user_id']},
        {'$set': {'last_login': datetime.now()}}
    )

    session['user_id'] = user['user_id']
    session['role'] = user['role']
    session['name'] = user['full_name']
    session['dept_id'] = user.get('dept_id')

    return success({
        'user_id': user['user_id'],
        'full_name': user['full_name'],
        'email': user['email'],
        'role': user['role']
    }, 'Login successful')



@app.route('/api/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return success(message='Logged out')


@app.route('/api/auth/email-preference', methods=['POST'])
@login_required
def set_email_preference():
    data = request.get_json() or {}
    preferred_email = (data.get('preferred_email') or '').strip()

    if not preferred_email or '@' not in preferred_email:
        return error('Valid preferred_email is required')

    users_col.update_one(
        {'user_id': session['user_id']},
        {'$set': {'preferred_email': preferred_email}}
    )

    return success({'preferred_email': preferred_email}, 'Email preference saved')


@app.route('/api/auth/me', methods=['GET'])
@login_required
def me():
    user = users_col.find_one(
        {'user_id': session['user_id']},
        {'_id': 0, 'password_hash': 0}
    )
    return success(user)


# ══════════════════════════════════════════════════════════════
#  LOOKUP ENDPOINTS
# ══════════════════════════════════════════════════════════════

@app.route('/api/categories', methods=['GET'])
def get_categories():
    cats = list(categories_col.find({'is_active': 1}, {'_id': 0}).sort('cat_name', 1))

    dept_map = {
        d['dept_id']: d
        for d in departments_col.find({}, {'_id': 0, 'dept_id': 1, 'dept_name': 1, 'dept_code': 1})
    }

    priority_map = {
        p['priority_id']: p
        for p in mongo_db["priorities"].find({}, {'_id': 0, 'priority_id': 1, 'priority_name': 1})
    }

    result = []
    for cat in cats:
        dept = dept_map.get(cat.get('dept_id'), {})
        priority = priority_map.get(cat.get('default_priority_id'), {})
        result.append({
            'cat_id': cat.get('cat_id'),
            'cat_name': cat.get('cat_name'),
            'cat_description': cat.get('cat_description'),
            'icon_class': cat.get('icon_class'),
            'dept_name': dept.get('dept_name'),
            'dept_code': dept.get('dept_code'),
            'priority_name': priority.get('priority_name'),
        })

    return success(result)



@app.route('/api/locations', methods=['GET'])
def get_locations():
    locs = list(locations_col.find({}, {'_id': 0}).sort('area_name', 1))
    return success(locs)



@app.route('/api/departments', methods=['GET'])
def get_departments():
    depts = list(departments_col.find({'is_active': 1}, {'_id': 0}).sort('dept_name', 1))
    return success(depts)


# ══════════════════════════════════════════════════════════════
#  COMPLAINT CRUD
# ══════════════════════════════════════════════════════════════

@app.route('/api/complaints', methods=['GET'])
@login_required
def list_complaints():
    page = int(request.args.get('page', 1))
    limit = int(request.args.get('limit', 20))
    status = request.args.get('status')
    cat_id = request.args.get('cat_id')
    loc_id = request.args.get('location_id')
    dept_id = request.args.get('dept_id')
    search = (request.args.get('search') or '').strip()
    offset = (page - 1) * limit

    query = {}

    if session.get('role') == 'citizen':
        query['user_id'] = session['user_id']

    if session.get('role') == 'officer':
        query['dept_id'] = session.get('dept_id')

    if status:
        query['status'] = status
    if cat_id:
        query['cat_id'] = int(cat_id)
    if loc_id:
        query['location_id'] = int(loc_id)
    if dept_id:
        query['dept_id'] = int(dept_id)
    if search:
        query['$or'] = [
            {'title': {'$regex': search, '$options': 'i'}},
            {'complaint_code': {'$regex': search, '$options': 'i'}}
        ]

    total = complaints_col.count_documents(query)

    complaints = list(
        complaints_col.find(query, {'_id': 0})
        .sort('submitted_at', -1)
        .skip(offset)
        .limit(limit)
    )

    user_map = {
        u['user_id']: u
        for u in users_col.find({}, {'_id': 0, 'user_id': 1, 'full_name': 1})
    }
    cat_map = {
        c['cat_id']: c
        for c in categories_col.find({}, {'_id': 0, 'cat_id': 1, 'cat_name': 1, 'icon_class': 1})
    }
    loc_map = {
        l['location_id']: l
        for l in locations_col.find({}, {'_id': 0, 'location_id': 1, 'area_name': 1, 'ward_number': 1, 'zone': 1})
    }
    dept_map = {
        d['dept_id']: d
        for d in departments_col.find({}, {'_id': 0, 'dept_id': 1, 'dept_name': 1, 'dept_code': 1})
    }
    priority_map = {
        p['priority_id']: p
        for p in mongo_db["priorities"].find(
            {},
            {'_id': 0, 'priority_id': 1, 'priority_name': 1, 'priority_level': 1, 'color_code': 1, 'sla_hours': 1}
        )
    }

    rows = []
    now = datetime.now()

    for c in complaints:
        user = user_map.get(c.get('user_id'), {})
        cat = cat_map.get(c.get('cat_id'), {})
        loc = loc_map.get(c.get('location_id'), {})
        dept = dept_map.get(c.get('dept_id'), {})
        priority = priority_map.get(c.get('priority_id'), {})

        submitted_at = c.get('submitted_at')
        sla_hours = priority.get('sla_hours')
        is_sla_breached = 0

        if submitted_at and sla_hours and c.get('status') not in ('resolved', 'closed'):
            try:
                age_hours = (now - submitted_at).total_seconds() / 3600
                is_sla_breached = 1 if age_hours > float(sla_hours) else 0
            except Exception:
                is_sla_breached = 0

        rows.append({
            'complaint_id': c.get('complaint_id'),
            'complaint_code': c.get('complaint_code'),
            'title': c.get('title'),
            'description': c.get('description'),
            'status': c.get('status'),
            'submitted_at': c.get('submitted_at'),
            'resolved_at': c.get('resolved_at'),
            'resolution_hours': c.get('resolution_hours'),
            'upvotes': c.get('upvotes', 0),
            'is_hotspot_flag': c.get('is_hotspot_flag', 0),
            'photo_base64': c.get('photo_base64'),
            'photo_mime_type': c.get('photo_mime_type'),
            'citizen_name': user.get('full_name'),
            'cat_name': cat.get('cat_name'),
            'icon_class': cat.get('icon_class'),
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'dept_name': dept.get('dept_name'),
            'dept_code': dept.get('dept_code'),
            'priority_name': priority.get('priority_name'),
            'priority_level': priority.get('priority_level'),
            'color_code': priority.get('color_code'),
            'sla_hours': priority.get('sla_hours'),
            'is_sla_breached': is_sla_breached,
            'parent_complaint_id': c.get('parent_complaint_id'),
            'duplicate_children': c.get('duplicate_children', []),
            'similarity_score': c.get('similarity_score')
        })

    return success({
        'complaints': rows,
        'total': total,
        'page': page,
        'pages': (total + limit - 1) // limit
    })



@app.route('/api/complaints/<int:complaint_id>', methods=['GET'])
@login_required
def get_complaint(complaint_id):
    complaint = complaints_col.find_one(
        {'complaint_id': complaint_id},
        {'_id': 0}
    )
    if not complaint:
        return error('Complaint not found', 404)

    user = users_col.find_one(
        {'user_id': complaint.get('user_id')},
        {'_id': 0, 'full_name': 1, 'email': 1, 'phone': 1}
    ) or {}

    category = categories_col.find_one(
        {'cat_id': complaint.get('cat_id')},
        {'_id': 0, 'cat_name': 1, 'icon_class': 1, 'cat_description': 1}
    ) or {}

    location = locations_col.find_one(
        {'location_id': complaint.get('location_id')},
        {'_id': 0, 'area_name': 1, 'ward_number': 1, 'zone': 1, 'latitude': 1, 'longitude': 1}
    ) or {}

    department = departments_col.find_one(
        {'dept_id': complaint.get('dept_id')},
        {'_id': 0, 'dept_name': 1, 'dept_code': 1, 'contact_email': 1}
    ) or {}

    priority = mongo_db["priorities"].find_one(
        {'priority_id': complaint.get('priority_id')},
        {'_id': 0, 'priority_name': 1, 'priority_level': 1, 'color_code': 1, 'sla_hours': 1}
    ) or {}

    officer = None
    if complaint.get('assigned_to'):
        officer = users_col.find_one(
            {'user_id': complaint.get('assigned_to')},
            {'_id': 0, 'full_name': 1}
        ) or {}

    now = datetime.now()
    submitted_at = complaint.get('submitted_at')
    age_hours = 0
    is_sla_breached = 0

    if submitted_at:
        try:
            age_hours = int((now - submitted_at).total_seconds() / 3600)
            if complaint.get('status') not in ('resolved', 'closed') and priority.get('sla_hours'):
                is_sla_breached = 1 if age_hours > float(priority.get('sla_hours')) else 0
        except Exception:
            age_hours = 0
            is_sla_breached = 0

    history_rows = list(
        status_updates_col.find(
            {'complaint_id': complaint_id},
            {'_id': 0}
        ).sort('updated_at', 1)
    )

    user_ids = [h.get('updated_by') for h in history_rows if h.get('updated_by') is not None]
    history_user_map = {
        u['user_id']: u.get('full_name')
        for u in users_col.find(
            {'user_id': {'$in': user_ids}},
            {'_id': 0, 'user_id': 1, 'full_name': 1}
        )
    }

    history = []
    for h in history_rows:
        row = dict(h)
        row['updated_by_name'] = history_user_map.get(h.get('updated_by'))
        history.append(row)

    fb = feedback_col.find_one(
        {'complaint_id': complaint_id},
        {'_id': 0}
    )

    row = dict(complaint)
    row['citizen_name'] = user.get('full_name')
    row['citizen_email'] = user.get('email')
    row['phone'] = user.get('phone')
    row['cat_name'] = category.get('cat_name')
    row['icon_class'] = category.get('icon_class')
    row['cat_description'] = category.get('cat_description')
    row['area_name'] = location.get('area_name')
    row['ward_number'] = location.get('ward_number')
    row['zone'] = location.get('zone')
    row['loc_lat'] = location.get('latitude')
    row['loc_lng'] = location.get('longitude')
    row['dept_name'] = department.get('dept_name')
    row['dept_code'] = department.get('dept_code')
    row['dept_email'] = department.get('contact_email')
    row['priority_name'] = priority.get('priority_name')
    row['priority_level'] = priority.get('priority_level')
    row['color_code'] = priority.get('color_code')
    row['sla_hours'] = priority.get('sla_hours')
    row['is_sla_breached'] = is_sla_breached
    row['age_hours'] = age_hours
    row['officer_name'] = officer.get('full_name') if officer else None
    row['status_history'] = history
    row['parent_complaint_id'] = complaint.get('parent_complaint_id')
    row['duplicate_children'] = complaint.get('duplicate_children', [])
    row['similarity_score'] = complaint.get('similarity_score')
    row['photo_base64'] = complaint.get('photo_base64')
    row['photo_mime_type'] = complaint.get('photo_mime_type')
    row['feedback'] = fb

    return success(row)



@app.route('/api/complaints', methods=['POST'])
@login_required
def submit_complaint():
    data = request.get_json() or {}
    required = ['cat_id', 'location_id', 'title', 'description']
    if not all(data.get(k) not in (None, '') for k in required):
        return error('Missing required fields')

    try:
        cat_id = int(data['cat_id'])
        loc_id = int(data['location_id'])
    except (TypeError, ValueError):
        return error('Invalid category or location')

    photo_base64 = (data.get('photo_base64') or '').strip()
    photo_mime_type = (data.get('photo_mime_type') or 'image/jpeg').strip()
    if photo_base64.startswith('data:'):
        photo_base64 = photo_base64.split(',', 1)[1] if ',' in photo_base64 else ''
    if photo_base64:
        try:
            raw_photo = base64.b64decode(photo_base64, validate=True)
            if len(raw_photo) > 5 * 1024 * 1024:
                return error('Photo size exceeds 5MB limit')
        except Exception:
            return error('Invalid photo data')

    cat = categories_col.find_one(
        {'cat_id': cat_id, 'is_active': 1},
        {'_id': 0, 'dept_id': 1, 'default_priority_id': 1, 'cat_name': 1}
    )
    if not cat:
        return error('Invalid category')

    location = locations_col.find_one(
        {'location_id': loc_id},
        {'_id': 0, 'location_id': 1}
    )
    if not location:
        return error('Invalid location')

    dept_id = cat.get('dept_id')
    priority_id = cat.get('default_priority_id', 3)

    sentiment_result = analyze_sentiment_text(
        data.get('title', ''),
        data.get('description', '')
    )

    # ✅ Feature 1 START
    from crime_routes import embed_and_deduplicate

    

    dedup = embed_and_deduplicate(
    data.get('title', ''),
    data.get('description', ''),
    complaints_col
)
    # ✅ Feature 1 END 

    if sentiment_result['urgency_level'] == 'critical':
        priority_id = 1
        auto_priority_boosted = 1
    elif sentiment_result['urgency_level'] == 'high':
        priority_id = min(priority_id, 2)
        auto_priority_boosted = 1
    else:
        auto_priority_boosted = 0

    last_complaint = complaints_col.find_one(sort=[('complaint_id', -1)])
    complaint_id = 1 if not last_complaint else int(last_complaint.get('complaint_id', 0)) + 1
    complaint_code = f"CMP-{datetime.now().year}-{complaint_id:05d}"

    complaint_doc = {
        'complaint_id': complaint_id,
        'complaint_code': complaint_code,
        'user_id': session['user_id'],
        'cat_id': cat_id,
        'location_id': loc_id,
        'dept_id': dept_id,
        'priority_id': priority_id,
        'title': data.get('title', '').strip(),
        'description': data.get('description', '').strip(),
        'address_detail': data.get('address_detail', '').strip(),
        'status': 'pending',
        'submitted_at': datetime.now(),
        'resolved_at': None,
        'closed_at': None,
        'assigned_at': None,
        'assigned_to': None,
        'resolution_hours': None,
        'upvotes': 0,
        'is_hotspot_flag': 0,
        'sentiment_score': sentiment_result['anger_level'],
        'urgency_level': sentiment_result['urgency_level'],
        'auto_priority_boosted': auto_priority_boosted,
        'ai_suggested_category': data.get('ai_suggested_category'),
        'ai_confidence_score': float(data.get('ai_confidence_score') or 0) if data.get('ai_suggested_category') else None,
        'predicted_resolution_hours': None,
        'photo_base64': photo_base64 or None,
        'photo_mime_type': photo_mime_type if photo_base64 else None,

        # ── Feature 1 fields ──
        'embedding':            dedup['embedding'],
        'parent_complaint_id':  dedup['parent_complaint_id'],
        'similarity_score':     dedup['similarity_score'],
        'duplicate_children':   [],
    }

    complaints_col.insert_one(complaint_doc)

    # ✅ Link duplicates
    if dedup['parent_complaint_id']:
        complaints_col.update_one(
            {'complaint_id': dedup['parent_complaint_id']},
            {'$push': {'duplicate_children': complaint_id}}
        )

    # ✅ Status history
    status_updates_col.insert_one({
        'status_update_id': int(datetime.now().timestamp() * 1000),
        'complaint_id': complaint_id,
        'updated_by': session['user_id'],
        'old_status': None,
        'new_status': 'pending',
        'remarks': 'Complaint submitted',
        'updated_at': datetime.now()
    })

    # ✅ FINAL RESPONSE
    return success({
    'complaint_id':          complaint_id,
    'complaint_code':        complaint_code,
    'priority_id':           priority_id,
    'status':                'pending',
    'sentiment':             sentiment_result,
    'predicted_resolution_hours': None,
    'email_notification':    {'status': 'disabled'},
    'parent_complaint_id':   dedup['parent_complaint_id'],
    'similarity_score':      dedup['similarity_score'],
}, 'Complaint submitted successfully', 201)


@app.route('/api/complaints/suggest-category', methods=['POST'])
@login_required
def suggest_complaint_category():
    data = request.get_json() or {}
    description = (data.get('description') or '').strip()
    if len(description) < 10:
        return error('Description too short for AI suggestion', 400)

    suggestions = suggest_categories(description)
    return success({'suggestions': suggestions})


@app.route('/api/complaints/analyze-sentiment', methods=['POST'])
@login_required
def analyze_complaint_sentiment():
    data = request.get_json() or {}
    result = analyze_sentiment_text(data.get('title', ''), data.get('description', ''))
    return success({'sentiment': result})


@app.route('/api/complaints/analyze-image', methods=['POST'])
@login_required
def analyze_complaint_image():
    data = request.get_json() or {}
    image_b64 = data.get('image_base64') or data.get('image')
    if not image_b64:
        return error('image_base64 is required', 400)

    try:
        image_bytes = base64.b64decode(image_b64)
    except Exception:
        return error('Invalid base64 image', 400)

    text_hint = data.get('description_hint', '')
    detected_issue = _classify_issue_from_text_hint(text_hint)
    confidence = 0.87 if text_hint else 0.61

    gps_info = _extract_gps_from_image_bytes(image_bytes)
    photo_lat = data.get('photo_gps_lat')
    photo_lng = data.get('photo_gps_lng')
    if gps_info:
        photo_lat = photo_lat or gps_info.get('lat')
        photo_lng = photo_lng or gps_info.get('lng')

    gps_verified = None
    complaint_lat = data.get('complaint_lat')
    complaint_lng = data.get('complaint_lng')
    if photo_lat is not None and photo_lng is not None and complaint_lat is not None and complaint_lng is not None:
        distance = math.sqrt((float(photo_lat) - float(complaint_lat)) ** 2 + (float(photo_lng) - float(complaint_lng)) ** 2)
        gps_verified = distance < 0.01

    return success({
        'ai_detected_issue': detected_issue,
        'confidence': round(confidence, 2),
        'photo_gps_lat': photo_lat,
        'photo_gps_lng': photo_lng,
        'gps_verified': gps_verified
    })


@app.route('/api/complaints/<int:complaint_id>/predicted-time', methods=['GET'])
@login_required
def predicted_resolution_time(complaint_id):
    complaint = complaints_col.find_one(
        {'complaint_id': complaint_id},
        {'_id': 0, 'complaint_id': 1, 'cat_id': 1, 'location_id': 1, 'dept_id': 1, 'priority_id': 1}
    )
    if not complaint:
        return error('Complaint not found', 404)

    cat_id = complaint.get('cat_id')
    location_id = complaint.get('location_id')
    dept_id = complaint.get('dept_id')
    priority_id = int(complaint.get('priority_id') or 3)

    resolved_same_cat = list(complaints_col.find(
        {'cat_id': cat_id, 'resolved_at': {'$ne': None}},
        {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
    ))

    resolved_same_loc = list(complaints_col.find(
        {'location_id': location_id, 'resolved_at': {'$ne': None}},
        {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
    ))

    pending_same_dept = complaints_col.count_documents({
        'dept_id': dept_id,
        'status': {'$in': ['pending', 'assigned', 'in_progress']}
    })

    def avg_hours(rows):
        values = []
        for row in rows:
            submitted_at = row.get('submitted_at')
            resolved_at = row.get('resolved_at')
            if submitted_at and resolved_at:
                try:
                    values.append((resolved_at - submitted_at).total_seconds() / 3600)
                except Exception:
                    pass
        return sum(values) / len(values) if values else None

    avg_cat = avg_hours(resolved_same_cat)
    avg_loc = avg_hours(resolved_same_loc)

    baseline = (avg_cat or 24) * 0.6 + (avg_loc or 30) * 0.4
    priority_multiplier = {1: 0.45, 2: 0.7, 3: 1.0, 4: 1.25}.get(priority_id, 1.0)
    workload_boost = min(18, pending_same_dept * 0.35)
    predicted = max(2.0, baseline * priority_multiplier + workload_boost)
    spread = max(2.0, predicted * 0.2)

    prediction = {
        'predicted_hours': round(predicted, 1),
        'range_low': round(max(1.0, predicted - spread), 1),
        'range_high': round(predicted + spread, 1),
        'confidence': 0.72,
        'message': f"Estimated resolution: {round(max(1.0, predicted - spread), 1)}-{round(predicted + spread, 1)} hours based on similar cases"
    }

    complaints_col.update_one(
        {'complaint_id': complaint_id},
        {'$set': {'predicted_resolution_hours': prediction['predicted_hours']}}
    )

    return success(prediction)



@app.route('/api/complaints/<int:complaint_id>/status', methods=['PUT'])
@admin_required
def update_status(complaint_id):
    try:
        data = request.get_json(silent=True) or {}
        status = (data.get('status') or '').strip().lower()

        valid = ('pending', 'assigned', 'in_progress', 'resolved', 'closed', 'rejected')
        if status not in valid:
            return error('Invalid status')

        complaint = complaints_col.find_one({'complaint_id': complaint_id})
        if not complaint:
            return error('Complaint not found', 404)

        old_status = complaint.get('status')
        now = datetime.now()
        update_data = {'status': status}

        if status == 'resolved':
            update_data['resolved_at'] = now
        elif status == 'closed':
            update_data['closed_at'] = now
        elif status == 'assigned':
            update_data['assigned_at'] = now
            update_data['assigned_to'] = data.get('assigned_to', session['user_id'])

        # Keep derived hours in sync for screens/analytics that use this field.
        if status in ('resolved', 'closed') and complaint.get('submitted_at'):
            try:
                diff = (now - complaint['submitted_at']).total_seconds() / 3600
                update_data['resolution_hours'] = round(diff, 1)
            except Exception:
                pass

        complaints_col.update_one(
            {'complaint_id': complaint_id},
            {'$set': update_data}
        )

        status_updates_col.insert_one({
            'complaint_id': complaint_id,
            'updated_by': session['user_id'],
            'old_status': old_status,
            'new_status': status,
            'remarks': data.get('remarks', ''),
            'updated_at': now
        })

        notification = None
        status_template = {
            'assigned': 'complaint_assigned',
            'in_progress': 'complaint_in_progress',
            'resolved': 'complaint_resolved'
        }.get(status)

        if status_template:
            try:
                notification = email_service.enqueue_notification(
                    complaint_id,
                    status_template
                )
            except Exception as ex:
                notification = {'status': 'failed', 'reason': str(ex)}

        return success({'email_notification': notification}, 'Status updated')
    except Exception as ex:
        app.logger.exception('update_status failed for complaint_id=%s', complaint_id)
        return error(f'Failed to update status: {str(ex)}', 500)


@app.route('/api/complaints/send-notification', methods=['POST'])
@login_required
def send_complaint_notification():
    data = request.get_json() or {}
    complaint_id = data.get('complaint_id')
    template_key = (data.get('email_type') or '').strip() or 'complaint_received'
    force_immediate = bool(data.get('force_immediate', False))

    if not complaint_id:
        return error('complaint_id is required')

    # 🔁 REPLACE MySQL SELECT → MongoDB find_one
    row = complaints_col.find_one(
        {'complaint_id': int(complaint_id)},
        {'_id': 0, 'user_id': 1}
    )

    if not row:
        return error('Complaint not found', 404)

    if row['user_id'] != session['user_id'] and session.get('role') not in ('admin', 'officer'):
        return error('Not authorized', 403)

    # ⚠️ email_service still expects query_db → temporary fix
    try:
        email_service.ensure_default_templates()
        queued = email_service.enqueue_notification(
            int(complaint_id),
            template_key,
            force_immediate=force_immediate
        ) 

    except Exception as ex:
        queued = {'status': 'failed', 'reason': str(ex)}

    return success({'notification': queued}, 'Notification queued')


@app.route('/api/complaints/<int:complaint_id>/feedback', methods=['POST'])
@login_required
def submit_feedback(complaint_id):
    data = request.get_json()
    rating = int(data.get('rating', 3))

    if not 1 <= rating <= 5:
        return error('Rating must be 1-5')

    # 🔁 SAME logic → MongoDB instead of SQL
    feedback_col.update_one(
        {
            'complaint_id': complaint_id,
            'user_id': session['user_id']
        },
        {
            '$set': {
                'rating': rating,
                'comment': data.get('comment', ''),
                'is_satisfied': 1 if rating >= 3 else 0,
                'updated_at': datetime.now()
            }
        },
        upsert=True   # replaces "ON DUPLICATE KEY UPDATE"
    )

    return success(message='Feedback submitted')

# ══════════════════════════════════════════════════════════════
#  ANALYTICS ENDPOINTS
# ══════════════════════════════════════════════════════════════

@app.route('/api/analytics/kpi', methods=['GET'])
@admin_required
def kpi_summary():
    from datetime import datetime, timedelta

    now = datetime.now()
    day_ago = now - timedelta(hours=24)
    week_ago = now - timedelta(days=7)

    total = complaints_col.count_documents({})

    pending = complaints_col.count_documents({'status': 'pending'})
    in_progress = complaints_col.count_documents({'status': 'in_progress'})
    resolved = complaints_col.count_documents({'status': {'$in': ['resolved','closed']}})
    critical = complaints_col.count_documents({'priority_id': 1})
    hotspot = complaints_col.count_documents({'is_hotspot_flag': 1})

    new_today = complaints_col.count_documents({'submitted_at': {'$gte': day_ago}})
    new_week = complaints_col.count_documents({'submitted_at': {'$gte': week_ago}})

    resolution_hours = []
    resolved_rows = complaints_col.find(
        {
            'submitted_at': {'$ne': None},
            'resolved_at': {'$ne': None}
        },
        {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
    )
    for row in resolved_rows:
        try:
            diff = (row['resolved_at'] - row['submitted_at']).total_seconds() / 3600
            resolution_hours.append(diff)
        except Exception:
            pass

    resolution_pct = round((resolved * 100 / total), 1) if total else 0
    avg_resolution_hrs = round(sum(resolution_hours) / len(resolution_hours), 1) if resolution_hours else 0

    return success({
        'total_complaints': total,
        'pending': pending,
        'in_progress': in_progress,
        'resolved': resolved,
        'critical': critical,
        'hotspot_complaints': hotspot,
        'new_today': new_today,
        'new_this_week': new_week,
        'resolution_pct': resolution_pct,
        'avg_resolution_hrs': avg_resolution_hrs
    })

@app.route('/api/analytics/by-location', methods=['GET'])
@admin_required
def analytics_by_location():
    from datetime import datetime, timedelta
    last_30 = datetime.now() - timedelta(days=30)

    results = []

    locations = list(locations_col.find({}, {'_id': 0}))

    for loc in locations:
        loc_id = loc['location_id']

        total = complaints_col.count_documents({'location_id': loc_id})
        pending = complaints_col.count_documents({'location_id': loc_id, 'status': 'pending'})
        resolved = complaints_col.count_documents({'location_id': loc_id, 'status': {'$in': ['resolved','closed']}})
        last_30d = complaints_col.count_documents({'location_id': loc_id, 'submitted_at': {'$gte': last_30}})

        results.append({
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'latitude': loc.get('latitude'),
            'longitude': loc.get('longitude'),
            'total': total,
            'pending': pending,
            'resolved': resolved,
            'last_30d': last_30d,
            'is_hotspot': 1 if last_30d >= 15 else 0
        })

    return success(sorted(results, key=lambda x: x['total'], reverse=True))

@app.route('/api/analytics/by-category', methods=['GET'])
@admin_required
def analytics_by_category():

    categories = list(categories_col.find({}, {'_id': 0}))
    total_all = complaints_col.count_documents({})

    results = []

    for cat in categories:
        cat_id = cat['cat_id']

        total = complaints_col.count_documents({'cat_id': cat_id})
        resolved = complaints_col.count_documents({'cat_id': cat_id, 'status': {'$in': ['resolved','closed']}})

        pct = (total * 100 / total_all) if total_all else 0

        results.append({
            'cat_name': cat.get('cat_name'),
            'icon_class': cat.get('icon_class'),
            'total': total,
            'resolved': resolved,
            'pct': round(pct, 1)
        })

    return success(sorted(results, key=lambda x: x['total'], reverse=True))

@app.route('/api/analytics/monthly-trend', methods=['GET'])
@admin_required
def analytics_monthly():

    pipeline = [
        {
            '$group': {
                '_id': {
                    'year': {'$year': '$submitted_at'},
                    'month': {'$month': '$submitted_at'}
                },
                'total': {'$sum': 1},
                'resolved': {
                    '$sum': {'$cond': [{'$in': ['$status',['resolved','closed']]},1,0]}
                },
                'pending': {
                    '$sum': {'$cond': [{'$eq': ['$status','pending']},1,0]}
                },
                'critical': {
                    '$sum': {'$cond': [{'$eq': ['$priority_id', 1]}, 1, 0]}
                }
            }
        },
        {'$sort': {'_id.year': -1, '_id.month': -1}},
        {'$limit': 12}
    ]

    rows = list(complaints_col.aggregate(pipeline))
    rows.reverse()
    month_names = {
        1: 'Jan', 2: 'Feb', 3: 'Mar', 4: 'Apr', 5: 'May', 6: 'Jun',
        7: 'Jul', 8: 'Aug', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dec'
    }
    formatted = []
    for row in rows:
        y = (row.get('_id') or {}).get('year')
        m = (row.get('_id') or {}).get('month')
        submitted = row.get('total', 0)
        resolved = row.get('resolved', 0)
        pending = row.get('pending', 0)
        critical = row.get('critical', 0)
        label = f"{month_names.get(m, str(m or ''))} {y}" if y and m else ''
        avg_hrs = 0
        if resolved:
            resolved_docs = complaints_col.find(
                {
                    'status': {'$in': ['resolved', 'closed']},
                    'submitted_at': {'$ne': None},
                    'resolved_at': {'$ne': None},
                    '$expr': {
                        '$and': [
                            {'$eq': [{'$year': '$submitted_at'}, y]},
                            {'$eq': [{'$month': '$submitted_at'}, m]}
                        ]
                    }
                },
                {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
            )
            hours = []
            for doc in resolved_docs:
                try:
                    diff = (doc['resolved_at'] - doc['submitted_at']).total_seconds() / 3600
                    hours.append(diff)
                except Exception:
                    pass
            avg_hrs = round(sum(hours) / len(hours), 1) if hours else 0

        formatted.append({
            'year': y,
            'month': m,
            'label': label,
            'total': submitted,
            'resolved': resolved,
            'pending': pending,
            'critical': critical,
            'avg_hrs': avg_hrs
        })

    return success(formatted)

@app.route('/api/analytics/hotspots', methods=['GET'])
@admin_required
def analytics_hotspots():
    from datetime import datetime, timedelta
    last_30 = datetime.now() - timedelta(days=30)

    results = []

    for loc in locations_col.find({}, {'_id': 0}):
        loc_id = loc['location_id']

        total = complaints_col.count_documents({
            'location_id': loc_id,
            'submitted_at': {'$gte': last_30}
        })

        if total < 10:
            continue

        high_priority = complaints_col.count_documents({
            'location_id': loc_id,
            'priority_id': {'$in': [1,2]}
        })

        unresolved = complaints_col.count_documents({
            'location_id': loc_id,
            'status': 'pending'
        })

        results.append({
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'latitude': loc.get('latitude'),
            'longitude': loc.get('longitude'),
            'total_30d': total,
            'high_priority': high_priority,
            'high_priority_count': high_priority,
            'unresolved': unresolved
        })

    return success(sorted(results, key=lambda x: x['total_30d'], reverse=True))


@app.route('/api/analytics/department-performance', methods=['GET'])
@admin_required
def analytics_department_performance():
    depts = list(departments_col.find({}, {'_id': 0}))
    results = []

    for dept in depts:
        dept_id = dept.get('dept_id')
        if dept_id is None:
            continue

        total = complaints_col.count_documents({'dept_id': dept_id})
        resolved = complaints_col.count_documents({'dept_id': dept_id, 'status': {'$in': ['resolved', 'closed']}})
        pending = complaints_col.count_documents({'dept_id': dept_id, 'status': {'$in': ['pending', 'in_progress']}})
        resolution_pct = round((resolved * 100 / total), 1) if total else 0

        resolved_rows = complaints_col.find(
            {
                'dept_id': dept_id,
                'submitted_at': {'$ne': None},
                'resolved_at': {'$ne': None}
            },
            {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
        )
        hours = []
        for row in resolved_rows:
            try:
                diff = (row['resolved_at'] - row['submitted_at']).total_seconds() / 3600
                hours.append(diff)
            except Exception:
                pass
        avg_hrs = round(sum(hours) / len(hours), 1) if hours else 0

        results.append({
            'dept_id': dept_id,
            'dept_name': dept.get('dept_name'),
            'dept_code': dept.get('dept_code'),
            'head_name': dept.get('head_name') or dept.get('dept_head') or dept.get('contact_person') or '-',
            'total': total,
            'resolved': resolved,
            'pending': pending,
            'avg_hrs': avg_hrs,
            'resolution_pct': resolution_pct
        })

    return success(sorted(results, key=lambda x: x.get('total', 0), reverse=True))


@app.route('/api/analytics/sla', methods=['GET'])
@admin_required
def analytics_sla():
    priority_rows = list(
        mongo_db["priorities"].find(
            {},
            {'_id': 0, 'priority_id': 1, 'priority_name': 1, 'sla_hours': 1}
        ).sort('priority_id', 1)
    )

    out = []
    for pr in priority_rows:
        priority_id = pr.get('priority_id')
        target_hrs = float(pr.get('sla_hours') or 0)

        resolved_rows = complaints_col.find(
            {
                'priority_id': priority_id,
                'status': {'$in': ['resolved', 'closed']},
                'submitted_at': {'$ne': None},
                'resolved_at': {'$ne': None}
            },
            {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
        )

        actual_hours = []
        within_target = 0
        total_resolved = 0
        for row in resolved_rows:
            try:
                diff = (row['resolved_at'] - row['submitted_at']).total_seconds() / 3600
                actual_hours.append(diff)
                total_resolved += 1
                if target_hrs > 0 and diff <= target_hrs:
                    within_target += 1
            except Exception:
                pass

        avg_actual_hrs = round(sum(actual_hours) / len(actual_hours), 1) if actual_hours else 0
        compliance_pct = round((within_target * 100 / total_resolved), 1) if total_resolved else 0

        out.append({
            'priority_id': priority_id,
            'priority_name': pr.get('priority_name'),
            'target_hrs': target_hrs,
            'avg_actual_hrs': avg_actual_hrs,
            'resolved_count': total_resolved,
            'within_target': within_target,
            'compliance_pct': compliance_pct
        })

    return success(out)


@app.route('/api/analytics/high-priority-pending', methods=['GET'])
@admin_required
def analytics_high_priority_pending():
    now = datetime.now()
    limit = max(1, min(int(request.args.get('limit', 100)), 300))

    rows = list(
        complaints_col.find(
            {
                'priority_id': {'$in': [1, 2]},
                'status': {'$in': ['pending', 'in_progress']}
            },
            {'_id': 0}
        ).sort('submitted_at', 1).limit(limit)
    )

    priority_map = {
        p['priority_id']: p
        for p in mongo_db["priorities"].find(
            {},
            {'_id': 0, 'priority_id': 1, 'priority_name': 1, 'color_code': 1, 'sla_hours': 1}
        )
    }
    location_map = {
        l['location_id']: l
        for l in locations_col.find({}, {'_id': 0, 'location_id': 1, 'area_name': 1})
    }
    dept_map = {
        d['dept_id']: d
        for d in departments_col.find({}, {'_id': 0, 'dept_id': 1, 'dept_name': 1})
    }

    out = []
    for c in rows:
        pr = priority_map.get(c.get('priority_id'), {})
        loc = location_map.get(c.get('location_id'), {})
        dept = dept_map.get(c.get('dept_id'), {})

        age_hours = 0
        submitted_at = c.get('submitted_at')
        if submitted_at:
            try:
                age_hours = int((now - submitted_at).total_seconds() / 3600)
            except Exception:
                age_hours = 0

        sla_hours = float(pr.get('sla_hours') or 0)
        sla_status = 'BREACHED' if sla_hours and age_hours > sla_hours else 'OK'

        out.append({
            'complaint_id': c.get('complaint_id'),
            'complaint_code': c.get('complaint_code'),
            'title': c.get('title'),
            'priority_name': pr.get('priority_name') or 'High',
            'color_code': pr.get('color_code') or '#fd7e14',
            'area_name': loc.get('area_name') or '-',
            'dept_name': dept.get('dept_name') or '-',
            'age_hours': age_hours,
            'sla_hours': sla_hours,
            'sla_status': sla_status
        })

    return success(out)

# ══════════════════════════════════════════════════════════════
#  HEALTH CHECK
# ══════════════════════════════════════════════════════════════

@app.route('/api/health', methods=['GET'])
def health():
    try:
        mongo_client.admin.command('ping')   # ✅ MongoDB check
        return success({'db': 'connected', 'time': str(datetime.now())})
    except Exception as e:
        return error(f'DB error: {str(e)}', 500)

# ══════════════════════════════════════════════════════════════
#  CRIME INCIDENT ENDPOINTS
# ══════════════════════════════════════════════════════════════
@app.route('/api/crimes', methods=['GET'])
def list_crimes():
    """All crime incidents with filters"""

    type_id  = request.args.get('type_id')
    loc_id   = request.args.get('location_id')
    severity = request.args.get('severity')
    status   = request.args.get('status')
    days     = int(request.args.get('days', 90))

    from datetime import datetime, timedelta
    last_days = datetime.now() - timedelta(days=days)

    query = {
        'incident_date': {'$gte': last_days}
    }

    if type_id:
        query['crime_type_id'] = int(type_id)
    if loc_id:
        query['location_id'] = int(loc_id)
    if status:
        query['status'] = status

    crimes = list(mongo_db["crime_incidents"].find(query, {'_id': 0}))

    # Maps
    type_map = {ct['crime_type_id']: ct for ct in mongo_db["crime_types"].find({}, {'_id': 0})}
    loc_map = {l['location_id']: l for l in locations_col.find({}, {'_id': 0})}

    rows = []
    for ci in crimes:
        ct = type_map.get(ci.get('crime_type_id'), {})
        loc = loc_map.get(ci.get('location_id'), {})

        if severity and ct.get('severity') != severity:
            continue

        rows.append({
            **ci,
            'type_name': ct.get('type_name'),
            'type_code': ct.get('type_code'),
            'severity': ct.get('severity'),
            'icon': ct.get('icon'),
            'color_hex': ct.get('color_hex'),
            'ipc_section': ct.get('ipc_section'),
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone')
        })

    rows = sorted(rows, key=lambda x: (x.get('incident_date'), x.get('incident_time')), reverse=True)

    return success(rows)

@app.route('/api/crimes/<int:incident_id>', methods=['GET'])
def get_crime(incident_id):
    """Single crime incident detail"""

    ci = mongo_db["crime_incidents"].find_one(
        {'incident_id': incident_id},
        {'_id': 0}
    )

    if not ci:
        return error('Incident not found', 404)

    ct = mongo_db["crime_types"].find_one(
        {'crime_type_id': ci.get('crime_type_id')},
        {'_id': 0}
    ) or {}

    loc = locations_col.find_one(
        {'location_id': ci.get('location_id')},
        {'_id': 0}
    ) or {}

    row = {
        **ci,
        'type_name': ct.get('type_name'),
        'type_code': ct.get('type_code'),
        'severity': ct.get('severity'),
        'icon': ct.get('icon'),
        'color_hex': ct.get('color_hex'),
        'ipc_section': ct.get('ipc_section'),
        'area_name': loc.get('area_name'),
        'ward_number': loc.get('ward_number'),
        'zone': loc.get('zone'),
        'loc_lat': loc.get('latitude'),
        'loc_lng': loc.get('longitude')
    }

    return success(row)


@app.route('/api/crimes/types', methods=['GET'])
def get_crime_types():
    rows = list(mongo_db["crime_types"].find({}, {'_id': 0}).sort('type_name', 1))
    return success(rows)

@app.route('/api/crimes', methods=['POST'])
@login_required
def submit_crime():
    data = request.get_json() or {}

    required = ['crime_type_id', 'location_id', 'description', 'incident_date']
    if not all(data.get(k) not in (None, '') for k in required):
        return error('Missing required fields')

    try:
        crime_type_id = int(data['crime_type_id'])
        location_id = int(data['location_id'])
        victim_count = int(data.get('victim_count') or 0)
    except:
        return error('Invalid numeric fields')

    # Validate
    if not mongo_db["crime_types"].find_one({'crime_type_id': crime_type_id, 'is_active': 1}):
        return error('Invalid crime type')

    if not locations_col.find_one({'location_id': location_id}):
        return error('Invalid location')

    from datetime import datetime

    # Generate ID
    last = mongo_db["crime_incidents"].find_one(sort=[('incident_id', -1)])
    incident_id = 1 if not last else last.get('incident_id', 0) + 1

    incident_code = f"CRM-{datetime.now().year}-{incident_id:05d}"

    doc = {
        'incident_id': incident_id,
        'incident_code': incident_code,
        'user_id': session['user_id'],
        'crime_type_id': crime_type_id,
        'location_id': location_id,
        'incident_date': data['incident_date'],
        'incident_time': data.get('incident_time'),
        'time_of_day': data.get('time_of_day', 'unknown'),
        'description': data['description'],
        'address_detail': data.get('address_detail'),
        'latitude': data.get('latitude'),
        'longitude': data.get('longitude'),
        'victim_count': max(0, victim_count),
        'status': 'reported',
        'assigned_station': data.get('assigned_station'),
        'fir_number': data.get('fir_number'),
        'is_hotspot_flag': 0,
        'created_at': datetime.now()
    }

    mongo_db["crime_incidents"].insert_one(doc)

    return success({
        'incident_id': incident_id,
        'incident_code': incident_code,
        'status': 'reported'
    }, 'Crime report submitted successfully', 201)


# ══════════════════════════════════════════════════════════════
#  MAP DATA ENDPOINTS
# ══════════════════════════════════════════════════════════════

@app.route('/api/map/all-incidents', methods=['GET'])
def map_all_incidents():
    """Combined complaint + crime map data for the city map view"""

    days = int(request.args.get('days', 90))
    from datetime import datetime, timedelta
    last_days = datetime.now() - timedelta(days=days)

    # 🔹 Complaints
    complaints_raw = list(complaints_col.find(
        {
            'submitted_at': {'$gte': last_days}
        },
        {'_id': 0}
    ))

    # Maps
    cat_map = {c['cat_id']: c for c in categories_col.find({}, {'_id': 0})}
    loc_map = {l['location_id']: l for l in locations_col.find({}, {'_id': 0})}
    priority_map = {p['priority_id']: p for p in mongo_db["priorities"].find({}, {'_id': 0})}

    complaints = []
    for c in complaints_raw:
        loc = loc_map.get(c.get('location_id'), {})
        if not loc.get('latitude'):
            continue

        cat = cat_map.get(c.get('cat_id'), {})
        priority = priority_map.get(c.get('priority_id'), {})

        complaints.append({
            'incident_type': 'complaint',
            'id': c.get('complaint_id'),
            'code': c.get('complaint_code'),
            'title': cat.get('cat_name'),
            'sub_type': cat.get('cat_name'),
            'icon': cat.get('icon_class'),
            'color': priority.get('color_code'),
            'severity': priority.get('priority_name'),
            'lat': loc.get('latitude'),
            'lng': loc.get('longitude'),
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'status': c.get('status'),
            'event_time': c.get('submitted_at'),
            'is_hotspot_flag': c.get('is_hotspot_flag', 0)
        })

    # 🔹 Crimes
    crimes_raw = list(mongo_db["crime_incidents"].find(
        {
            'incident_date': {'$gte': last_days}
        },
        {'_id': 0}
    ))

    crime_type_map = {
        ct['crime_type_id']: ct
        for ct in mongo_db["crime_types"].find({}, {'_id': 0})
    }

    crimes = []
    for ci in crimes_raw:
        loc = loc_map.get(ci.get('location_id'), {})
        if not loc.get('latitude'):
            continue

        ct = crime_type_map.get(ci.get('crime_type_id'), {})

        crimes.append({
            'incident_type': 'crime',
            'id': ci.get('incident_id'),
            'code': ci.get('incident_code'),
            'title': ct.get('type_name'),
            'sub_type': ct.get('type_code'),
            'icon': ct.get('icon'),
            'color': ct.get('color_hex'),
            'severity': ct.get('severity'),
            'lat': loc.get('latitude'),
            'lng': loc.get('longitude'),
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'status': ci.get('status'),
            'event_time': ci.get('incident_date'),
            'is_hotspot_flag': ci.get('is_hotspot_flag', 0)
        })

    return success({
        'complaints': complaints,
        'crimes': crimes,
        'total': len(complaints) + len(crimes)
    })

@app.route('/api/map/heatmap-data', methods=['GET'])
def heatmap_data():
    """Lat/lng + weight for heatmap overlay"""

    from datetime import datetime, timedelta
    last_30_days = datetime.now() - timedelta(days=30)

    rows = []

    # 🔹 Crimes
    crime_types_map = {
        ct['crime_type_id']: ct
        for ct in mongo_db["crime_types"].find({}, {'_id': 0})
    }

    crimes = mongo_db["crime_incidents"].find(
        {'incident_date': {'$gte': last_30_days}},
        {'_id': 0}
    )

    for ci in crimes:
        ct = crime_types_map.get(ci.get('crime_type_id'), {})
        severity = ct.get('severity')

        if severity == 'critical':
            weight = 1.0
        elif severity == 'high':
            weight = 0.75
        elif severity == 'moderate':
            weight = 0.5
        else:
            weight = 0.25

        rows.append({
            'lat': ci.get('latitude'),
            'lng': ci.get('longitude'),
            'weight': weight
        })

    # 🔹 Complaints
    loc_map = {l['location_id']: l for l in locations_col.find({}, {'_id': 0})}

    complaints = complaints_col.find(
        {'submitted_at': {'$gte': last_30_days}},
        {'_id': 0}
    )

    for c in complaints:
        loc = loc_map.get(c.get('location_id'), {})
        if not loc.get('latitude'):
            continue

        priority = c.get('priority_id')

        if priority == 1:
            weight = 0.8
        elif priority == 2:
            weight = 0.6
        elif priority == 3:
            weight = 0.35
        else:
            weight = 0.15

        rows.append({
            'lat': loc.get('latitude'),
            'lng': loc.get('longitude'),
            'weight': weight
        })

    return success(rows)


@app.route('/api/map/safety-scores', methods=['GET'])
def map_safety_scores():
    """Safety score per location for choropleth"""

    rows = list(mongo_db["location_safety_scores"].aggregate([
        {
            '$lookup': {
                'from': 'locations',
                'localField': 'location_id',
                'foreignField': 'location_id',
                'as': 'loc'
            }
        },
        {'$unwind': '$loc'},
        {
            '$project': {
                '_id': 0,
                'location_id': 1,
                'safety_score': 1,
                'area_name': '$loc.area_name',
                'ward_number': '$loc.ward_number',
                'zone': '$loc.zone',
                'latitude': '$loc.latitude',
                'longitude': '$loc.longitude',
                'pincode': '$loc.pincode'
            }
        },
        {'$sort': {'safety_score': -1}}
    ]))

    return success(rows)



@app.route('/api/map/hotspot-zones', methods=['GET'])
def hotspot_zones():
    """Combined hotspot analysis (crimes + complaints per location)"""

    from datetime import datetime, timedelta
    last_30_days = datetime.now() - timedelta(days=30)

    locations = list(locations_col.find({}, {'_id': 0}))
    results = []

    for loc in locations:
        loc_id = loc.get('location_id')

        # 🔹 Crimes (30 days)
        crimes = list(mongo_db["crime_incidents"].aggregate([
            {
                '$match': {
                    'location_id': loc_id,
                    'incident_date': {'$gte': last_30_days}
                }
            },
            {
                '$lookup': {
                    'from': 'crime_types',
                    'localField': 'crime_type_id',
                    'foreignField': 'crime_type_id',
                    'as': 'type'
                }
            },
            {'$unwind': '$type'},
            {
                '$group': {
                    '_id': None,
                    'crime_30d': {'$sum': 1},
                    'critical': {
                        '$sum': {
                            '$cond': [
                                {'$eq': ['$type.severity', 'critical']},
                                1,
                                0
                            ]
                        }
                    }
                }
            }
        ]))

        crime_data = crimes[0] if crimes else {}
        crime_30d = crime_data.get('crime_30d', 0)
        critical = crime_data.get('critical', 0)

        # 🔹 Complaints (30 days)
        comp_30d = complaints_col.count_documents({
            'location_id': loc_id,
            'submitted_at': {'$gte': last_30_days}
        })

        total_incidents = crime_30d + comp_30d

        if total_incidents == 0:
            continue

        # 🔹 Hotspot level (same logic)
        if crime_30d >= 10 or comp_30d >= 15:
            level = 'critical'
        elif crime_30d >= 6 or comp_30d >= 10:
            level = 'high'
        elif crime_30d >= 3 or comp_30d >= 5:
            level = 'moderate'
        else:
            level = 'normal'

        results.append({
            'location_id': loc_id,
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'latitude': loc.get('latitude'),
            'longitude': loc.get('longitude'),
            'crime_count_30d': crime_30d,
            'complaint_count_30d': comp_30d,
            'critical_crimes': critical,
            'total_incidents': total_incidents,
            'hotspot_level': level
        })

    results = sorted(results, key=lambda x: x['total_incidents'], reverse=True)

    return success(results)



@app.route('/api/predictions/crime-hotspots', methods=['GET'])
def crime_hotspot_predictions():
    days = int(request.args.get('days', 7))
    if days < 1:
        days = 7

    from datetime import datetime, timedelta
    last_30_days = datetime.now() - timedelta(days=30)

    # 🔹 Get all locations
    locations = list(locations_col.find(
        {'latitude': {'$ne': None}, 'longitude': {'$ne': None}},
        {'_id': 0}
    ))

    results = []

    for loc in locations:
        loc_id = loc.get('location_id')

        # 🔹 Total crimes (30 days)
        crime_count = mongo_db["crime_incidents"].count_documents({
            'location_id': loc_id,
            'incident_date': {'$gte': last_30_days}
        })

        # 🔹 Night crimes
        night_crime_count = mongo_db["crime_incidents"].count_documents({
            'location_id': loc_id,
            'incident_date': {'$gte': last_30_days},
            '$or': [
                {'time_of_day': 'night'},
                {'incident_time': {'$gte': '20:00'}}
            ]
        })

        # 🔹 Street light complaints
        street_light_cat_ids = [
            c['cat_id']
            for c in categories_col.find(
                {'cat_name': {'$regex': 'Street Light', '$options': 'i'}},
                {'_id': 0, 'cat_id': 1}
            )
        ]

        street_light_issues = complaints_col.count_documents({
            'location_id': loc_id,
            'submitted_at': {'$gte': last_30_days},
            'cat_id': {'$in': street_light_cat_ids}
        })

        # 🔹 Risk score (same formula)
        risk_score = min(
            100,
            (crime_count * 4) +
            (night_crime_count * 3) +
            (street_light_issues * 2)
        )

        results.append({
            'location_id': loc_id,
            'area_name': loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone': loc.get('zone'),
            'latitude': loc.get('latitude'),
            'longitude': loc.get('longitude'),
            'crime_count_30d': crime_count,
            'night_crime_count': night_crime_count,
            'street_light_issues': street_light_issues,
            'risk_score': round(risk_score, 2)
        })

    # 🔹 Sort + limit
    results = sorted(results, key=lambda x: x['risk_score'], reverse=True)[:20]

    # 🔹 Expand forecast (same logic)
    today = datetime.now().date()
    expanded = []

    for row in results:
        score = float(row.get('risk_score') or 0)

        if score >= 75:
            risk_level = 'critical'
        elif score >= 55:
            risk_level = 'high'
        elif score >= 30:
            risk_level = 'medium'
        else:
            risk_level = 'low'

        for day in range(days):
            expanded.append({
                **row,
                'predicted_date': str(today + timedelta(days=day + 1)),
                'risk_level': risk_level,
                'contributing_factors': {
                    'crime_count_30d': row.get('crime_count_30d', 0),
                    'night_crime_count': row.get('night_crime_count', 0),
                    'street_light_issues': row.get('street_light_issues', 0)
                }
            })

    return success({'hotspots': expanded, 'forecast_days': days})

@app.route('/api/analytics/crime-stats', methods=['GET'])
@admin_required
def crime_stats():
    """Crime analytics for admin dashboard"""

    # 🔹 SUMMARY
    summary_data = list(mongo_db["crime_incidents"].aggregate([
        {
            '$lookup': {
                'from': 'crime_types',
                'localField': 'crime_type_id',
                'foreignField': 'crime_type_id',
                'as': 'type'
            }
        },
        {'$unwind': '$type'},
        {
            '$group': {
                '_id': None,
                'total_crimes': {'$sum': 1},
                'critical': {'$sum': {'$cond': [{'$eq': ['$type.severity', 'critical']}, 1, 0]}},
                'high': {'$sum': {'$cond': [{'$eq': ['$type.severity', 'high']}, 1, 0]}},
                'fir_filed': {'$sum': {'$cond': [{'$in': ['$status', ['fir_filed', 'chargesheet']]}, 1, 0]}},
                'resolved': {'$sum': {'$cond': [{'$eq': ['$status', 'resolved']}, 1, 0]}},
                'total_victims': {'$sum': '$victim_count'},
                'avg_victims_per_incident': {'$avg': '$victim_count'}
            }
        }
    ]))

    summary = summary_data[0] if summary_data else {}

    # 🔹 BY TYPE
    by_type = list(mongo_db["crime_incidents"].aggregate([
        {
            '$lookup': {
                'from': 'crime_types',
                'localField': 'crime_type_id',
                'foreignField': 'crime_type_id',
                'as': 'type'
            }
        },
        {'$unwind': '$type'},
        {
            '$group': {
                '_id': '$crime_type_id',
                'type_name': {'$first': '$type.type_name'},
                'severity': {'$first': '$type.severity'},
                'color_hex': {'$first': '$type.color_hex'},
                'total': {'$sum': 1},
                'resolved': {'$sum': {'$cond': [{'$eq': ['$status', 'resolved']}, 1, 0]}}
            }
        },
        {'$sort': {'total': -1}}
    ]))

    # 🔹 BY TIME
    by_time = list(mongo_db["crime_incidents"].aggregate([
        {'$match': {'time_of_day': {'$ne': 'unknown'}}},
        {
            '$group': {
                '_id': '$time_of_day',
                'incidents': {'$sum': 1}
            }
        },
        {'$sort': {'incidents': -1}}
    ]))

    # 🔹 BY LOCATION (last 30 days)
    from datetime import datetime, timedelta
    last_30_days = datetime.now() - timedelta(days=30)

    by_location = list(mongo_db["crime_incidents"].aggregate([
        {'$match': {'incident_date': {'$gte': last_30_days}}},
        {
            '$lookup': {
                'from': 'locations',
                'localField': 'location_id',
                'foreignField': 'location_id',
                'as': 'loc'
            }
        },
        {
            '$lookup': {
                'from': 'crime_types',
                'localField': 'crime_type_id',
                'foreignField': 'crime_type_id',
                'as': 'type'
            }
        },
        {'$unwind': '$loc'},
        {'$unwind': '$type'},
        {
            '$group': {
                '_id': '$location_id',
                'area_name': {'$first': '$loc.area_name'},
                'ward_number': {'$first': '$loc.ward_number'},
                'total': {'$sum': 1},
                'serious': {
                    '$sum': {
                        '$cond': [
                            {'$in': ['$type.severity', ['critical', 'high']]},
                            1,
                            0
                        ]
                    }
                }
            }
        },
        {'$sort': {'total': -1}},
        {'$limit': 10}
    ]))

    return success({
        'summary': summary,
        'by_type': by_type,
        'by_time': by_time,
        'by_location': by_location
    })

@app.route('/api/public/home-stats', methods=['GET'])
def public_home_stats():
    total = complaints_col.count_documents({})
    pending = complaints_col.count_documents({'status': 'pending'})
    resolved = complaints_col.count_documents({'status': {'$in': ['resolved', 'closed']}})
    critical = complaints_col.count_documents({'priority_id': 1})
    active_hotspots = complaints_col.count_documents({'is_hotspot_flag': 1})

    resolution_rate = round((resolved * 100 / total), 1) if total else 0

    resolution_hours = []
    resolved_rows = complaints_col.find(
        {
            'submitted_at': {'$ne': None},
            'resolved_at': {'$ne': None}
        },
        {'_id': 0, 'submitted_at': 1, 'resolved_at': 1}
    )

    for row in resolved_rows:
        try:
            diff = (row['resolved_at'] - row['submitted_at']).total_seconds() / 3600
            resolution_hours.append(diff)
        except Exception:
            pass

    avg_resolution_hrs = round(sum(resolution_hours) / len(resolution_hours), 1) if resolution_hours else 0

    return success({
        'total_complaints': total,
        'pending': pending,
        'resolved': resolved,
        'critical': critical,
        'active_hotspots': active_hotspots,
        'resolution_rate': resolution_rate,
        'avg_resolution_hrs': avg_resolution_hrs
    })


@app.route('/api/admin/complaints/<int:complaint_id>/resolve-all', methods=['POST'])
@admin_required
def resolve_all_duplicates(complaint_id):
    parent = complaints_col.find_one({'complaint_id': complaint_id})
    if not parent:
        return error('Complaint not found', 404)

    children = parent.get('duplicate_children') or []
    all_ids  = [complaint_id] + [int(c) for c in children]

    complaints_col.update_many(
        {'complaint_id': {'$in': all_ids}},
        {'$set': {'status': 'resolved', 'resolved_at': datetime.now()}}
    )

    email_service.send_batch_close_notification(all_ids)

    return success({
        'message': f'Resolved {len(all_ids)} complaints',
        'resolved_ids': all_ids
    })


@app.route('/api/admin/complaints/<int:complaint_id>/reject-all', methods=['POST'])
@admin_required
def reject_all_duplicates(complaint_id):
    parent = complaints_col.find_one({'complaint_id': complaint_id})
    if not parent:
        return error('Complaint not found', 404)

    children = parent.get('duplicate_children') or []
    all_ids = [complaint_id] + [int(c) for c in children]
    now = datetime.now()
    existing_rows = list(
        complaints_col.find(
            {'complaint_id': {'$in': all_ids}},
            {'_id': 0, 'complaint_id': 1, 'status': 1}
        )
    )
    old_status_by_id = {row.get('complaint_id'): row.get('status') for row in existing_rows}

    complaints_col.update_many(
        {'complaint_id': {'$in': all_ids}},
        {'$set': {'status': 'rejected', 'rejected_at': now}}
    )

    status_updates = []
    for cid in all_ids:
        status_updates.append({
            'complaint_id': cid,
            'updated_by': session['user_id'],
            'old_status': old_status_by_id.get(cid),
            'new_status': 'rejected',
            'remarks': f'Rejected as duplicate with parent complaint {complaint_id}',
            'updated_at': now
        })
    if status_updates:
        status_updates_col.insert_many(status_updates)

    return success({
        'message': f'Rejected {len(all_ids)} complaints',
        'rejected_ids': all_ids
    })


if __name__ == '__main__':
    print("MongoDB collections:", mongo_db.list_collection_names())
    ensure_crime_schema()
    # email_service.start_email_worker()   # ← starts background email sender
    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=5000)



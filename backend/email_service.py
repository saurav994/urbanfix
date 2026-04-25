"""
CRIME & MAP API ROUTES — MongoDB version
All query_db / SQL replaced with pymongo queries.
These routes are already present in app.py (MongoDB versions).
This file contains the ORIGINAL MySQL versions converted to MongoDB
for reference / merging purposes.

NOTE: app.py already has MongoDB versions of most of these routes.
      Use this file to REPLACE any remaining MySQL versions.
"""

from datetime import datetime, timedelta
import json
import numpy as np
from sentence_transformers import SentenceTransformer

# ── Embedder for deduplication (Feature 1) ─────────────────
_embedder = SentenceTransformer('all-MiniLM-L6-v2')


def _cosine_similarity(vec1, vec2):
    v1, v2 = np.array(vec1), np.array(vec2)
    denom = np.linalg.norm(v1) * np.linalg.norm(v2)
    return float(np.dot(v1, v2) / denom) if denom else 0.0


def _find_duplicate_complaint(new_embedding, complaints_col, threshold=0.85):
    """Scan open complaints from last 30 days for semantic duplicates."""
    cutoff = datetime.now() - timedelta(days=30)
    candidates = complaints_col.find({
        'embedding': {'$exists': True, '$ne': None},
        'parent_complaint_id': None,
        'status': {'$nin': ['resolved', 'closed']},
        'submitted_at': {'$gte': cutoff}
    }, {'complaint_id': 1, 'complaint_code': 1, 'embedding': 1})

    best_match, best_score = None, 0.0
    for doc in candidates:
        raw = doc.get('embedding')
        if not raw:
            continue
        stored_vec = json.loads(raw) if isinstance(raw, str) else raw
        score = _cosine_similarity(new_embedding, stored_vec)
        if score > best_score:
            best_score = score
            best_match = doc

    return (best_match, best_score) if best_score >= threshold else (None, 0.0)


def embed_and_deduplicate(title, description, complaints_col):
    """
    Embed complaint text and check for duplicates.
    Returns dict ready to spread into complaint_doc.
    """
    text = f"{title} {description}".strip()
    embedding = _embedder.encode(text).tolist()
    match, score = _find_duplicate_complaint(embedding, complaints_col)
    parent_id = match['complaint_id'] if match else None
    return {
        'embedding': json.dumps(embedding),
        'parent_complaint_id': parent_id,
        'similarity_score': round(score, 4) if parent_id else None
    }


# ══════════════════════════════════════════════════════════════
#  CRIME INCIDENT ENDPOINTS  (MongoDB)
# ══════════════════════════════════════════════════════════════

def register_crime_routes(app, mongo_db, success, error, admin_required, login_required):
    """
    Call this once from app.py after creating the Flask app:
        from crime_routes import register_crime_routes
        register_crime_routes(app, mongo_db, success, error, admin_required, login_required)
    """

    crime_incidents_col = mongo_db["crime_incidents"]
    crime_types_col     = mongo_db["crime_types"]
    locations_col       = mongo_db["locations"]
    complaints_col      = mongo_db["complaints"]
    priorities_col      = mongo_db["priorities"]

    # ── helpers ────────────────────────────────────────────
    def _type_map():
        return {ct['crime_type_id']: ct for ct in crime_types_col.find({}, {'_id': 0})}

    def _loc_map():
        return {l['location_id']: l for l in locations_col.find({}, {'_id': 0})}

    # ──────────────────────────────────────────────────────
    @app.route('/api/crimes', methods=['GET'])
    def list_crimes():
        from flask import request
        type_id  = request.args.get('type_id')
        loc_id   = request.args.get('location_id')
        severity = request.args.get('severity')
        status   = request.args.get('status')
        days     = int(request.args.get('days', 90))

        cutoff = datetime.now() - timedelta(days=days)
        query = {'incident_date': {'$gte': cutoff}}
        if type_id:  query['crime_type_id'] = int(type_id)
        if loc_id:   query['location_id']   = int(loc_id)
        if status:   query['status']         = status

        crimes = list(crime_incidents_col.find(query, {'_id': 0}))
        tm, lm = _type_map(), _loc_map()

        rows = []
        for ci in crimes:
            ct  = tm.get(ci.get('crime_type_id'), {})
            loc = lm.get(ci.get('location_id'), {})
            if severity and ct.get('severity') != severity:
                continue
            rows.append({
                **ci,
                'type_name':    ct.get('type_name'),
                'type_code':    ct.get('type_code'),
                'severity':     ct.get('severity'),
                'icon':         ct.get('icon'),
                'color_hex':    ct.get('color_hex'),
                'ipc_section':  ct.get('ipc_section'),
                'area_name':    loc.get('area_name'),
                'ward_number':  loc.get('ward_number'),
                'zone':         loc.get('zone'),
            })

        rows.sort(key=lambda x: (x.get('incident_date'), x.get('incident_time')), reverse=True)
        return success(rows)

    # ──────────────────────────────────────────────────────
    @app.route('/api/crimes/<int:incident_id>', methods=['GET'])
    def get_crime(incident_id):
        ci = crime_incidents_col.find_one({'incident_id': incident_id}, {'_id': 0})
        if not ci:
            return error('Incident not found', 404)

        ct  = crime_types_col.find_one({'crime_type_id': ci.get('crime_type_id')}, {'_id': 0}) or {}
        loc = locations_col.find_one({'location_id': ci.get('location_id')}, {'_id': 0}) or {}

        return success({
            **ci,
            'type_name':   ct.get('type_name'),
            'type_code':   ct.get('type_code'),
            'severity':    ct.get('severity'),
            'icon':        ct.get('icon'),
            'color_hex':   ct.get('color_hex'),
            'ipc_section': ct.get('ipc_section'),
            'area_name':   loc.get('area_name'),
            'ward_number': loc.get('ward_number'),
            'zone':        loc.get('zone'),
            'loc_lat':     loc.get('latitude'),
            'loc_lng':     loc.get('longitude'),
        })

    # ──────────────────────────────────────────────────────
    @app.route('/api/crimes/types', methods=['GET'])
    def get_crime_types():
        rows = list(crime_types_col.find({}, {'_id': 0}).sort('type_name', 1))
        return success(rows)

    # ══════════════════════════════════════════════════════
    #  MAP DATA ENDPOINTS
    # ══════════════════════════════════════════════════════

    @app.route('/api/map/all-incidents', methods=['GET'])
    def map_all_incidents():
        from flask import request
        days   = int(request.args.get('days', 90))
        cutoff = datetime.now() - timedelta(days=days)
        lm     = _loc_map()
        tm     = _type_map()
        pm     = {p['priority_id']: p for p in priorities_col.find({}, {'_id': 0})}
        cat_map = {c['cat_id']: c for c in mongo_db['categories'].find({}, {'_id': 0})}

        # Complaints
        complaints_out = []
        for c in complaints_col.find({'submitted_at': {'$gte': cutoff}}, {'_id': 0}):
            loc = lm.get(c.get('location_id'), {})
            if not loc.get('latitude'):
                continue
            cat = cat_map.get(c.get('cat_id'), {})
            p   = pm.get(c.get('priority_id'), {})
            complaints_out.append({
                'incident_type': 'complaint',
                'id':            c.get('complaint_id'),
                'code':          c.get('complaint_code'),
                'title':         cat.get('cat_name'),
                'sub_type':      cat.get('cat_name'),
                'icon':          cat.get('icon_class'),
                'color':         p.get('color_code'),
                'severity':      p.get('priority_name'),
                'lat':           loc.get('latitude'),
                'lng':           loc.get('longitude'),
                'area_name':     loc.get('area_name'),
                'ward_number':   loc.get('ward_number'),
                'zone':          loc.get('zone'),
                'status':        c.get('status'),
                'event_time':    c.get('submitted_at'),
                'is_hotspot_flag': c.get('is_hotspot_flag', 0),
            })

        # Crimes
        crimes_out = []
        for ci in crime_incidents_col.find({'incident_date': {'$gte': cutoff}}, {'_id': 0}):
            loc = lm.get(ci.get('location_id'), {})
            if not loc.get('latitude'):
                continue
            ct = tm.get(ci.get('crime_type_id'), {})
            crimes_out.append({
                'incident_type': 'crime',
                'id':            ci.get('incident_id'),
                'code':          ci.get('incident_code'),
                'title':         ct.get('type_name'),
                'sub_type':      ct.get('type_code'),
                'icon':          ct.get('icon'),
                'color':         ct.get('color_hex'),
                'severity':      ct.get('severity'),
                'lat':           loc.get('latitude'),
                'lng':           loc.get('longitude'),
                'area_name':     loc.get('area_name'),
                'ward_number':   loc.get('ward_number'),
                'zone':          loc.get('zone'),
                'status':        ci.get('status'),
                'event_time':    ci.get('incident_date'),
                'is_hotspot_flag': ci.get('is_hotspot_flag', 0),
            })

        return success({
            'complaints': complaints_out,
            'crimes':     crimes_out,
            'total':      len(complaints_out) + len(crimes_out)
        })

    # ──────────────────────────────────────────────────────
    @app.route('/api/map/heatmap-data', methods=['GET'])
    def heatmap_data():
        cutoff = datetime.now() - timedelta(days=30)
        tm = _type_map()
        lm = _loc_map()
        rows = []

        severity_weight = {'critical': 1.0, 'high': 0.75, 'moderate': 0.5}
        for ci in crime_incidents_col.find({'incident_date': {'$gte': cutoff}}, {'_id': 0}):
            ct = tm.get(ci.get('crime_type_id'), {})
            rows.append({
                'lat':    ci.get('latitude'),
                'lng':    ci.get('longitude'),
                'weight': severity_weight.get(ct.get('severity'), 0.25)
            })

        priority_weight = {1: 0.8, 2: 0.6, 3: 0.35}
        for c in complaints_col.find({'submitted_at': {'$gte': cutoff}}, {'_id': 0}):
            loc = lm.get(c.get('location_id'), {})
            if not loc.get('latitude'):
                continue
            rows.append({
                'lat':    loc.get('latitude'),
                'lng':    loc.get('longitude'),
                'weight': priority_weight.get(int(c.get('priority_id') or 4), 0.15)
            })

        return success(rows)

    # ──────────────────────────────────────────────────────
    @app.route('/api/map/safety-scores', methods=['GET'])
    def map_safety_scores():
        rows = list(mongo_db['location_safety_scores'].aggregate([
            {'$lookup': {'from': 'locations', 'localField': 'location_id',
                         'foreignField': 'location_id', 'as': 'loc'}},
            {'$unwind': '$loc'},
            {'$project': {
                '_id': 0, 'location_id': 1, 'safety_score': 1,
                'area_name':    '$loc.area_name',
                'ward_number':  '$loc.ward_number',
                'zone':         '$loc.zone',
                'latitude':     '$loc.latitude',
                'longitude':    '$loc.longitude',
                'pincode':      '$loc.pincode',
            }},
            {'$sort': {'safety_score': -1}}
        ]))
        return success(rows)

    # ──────────────────────────────────────────────────────
    @app.route('/api/map/hotspot-zones', methods=['GET'])
    def hotspot_zones():
        cutoff = datetime.now() - timedelta(days=30)
        tm = _type_map()
        results = []

        for loc in locations_col.find({}, {'_id': 0}):
            loc_id = loc.get('location_id')

            # Crime count + critical count
            crime_30d, critical = 0, 0
            for ci in crime_incidents_col.find(
                {'location_id': loc_id, 'incident_date': {'$gte': cutoff}}, {'crime_type_id': 1}
            ):
                crime_30d += 1
                ct = tm.get(ci.get('crime_type_id'), {})
                if ct.get('severity') == 'critical':
                    critical += 1

            comp_30d = complaints_col.count_documents({
                'location_id': loc_id,
                'submitted_at': {'$gte': cutoff}
            })

            total = crime_30d + comp_30d
            if total == 0:
                continue

            if crime_30d >= 10 or comp_30d >= 15:   level = 'critical'
            elif crime_30d >= 6 or comp_30d >= 10:  level = 'high'
            elif crime_30d >= 3 or comp_30d >= 5:   level = 'moderate'
            else:                                    level = 'normal'

            results.append({
                'location_id':        loc_id,
                'area_name':          loc.get('area_name'),
                'ward_number':        loc.get('ward_number'),
                'zone':               loc.get('zone'),
                'latitude':           loc.get('latitude'),
                'longitude':          loc.get('longitude'),
                'crime_count_30d':    crime_30d,
                'complaint_count_30d': comp_30d,
                'critical_crimes':    critical,
                'total_incidents':    total,
                'hotspot_level':      level,
            })

        return success(sorted(results, key=lambda x: x['total_incidents'], reverse=True))

    # ──────────────────────────────────────────────────────
    @app.route('/api/analytics/crime-stats', methods=['GET'])
    @admin_required
    def crime_stats():
        # Summary
        summary_agg = list(crime_incidents_col.aggregate([
            {'$lookup': {'from': 'crime_types', 'localField': 'crime_type_id',
                         'foreignField': 'crime_type_id', 'as': 'type'}},
            {'$unwind': '$type'},
            {'$group': {
                '_id': None,
                'total_crimes':            {'$sum': 1},
                'critical':                {'$sum': {'$cond': [{'$eq': ['$type.severity', 'critical']}, 1, 0]}},
                'high':                    {'$sum': {'$cond': [{'$eq': ['$type.severity', 'high']}, 1, 0]}},
                'fir_filed':               {'$sum': {'$cond': [{'$in': ['$status', ['fir_filed', 'chargesheet']]}, 1, 0]}},
                'resolved':                {'$sum': {'$cond': [{'$eq': ['$status', 'resolved']}, 1, 0]}},
                'total_victims':           {'$sum': '$victim_count'},
                'avg_victims_per_incident':{'$avg': '$victim_count'},
            }}
        ]))
        summary = summary_agg[0] if summary_agg else {}
        summary.pop('_id', None)

        # By type
        by_type = list(crime_incidents_col.aggregate([
            {'$lookup': {'from': 'crime_types', 'localField': 'crime_type_id',
                         'foreignField': 'crime_type_id', 'as': 'type'}},
            {'$unwind': '$type'},
            {'$group': {
                '_id':       '$crime_type_id',
                'type_name': {'$first': '$type.type_name'},
                'severity':  {'$first': '$type.severity'},
                'color_hex': {'$first': '$type.color_hex'},
                'total':     {'$sum': 1},
                'resolved':  {'$sum': {'$cond': [{'$eq': ['$status', 'resolved']}, 1, 0]}},
            }},
            {'$sort': {'total': -1}}
        ]))
        for r in by_type:
            r.pop('_id', None)

        # By time of day
        by_time = list(crime_incidents_col.aggregate([
            {'$match': {'time_of_day': {'$ne': 'unknown'}}},
            {'$group': {'_id': '$time_of_day', 'incidents': {'$sum': 1}}},
            {'$sort': {'incidents': -1}}
        ]))
        by_time = [{'time_of_day': r['_id'], 'incidents': r['incidents']} for r in by_time]

        # By location (last 30 days)
        cutoff = datetime.now() - timedelta(days=30)
        by_location = list(crime_incidents_col.aggregate([
            {'$match': {'incident_date': {'$gte': cutoff}}},
            {'$lookup': {'from': 'locations',   'localField': 'location_id',   'foreignField': 'location_id',   'as': 'loc'}},
            {'$lookup': {'from': 'crime_types', 'localField': 'crime_type_id', 'foreignField': 'crime_type_id', 'as': 'type'}},
            {'$unwind': '$loc'},
            {'$unwind': '$type'},
            {'$group': {
                '_id':         '$location_id',
                'area_name':   {'$first': '$loc.area_name'},
                'ward_number': {'$first': '$loc.ward_number'},
                'total':       {'$sum': 1},
                'serious':     {'$sum': {'$cond': [{'$in': ['$type.severity', ['critical', 'high']]}, 1, 0]}},
            }},
            {'$sort': {'total': -1}},
            {'$limit': 10}
        ]))
        for r in by_location:
            r.pop('_id', None)

        return success({
            'summary':     summary,
            'by_type':     by_type,
            'by_time':     by_time,
            'by_location': by_location,
        })

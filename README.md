# UrbanFix Complaint Analytics Platform (MongoDB)

UrbanFix is a civic issue + crime reporting and analytics platform built with:

- Backend: Flask (Python)
- Database: MongoDB
- Frontend: HTML/CSS/JS dashboards

## Tech Stack

- Python 3.10+
- Flask + Flask-CORS
- PyMongo
- Scikit-learn / NLTK (AI helpers)
- Chart.js / Leaflet (frontend analytics + maps)

## Project Paths (this machine)

- Project root: `C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main`
- Backend: `backend\app.py`
- Frontend: `frontend\index.html`

## Quick Start (MongoDB)

### 1. Open project root

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main"
```

### 2. Create + activate venv

```powershell
py -3.10 -m venv .venv310
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv310\Scripts\Activate.ps1"
```

### 3. Install dependencies

```powershell
python -m pip install -r backend\requirements.txt
```

### 4. Configure backend env (`backend\.env`)

```env
MONGO_URI=mongodb://localhost:27017/
MONGO_DB=smartcity_db
SECRET_KEY=urbanfix_secret_change_me
```

### 5. Ensure MongoDB is running

```powershell
mongosh "mongodb://localhost:27017" --eval "db.adminCommand({ ping: 1 })"
```

### 6. Run backend

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv310\Scripts\Activate.ps1"
python backend\app.py
```

### 7. Run frontend (new terminal)

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main\frontend"
py -3.10 -m http.server 8000
```

### 8. Open app

- Frontend: `http://127.0.0.1:8000/index.html?v=20260425`
- Health check: `http://127.0.0.1:5000/api/health`

## Demo Login Credentials

- Admin: `admin@smartcity.gov` / `Admin@123`
- Citizen: `aarav.sharma@gmail.com` / `Admin@123`
- Officer: `eng1@smartcity.gov` / `Admin@123`

## GitHub Push (existing repo)

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main"
git add .
git commit -m "Docs: align setup with MongoDB"
git push
```

## Notes

- This repository uses MongoDB runtime. Old MySQL docs/snippets were removed or marked legacy.
- If branding looks old in browser, use hard refresh (`Ctrl+F5`) or append `?v=20260425`.

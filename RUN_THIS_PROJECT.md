# UrbanFix Quick Run Guide (MongoDB)

This project runs with:

- Database: `MongoDB`
- Backend URL: `http://127.0.0.1:5000`
- Frontend URL: `http://127.0.0.1:8000`

## Project Structure

```text
UrbanFix_complete_withmap-main/
|- backend/
|  |- app.py
|  |- requirements.txt
|  `- .env
|- frontend/
|  |- index.html
|  `- pages/
|- database/
`- .vscode/
```

## One-Time Setup

### 1. Open project root

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main"
```

### 2. Create and activate Python environment

```powershell
py -3.10 -m venv .venv310
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv310\Scripts\Activate.ps1"
```

### 3. Install backend packages

```powershell
python -m pip install -r backend\requirements.txt
```

### 4. Configure MongoDB (if needed)

Create/update `backend\.env` with:

```env
MONGO_URI=mongodb://localhost:27017/
MONGO_DB=smartcity_db
SECRET_KEY=urbanfix_secret_change_me
```

### 5. Start MongoDB service

- Ensure MongoDB is running locally on port `27017`.
- Optional check in terminal:

```powershell
mongosh "mongodb://localhost:27017" --eval "db.adminCommand({ ping: 1 })"
```

## Run The Project

### Terminal 1: Start backend

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv310\Scripts\Activate.ps1"
python backend\app.py
```

Single-line backend command:

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main"; Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass; & ".\.venv310\Scripts\Activate.ps1"; python backend\app.py
```

### Terminal 2: Start frontend

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main\frontend"
py -3.10 -m http.server 8000
```

Single-line frontend command:

```powershell
cd "C:\Users\saura\Downloads\urbanfix_complete_withmap-mongodb\UrbanFix_complete_withmap-main\frontend"; py -3.10 -m http.server 8000
```

## Open in Browser

- Frontend: `http://127.0.0.1:8000/index.html?v=20260425`
- Backend health: `http://127.0.0.1:5000/api/health`

## Login Credentials

- Admin: `admin@smartcity.gov` / `Admin@123`
- Citizen: `aarav.sharma@gmail.com` / `Admin@123`
- Officer: `eng1@smartcity.gov` / `Admin@123`

## Notes

- `embeddings.position_ids | UNEXPECTED` warning at startup is non-blocking in this project.
- If a page shows old branding, do hard refresh (`Ctrl+F5`) or open with a query param like `?v=20260425`.

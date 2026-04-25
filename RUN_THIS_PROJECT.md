# UrbanFix Quick Run Guide

This project is already set up to run with:

- MySQL user: `root`
- MySQL port: `3307`
- Database: `smartcity_db`
- Backend URL: `http://127.0.0.1:5000`
- Frontend URL: `http://127.0.0.1:8000`

## Project Structure

```text
smartcity_complete_withmap-main/
|- database/
|  |- schema.sql
|  |- seed_data.sql
|  `- analytics_queries.sql
|- backend/
|  |- app.py
|  |- requirements.txt
|  `- .env
|- frontend/
|  |- index.html
|  `- pages/
`- .vscode/
```

## One-Time Setup

### 1. Create Python environment

```powershell
cd "C:\Users\saura\Downloads\smartcity_complete_withmap-main\smartcity_complete_withmap-main"
py -3.10 -m venv .venv310
```

### 2. Activate environment

```powershell
& "C:\Users\saura\Downloads\smartcity_complete_withmap-main\.venv310\Scripts\Activate.ps1"
```

If PowerShell blocks it:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& "C:\Users\saura\Downloads\smartcity_complete_withmap-main\.venv310\Scripts\Activate.ps1"
```

### 3. Install backend packages

```powershell
python -m pip install -r backend\requirements.txt
```

### 4. Load MySQL database

```powershell
$env:MYSQL_PWD='#Mysql5094'
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root --port=3307 -e "DROP DATABASE IF EXISTS smartcity_db;"
Get-Content database\schema.sql | & "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root --port=3307
Get-Content database\seed_data.sql | & "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root --port=3307
```

### 5. Verify database

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" --user=root --port=3307 -e "USE smartcity_db; SELECT COUNT(*) AS users_count FROM users; SELECT COUNT(*) AS complaints_count FROM complaints;"
```

Expected result:

- `users_count = 100`
- `complaints_count = 500`

## Run The Project

### Terminal 1: Start backend

```powershell
cd "C:\Users\saura\Downloads\smartcity_complete_withmap-main\smartcity_complete_withmap-main"
& "C:\Users\saura\Downloads\smartcity_complete_withmap-main\.venv310\Scripts\Activate.ps1"
python backend\app.py
```



cd "C:\Users\saura\Downloads\smartcity_complete_withmap-mongodb\smartcity_complete_withmap-main"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
& ".\.venv310\Scripts\Activate.ps1"
python backend\app.py





### Terminal 2: Start frontend

```powershell
cd "C:\Users\saura\Downloads\smartcity_complete_withmap-main\smartcity_complete_withmap-main\frontend"
py -3.10 -m http.server 8000
```


# Stop old frontend server first (Ctrl+C in that terminal)

cd "C:\Users\saura\Downloads\smartcity_complete_withmap-mongodb\smartcity_complete_withmap-main\frontend"
py -3.10 -m http.server 8000




### Open in browser

- Frontend: `http://127.0.0.1:8000`






http://127.0.0.1:8000/index.html?v=99999

http://127.0.0.1:8000/index.html?v=20260425

- Backend health check: `http://127.0.0.1:5000/api/health`

http://127.0.0.1:5000/api/public/home-stats


## Login Credentials

- Admin: `admin@smartcity.gov` / `Admin@123`
- Citizen: `aarav.sharma@gmail.com` / `Admin@123`
- Officer: `eng1@smartcity.gov` / `Admin@123`

## MySQL Workbench

Use this connection:

- Host: `127.0.0.1`
- Port: `3307`
- Username: `root`
- Password: `#Mysql5094`

To export the whole database:

1. Open MySQL Workbench
2. Open your connection
3. Click `Data Export`
4. Select `smartcity_db`
5. Choose `Export to Self-Contained File`
6. Click `Start Export`


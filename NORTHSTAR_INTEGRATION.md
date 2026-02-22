# Northstar Access Platform - Integrated Frontend + Backend

## Overview

This implementation provides the **Northstar Access Platform**, a unified system for enterprise food-access planning in **Minnesota**, with detailed transit operations only in the **Twin Cities 10-county metro**.

## Architecture

```
[Next.js Frontend]  --(JWT)-->  [Next.js API (proxy)]  --(HTTP)-->  [Enterprise Backend (FastAPI)]
                                                       |
                                                       v
                                              [Postgres + PostGIS (foodaccess)]
```

### Components

1. **Frontend (Next.js)**
   - `/app/enterprise` - Wizard-based enterprise scenario builder
   - `/app/login` - Demo authentication
   - `/app/public` - Public access page

2. **Next.js API Routes** (Thin proxies, no business logic)
   - `/api/auth/login` → Backend auth
   - `/api/enterprise/locations/cities` → Backend cities
   - `/api/enterprise/advisor/suggest-sites` → Backend advisor
   - `/api/enterprise/simulation/run` → Backend simulation start
   - `/api/enterprise/simulation/{runId}` → Backend simulation status/results

3. **Enterprise Backend (FastAPI)**
   - Real business logic and database access
   - JWT authentication verification
   - PostGIS spatial queries
   - Async simulation worker

4. **Database (PostgreSQL + PostGIS)**
   - `foodaccess` schema with geographic, socioeconomic, and simulation data
   - New tables: `scenario_runs`, `scenario_facilities`, `simulation_results`

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js 18+
- PostgreSQL 17+ with PostGIS 3.6+

### 1. Database Setup

Run the schema extension to add new tables:

```bash
psql -U postgres -d foodaccess -f backend/schema_extension.sql
```

### 2. Backend Setup

```bash
cd backend

# On macOS/Linux:
chmod +x startup.sh
./startup.sh

# On Windows PowerShell:
.\startup.ps1
```

Or manually:

```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

The backend will start on `http://localhost:8000`.

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

The frontend will start on `http://localhost:3000`.

## Environment Variables

### Backend

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql://postgres:password@localhost:5432/foodaccess` | PostgreSQL connection |
| `JWT_SECRET` | `northstar-demo-secret-key-change-in-production` | JWT signing key |
| `BACKEND_PORT` | `8000` | Server port |

### Frontend

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKEND_URL` | `http://localhost:8000` | Backend API URL |

## API Endpoints

### Authentication

```http
POST /api/auth/login
{
  "email": "user@example.com",
  "password": "any",
  "experience": "enterprise"
}
```

### Cities

```http
GET /enterprise/locations/cities
Authorization: Bearer <JWT>
```

Returns Minnesota cities with Twin Cities metro flags from PostGIS.

### Site Suggestion (Advisor)

```http
POST /enterprise/advisor/suggest-sites
Authorization: Bearer <JWT>
{
  "city_name": "Minneapolis",
  "start_date": "2026-03-01",
  "max_new_sites": 5,
  "facility_types": ["food_bank", "distribution_center"],
  "prioritize_high_need": true,
  "prioritize_transit_access": true,
  "include_rural_isolated": true
}
```

Uses `socioeconomic_data.need_score` and transit access to suggest sites.

### Start Simulation

```http
POST /enterprise/simulation/run
Authorization: Bearer <JWT>
{
  "city_name": "Minneapolis",
  "start_date": "2026-03-01",
  "days": 365,
  "facility_ids": ["fac-1", "fac-2"]
}
```

Returns `runId` for polling.

### Get Simulation Status/Results

```http
GET /enterprise/simulation/{runId}?start=2026-06-01&end=2026-08-31&mode=drive,transit
Authorization: Bearer <JWT>
```

Returns status if running, full results if complete.

## Frontend Rectifications Summary

| Placeholder | Rectification |
|-------------|---------------|
| Hardcoded city list | Now fetches from `/api/enterprise/locations/cities` |
| Mock site suggestions | Now calls `/api/enterprise/advisor/suggest-sites` with real data |
| Fake progress bar | Now polls `/api/enterprise/simulation/{runId}` for real progress |
| Mock simulation results | Now fetches from backend with filter support |
| Client-side JWT generation | Now uses backend `/api/auth/login` with proper signing |

## Simulation Worker

The simulation worker (`simulation_worker.py`) runs asynchronously and:

1. Loads synthetic agents from `synthetic_agents` table
2. Runs 365-day demand simulation using Poisson arrival rates
3. Calculates mode choice (drive/transit/walk/delivery)
4. Stores results in `simulation_results` table
5. Updates progress in memory (replace with Redis in production)

## Database Schema Extensions

### New Tables

- `scenario_runs` - Simulation run metadata
- `scenario_facilities` - Link scenarios to facilities
- `simulation_results` - Per-day, per-facility, per-hour results

### Views

- `vw_active_facilities` - Active facilities with county info
- `vw_transit_access` - Transit accessibility by block group
- `vw_simulation_summary` - Aggregated simulation stats

## Security Notes

1. **Demo Mode**: Login accepts any credentials. Replace with real auth in production.
2. **JWT Secret**: Change `JWT_SECRET` environment variable in production.
3. **CORS**: Currently allows all origins. Restrict in production.
4. **Database**: Use connection pooling and prepared statements (implemented).

## Production Deployment

1. Use a proper WSGI server (Gunicorn) behind a reverse proxy (Nginx)
2. Set up Redis for simulation status and caching
3. Use a task queue (Celery/RQ) for simulations
4. Enable HTTPS and secure cookies
5. Restrict CORS to your domain
6. Use proper secrets management (AWS Secrets Manager, etc.)

Example production startup:

```bash
gunicorn -w 4 -k uvicorn.workers.UvicornWorker main:app --bind 0.0.0.0:8000
```

## Development

### Backend Hot Reload

The backend uses Uvicorn's hot reload in development:

```bash
python main.py  # Auto-reloads on file changes
```

### Frontend Hot Reload

```bash
npm run dev  # Next.js hot reload
```

### Testing the API

Visit `http://localhost:8000/docs` for interactive Swagger UI.

## Troubleshooting

### Backend Connection Refused

- Check if PostgreSQL is running
- Verify `DATABASE_URL` is correct
- Ensure PostGIS extension is enabled

### Frontend 503 Errors

- Verify backend is running on port 8000
- Check `BACKEND_URL` environment variable
- Look at browser console for CORS errors

### JWT Errors

- Clear browser localStorage and re-login
- Verify `JWT_SECRET` matches between sessions

## License

Copyright 2024 Northstar Access Platform. All rights reserved.

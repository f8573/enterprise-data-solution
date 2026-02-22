"""
Northstar Access Platform - Enterprise Backend
===============================================
FastAPI backend for the Northstar Access Platform.

This backend provides:
- City locations (Minnesota only, with Twin Cities metro flags)
- Site suggestion advisor using socioeconomic data
- 365-day simulation management
- Real-time simulation status polling
- JWT-based authentication (demo mode)

All data is sourced from the foodaccess PostgreSQL/PostGIS database.
"""

import os
import uuid
import asyncio
from datetime import datetime, timedelta, date
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager
from enum import Enum

from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import uvicorn

from database import get_db, Database
from auth import create_access_token, verify_token, TokenPayload
from simulation_worker import SimulationWorker, get_simulation_status


# =============================================================================
# Configuration
# =============================================================================

BACKEND_PORT = int(os.environ.get("BACKEND_PORT", 8000))
JWT_SECRET = os.environ.get("JWT_SECRET", "northstar-demo-secret-key")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# Demo mode: set to False in production to require authentication
DEMO_MODE = os.environ.get("DEMO_MODE", "true").lower() == "true"

# Twin Cities metro county FIPS codes
METRO_COUNTY_FIPS = [
    "003",  # Anoka
    "019",  # Carver
    "025",  # Chisago
    "037",  # Dakota
    "053",  # Hennepin
    "059",  # Isanti
    "123",  # Ramsey
    "139",  # Scott
    "141",  # Sherburne
    "163",  # Washington
]


# =============================================================================
# Pydantic Models
# =============================================================================

class City(BaseModel):
    id: str
    name: str
    county: str
    is_twin_cities_metro: bool = Field(..., alias="isTwinCitiesMetro")
    center: List[float]  # [lng, lat]
    bounds: List[float]  # [west, south, east, north]
    
    class Config:
        populate_by_name = True


class CitiesResponse(BaseModel):
    cities: List[City]
    twin_cities_metro: List[City]


class FacilityType(str, Enum):
    DISTRIBUTION_CENTER = "distribution_center"
    FOOD_BANK = "food_bank"
    MOBILE_HUB = "mobile_hub"


class SiteSuggestionRequest(BaseModel):
    city_name: str
    start_date: str
    max_new_sites: int = Field(default=5, ge=1, le=20)
    facility_types: List[str]  # Accept any string (food_bank, distribution_center, mobile_hub)
    prioritize_high_need: bool = True
    prioritize_transit_access: bool = True
    include_rural_isolated: bool = True


class SuggestedFacility(BaseModel):
    id: str
    name: str
    type: FacilityType
    location: List[float]  # [lng, lat]
    capacity: int
    is_existing: bool = False
    coverage_score: float
    equity_score: float
    estimated_capacity: int
    accepted: bool = True


class SiteSuggestionResponse(BaseModel):
    suggestions: List[SuggestedFacility]
    heatmap_geojson: Optional[Dict[str, Any]] = None
    run_id: str


class SimulationRunRequest(BaseModel):
    city_name: str
    start_date: str
    days: int = Field(default=365, ge=1, le=730)
    suggest_sites: bool = False
    site_options: Optional[Dict[str, Any]] = None
    simulation_options: Optional[Dict[str, Any]] = None
    scenario_name: Optional[str] = None
    facility_ids: List[str] = []


class SimulationRunResponse(BaseModel):
    run_id: str
    status: str
    message: str


class SimulationStatusResponse(BaseModel):
    run_id: str
    status: str  # queued, running_sites, running_sim, complete, failed
    progress: float
    created_at: str
    updated_at: Optional[str] = None
    completed_at: Optional[str] = None
    error: Optional[str] = None


class SimulationResultsResponse(BaseModel):
    run: SimulationStatusResponse
    facilities: List[Dict[str, Any]]
    demand: Dict[str, Any]
    routing: Dict[str, Any]
    equity: Dict[str, Any]
    demand_density_geojson: Optional[Dict[str, Any]] = None
    routes_geojson: Optional[Dict[str, Any]] = None


class LoginRequest(BaseModel):
    email: str
    password: str
    experience: str = "enterprise"


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class ApiResponse(BaseModel):
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None


# =============================================================================
# FastAPI App Setup
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print("Starting Northstar Access Platform Backend...")
    yield
    # Shutdown
    print("Shutting down...")


app = FastAPI(
    title="Northstar Access Platform API",
    description="Enterprise backend for food access planning in Minnesota",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, restrict this
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer(auto_error=False)


# =============================================================================
# Authentication
# =============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> TokenPayload:
    """Validate JWT token and return user payload."""
    # In demo mode, allow requests without authentication
    if DEMO_MODE:
        if not credentials:
            # Return a demo user payload
            return TokenPayload(
                sub="demo_user",
                email="demo@example.com",
                roles=["enterprise"],
                exp=datetime.utcnow() + timedelta(hours=24),
                iat=datetime.utcnow()
            )
    
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    payload = verify_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return payload


@app.post("/api/auth/login", response_model=ApiResponse)
async def login(request: LoginRequest):
    """
    Demo login endpoint.
    Accepts any credentials and returns a signed JWT.
    """
    user_id = f"user_{uuid.uuid4().hex[:8]}"
    roles = ["enterprise"] if request.experience == "enterprise" else ["public"]
    
    token = create_access_token(
        data={
            "sub": user_id,
            "email": request.email or "demo@example.com",
            "roles": roles,
        }
    )
    
    return ApiResponse(
        success=True,
        data={
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": user_id,
                "email": request.email or "demo@example.com",
                "roles": roles,
            }
        }
    )


# =============================================================================
# Locations API
# =============================================================================

@app.get("/enterprise/locations/cities", response_model=ApiResponse)
async def get_cities(
    db: Database = Depends(get_db),
    user: TokenPayload = Depends(get_current_user)
):
    """
    Get all Minnesota cities with Twin Cities metro flags.
    Data is pulled from PostGIS database.
    """
    try:
        cities = await db.get_minnesota_cities()
        
        # Mark Twin Cities metro cities
        for city in cities:
            city["isTwinCitiesMetro"] = city["county"] in [
                "Anoka", "Carver", "Chisago", "Dakota", "Hennepin",
                "Isanti", "Ramsey", "Scott", "Sherburne", "Washington"
            ]
        
        metro_cities = [c for c in cities if c["isTwinCitiesMetro"]]
        
        return ApiResponse(
            success=True,
            data={
                "cities": cities,
                "twinCitiesMetro": metro_cities,
            }
        )
    except Exception as e:
        import traceback
        print(f"[DEBUG] ERROR in get_cities: {e}")
        print(f"[DEBUG] Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch cities: {str(e)}"
        )


# Test endpoint for advisor
@app.get("/enterprise/advisor/test", response_model=ApiResponse)
async def advisor_test():
    """Test endpoint to verify advisor is accessible."""
    print(f"[DEBUG] advisor_test called")
    return ApiResponse(success=True, data={"message": "Advisor endpoint is accessible"})


@app.post("/enterprise/org-facilities/import", response_model=ApiResponse)
async def import_facilities(
    city_name: str,
    facilities: List[Dict[str, Any]],
    db: Database = Depends(get_db),
    user: TokenPayload = Depends(get_current_user)
):
    """
    Import existing organization facilities.
    Snaps lat/lon to block groups and inserts into facilities table.
    """
    try:
        imported = await db.import_facilities(city_name, facilities)
        return ApiResponse(
            success=True,
            data={"imported": len(imported), "facilities": imported}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to import facilities: {str(e)}"
        )


# =============================================================================
# Advisor API
# =============================================================================

# Simple POST test endpoint
@app.post("/enterprise/advisor/test-post", response_model=ApiResponse)
async def advisor_test_post(request: dict):
    """Test POST endpoint to verify advisor POST is accessible."""
    print(f"[DEBUG] advisor_test_post called with: {request}")
    return ApiResponse(success=True, data={"received": request})


@app.post("/enterprise/advisor/suggest-sites", response_model=ApiResponse)
async def suggest_sites(
    request: SiteSuggestionRequest,
    db: Database = Depends(get_db),
    user: TokenPayload = Depends(get_current_user)
):
    """
    Run site suggestion advisor.
    Uses socioeconomic data and transit access to identify optimal facility locations.
    """
    try:
        print(f"[DEBUG] ===== suggest_sites endpoint START =====")
        print(f"[DEBUG] request type: {type(request)}")
        print(f"[DEBUG] request.city_name: {request.city_name}")
        print(f"[DEBUG] request.facility_types: {request.facility_types}")
        print(f"[DEBUG] request.max_new_sites: {request.max_new_sites}")
        print(f"[DEBUG] db pool exists: {db.pool is not None}")
        run_id = f"advisor-{uuid.uuid4().hex[:8]}"
        print(f"[DEBUG] Generated run_id: {run_id}")
        
        # Resolve city to county and block groups
        print(f"[DEBUG] Looking up city info for: {request.city_name}")
        city_info = await db.get_city_info(request.city_name)
        if not city_info:
            print(f"[DEBUG] City not found: {request.city_name}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"City not found: {request.city_name}"
            )
        print(f"[DEBUG] Found city_info: county_fips={city_info['county_fips']}, is_metro={city_info['is_metro']}")
        
        # Get under-served, high-need zones
        print(f"[DEBUG] Calling get_underserved_zones with county_fips={city_info['county_fips']}")
        underserved_zones = await db.get_underserved_zones(
            county_fips=city_info["county_fips"],
            prioritize_high_need=request.prioritize_high_need,
            prioritize_transit_access=request.prioritize_transit_access and city_info["is_metro"],
            include_rural=request.include_rural_isolated,
        )
        print(f"[DEBUG] Got {len(underserved_zones)} underserved zones")
        
        # Run siting optimization
        print(f"[DEBUG] Calling optimize_sites")
        suggestions = await db.optimize_sites(
            zones=underserved_zones,
            facility_types=request.facility_types,
            max_sites=request.max_new_sites,
            run_id=run_id,
        )
        print(f"[DEBUG] optimize_sites returned {len(suggestions)} suggestions")
        
        # Generate need heatmap GeoJSON
        print(f"[DEBUG] Generating heatmap")
        heatmap_geojson = await db.generate_need_heatmap(
            county_fips=city_info["county_fips"]
        )
        print(f"[DEBUG] Heatmap generated with {len(heatmap_geojson.get('features', []))} features")
        
        return ApiResponse(
            success=True,
            data={
                "suggestions": suggestions,
                "heatmapGeoJSON": heatmap_geojson,
                "runId": run_id,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        print(f"[DEBUG] ERROR in suggest_sites: {e}")
        print(f"[DEBUG] Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Site suggestion failed: {str(e)}"
        )


# =============================================================================
# Simulation API
# =============================================================================

@app.post("/enterprise/simulation/run", response_model=ApiResponse)
async def start_simulation(
    request: SimulationRunRequest,
    db: Database = Depends(get_db),
    user: TokenPayload = Depends(get_current_user)
):
    """
    Start a 365-day simulation.
    Creates a scenario_run record and enqueues the simulation job.
    """
    try:
        run_id = f"sim-{uuid.uuid4().hex[:12]}"
        
        # Validate city
        city_info = await db.get_city_info(request.city_name)
        if not city_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"City not found: {request.city_name}"
            )
        
        # Check coverage windows
        await db.validate_coverage_windows(
            city_info=city_info,
            start_date=request.start_date,
            days=request.days
        )
        
        # Create scenario run record
        await db.create_scenario_run(
            run_id=run_id,
            city_name=request.city_name,
            county_fips=city_info["county_fips"],
            is_twin_cities_metro=city_info["is_metro"],
            start_date=request.start_date,
            days=request.days,
            suggest_sites=request.suggest_sites,
            scenario_name=request.scenario_name or f"Scenario {run_id[:8]}",
            facility_ids=request.facility_ids,
        )
        
        # Enqueue simulation job (async)
        worker = SimulationWorker(db)
        asyncio.create_task(worker.run_simulation(
            run_id=run_id,
            city_info=city_info,
            request=request
        ))
        
        return ApiResponse(
            success=True,
            data={"runId": run_id}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start simulation: {str(e)}"
        )


@app.get("/enterprise/simulation/{run_id}", response_model=ApiResponse)
async def get_simulation(
    run_id: str,
    start: Optional[str] = None,
    end: Optional[str] = None,
    mode: Optional[str] = None,  # comma-separated: drive,transit,walk,delivery
    db: Database = Depends(get_db),
    user: TokenPayload = Depends(get_current_user)
):
    """
    Get simulation status or results.
    If status is 'complete', returns full results with optional filters.
    """
    try:
        # Parse mode filters
        mode_filters = mode.split(",") if mode else None
        
        # Get run status
        run_status = await db.get_scenario_run(run_id)
        if not run_status:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Simulation not found: {run_id}"
            )
        
        # If still running, return status only
        if run_status["status"] in ("queued", "running_sites", "running_sim"):
            progress = await get_simulation_status(run_id)
            return ApiResponse(
                success=True,
                data={
                    "status": run_status["status"],
                    "progress": progress,
                }
            )
        
        # If failed, return error
        if run_status["status"] == "failed":
            return ApiResponse(
                success=False,
                error=run_status.get("error", "Simulation failed")
            )
        
        # Return full results
        results = await db.get_simulation_results(
            run_id=run_id,
            start_date=start,
            end_date=end,
            mode_filters=mode_filters
        )
        
        return ApiResponse(success=True, data=results)
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get simulation: {str(e)}"
        )


# =============================================================================
# Health Check
# =============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=BACKEND_PORT,
        reload=True,
        log_level="info"
    )

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.legs import router as legs_router
from app.api.recovery import router as recovery_router
from app.api.simulator import alerts_router, simulator_router
from app.api.trips import router as trips_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="TripStitch Live API",
    description="Zero-PNR Multi-Leg Travel Disruption & Agentic Recovery Gateway",
    version="0.5.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "tripstitch-api",
        "environment": settings.environment,
    }


app.include_router(trips_router, prefix="/api/v1")
app.include_router(legs_router, prefix="/api/v1")
app.include_router(simulator_router, prefix="/api/v1")
app.include_router(alerts_router, prefix="/api/v1")
app.include_router(recovery_router, prefix="/api/v1")

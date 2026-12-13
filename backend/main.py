"""EcoTwin AI backend - FastAPI entry point.

Run (from the backend/ folder):
    .venv\\Scripts\\python.exe -m uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from config import settings
from routes import ai, air_quality, buildings, environment, health, landuse, location, profile, shadow, solar
from schemas import ErrorBody, ErrorResponse, Meta
from services.http_client import UpstreamError, create_http_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = create_http_client(settings.http_timeout_s)
    try:
        yield
    finally:
        await app.state.http_client.aclose()


app = FastAPI(
    title="CityCo AI Backend",
    version=settings.app_version,
    description=(
        "Environmental data API for CityCo AI. Every response carries a `meta` block "
        "(sozlesmeson.md section 5.1). Weather data: Open-Meteo (CC BY 4.0), model output. "
        "Air quality: Open-Meteo Air Quality (CAMS European ensemble, model) and OpenAQ v3 stations. "
        "Location: OpenStreetMap Nominatim (© OpenStreetMap contributors, ODbL) and "
        "Open-Meteo Elevation (Copernicus DEM GLO-90). "
        "Solar: PVGIS 5.3 (EU JRC). Buildings: OpenStreetMap via Overpass API (© OpenStreetMap contributors, ODbL)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


def _error(status: int, source: str, code: str, message: str, details=None) -> JSONResponse:
    body = ErrorResponse(
        meta=Meta(source=source, is_mock=False, is_simulated=False),
        error=ErrorBody(code=code, message=message, details=details),
    )
    return JSONResponse(status_code=status, content=jsonable_encoder(body))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"loc": list(err.get("loc", [])), "msg": err.get("msg"), "input": err.get("input")}
        for err in exc.errors()
    ]
    return _error(422, "EcoTwin Backend", "invalid_parameters", "Invalid request parameters", details)


@app.exception_handler(UpstreamError)
async def upstream_error_handler(_: Request, exc: UpstreamError) -> JSONResponse:
    return _error(exc.status_code, exc.source, exc.code, exc.message, exc.details)


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return _error(exc.status_code, "EcoTwin Backend", "http_error", str(exc.detail))


app.include_router(health.router)
app.include_router(environment.router)
app.include_router(air_quality.router)
app.include_router(location.router)
app.include_router(solar.router)
app.include_router(buildings.router)
app.include_router(shadow.router)
app.include_router(landuse.router)
app.include_router(profile.router)
app.include_router(ai.router)
app.include_router(ai.scenario_router)

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.services.auth_service import seed_default_users_if_enabled
from app.services.bayesian_service import ensure_default_bayesian_network
from app.services.causal_service import ensure_default_causal_rules
from app.services.copilot_service import ensure_approved_technical_docs
from app.services.early_warning_service import ensure_default_early_warning_config
from app.services.edge_service import ensure_default_edge_gateway
from app.services.energy_carbon_service import ensure_default_carbon_configs
from app.services.equipment_service import seed_sample_equipment_if_empty
from app.services.knowledge_graph_service import ensure_sample_ahu_knowledge_graph
from app.services.operations_service import seed_operations_sample_data
from app.services.quality_service import ensure_default_thresholds
from app.ml.train_baseline import train_and_register_baseline_models


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_default_users_if_enabled(db)
        seed_sample_equipment_if_empty(db)
        ensure_default_thresholds(db)
        ensure_default_causal_rules(db)
        ensure_default_bayesian_network(db)
        ensure_sample_ahu_knowledge_graph(db)
        seed_operations_sample_data(db)
        train_and_register_baseline_models(db)
        ensure_default_carbon_configs(db)
        ensure_default_early_warning_config(db)
        ensure_approved_technical_docs(db)
        ensure_default_edge_gateway(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "PREVENTIQ AI — Integrated Predictive HVAC Maintenance, Data Trust, "
        "Explainability, Digital Twin, Simulation, Optimization & Continuous Learning Platform (Modules 01–18)."
    ),
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.detail,
            "status_code": exc.status_code,
            "error_code": "HTTP_ERROR",
            "path": request.url.path,
        },
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "detail": exc.errors(),
            "status_code": 422,
            "error_code": "VALIDATION_ERROR",
            "path": request.url.path,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected internal server error occurred.",
            "status_code": 500,
            "error_code": "INTERNAL_SERVER_ERROR",
            "path": request.url.path,
        },
    )


app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "modules": "01-18",
    }

import uuid
from contextlib import asynccontextmanager
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import get_settings
from app.core.database import check_database_connection
from app.core.exceptions import (
    AppException,
    app_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from app.core.logging import configure_logging
from app.core.rate_limit import limiter
from app.routers import accounting as accounting_router
from app.routers import auth as auth_router
from app.routers import companies as companies_router
from app.routers import customers as customers_router
from app.routers import dashboard as dashboard_router
from app.routers import employees as employees_router
from app.routers import expenses as expenses_router
from app.routers import inventory as inventory_router
from app.routers import notifications as notifications_router
from app.routers import payroll as payroll_router
from app.routers import products as products_router
from app.routers import purchases as purchases_router
from app.routers import reports as reports_router
from app.routers import sales as sales_router
from app.routers import settings as settings_router
from app.routers import suppliers as suppliers_router
from app.routers import users as users_router

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging(debug=settings.DEBUG)
    yield


def create_app() -> FastAPI:
    application = FastAPI(
        title=f"{settings.APP_NAME} API",
        version=settings.APP_VERSION,
        description="Enterprise Resource Planning SaaS REST API (/api/v1)",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.state.limiter = limiter
    application.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    application.add_exception_handler(AppException, app_exception_handler)
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Company-ID", "X-Request-ID"],
    )

    @application.middleware("http")
    async def security_headers_and_request_id(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response

    api_v1_router = APIRouter(prefix=settings.API_V1_PREFIX)

    @api_v1_router.get("/health", tags=["System"])
    def api_health():
        return {
            "status": "ok",
            "service": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
        }

    @api_v1_router.get("/health/ready", tags=["System"])
    def api_readiness():
        try:
            db_status = check_database_connection()
            return {"status": "ready", "database": db_status}
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}") from exc

    api_v1_router.include_router(auth_router.router)
    api_v1_router.include_router(dashboard_router.router)
    api_v1_router.include_router(companies_router.router)
    api_v1_router.include_router(customers_router.router)
    api_v1_router.include_router(suppliers_router.router)
    api_v1_router.include_router(products_router.router)
    api_v1_router.include_router(inventory_router.router)
    api_v1_router.include_router(purchases_router.router)
    api_v1_router.include_router(sales_router.router)
    api_v1_router.include_router(accounting_router.router)
    api_v1_router.include_router(expenses_router.router)
    api_v1_router.include_router(employees_router.router)
    api_v1_router.include_router(payroll_router.router)
    api_v1_router.include_router(reports_router.router)
    api_v1_router.include_router(notifications_router.router)
    api_v1_router.include_router(settings_router.router)
    api_v1_router.include_router(users_router.users_router)
    api_v1_router.include_router(users_router.roles_router)

    application.include_router(api_v1_router)

    @application.get("/health", tags=["System"])
    def root_health():
        return {"status": "ok", "service": settings.APP_NAME}

    return application


app = create_app()

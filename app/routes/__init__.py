from app.routes.public_routes import router as public_router
from app.routes.admin_routes import router as admin_router
from app.routes.api_routes import router as api_router

__all__ = ["public_router", "admin_router", "api_router"]

"""
API v1 Router Aggregator
========================

WHY THIS EXISTS:
    This file collects all v1 route modules into a single router.
    main.py only needs to include ONE router — this one — instead of
    importing every individual route file.

    As the app grows, new route modules are added here in one line.
    This keeps main.py clean and the route registration centralized.
"""

from fastapi import APIRouter

from src.api.v1.routes import analytics, api_keys, chat, health, models, projects, prompts, logs

# The parent router for all /api/v1/* routes
api_v1_router = APIRouter(prefix="/api/v1")

# Register all v1 route modules
api_v1_router.include_router(projects.workspace_router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(api_keys.router)
api_v1_router.include_router(models.router)
api_v1_router.include_router(chat.router)
api_v1_router.include_router(prompts.router)
api_v1_router.include_router(analytics.router)
api_v1_router.include_router(logs.router)

# Health routes are mounted without the /api/v1 prefix — they live at /health, /ready
# (convention: health endpoints are at the root, not versioned)
health_router = health.router

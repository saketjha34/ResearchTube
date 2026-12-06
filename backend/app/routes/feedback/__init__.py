"""
app.routes.feedback — Feedback & Ticketing Routes Package.
"""

from fastapi import APIRouter

from app.routes.feedback.options_routes import router as options_router
from app.routes.feedback.ticket_actions_routes import router as ticket_actions_router
from app.routes.feedback.ticket_routes import router as ticket_router
from app.routes.feedback.webhook_routes import router as webhook_router

router = APIRouter(
    prefix="/feedback",
    tags=["Feedback"],
)

router.include_router(options_router)
router.include_router(ticket_router)
router.include_router(ticket_actions_router)
router.include_router(webhook_router)

__all__ = ["router"]

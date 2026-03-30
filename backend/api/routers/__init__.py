from fastapi import APIRouter
from . import chat, document

router = APIRouter()

router.include_router(chat.router)
router.include_router(document.router)

__all__ = ["router"]
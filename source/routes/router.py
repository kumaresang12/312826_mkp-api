from fastapi import APIRouter
from routes.websocketRoute import router as websocketRouter
from routes.generateCDNCookiesRoute import cloudFrontRouter

router = APIRouter()

router.include_router(websocketRouter)
router.include_router(cloudFrontRouter)

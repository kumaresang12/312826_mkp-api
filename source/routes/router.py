from fastapi import APIRouter
from routes.websocketRoute import router as websocketRouter
from routes.generateCDNCookiesRoute import cloudFrontRouter
from routes.mcpClientRoutes import router as mcpClientRouter

router = APIRouter()

router.include_router(websocketRouter)
router.include_router(cloudFrontRouter)
router.include_router(mcpClientRouter)

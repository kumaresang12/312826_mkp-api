from fastapi import APIRouter
from routes.websocketRoute import router as websocketRouter
from routes.adminAgentRoute import router as AdminAgentRouter
from routes.projectDetailsRoute import router as ProjectDetailsRouter
from routes.fetchEcosystemPartnerRoute import ecosystemRouter
from routes.fetchSolutionRoute import solutionRouter
from routes.fetchIndustryRoute import industryRouter
from routes.fetchCatalogRoute import catalogRouter
from routes.authRoute import router as authRouter
from routes.llmConfigRoute import router as llmconfigRouter
from routes.agentRoute import router as agentRouter
from routes.generateCDNCookiesRoute import cloudFrontRouter

router = APIRouter()

router.include_router(websocketRouter)
router.include_router(ProjectDetailsRouter)
router.include_router(authRouter, prefix="/auth", tags=["Auth"])
router.include_router(AdminAgentRouter)
router.include_router(ecosystemRouter)
router.include_router(solutionRouter)
router.include_router(industryRouter)
router.include_router(llmconfigRouter)
router.include_router(catalogRouter)
router.include_router(agentRouter)
router.include_router(cloudFrontRouter)
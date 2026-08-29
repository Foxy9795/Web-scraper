from fastapi import APIRouter
from app.api.auth import router as auth_router
from app.api.products import router as products_router
from app.api.stores import router as stores_router
from app.api.compare import router as compare_router
from app.api.deals import router as deals_router
from app.api.reviews import router as reviews_router
from app.api.alerts import router as alerts_router
from app.api.audit import router as audit_router
from app.api.image_proxy import router as image_router
from app.api.export import router as export_router
from app.api.integrations import router as integrations_router
from app.api.extension import router as extension_router
from app.api.vault import router as vault_router
from app.api.intelligence import router as intelligence_router
from app.api.groups import router as groups_router

api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(products_router)
api_router.include_router(stores_router)
api_router.include_router(compare_router)
api_router.include_router(deals_router)
api_router.include_router(reviews_router)
api_router.include_router(alerts_router)
api_router.include_router(audit_router)
api_router.include_router(image_router)
api_router.include_router(export_router)
api_router.include_router(integrations_router)
api_router.include_router(extension_router)
api_router.include_router(vault_router)
api_router.include_router(intelligence_router)
api_router.include_router(groups_router)





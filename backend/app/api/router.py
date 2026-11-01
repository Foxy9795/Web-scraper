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
from app.api.wishlist import router as wishlist_router
from app.api.settings import router as settings_router
from app.api.custom_extractor import router as custom_extractor_router
from app.api.scraper_gateway import router as scraper_gateway_router
from app.api.search import router as search_router
from app.api.spec_alerts import router as spec_alerts_router
from app.api.digest import router as digest_router
from app.api.personal_api import router as personal_api_router
from app.api.deal_notes import router as deal_notes_router
from app.api.purchases import router as purchases_router
from app.api.discover import router as discover_router
from app.api.currency import router as currency_router
from app.api.jobs import router as jobs_router
from app.api.addresses import router as addresses_router
from app.api.product_links import router as product_links_router
from app.api.image_staging import router as image_staging_router
from app.api.archive import router as archive_router
from app.api.insights import router as insights_router

api_router = APIRouter()

from app.api.changes import router as changes_router
api_router.include_router(changes_router)
from app.api.app_runtime import router as app_runtime_router
api_router.include_router(app_runtime_router)
from app.api.personal_data import router as personal_data_router
api_router.include_router(personal_data_router)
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
api_router.include_router(wishlist_router)
api_router.include_router(settings_router)
api_router.include_router(custom_extractor_router)
api_router.include_router(scraper_gateway_router)
api_router.include_router(search_router)
api_router.include_router(spec_alerts_router)
api_router.include_router(digest_router)
api_router.include_router(personal_api_router)
api_router.include_router(deal_notes_router)
api_router.include_router(purchases_router)
api_router.include_router(discover_router)
api_router.include_router(currency_router)
api_router.include_router(jobs_router)
api_router.include_router(addresses_router)
api_router.include_router(product_links_router)
api_router.include_router(image_staging_router)
api_router.include_router(insights_router)
api_router.include_router(archive_router)

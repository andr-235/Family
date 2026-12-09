from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.accounts import router as accounts_router
from app.api.albums import router as albums_router
from app.api.auth import router as auth_router
from app.api.comments import router as comments_router
from app.api.errors import install_post_errors, validation_error
from app.api.exports import router as exports_router
from app.api.favorites import router as favorites_router
from app.api.health import router as health_router
from app.api.invitations import router as invitations_router
from app.api.memories import router as memories_router
from app.api.middleware import log_request
from app.api.posts import router as posts_router
from app.api.profiles import router as profiles_router
from app.api.search import router as search_router
from app.api.storage import router as storage_router
from app.api.whats_new import router as whats_new_router
from app.core.config import CorsSettings
from app.core.lifespan import lifespan

app = FastAPI(lifespan=lifespan)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(accounts_router)
app.include_router(invitations_router)
app.include_router(posts_router)
app.include_router(comments_router)
app.include_router(albums_router)
app.include_router(profiles_router)
app.include_router(favorites_router)
app.include_router(exports_router)
app.include_router(memories_router)
app.include_router(whats_new_router)
app.include_router(search_router)
app.include_router(storage_router)
install_post_errors(app)
app.middleware("http")(log_request)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CorsSettings().allowed_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.exception_handler(RequestValidationError)(validation_error)

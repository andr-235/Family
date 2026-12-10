from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.accounts import router as accounts_router
from app.api.albums import router as albums_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.chat_push import router as chat_push_router
from app.api.comments import router as comments_router
from app.api.exports import router as exports_router
from app.api.health import router as health_router
from app.api.invitations import router as invitations_router
from app.api.likes import router as likes_router
from app.api.photos import router as photos_router
from app.api.posts import router as posts_router
from app.api.videos import router as videos_router
from app.core.config import CorsSettings
from app.core.lifespan import lifespan
from app.core.middleware import API_V1_PREFIX, apply_api_cache_policy, log_request
from app.infrastructure.chat_events import ChatEvents
from app.infrastructure.http.errors import (
    install_service_errors,
    internal_server_error,
    validation_error,
)

app = FastAPI(lifespan=lifespan)
app.state.chat_events = ChatEvents()
app.state.chat_push = None
app.state.allowed_origins = CorsSettings().allowed_origins
app.include_router(health_router)
api_v1 = APIRouter(prefix=API_V1_PREFIX)
api_v1.include_router(auth_router)
api_v1.include_router(accounts_router)
api_v1.include_router(invitations_router)
api_v1.include_router(posts_router)
api_v1.include_router(photos_router)
api_v1.include_router(likes_router)
api_v1.include_router(videos_router)
api_v1.include_router(comments_router)
api_v1.include_router(chat_router)
api_v1.include_router(chat_push_router)
api_v1.include_router(albums_router)
api_v1.include_router(exports_router)
app.include_router(api_v1)
install_service_errors(app)
app.middleware("http")(log_request)
app.add_middleware(
    CORSMiddleware,
    allow_origins=app.state.allowed_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.middleware("http")(apply_api_cache_policy)
app.exception_handler(RequestValidationError)(validation_error)
app.exception_handler(Exception)(internal_server_error)

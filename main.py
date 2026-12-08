from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.auth import router as auth_router
from app.api.errors import validation_error
from app.api.middleware import log_request
from app.core.lifespan import lifespan

app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.middleware("http")(log_request)
app.exception_handler(RequestValidationError)(validation_error)

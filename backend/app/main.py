"""BlindSpot API."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routes import audits

log = logging.getLogger("blindspot")
state = {"missing_models": [], "groq": "off"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    audits.store.seed_golden()
    if settings.groq_enabled:
        from .core.groq import groq
        try:
            state["missing_models"] = await groq().missing_models()
            state["groq"] = "ok" if not state["missing_models"] else "models_missing"
        except Exception as e:
            state["groq"] = "unreachable"
            log.warning("Groq health check failed: %s", type(e).__name__)
        if state["missing_models"]:
            log.warning("These Groq models aren't available: %s. Set GROQ_MODEL_FAST / GROQ_MODEL_DEEP.", state["missing_models"])
    yield


app = FastAPI(title="BlindSpot", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")], allow_methods=["GET", "POST"], allow_headers=["*"],
                   expose_headers=["Content-Disposition"])
app.include_router(audits.router)


@app.get("/health")
def health():
    return {"status": "ok", "engine": "groq" if settings.groq_enabled else "simulated", **state}

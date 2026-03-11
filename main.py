"""Adaptive Diagnostic Engine — FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.db.connection import close_connection
from app.routes.session import router as session_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown hooks."""
    yield
    await close_connection()


app = FastAPI(
    title="Adaptive Diagnostic Engine",
    description=(
        "A 1-Dimension Adaptive Testing system using 2-Parameter IRT (2PL). "
        "Dynamically selects GRE-style questions based on student ability, "
        "then generates a personalized study plan via LLM."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(session_router, tags=["Adaptive Test"])


@app.get("/api/health", tags=["Health"])
async def health():
    return {"status": "ok", "service": "Adaptive Diagnostic Engine"}


# Static files mount MUST be last — it catches all unmatched routes
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")

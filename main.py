"""Adaptive Diagnostic Engine — FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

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

app.include_router(session_router, tags=["Adaptive Test"])


@app.get("/", tags=["Health"])
async def root():
    return {"status": "ok", "service": "Adaptive Diagnostic Engine"}

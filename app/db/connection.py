"""Async MongoDB connection using motor."""

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import settings

_client: AsyncIOMotorClient | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongodb_uri)
    return _client


def get_database() -> AsyncIOMotorDatabase:
    return get_client()[settings.database_name]


async def ensure_indexes() -> None:
    """Create database indexes on startup (idempotent)."""
    db = get_database()
    await db.questions.create_index("difficulty")
    await db.questions.create_index("topic")
    # Auto-expire abandoned sessions after 24 hours of inactivity
    await db.user_sessions.create_index("updated_at", expireAfterSeconds=86400)


async def close_connection() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None

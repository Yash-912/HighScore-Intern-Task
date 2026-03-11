"""Database query helpers — thin async wrappers around MongoDB operations."""

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.connection import get_database


async def get_db() -> AsyncIOMotorDatabase:
    return get_database()


# ── Questions ─────────────────────────────────────────────────────────────────


async def get_all_questions(db: AsyncIOMotorDatabase) -> list[dict]:
    return await db.questions.find().to_list(length=None)


async def get_question_by_id(db: AsyncIOMotorDatabase, question_id: str) -> dict | None:
    return await db.questions.find_one({"_id": ObjectId(question_id)})


# ── Sessions ──────────────────────────────────────────────────────────────────


async def create_session(db: AsyncIOMotorDatabase, session_data: dict) -> str:
    result = await db.user_sessions.insert_one(session_data)
    return str(result.inserted_id)


async def get_session(db: AsyncIOMotorDatabase, session_id: str) -> dict | None:
    return await db.user_sessions.find_one({"_id": ObjectId(session_id)})


async def update_session(db: AsyncIOMotorDatabase, session_id: str, update: dict) -> None:
    await db.user_sessions.update_one(
        {"_id": ObjectId(session_id)},
        {"$set": update},
    )


async def push_response(db: AsyncIOMotorDatabase, session_id: str, response: dict) -> None:
    await db.user_sessions.update_one(
        {"_id": ObjectId(session_id)},
        {"$push": {"responses": response}},
    )

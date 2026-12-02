#!/usr/bin/env python3
"""Migrate existing SQLite data (discount_hunter.db) into MongoDB idempotently."""

import argparse
import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
from pymongo import UpdateOne

from backend.database import close_db, get_mongo_db, init_db


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    text = str(val).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


async def migrate(sqlite_path: Path, mongo_url: str | None, db_name: str | None, include_test_users: bool) -> None:
    if not sqlite_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {sqlite_path}")

    if mongo_url:
        os.environ["DATABASE_URL"] = mongo_url
    if db_name:
        os.environ["MONGODB_DB"] = db_name

    await init_db()
    db = get_mongo_db()

    conn = sqlite3.connect(str(sqlite_path))
    conn.row_factory = sqlite3.Row
    try:
        user_rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
        excluded_user_ids = {
            int(r["id"])
            for r in user_rows
            if not include_test_users and str(r["email"]).endswith("@example.com")
        }

        users_docs = []
        for r in user_rows:
            uid = int(r["id"])
            if uid in excluded_user_ids:
                continue
            users_docs.append(
                {
                    "id": uid,
                    "name": r["name"],
                    "email": r["email"],
                    "password_hash": r["password_hash"],
                    "telegram_chat_id": r["telegram_chat_id"],
                    "discount_threshold": int(r["discount_threshold"] or 50),
                    "location_pincode": r["location_pincode"],
                    "location_lat": r["location_lat"],
                    "location_lng": r["location_lng"],
                    "is_active": bool(r["is_active"]),
                    "created_at": _parse_dt(r["created_at"]),
                    "updated_at": _parse_dt(r["updated_at"]),
                }
            )

        deals_docs = []
        for r in conn.execute("SELECT * FROM deals ORDER BY id ASC").fetchall():
            if int(r["user_id"]) in excluded_user_ids:
                continue
            deals_docs.append(
                {
                    "id": int(r["id"]),
                    "user_id": int(r["user_id"]),
                    "name": r["name"],
                    "platform": r["platform"],
                    "mrp": float(r["mrp"]),
                    "price": float(r["price"]),
                    "discount_pct": float(r["discount_pct"]),
                    "url": r["url"],
                    "image_url": r["image_url"],
                    "category": r["category"],
                    "created_at": _parse_dt(r["created_at"]),
                    "is_active": bool(r["is_active"]),
                    "is_favorite": bool(r["is_favorite"]),
                }
            )

        scan_docs = []
        for r in conn.execute("SELECT * FROM scan_history ORDER BY id ASC").fetchall():
            if int(r["user_id"]) in excluded_user_ids:
                continue
            scan_docs.append(
                {
                    "id": int(r["id"]),
                    "user_id": int(r["user_id"]),
                    "platform": r["platform"],
                    "scan_type": r["scan_type"] or "scheduled",
                    "deals_found": int(r["deals_found"] or 0),
                    "status": r["status"] or "pending",
                    "error_message": r["error_message"],
                    "started_at": _parse_dt(r["started_at"]),
                    "completed_at": _parse_dt(r["completed_at"]),
                }
            )

        error_docs = []
        for r in conn.execute("SELECT * FROM error_logs ORDER BY id ASC").fetchall():
            if int(r["user_id"]) in excluded_user_ids:
                continue
            error_docs.append(
                {
                    "id": int(r["id"]),
                    "user_id": int(r["user_id"]),
                    "platform": r["platform"],
                    "error_type": r["error_type"],
                    "error_message": r["error_message"],
                    "solution": r["solution"],
                    "resolved": bool(r["resolved"]),
                    "occurred_at": _parse_dt(r["occurred_at"]),
                    "resolved_at": _parse_dt(r["resolved_at"]),
                }
            )

        for col_name, docs in (
            ("users", users_docs),
            ("deals", deals_docs),
            ("scan_history", scan_docs),
            ("error_logs", error_docs),
        ):
            if docs:
                ops = [
                    UpdateOne({"id": doc["id"]}, {"$setOnInsert": doc}, upsert=True)
                    for doc in docs
                ]
                await db[col_name].bulk_write(ops, ordered=False)
                max_id = max(doc["id"] for doc in docs)
                await db["counters"].update_one(
                    {"_id": col_name},
                    {"$max": {"seq": max_id}},
                    upsert=True,
                )
            print(f"{col_name}: processed {len(docs)} record(s)")

        if excluded_user_ids:
            print(f"Skipped {len(excluded_user_ids)} @example.com test user(s) (pass --include-test-users to copy them).")
    finally:
        conn.close()
        await close_db()


def main():
    load_dotenv(override=False)
    parser = argparse.ArgumentParser(description="Migrate SQLite data to MongoDB")
    parser.add_argument(
        "--sqlite-path",
        default=str(PROJECT_ROOT / "discount_hunter.db"),
        help="Path to SQLite database file",
    )
    parser.add_argument("--mongo-url", default=None, help="MongoDB connection URI (defaults to DATABASE_URL)")
    parser.add_argument("--db-name", default=None, help="Target MongoDB database name")
    parser.add_argument(
        "--include-test-users",
        action="store_true",
        help="Also migrate @example.com pytest accounts",
    )
    args = parser.parse_args()

    asyncio.run(
        migrate(
            sqlite_path=Path(args.sqlite_path),
            mongo_url=args.mongo_url,
            db_name=args.db_name,
            include_test_users=args.include_test_users,
        )
    )


if __name__ == "__main__":
    main()

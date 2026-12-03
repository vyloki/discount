"""MongoDB-only async data store backed by PyMongo AsyncMongoClient."""

from __future__ import annotations

import re
from typing import Any, Callable, Optional

from pymongo import ASCENDING, DESCENDING, InsertOne, ReturnDocument, UpdateOne
from pymongo.errors import DuplicateKeyError

from .database import get_mongo_db
from .models import Deal, ErrorLog, ScanHistory, ScanStatus, User, utc_now


class DuplicateEmailError(ValueError):
    """Raised when registering or updating a user with an already-taken email."""


def _exact_ci_regex(value: str) -> dict[str, str]:
    return {"$regex": f"^{re.escape(value)}$", "$options": "i"}


def _contains_ci_regex(value: str) -> dict[str, str]:
    return {"$regex": re.escape(value), "$options": "i"}


def _doc_to_user(doc: dict[str, Any]) -> User:
    return User(
        id=int(doc["id"]),
        name=doc["name"],
        email=doc["email"],
        password_hash=doc["password_hash"],
        telegram_chat_id=doc.get("telegram_chat_id"),
        discount_threshold=int(doc.get("discount_threshold", 50)),
        location_pincode=doc.get("location_pincode"),
        location_lat=doc.get("location_lat"),
        location_lng=doc.get("location_lng"),
        cookie_sync_token=doc.get("cookie_sync_token"),
        is_active=bool(doc.get("is_active", True)),
        created_at=doc.get("created_at"),
        updated_at=doc.get("updated_at"),
    )


def _doc_to_deal(doc: dict[str, Any]) -> Deal:
    return Deal(
        id=int(doc["id"]),
        user_id=int(doc["user_id"]),
        name=doc["name"],
        platform=doc["platform"],
        mrp=float(doc["mrp"]),
        price=float(doc["price"]),
        discount_pct=float(doc["discount_pct"]),
        url=doc.get("url"),
        image_url=doc.get("image_url"),
        category=doc.get("category"),
        created_at=doc.get("created_at"),
        is_active=bool(doc.get("is_active", True)),
        is_favorite=bool(doc.get("is_favorite", False)),
    )


def _doc_to_scan(doc: dict[str, Any]) -> ScanHistory:
    return ScanHistory(
        id=int(doc["id"]),
        user_id=int(doc["user_id"]),
        platform=doc["platform"],
        scan_type=doc.get("scan_type", "scheduled"),
        deals_found=int(doc.get("deals_found", 0)),
        status=doc.get("status", ScanStatus.PENDING.value),
        error_message=doc.get("error_message"),
        started_at=doc.get("started_at"),
        completed_at=doc.get("completed_at"),
    )


def _doc_to_error(doc: dict[str, Any]) -> ErrorLog:
    return ErrorLog(
        id=int(doc["id"]),
        user_id=int(doc["user_id"]),
        platform=doc["platform"],
        error_type=doc["error_type"],
        error_message=doc["error_message"],
        solution=doc.get("solution"),
        resolved=bool(doc.get("resolved", False)),
        occurred_at=doc.get("occurred_at"),
        resolved_at=doc.get("resolved_at"),
    )


_MUTABLE_DEAL_FIELDS = {
    "name",
    "platform",
    "mrp",
    "price",
    "discount_pct",
    "url",
    "image_url",
    "category",
    "is_active",
    "is_favorite",
}

_ALLOWED_ERROR_FIELDS = {
    "platform",
    "error_type",
    "error_message",
    "solution",
    "resolved",
}


class MongoStore:
    """Async MongoDB data store backed by PyMongo AsyncMongoClient."""

    def __init__(self, raw_url: str, db_name: str | None = None):
        self.raw_url = raw_url
        self.db_name = db_name

    def _db(self):
        return get_mongo_db(self.raw_url, db_name=self.db_name)

    async def _reserve_ids(self, collection_name: str, count: int) -> list[int]:
        if count <= 0:
            return []
        doc = await self._db()["counters"].find_one_and_update(
            {"_id": collection_name},
            {"$inc": {"seq": count}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        end_seq = int(doc["seq"])
        return list(range(end_seq - count + 1, end_seq + 1))

    async def _next_id(self, collection_name: str) -> int:
        return (await self._reserve_ids(collection_name, 1))[0]

    async def init_db(self) -> None:
        db = self._db()
        await db["users"].create_index([("id", ASCENDING)], unique=True, name="uq_users_id")
        await db["users"].create_index([("email", ASCENDING)], unique=True, name="uq_users_email")
        await db["users"].create_index(
            [("cookie_sync_token", ASCENDING)],
            unique=True,
            sparse=True,
            name="uq_users_sync_token",
        )

        await db["platform_sessions"].create_index(
            [("platform", ASCENDING)],
            unique=True,
            name="uq_platform_sessions_platform",
        )

        await db["deals"].create_index([("id", ASCENDING)], unique=True, name="uq_deals_id")
        await db["deals"].create_index(
            [("user_id", ASCENDING), ("is_active", ASCENDING), ("discount_pct", DESCENDING)],
            name="ix_deals_user_active_disc",
        )
        await db["deals"].create_index(
            [("user_id", ASCENDING), ("url", ASCENDING)],
            name="ix_deals_user_url",
        )
        await db["deals"].create_index(
            [("user_id", ASCENDING), ("name", ASCENDING), ("platform", ASCENDING)],
            name="ix_deals_user_name_plat",
        )
        await db["deals"].create_index(
            [("user_id", ASCENDING), ("category", ASCENDING)],
            name="ix_deals_user_category",
        )

        await db["scan_history"].create_index([("id", ASCENDING)], unique=True, name="uq_scan_id")
        await db["scan_history"].create_index(
            [("user_id", ASCENDING), ("started_at", DESCENDING)],
            name="ix_scan_user_started",
        )

        await db["error_logs"].create_index([("id", ASCENDING)], unique=True, name="uq_error_id")
        await db["error_logs"].create_index(
            [("user_id", ASCENDING), ("occurred_at", DESCENDING)],
            name="ix_error_user_occurred",
        )

    # ── Users ─────────────────────────────────────────────────────────────

    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        doc = await self._db()["users"].find_one({"id": user_id})
        return _doc_to_user(doc) if doc else None

    async def get_user_by_email(self, email: str) -> Optional[User]:
        doc = await self._db()["users"].find_one({"email": email})
        return _doc_to_user(doc) if doc else None

    async def create_user(
        self,
        *,
        name: str,
        email: str,
        password_hash: str,
        discount_threshold: int,
        location_pincode: str,
        location_lat: float,
        location_lng: float,
    ) -> User:
        now = utc_now()
        user_id = await self._next_id("users")
        doc = {
            "id": user_id,
            "name": name,
            "email": email,
            "password_hash": password_hash,
            "telegram_chat_id": None,
            "discount_threshold": discount_threshold,
            "location_pincode": location_pincode,
            "location_lat": location_lat,
            "location_lng": location_lng,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        try:
            await self._db()["users"].insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateEmailError("Email already registered") from exc
        return _doc_to_user(doc)

    async def update_user(self, user_id: int, updates: dict[str, Any]) -> Optional[User]:
        if not updates:
            return await self.get_user_by_id(user_id)

        payload = dict(updates)
        payload["updated_at"] = utc_now()
        try:
            doc = await self._db()["users"].find_one_and_update(
                {"id": user_id},
                {"$set": payload},
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError as exc:
            raise DuplicateEmailError("Email already registered") from exc
        return _doc_to_user(doc) if doc else None

    async def resolve_target_user_id(self, user_email: str | None = None) -> Optional[int]:
        users = self._db()["users"]
        if user_email:
            doc = await users.find_one({"email": user_email.strip()}, {"id": 1})
            if doc is not None:
                return int(doc["id"])

        doc = await users.find_one({"is_active": True}, {"id": 1}, sort=[("id", ASCENDING)])
        return int(doc["id"]) if doc is not None else None

    # ── Deals ─────────────────────────────────────────────────────────────

    @staticmethod
    def _build_deal_filter(
        user_id: int,
        min_discount: Optional[int] = None,
        max_discount: Optional[int] = None,
        platform: Optional[str] = None,
        search: Optional[str] = None,
    ) -> dict[str, Any]:
        flt: dict[str, Any] = {"user_id": user_id, "is_active": True}

        if min_discount is not None or max_discount is not None:
            disc_cond: dict[str, Any] = {}
            if min_discount is not None:
                disc_cond["$gte"] = min_discount
            if max_discount is not None:
                disc_cond["$lte"] = max_discount
            flt["discount_pct"] = disc_cond

        if platform:
            flt["platform"] = _exact_ci_regex(platform)

        if search:
            flt["name"] = _contains_ci_regex(search)

        return flt

    async def reclassify_active_deals(self, classify_fn: Callable[[str], str]) -> int:
        deals_col = self._db()["deals"]
        cursor = deals_col.find({"is_active": True}, {"id": 1, "name": 1, "category": 1})
        ops: list[UpdateOne] = []
        async for doc in cursor:
            new_cat = classify_fn(doc.get("name") or "")
            if doc.get("category") != new_cat:
                ops.append(UpdateOne({"id": doc["id"]}, {"$set": {"category": new_cat}}))
        if ops:
            await deals_col.bulk_write(ops, ordered=False)
        return len(ops)

    async def get_deal_category_counts(
        self,
        *,
        user_id: int,
        min_discount: Optional[int] = None,
        max_discount: Optional[int] = None,
        platform: Optional[str] = None,
        search: Optional[str] = None,
    ) -> dict[Optional[str], int]:
        flt = self._build_deal_filter(
            user_id=user_id,
            min_discount=min_discount,
            max_discount=max_discount,
            platform=platform,
            search=search,
        )
        pipeline = [
            {"$match": flt},
            {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        ]
        counts: dict[Optional[str], int] = {}
        cursor = await self._db()["deals"].aggregate(pipeline)
        async for row in cursor:
            counts[row["_id"]] = int(row["count"])
        return counts

    async def list_deals(
        self,
        *,
        user_id: int,
        page: int,
        per_page: int,
        sort: Optional[str],
        min_discount: Optional[int],
        max_discount: Optional[int],
        platform: Optional[str],
        search: Optional[str],
        category: Optional[str],
        known_categories: list[str],
    ) -> tuple[list[Deal], int]:
        flt = self._build_deal_filter(
            user_id=user_id,
            min_discount=min_discount,
            max_discount=max_discount,
            platform=platform,
            search=search,
        )
        if category and category != "All":
            if category == "Other":
                flt["$or"] = [
                    {"category": "Other"},
                    {"category": None},
                    {"category": {"$nin": known_categories}},
                ]
            else:
                flt["category"] = category

        deals_col = self._db()["deals"]
        total = await deals_col.count_documents(flt)

        if sort == "price_asc":
            sort_spec = [("price", ASCENDING), ("id", ASCENDING)]
        elif sort == "recent":
            sort_spec = [("created_at", DESCENDING), ("id", DESCENDING)]
        else:
            sort_spec = [("discount_pct", DESCENDING), ("id", ASCENDING)]

        offset = (page - 1) * per_page
        cursor = deals_col.find(flt).sort(sort_spec).skip(offset).limit(per_page)
        docs = await cursor.to_list(length=per_page)
        return [_doc_to_deal(d) for d in docs], int(total)

    async def upsert_single_deal(
        self,
        *,
        user_id: int,
        deal_data: dict[str, Any],
        classify_fn: Callable[[str], str],
    ) -> Deal:
        deals_col = self._db()["deals"]
        url_val = deal_data.get("url")
        if url_val:
            existing = await deals_col.find_one({"user_id": user_id, "url": url_val})
            if existing:
                updates = {
                    k: v for k, v in deal_data.items() if k in _MUTABLE_DEAL_FIELDS
                }
                if updates:
                    existing = await deals_col.find_one_and_update(
                        {"id": existing["id"], "user_id": user_id},
                        {"$set": updates},
                        return_document=ReturnDocument.AFTER,
                    )
                return _doc_to_deal(existing)

        now = utc_now()
        payload = {k: v for k, v in deal_data.items() if k in _MUTABLE_DEAL_FIELDS}
        if not payload.get("category"):
            payload["category"] = classify_fn(payload.get("name", ""))
        deal_id = await self._next_id("deals")
        doc = {
            "id": deal_id,
            "user_id": user_id,
            "name": payload["name"],
            "platform": payload["platform"],
            "mrp": float(payload["mrp"]),
            "price": float(payload["price"]),
            "discount_pct": float(payload["discount_pct"]),
            "url": payload.get("url"),
            "image_url": payload.get("image_url"),
            "category": payload.get("category"),
            "created_at": now,
            "is_active": bool(payload.get("is_active", True)),
            "is_favorite": bool(payload.get("is_favorite", False)),
        }
        await deals_col.insert_one(doc)
        return _doc_to_deal(doc)

    async def create_bulk_deals(
        self,
        *,
        user_id: int,
        deals_data: list[dict[str, Any]],
        classify_fn: Callable[[str], str],
    ) -> int:
        if not deals_data:
            return 0
        now = utc_now()
        ids = await self._reserve_ids("deals", len(deals_data))
        docs = []
        for deal_id, raw in zip(ids, deals_data):
            payload = {k: v for k, v in raw.items() if k in _MUTABLE_DEAL_FIELDS}
            if not payload.get("category"):
                payload["category"] = classify_fn(payload.get("name", ""))
            docs.append(
                {
                    "id": deal_id,
                    "user_id": user_id,
                    "name": payload["name"],
                    "platform": payload["platform"],
                    "mrp": float(payload["mrp"]),
                    "price": float(payload["price"]),
                    "discount_pct": float(payload["discount_pct"]),
                    "url": payload.get("url"),
                    "image_url": payload.get("image_url"),
                    "category": payload.get("category"),
                    "created_at": now,
                    "is_active": True,
                    "is_favorite": bool(payload.get("is_favorite", False)),
                }
            )
        await self._db()["deals"].insert_many(docs)
        return len(docs)

    async def toggle_favorite_deal(self, *, user_id: int, deal_id: int) -> Optional[bool]:
        deals_col = self._db()["deals"]
        doc = await deals_col.find_one({"id": deal_id, "user_id": user_id}, {"is_favorite": 1})
        if not doc:
            return None
        new_fav = not bool(doc.get("is_favorite", False))
        await deals_col.update_one(
            {"id": deal_id, "user_id": user_id},
            {"$set": {"is_favorite": new_fav}},
        )
        return new_fav

    async def get_deal_by_id(self, *, user_id: int, deal_id: int) -> Optional[Deal]:
        doc = await self._db()["deals"].find_one({"id": deal_id, "user_id": user_id})
        return _doc_to_deal(doc) if doc else None

    # ── Scan History & Scraper Persistence ────────────────────────────────

    async def list_scan_history(
        self,
        *,
        user_id: int,
        limit: int,
        platform: Optional[str] = None,
    ) -> list[ScanHistory]:
        flt: dict[str, Any] = {"user_id": user_id}
        if platform:
            flt["platform"] = _exact_ci_regex(platform)
        cursor = (
            self._db()["scan_history"]
            .find(flt)
            .sort([("started_at", DESCENDING), ("id", DESCENDING)])
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [_doc_to_scan(d) for d in docs]

    async def create_pending_scans(self, *, user_id: int, platforms: list[str]) -> list[int]:
        if not platforms:
            return []
        now = utc_now()
        ids = await self._reserve_ids("scan_history", len(platforms))
        docs = [
            {
                "id": scan_id,
                "user_id": user_id,
                "platform": plat,
                "scan_type": "scheduled",
                "deals_found": 0,
                "status": ScanStatus.PENDING.value,
                "error_message": None,
                "started_at": now,
                "completed_at": None,
            }
            for scan_id, plat in zip(ids, platforms)
        ]
        await self._db()["scan_history"].insert_many(docs)
        return ids

    async def create_running_scan(
        self,
        *,
        user_id: int,
        platform: str,
        scan_type: str,
    ) -> int:
        now = utc_now()
        scan_id = await self._next_id("scan_history")
        await self._db()["scan_history"].insert_one(
            {
                "id": scan_id,
                "user_id": user_id,
                "platform": platform,
                "scan_type": scan_type,
                "deals_found": 0,
                "status": ScanStatus.RUNNING.value,
                "error_message": None,
                "started_at": now,
                "completed_at": None,
            }
        )
        return scan_id

    async def mark_scan_failed(self, *, scan_id: int, error_message: str) -> None:
        await self._db()["scan_history"].update_one(
            {"id": scan_id},
            {
                "$set": {
                    "status": ScanStatus.FAILED.value,
                    "error_message": error_message,
                    "completed_at": utc_now(),
                }
            },
        )

    async def upsert_deals_and_complete_scan(
        self,
        *,
        user_id: int,
        normalized_platform: str,
        cleaned_list: list[dict[str, Any]],
        urls_to_check: set[str],
        names_to_check: set[str],
        scan_id: Optional[int],
        scan_type: str,
    ) -> int:
        db = self._db()
        deals_col = db["deals"]
        now = utc_now()

        or_clauses: list[dict[str, Any]] = []
        if urls_to_check:
            or_clauses.append({"url": {"$in": list(urls_to_check)}})
        if names_to_check:
            or_clauses.append({"name": {"$in": list(names_to_check)}})

        existing_by_url: dict[str, dict[str, Any]] = {}
        existing_by_name_plat: dict[tuple[str, str], dict[str, Any]] = {}
        if or_clauses:
            cursor = deals_col.find(
                {"user_id": user_id, "$or": or_clauses},
                {"id": 1, "url": 1, "name": 1, "platform": 1},
            )
            async for doc in cursor:
                if doc.get("url"):
                    existing_by_url[doc["url"]] = doc
                existing_by_name_plat[(doc.get("name", ""), doc.get("platform", ""))] = doc

        pending_updates: dict[int, dict[str, Any]] = {}
        pending_inserts: list[dict[str, Any]] = []
        in_batch_by_url: dict[str, dict[str, Any]] = {}
        in_batch_by_name_plat: dict[tuple[str, str], dict[str, Any]] = {}
        saved_count = 0

        for cleaned_data in cleaned_list:
            url_val = cleaned_data.get("url")
            name_plat = (cleaned_data.get("name", ""), cleaned_data.get("platform", ""))

            existing_doc = existing_by_url.get(url_val) if url_val else None
            if not existing_doc:
                existing_doc = existing_by_name_plat.get(name_plat)

            if existing_doc is not None:
                pending_updates[int(existing_doc["id"])] = dict(cleaned_data)
            else:
                batch_doc = in_batch_by_url.get(url_val) if url_val else None
                if batch_doc is None:
                    batch_doc = in_batch_by_name_plat.get(name_plat)

                if batch_doc is not None:
                    batch_doc.update(cleaned_data)
                else:
                    new_doc = {
                        **cleaned_data,
                        "is_favorite": False,
                        "created_at": now,
                    }
                    pending_inserts.append(new_doc)
                    if url_val:
                        in_batch_by_url[url_val] = new_doc
                    in_batch_by_name_plat[name_plat] = new_doc
            saved_count += 1

        bulk_ops: list[UpdateOne | InsertOne] = [
            UpdateOne({"id": deal_id}, {"$set": payload})
            for deal_id, payload in pending_updates.items()
        ]
        if pending_inserts:
            new_ids = await self._reserve_ids("deals", len(pending_inserts))
            for deal_id, doc in zip(new_ids, pending_inserts):
                doc["id"] = deal_id
                bulk_ops.append(InsertOne(doc))

        if bulk_ops:
            await deals_col.bulk_write(bulk_ops, ordered=False)

        if scan_id is not None:
            await db["scan_history"].update_one(
                {"id": scan_id},
                {
                    "$set": {
                        "status": ScanStatus.COMPLETED.value,
                        "deals_found": saved_count,
                        "completed_at": now,
                    }
                },
            )
        else:
            new_scan_id = await self._next_id("scan_history")
            await db["scan_history"].insert_one(
                {
                    "id": new_scan_id,
                    "user_id": user_id,
                    "platform": normalized_platform,
                    "scan_type": scan_type,
                    "deals_found": saved_count,
                    "status": ScanStatus.COMPLETED.value,
                    "error_message": None,
                    "started_at": now,
                    "completed_at": now,
                }
            )

        return saved_count

    async def record_failed_scan(
        self,
        *,
        user_id: int,
        normalized_platform: str,
        error_type: str,
        error_message: str,
        solution: str,
        scan_id: Optional[int],
        scan_type: str,
    ) -> None:
        db = self._db()
        now = utc_now()
        if scan_id is not None:
            await db["scan_history"].update_one(
                {"id": scan_id},
                {
                    "$set": {
                        "status": ScanStatus.FAILED.value,
                        "error_message": error_message,
                        "completed_at": now,
                    }
                },
            )
        else:
            new_scan_id = await self._next_id("scan_history")
            await db["scan_history"].insert_one(
                {
                    "id": new_scan_id,
                    "user_id": user_id,
                    "platform": normalized_platform,
                    "scan_type": scan_type,
                    "deals_found": 0,
                    "status": ScanStatus.FAILED.value,
                    "error_message": error_message,
                    "started_at": now,
                    "completed_at": now,
                }
            )

        error_id = await self._next_id("error_logs")
        await db["error_logs"].insert_one(
            {
                "id": error_id,
                "user_id": user_id,
                "platform": normalized_platform,
                "error_type": error_type,
                "error_message": error_message,
                "solution": solution,
                "resolved": False,
                "occurred_at": now,
                "resolved_at": None,
            }
        )

    # ── Error Logs ────────────────────────────────────────────────────────

    async def list_errors(
        self,
        *,
        user_id: int,
        limit: int,
        resolved: Optional[bool] = None,
        platform: Optional[str] = None,
    ) -> list[ErrorLog]:
        flt: dict[str, Any] = {"user_id": user_id}
        if resolved is not None:
            flt["resolved"] = resolved
        if platform:
            flt["platform"] = _exact_ci_regex(platform)
        cursor = (
            self._db()["error_logs"]
            .find(flt)
            .sort([("occurred_at", DESCENDING), ("id", DESCENDING)])
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        return [_doc_to_error(d) for d in docs]

    async def resolve_error(
        self,
        *,
        user_id: int,
        error_id: int,
        solution: Optional[str] = None,
    ) -> bool:
        updates: dict[str, Any] = {
            "resolved": True,
            "resolved_at": utc_now(),
        }
        if solution:
            updates["solution"] = solution
        res = await self._db()["error_logs"].update_one(
            {"id": error_id, "user_id": user_id},
            {"$set": updates},
        )
        return res.matched_count > 0

    async def log_error(self, *, user_id: int, error_data: dict[str, Any]) -> int:
        error_id = await self._next_id("error_logs")
        payload = {k: v for k, v in error_data.items() if k in _ALLOWED_ERROR_FIELDS}
        await self._db()["error_logs"].insert_one(
            {
                "id": error_id,
                "user_id": user_id,
                "platform": payload["platform"],
                "error_type": payload["error_type"],
                "error_message": payload["error_message"],
                "solution": payload.get("solution"),
                "resolved": bool(payload.get("resolved", False)),
                "occurred_at": utc_now(),
                "resolved_at": None,
            }
        )
        return error_id

    # ── Platform Sessions & Sync Tokens ───────────────────────────────────

    async def get_or_create_sync_token(self, user_id: int) -> str:
        import secrets

        doc = await self._db()["users"].find_one({"id": user_id}, {"cookie_sync_token": 1})
        existing = (doc or {}).get("cookie_sync_token")
        if existing:
            return str(existing)

        token = f"dh_sync_{secrets.token_urlsafe(32)}"
        await self._db()["users"].update_one(
            {"id": user_id},
            {"$set": {"cookie_sync_token": token, "updated_at": utc_now()}},
        )
        return token

    async def rotate_sync_token(self, user_id: int) -> str:
        import secrets

        token = f"dh_sync_{secrets.token_urlsafe(32)}"
        await self._db()["users"].update_one(
            {"id": user_id},
            {"$set": {"cookie_sync_token": token, "updated_at": utc_now()}},
        )
        return token

    async def get_user_by_sync_token(self, sync_token: str) -> Optional[User]:
        cleaned = (sync_token or "").strip()
        if not cleaned:
            return None
        doc = await self._db()["users"].find_one({"cookie_sync_token": cleaned, "is_active": True})
        return _doc_to_user(doc) if doc else None

    async def upsert_platform_session(
        self,
        *,
        platform: str,
        cookie_header: str,
        extra: dict[str, Any] | None = None,
        source: str = "extension",
        status: str = "unknown",
        updated_by_user_id: Optional[int] = None,
    ) -> dict[str, Any]:
        from core.cookie_manager import (
            encrypt_secret,
            extract_extra_from_cookie,
            normalize_platform,
            update_cache,
        )

        norm = normalize_platform(platform)
        cleaned_cookie = (cookie_header or "").strip()
        merged_extra = extract_extra_from_cookie(norm, cleaned_cookie, extra)
        encrypted_extra = {k: encrypt_secret(v) for k, v in merged_extra.items() if v}
        now = utc_now()

        await self._db()["platform_sessions"].update_one(
            {"platform": norm},
            {
                "$set": {
                    "platform": norm,
                    "cookie_encrypted": encrypt_secret(cleaned_cookie),
                    "extra": encrypted_extra,
                    "status": status,
                    "source": source,
                    "updated_by_user_id": updated_by_user_id,
                    "updated_at": now,
                    "last_error": None,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )

        result = {
            "platform": norm,
            "cookie_header": cleaned_cookie,
            "extra": merged_extra,
            "status": status,
            "source": source,
            "updated_at": now,
            "last_validated_at": None,
            "last_error": None,
        }
        update_cache(norm, result)
        return result

    async def list_platform_sessions(self) -> dict[str, dict[str, Any]]:
        from core.cookie_manager import _decode_mongo_doc

        docs = await self._db()["platform_sessions"].find({}).to_list(length=50)
        sessions: dict[str, dict[str, Any]] = {}
        for doc in docs:
            decoded = _decode_mongo_doc(doc)
            if decoded.get("platform"):
                sessions[decoded["platform"]] = decoded
        return sessions

    async def mark_platform_session_status(
        self,
        *,
        platform: str,
        status: str,
        error: Optional[str] = None,
    ) -> None:
        from core.cookie_manager import invalidate_cache, normalize_platform

        norm = normalize_platform(platform)
        now = utc_now()
        await self._db()["platform_sessions"].update_one(
            {"platform": norm},
            {
                "$set": {
                    "platform": norm,
                    "status": status,
                    "last_validated_at": now,
                    "last_error": error,
                },
                "$setOnInsert": {
                    "cookie_encrypted": "",
                    "extra": {},
                    "source": "none",
                    "created_at": now,
                    "updated_at": None,
                },
            },
            upsert=True,
        )
        invalidate_cache(norm)

    async def delete_platform_session(self, platform: str) -> bool:
        from core.cookie_manager import invalidate_cache, normalize_platform

        norm = normalize_platform(platform)
        res = await self._db()["platform_sessions"].delete_one({"platform": norm})
        invalidate_cache(norm)
        return res.deleted_count > 0

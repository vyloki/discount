"""Track previously fetched deals and filter out repeats across scheduled scans."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from typing import Any

DEFAULT_STATE_FILE = Path(__file__).resolve().parent.parent / ".sent_deals_state.json"
_STATE_LOCK = threading.Lock()
_SIGNATURE_FIELDS = ("name", "mrp", "price", "discount_pct")


def get_state_file(state_file: Path | str | None = None) -> Path:
    """Resolve the JSON state file path used to remember the previous fetch."""
    if state_file is not None:
        return Path(state_file)
    override = (os.getenv("DEAL_STATE_FILE") or "").strip()
    return Path(override) if override else DEFAULT_STATE_FILE


def normalize_platform_key(platform: str) -> str:
    """Normalize a platform display name or slug to a canonical lowercase key."""
    return re.sub(r"[\s-]+", "_", (platform or "").strip().lower())


def deal_identity_key(deal: dict[str, Any]) -> str:
    """Build a stable identity key for a deal using platform + URL (or normalized name)."""
    plat = normalize_platform_key(str(deal.get("platform") or ""))
    raw_url = str(deal.get("url") or "").strip().rstrip("/")
    if raw_url:
        return f"{plat}::url::{raw_url}"
    norm_name = re.sub(r"\s+", " ", str(deal.get("name") or "").strip().lower())
    return f"{plat}::name::{norm_name}"


def _safe_float(val: Any) -> float:
    try:
        return round(float(val or 0), 2)
    except (ValueError, TypeError):
        return 0.0


def deal_signature(deal: dict[str, Any]) -> dict[str, Any]:
    """Extract comparable deal details so price/MRP/discount changes trigger a fresh alert."""
    norm_name = re.sub(r"\s+", " ", str(deal.get("name") or "").strip().lower())
    return {
        "name": norm_name,
        "mrp": _safe_float(deal.get("mrp")),
        "price": _safe_float(deal.get("price")),
        "discount_pct": _safe_float(deal.get("discount_pct")),
    }


def _signatures_match(prev_sig: dict[str, Any] | None, curr_sig: dict[str, Any]) -> bool:
    if not isinstance(prev_sig, dict):
        return False
    return all(prev_sig.get(field) == curr_sig.get(field) for field in _SIGNATURE_FIELDS)


def deduplicate_current_deals(deals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Remove duplicate deals within a single scrape batch while preserving order."""
    seen: set[str] = set()
    unique_batch: list[dict[str, Any]] = []
    for deal in deals:
        key = deal_identity_key(deal)
        if key in seen:
            continue
        seen.add(key)
        unique_batch.append(deal)
    return unique_batch


def _load_state_unlocked(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"platforms": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("platforms"), dict):
            return data
    except (OSError, json.JSONDecodeError, ValueError):
        pass
    return {"platforms": {}}


def _save_state_unlocked(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".deal_state_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            json.dump(state, tmp_file, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def filter_unique_deals(
    platform_key: str,
    deals: list[dict[str, Any]],
    state_file: Path | str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """
    Compare current fetch deals against the previous fetch snapshot for a platform.

    Returns:
        (unique_new_or_changed_deals, deduped_current_deals, previous_snapshot_map)
    """
    path = get_state_file(state_file)
    norm_plat = normalize_platform_key(platform_key)

    with _STATE_LOCK:
        state = _load_state_unlocked(path)
        prev_map: dict[str, dict[str, Any]] = dict(state["platforms"].get(norm_plat, {}))

    deduped_current = deduplicate_current_deals(deals)
    unique_deals: list[dict[str, Any]] = []

    for deal in deduped_current:
        key = deal_identity_key(deal)
        curr_sig = deal_signature(deal)
        if not _signatures_match(prev_map.get(key), curr_sig):
            unique_deals.append(deal)

    return unique_deals, deduped_current, prev_map


def commit_platform_snapshot(
    platform_key: str,
    deduped_current: list[dict[str, Any]],
    prev_map: dict[str, dict[str, Any]],
    failed_keys: set[str] | None = None,
    state_file: Path | str | None = None,
    preserve_if_empty: bool = False,
) -> None:
    """
    Persist the current fetch snapshot for a platform after Telegram delivery.
    Any deal that failed to send keeps its prior state so it can be retried next fetch.
    When preserve_if_empty is True and deduped_current is empty, keep prev_map intact
    so midnight/closed-store downtime does not wipe prior deals and cause morning repeats.
    """
    if preserve_if_empty and not deduped_current and prev_map:
        return

    path = get_state_file(state_file)
    norm_plat = normalize_platform_key(platform_key)
    now_iso = datetime.now(timezone.utc).isoformat()
    failed = failed_keys or set()

    next_map: dict[str, dict[str, Any]] = {}
    for deal in deduped_current:
        key = deal_identity_key(deal)
        if key in failed:
            if key in prev_map:
                next_map[key] = prev_map[key]
            continue
        sig = deal_signature(deal)
        sig["updated_at"] = now_iso
        next_map[key] = sig

    with _STATE_LOCK:
        state = _load_state_unlocked(path)
        state["platforms"][norm_plat] = next_map
        _save_state_unlocked(path, state)

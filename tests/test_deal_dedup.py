from datetime import datetime
import sys
import types

sys.path.insert(0, ".")

import pytest
from telegram.error import RetryAfter, TelegramError

from bot import telegram_notifier
from core.deal_tracker import (
    commit_platform_snapshot,
    deal_identity_key,
    filter_unique_deals,
)
from core.service_hours import (
    IST,
    StoreClosedError,
    is_platform_closed,
    is_time_in_window,
    parse_time_window,
    should_preserve_empty_snapshot,
)


def _deal(
    name: str = "Amul Butter 500g",
    platform: str = "BigBasket",
    mrp: float = 280.0,
    price: float = 120.0,
    discount_pct: float = 57.14,
    url: str = "https://www.bigbasket.com/pd/1001",
) -> dict:
    return {
        "name": name,
        "platform": platform,
        "mrp": mrp,
        "price": price,
        "discount_pct": discount_pct,
        "url": url,
    }


def test_first_fetch_then_exact_repeat_and_partial_new(tmp_path, monkeypatch):
    state_file = tmp_path / "state.json"
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))

    d1 = _deal(name="Item A", url="https://example.com/a")
    d2 = _deal(name="Item B", url="https://example.com/b")

    # Fetch 1: both unique
    u1, c1, p1 = filter_unique_deals("bigbasket", [d1, d2])
    assert [d["name"] for d in u1] == ["Item A", "Item B"]
    commit_platform_snapshot("bigbasket", c1, p1)

    # Fetch 2: exact same deals -> 0 unique
    u2, c2, p2 = filter_unique_deals("bigbasket", [d1, d2])
    assert u2 == []
    commit_platform_snapshot("bigbasket", c2, p2)

    # Fetch 3: old Item A + new Item C -> only Item C
    d3 = _deal(name="Item C", url="https://example.com/c")
    u3, c3, p3 = filter_unique_deals("bigbasket", [d1, d3])
    assert [d["name"] for d in u3] == ["Item C"]
    commit_platform_snapshot("bigbasket", c3, p3)

    # Fetch 4: Item B reappears (was absent in Fetch 3) -> Item B is unique vs Fetch 3
    u4, _, _ = filter_unique_deals("bigbasket", [d1, d2, d3])
    assert [d["name"] for d in u4] == ["Item B"]


def test_price_change_normalization_and_in_batch_dedup(tmp_path, monkeypatch):
    state_file = tmp_path / "state.json"
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))

    # Trailing slash + int/float normalization + in-batch duplicate
    d1 = _deal(name="Oil  1L", mrp=200, price=100, discount_pct=50, url="https://example.com/oil/")
    d1_dup = _deal(name="Oil 1L", mrp=200.0, price=100.0, discount_pct=50.0, url="https://example.com/oil")
    u1, c1, p1 = filter_unique_deals("zepto", [d1, d1_dup])
    assert len(u1) == 1
    assert len(c1) == 1
    commit_platform_snapshot("zepto", c1, p1)

    # Same product, no price change, trailing slash removed -> repeated (empty)
    u2, c2, p2 = filter_unique_deals("zepto", [d1_dup])
    assert u2 == []
    commit_platform_snapshot("zepto", c2, p2)

    # Same product, price dropped from 100 to 80 -> unique update
    d1_cheaper = _deal(name="Oil 1L", mrp=200.0, price=80.0, discount_pct=60.0, url="https://example.com/oil")
    u3, c3, p3 = filter_unique_deals("zepto", [d1_cheaper])
    assert len(u3) == 1
    assert u3[0]["price"] == 80.0
    commit_platform_snapshot("zepto", c3, p3)

    # Repeat at 80 -> skipped
    u4, _, _ = filter_unique_deals("zepto", [d1_cheaper])
    assert u4 == []


def test_missing_url_fallback_empty_fetch_and_corrupt_state(tmp_path, monkeypatch):
    state_file = tmp_path / "state.json"
    state_file.write_text("{corrupt json!!!", encoding="utf-8")
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))

    no_url_1 = _deal(name="Fresh   Tomato 1kg", url="")
    no_url_2 = _deal(name="fresh tomato 1kg", url="")

    # Recovers from corrupt file and deduplicates name-based items
    u1, c1, p1 = filter_unique_deals("blinkit", [no_url_1, no_url_2])
    assert len(u1) == 1
    commit_platform_snapshot("blinkit", c1, p1)

    # Repeat name with different casing/spacing -> treated as same
    u2, c2, p2 = filter_unique_deals("blinkit", [no_url_2])
    assert u2 == []
    commit_platform_snapshot("blinkit", c2, p2)

    # Empty fetch clears prior snapshot -> reappearing deal triggers again
    u3, c3, p3 = filter_unique_deals("blinkit", [])
    assert u3 == []
    commit_platform_snapshot("blinkit", c3, p3)

    u4, _, _ = filter_unique_deals("blinkit", [no_url_1])
    assert len(u4) == 1


def test_failed_telegram_delivery_retried_next_fetch(tmp_path, monkeypatch):
    state_file = tmp_path / "state.json"
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))

    d1 = _deal(name="Deal OK", url="https://example.com/ok")
    d2 = _deal(name="Deal Fail", url="https://example.com/fail")

    u1, c1, p1 = filter_unique_deals("amazon", [d1, d2])
    assert len(u1) == 2

    # Simulate Deal Fail failing to send to Telegram
    failed = {deal_identity_key(d2)}
    commit_platform_snapshot("amazon", c1, p1, failed_keys=failed)

    # Next fetch with same deals: Deal OK is skipped, Deal Fail is retried
    u2, _, _ = filter_unique_deals("amazon", [d1, d2])
    assert [d["name"] for d in u2] == ["Deal Fail"]


def test_telegram_batch_escaping_retry_and_zero_messages_on_empty(monkeypatch):
    sent_messages: list[str] = []
    call_counter = {"n": 0}

    class FakeBot:
        def __init__(self, token: str):
            self.token = token

        async def send_message(self, chat_id: str, text: str, parse_mode: str, disable_web_page_preview: bool):
            call_counter["n"] += 1
            if call_counter["n"] == 1:
                raise RetryAfter(0.01)
            if "FAIL_THIS" in text:
                raise TelegramError("Simulated error")
            sent_messages.append(text)

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "dummy-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setattr(telegram_notifier, "Bot", FakeBot)

    # Empty unique_deals -> sends 0 messages
    sent_count, failed = telegram_notifier.send_unique_deals_batch("BigBasket", [], 5, 50)
    assert sent_count == 0
    assert failed == set()
    assert sent_messages == []

    # Special HTML chars escaped + RetryAfter recovers + partial failure tracked
    d_ok = _deal(name="Fruits & Veg <Fresh>", url="https://example.com/item?a=1&b=2")
    d_fail = _deal(name="FAIL_THIS item", url="https://example.com/fail")

    sent_count, failed = telegram_notifier.send_unique_deals_batch("BigBasket", [d_ok, d_fail], 4, 50)
    assert sent_count == 1
    assert failed == {deal_identity_key(d_fail)}
    # 1 deal alert + 1 summary message
    assert len(sent_messages) == 2
    assert "Fruits &amp; Veg &lt;Fresh&gt;" in sent_messages[0]
    assert "a=1&amp;b=2" in sent_messages[0]
    assert "Sent <b>1</b> new unique deal (out of 4 active)" in sent_messages[1]


def test_main_run_all_dedup_and_exception_preservation(tmp_path, monkeypatch):
    import main as app_main

    state_file = tmp_path / "main_state.json"
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "dummy-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")

    sent_messages: list[str] = []

    class FakeBot:
        def __init__(self, token: str):
            self.token = token

        async def send_message(self, chat_id: str, text: str, parse_mode: str, disable_web_page_preview: bool):
            sent_messages.append(text)

    monkeypatch.setattr(telegram_notifier, "Bot", FakeBot)

    cycle_data = {
        "step": 1,
        "should_fail": False,
    }

    def fake_scrape(threshold: int = 50):
        if cycle_data["should_fail"]:
            raise RuntimeError("HTTP 429 rate limit")
        if cycle_data["step"] == 1:
            return [_deal(name="Milk 1L", url="https://example.com/milk")]
        if cycle_data["step"] == 2:
            return [_deal(name="Milk 1L", url="https://example.com/milk")]
        return [
            _deal(name="Milk 1L", url="https://example.com/milk"),
            _deal(name="Paneer 200g", url="https://example.com/paneer"),
        ]

    fake_mod = types.SimpleNamespace(scrape=fake_scrape)
    monkeypatch.setattr(app_main, "PLATFORMS", [("bigbasket", "scrapers.fake_bb", "BigBasket")])
    monkeypatch.setattr(app_main.importlib, "import_module", lambda path: fake_mod)

    # Cycle 1: sends Milk 1L alert + summary (2 messages)
    app_main.run_all(save_db=False)
    assert len(sent_messages) == 2

    # Cycle 2: identical deals -> sends 0 messages
    cycle_data["step"] = 2
    sent_messages.clear()
    app_main.run_all(save_db=False)
    assert sent_messages == []

    # Cycle 3 (failure): scraper fails -> 0 messages AND snapshot preserved
    cycle_data["should_fail"] = True
    app_main.run_all(save_db=False)
    assert sent_messages == []

    # Cycle 4 (recovery with Milk 1L + Paneer 200g): Milk 1L NOT repeated, only Paneer 200g sent + summary
    cycle_data["should_fail"] = False
    cycle_data["step"] = 3
    app_main.run_all(save_db=False)
    assert len(sent_messages) == 2
    assert "Paneer 200g" in sent_messages[0]
    assert "Milk 1L" not in sent_messages[0]


def test_service_hours_windows_and_midnight_wrap(monkeypatch):
    parsed = parse_time_window("23:30-06:00")
    assert parsed is not None
    start, end = parsed
    assert is_time_in_window(datetime(2026, 12, 4, 23, 30, tzinfo=IST).time(), start, end) is True
    assert is_time_in_window(datetime(2026, 12, 4, 1, 15, tzinfo=IST).time(), start, end) is True
    assert is_time_in_window(datetime(2026, 12, 4, 6, 0, tzinfo=IST).time(), start, end) is False
    assert is_time_in_window(datetime(2026, 12, 4, 14, 0, tzinfo=IST).time(), start, end) is False

    monkeypatch.setenv("PLATFORM_CLOSED_HOURS", "bigbasket:00:00-06:00,flipkart-minutes:23:30-06:00")
    monkeypatch.delenv("QUIET_HOURS", raising=False)

    midnight = datetime(2026, 12, 4, 1, 0, tzinfo=IST)
    morning = datetime(2026, 12, 4, 6, 30, tzinfo=IST)

    assert is_platform_closed("bigbasket", now=midnight) == (True, "00:00-06:00")
    assert is_platform_closed("flipkart_minutes", now=midnight) == (True, "23:30-06:00")
    assert is_platform_closed("amazon", now=midnight) == (False, None)
    assert is_platform_closed("bigbasket", now=morning) == (False, None)

    monkeypatch.delenv("MIDNIGHT_PRESERVE_EMPTY_HOURS", raising=False)
    assert should_preserve_empty_snapshot(now=midnight) is True
    assert should_preserve_empty_snapshot(now=morning) is False


def test_midnight_empty_fetch_preserves_snapshot_prevents_morning_spam(tmp_path, monkeypatch):
    state_file = tmp_path / "midnight_state.json"
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))

    night_deal = _deal(name="Basmati Rice 5kg", url="https://example.com/rice")
    u1, c1, p1 = filter_unique_deals("instamart", [night_deal])
    assert len(u1) == 1
    commit_platform_snapshot("instamart", c1, p1, preserve_if_empty=False)

    # Store closes at 1:00 AM and returns [] -> preserve_if_empty=True keeps snapshot
    u_mid, c_mid, p_mid = filter_unique_deals("instamart", [])
    assert u_mid == []
    commit_platform_snapshot("instamart", c_mid, p_mid, preserve_if_empty=True)

    # Store reopens at 6:30 AM with the exact same deal -> NOT re-sent!
    u_am, _, _ = filter_unique_deals("instamart", [night_deal])
    assert u_am == []

    # If a genuinely new deal also appears at 6:30 AM, only the new deal is sent
    new_am = _deal(name="Ghee 1L", url="https://example.com/ghee")
    u_am2, _, _ = filter_unique_deals("instamart", [night_deal, new_am])
    assert [d["name"] for d in u_am2] == ["Ghee 1L"]


def test_main_handles_closed_hours_and_store_closed_error(tmp_path, monkeypatch):
    import main as app_main

    state_file = tmp_path / "closed_state.json"
    monkeypatch.setenv("DEAL_STATE_FILE", str(state_file))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "dummy-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")

    sent_messages: list[str] = []
    recorded_errors: list[tuple] = []

    class FakeBot:
        def __init__(self, token: str):
            self.token = token

        async def send_message(self, chat_id: str, text: str, parse_mode: str, disable_web_page_preview: bool):
            sent_messages.append(text)

    monkeypatch.setattr(telegram_notifier, "Bot", FakeBot)
    monkeypatch.setattr(app_main, "_resolve_db_user_id", lambda: 1)
    monkeypatch.setattr(app_main, "_record_error_sync", lambda *args: recorded_errors.append(args))

    # Seed prior snapshot for both platforms
    bb_deal = _deal(name="BB Oats", platform="BigBasket", url="https://example.com/oats")
    fk_deal = _deal(name="FK Mango", platform="Flipkart Minutes", url="https://example.com/mango")
    _, c_bb, p_bb = filter_unique_deals("bigbasket", [bb_deal])
    commit_platform_snapshot("bigbasket", c_bb, p_bb)
    _, c_fk, p_fk = filter_unique_deals("flipkart_minutes", [fk_deal])
    commit_platform_snapshot("flipkart_minutes", c_fk, p_fk)

    bb_called = {"count": 0}

    def bb_scrape(threshold: int = 50):
        bb_called["count"] += 1
        return [bb_deal]

    def fk_scrape(threshold: int = 50):
        raise StoreClosedError("Flipkart Minutes closed for midnight")

    mods = {
        "scrapers.fake_bb": types.SimpleNamespace(scrape=bb_scrape),
        "scrapers.fake_fk": types.SimpleNamespace(scrape=fk_scrape),
    }
    monkeypatch.setattr(
        app_main,
        "PLATFORMS",
        [
            ("bigbasket", "scrapers.fake_bb", "BigBasket"),
            ("flipkart_minutes", "scrapers.fake_fk", "Flipkart Minutes"),
        ],
    )
    monkeypatch.setattr(app_main.importlib, "import_module", lambda path: mods[path])
    monkeypatch.setattr(
        app_main,
        "is_platform_closed",
        lambda key: (True, "00:00-06:00") if key == "bigbasket" else (False, None),
    )

    total = app_main.run_all(save_db=True)
    assert total == 0
    assert bb_called["count"] == 0  # Skipped before invoking scraper
    assert sent_messages == []
    assert recorded_errors == []

    # Both snapshots remain intact when stores reopen with the same deals
    u_bb, _, _ = filter_unique_deals("bigbasket", [bb_deal])
    u_fk, _, _ = filter_unique_deals("flipkart_minutes", [fk_deal])
    assert u_bb == []
    assert u_fk == []


def test_bigbasket_all_204_raises_store_closed_error(monkeypatch):
    import asyncio
    from scrapers import bigbasket

    monkeypatch.setattr(bigbasket, "BB_COOKIE", "session=dummy")

    class FakeResp:
        def __init__(self, status_code: int):
            self.status_code = status_code
            self.headers = {"content-type": "application/json"}
            self.content = b""

        def json(self):
            return {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, *args, **kwargs):
            return FakeResp(204)

    monkeypatch.setattr(bigbasket.httpx, "AsyncClient", FakeAsyncClient)
    with pytest.raises(StoreClosedError):
        asyncio.run(bigbasket._scrape_async(50))



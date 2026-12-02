from fastapi import APIRouter, Depends, Query, HTTPException
import asyncio

from ..auth import get_current_user

router = APIRouter(tags=["Search"])


@router.get("/")
async def search_across_platforms(
    q: str = Query(..., min_length=1, description="Search query"),
    current_user=Depends(get_current_user),
):
    """
    Search for a product across all supported platforms (BigBasket, Zepto,
    Blinkit, Instamart, Amazon, Flipkart Minutes) and return results with the cheapest option flagged.
    """
    if not q.strip():
        raise HTTPException(status_code=400, detail="Search query cannot be empty")

    platform_display_names = {
        "bigbasket": "BigBasket",
        "zepto": "Zepto",
        "blinkit": "Blinkit",
        "instamart": "Instamart",
        "amazon": "Amazon",
        "flipkart_minutes": "Flipkart Minutes",
    }

    async def _search_platform(platform: str) -> list[dict]:
        """Run a single platform search in a thread (scrapers are sync)."""
        try:
            if platform == "bigbasket":
                from scrapers.bigbasket import search_product
            elif platform == "zepto":
                from scrapers.zepto import search_product
            elif platform == "blinkit":
                from scrapers.blinkit import search_product
            elif platform == "instamart":
                from scrapers.instamart import search_product
            elif platform == "amazon":
                from scrapers.amazon import search_product
            elif platform == "flipkart_minutes":
                from scrapers.flipkart_minutes import search_product
            else:
                return []

            results = await asyncio.to_thread(search_product, q.strip())
            display_name = platform_display_names.get(platform, platform.capitalize())
            cleaned_results = []
            for r in results:
                cleaned = {k: v for k, v in r.items() if not k.startswith("_")}
                cleaned["platform"] = display_name
                cleaned_results.append(cleaned)
            return cleaned_results
        except Exception as e:
            print(f"[Search] {platform} error: {e}")
            return []

    # Run all searches in parallel
    all_results = await asyncio.gather(
        _search_platform("bigbasket"),
        _search_platform("zepto"),
        _search_platform("blinkit"),
        _search_platform("instamart"),
        _search_platform("amazon"),
        _search_platform("flipkart_minutes"),
    )

    # Flatten results
    flat: list[dict] = []
    for batch in all_results:
        flat.extend(batch)

    # Determine cheapest
    cheapest = None
    if flat:
        valid = [r for r in flat if r.get("price") and r["price"] > 0]
        if valid:
            cheapest_item = min(valid, key=lambda x: x["price"])
            cheapest = {
                "platform": cheapest_item["platform"],
                "name": cheapest_item.get("name", ""),
                "price": cheapest_item["price"],
            }

    # Mark each result as cheapest or not
    for r in flat:
        r["is_cheapest"] = (
            cheapest is not None
            and r.get("price") == cheapest["price"]
            and r.get("platform") == cheapest["platform"]
        )

    return {
        "query": q.strip(),
        "total": len(flat),
        "results": flat,
        "cheapest": cheapest,
    }

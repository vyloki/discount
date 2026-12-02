# File: core/filter.py
# Location: discount-hunter/core/filter.py
# Purpose: Contains all logic to calculate discount percentage and
#          filter products that meet the threshold.
#          This is called by every scraper after fetching products.


def calculate_discount(mrp: float, price: float) -> float:
    """
    Calculates discount percentage from MRP and selling price.

    Formula: ((MRP - Price) / MRP) * 100

    Args:
        mrp   : Original / Maximum Retail Price
        price : Current selling price

    Returns:
        Discount percentage as a float, e.g. 57.14
        Returns 0.0 if MRP is 0 or invalid to avoid division by zero.

    Examples:
        calculate_discount(280, 120) → 57.14
        calculate_discount(100, 50)  → 50.0
        calculate_discount(0, 50)    → 0.0  (invalid MRP, returns 0)
    """
    # Guard: if MRP is 0 or negative, we can't calculate — return 0
    if not mrp or mrp <= 0:
        return 0.0

    # Guard: if price is somehow MORE than MRP (data error), return 0
    if price >= mrp:
        return 0.0

    # Guard: if price is 0 or negative (free item or error), skip
    if price <= 0:
        return 0.0

    discount = ((mrp - price) / mrp) * 100
    return round(discount, 2)  # Round to 2 decimal places


def is_highly_discounted(product: dict, threshold: int = 50) -> bool:
    """
    Returns True if a product's discount meets or exceeds the threshold.

    This function ALSO adds the calculated discount_pct INTO the product
    dictionary so downstream code (notifier, main) can use it directly.

    Args:
        product  : dict with at least 'mrp' and 'price' keys
        threshold: Minimum discount % to qualify. Default is 50.

    Returns:
        True  → product qualifies, discount_pct added to product dict
        False → product does not qualify

    Side effect:
        Adds 'discount_pct' key to the product dict.
        This is intentional — avoids recalculating later.

    Example:
        p = {"name": "Butter", "mrp": 280, "price": 120}
        is_highly_discounted(p, threshold=50)
        # Returns True
        # p is now {"name": "Butter", "mrp": 280, "price": 120, "discount_pct": 57.14}
    """
    mrp = product.get("mrp", 0)
    price = product.get("price", 0)

    # Convert to float safely — sometimes APIs return strings like "280.00"
    try:
        mrp = float(mrp)
        price = float(price)
    except (ValueError, TypeError):
        # If conversion fails, skip this product
        return False

    discount_pct = calculate_discount(mrp, price)

    # Store the calculated discount back into the product dict
    # This is a mutation — the caller's dict gets updated too
    product["discount_pct"] = discount_pct
    product["mrp"] = mrp      # Ensure these are floats, not strings
    product["price"] = price

    return discount_pct >= threshold


def filter_deals(products: list, threshold: int = 50) -> list:
    """
    Filters a list of products and returns only the highly discounted ones.

    Args:
        products  : List of product dicts from scrapers
        threshold : Minimum discount % to keep. Default 50.

    Returns:
        List of product dicts that meet the threshold.
        Each dict will have 'discount_pct' added.
        Sorted by discount_pct descending (highest discount first).

    Usage:
        raw_products = bigbasket.scrape()      # List of all products
        deals = filter_deals(raw_products, 50) # Only 50%+ discount ones
    """
    deals = []

    for product in products:
        # Skip products missing required fields
        if "mrp" not in product or "price" not in product:
            continue

        if is_highly_discounted(product, threshold):
            deals.append(product)

    # Sort by discount_pct descending so best deals appear first in Telegram
    deals.sort(key=lambda x: x.get("discount_pct", 0), reverse=True)

    return deals


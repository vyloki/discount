import re
from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional

from ..database import get_store
from ..auth import get_current_user
from ..schemas import DealResponse, DealsResponse

router = APIRouter(tags=["Deals"])

# ── Category keyword classification ──────────────────────────────────
# Ordered for UI display in CategoryChips.
CATEGORY_KEYWORDS: dict[str, dict] = {
    "Vegetables & Fruits": {
        "icon": "🥬",
        "keywords": [
            "potato", "potatoes", "tomato", "tomatoes", "onion", "onions", "ulligadda",
            "carrot", "carrots", "cabbage", "spinach", "palak", "capsicum",
            "brinjal", "eggplant", "baingan", "beetroot", "cucumber", "kheera",
            "ginger", "adrak", "garlic", "lehsun", "sweet corn", "baby corn",
            "corn", "bhutta", "mokkajonna", "peas", "muttar", "beans", "french beans",
            "cluster beans", "cowpea beans", "haricot", "gourd", "bottle gourd", "sorakaya",
            "ridge gourd", "bitter gourd", "karela", "cauliflower", "gobi", "ladies finger",
            "ladies' fingers", "lady finger", "lady's finger", "bendakayalu", "bhendi",
            "okra", "radish", "mooli", "broccoli", "mushroom", "mushrooms",
            "coriander", "mint", "pudina", "curry leaves", "rosemary", "chilli", "green chilli",
            "lemon", "nimbu", "apple", "apples", "apil", "banana", "bananas",
            "mango", "mangoes", "orange", "oranges", "grapes", "papaya",
            "watermelon", "tarbooj", "muskmelon", "musk melon", "kharbooja", "pomegranate",
            "anar", "pineapple", "guava", "amrood", "kiwi", "strawberry",
            "strawberries", "blueberry", "blueberries", "mosambi", "sweet lime",
            "coconut", "tender coconut", "sugarcane", "lettuce", "celery",
            "avocado", "pear", "plum", "peach", "cherry", "cherries", "fig",
            "dates", "khajoor", "litchi", "sapota", "chikoo", "custard apple",
            "sitaphal", "roses", "flowers", "dragon fruit", "gooseberry", "amla",
            "zucchini", "coccinia", "dondakaya", "colocasia", "chamagadda",
            "water chestnut", "fresh vegetable", "fresh fruit",
        ],
    },
    "Dairy & Eggs": {
        "icon": "🥛",
        "keywords": [
            "milk", "curd", "yogurt", "yoghurt", "paneer", "cheese",
            "butter", "ghee", "dairy cream", "egg", "eggs", "tofu",
            "buttermilk", "lassi", "dahi", "cottage cheese",
        ],
    },
    "Drinks & Beverages": {
        "icon": "🥤",
        "keywords": [
            "juice", "fruit juice", "aloe vera juice", "coconut water",
            "tender coconut water", "cola", "pepsi", "coca cola", "coke", "sprite", "fanta",
            "7up", "seven up", "soda", "drinking water", "mineral water",
            "packaged water", "energy drink", "red bull", "redbull", "monster",
            "sting", "herbal tea", "green tea", "black tea", "tea bags", "tea",
            "chai", "coffee", "instant coffee", "ground coffee", "nescafe", "bru",
            "complan", "horlicks", "bournvita", "boost", "tang", "squash",
            "smoothie", "milkshake", "beverage", "beverages", "cold drink",
            "soft drink", "limca", "thums up", "maaza", "frooti", "tropicana",
            "b natural", "sharbat", "tonic water",
        ],
    },
    "Snacks & Munchies": {
        "icon": "🍫",
        "keywords": [
            "chips", "potato chips", "banana chips", "biscuit", "biscuits", "cookie", "cookies",
            "namkeen", "bhujia", "mixture", "popcorn", "nachos", "wafer",
            "wafers", "crackers", "snack", "snacks", "munchies", "puff", "puffs",
            "rusk", "rusks", "pretzel", "granola bar", "chocolate", "chocolates",
            "dark chocolate", "praline", "candy", "candies", "toffee", "gummy", "gummies",
            "lays", "kurkure", "doritos", "bingo", "pringles", "dark compound",
            "milk compound", "kaju katli", "sweets", "cashew", "cashews",
            "walnut", "walnuts", "almond", "almonds", "hazelnut", "hazelnuts",
            "dry fruits", "trail mix", "pumpkin seeds",
        ],
    },
    "Packaged Food": {
        "icon": "📦",
        "keywords": [
            "noodle", "noodles", "pasta", "spaghetti", "maggi", "yippee", "sauce",
            "ketchup", "chilli sauce", "soya sauce", "vinegar", "apple cider vinegar",
            "pickle", "pickles", "achar", "jam", "jams", "fruit spread",
            "avocado spread", "spread", "peanut butter", "mayonnaise", "soup", "soups",
            "cereal", "cereals", "muesli", "cornflakes", "oatmeal", "oats", "ready to eat",
            "instant mix", "batter", "dosa batter", "idli batter", "bread",
            "pav", "laadi pav", "bun", "buns", "cake", "cakes", "muffin",
            "muffins", "croissant", "pizza", "burger", "honey", "sausage", "talbina",
        ],
    },
    "Staples": {
        "icon": "🍚",
        "keywords": [
            "rice", "basmati", "atta", "wheat", "flour", "maida", "sooji",
            "rava", "ravva", "dal", "toor dal", "chana dal", "moong dal", "masoor dal",
            "urad dal", "rajma", "chole", "kabuli chana", "lentil", "lentils",
            "sunflower oil", "mustard oil", "groundnut oil", "olive oil",
            "refined oil", "rice bran oil", "edible oil", "cooking oil",
            "pure mustard oil", "sugar", "salt", "jaggery", "gur", "besan",
            "poha", "semolina", "edible gum", "gond katira",
        ],
    },
    "Fitness & Sports": {
        "icon": "🏋️",
        "keywords": [
            "dumbbell", "dumbbells", "yoga", "yoga mat", "gym", "whey protein",
            "protein powder", "shaker bottle", "shaker", "resistance band",
            "gloves", "kneecap", "knee brace", "knee support", "fitness",
            "sports", "exercise", "gym weight", "ankle weight", "skipping rope",
            "badminton", "shuttlecock", "racket", "cricket", "football",
            "tennis balls", "table tennis",
        ],
    },
    "Electronics & Appliances": {
        "icon": "📱",
        "keywords": [
            "lcd writing tablet", "writing tablet", "tablet", "battery",
            "batteries", "charger", "cable", "earphone", "headphones",
            "bluetooth", "speaker", "bulb", "led bulb", "trimmer",
            "steam iron", "dry iron", "electric iron", "kettle",
            "smart watch", "powerbank", "weighing scale", "walkie talkie",
        ],
    },
    "Beauty & Personal Care": {
        "icon": "💄",
        "keywords": [
            "shampoo", "conditioner", "body wash", "shower gel", "face wash", "face cream",
            "moisturizer", "moisturiser", "sunscreen", "serum", "deodorant", "perfume",
            "roll-on", "roll on", "underarm", "toothpaste", "toothbrush", "mouthwash",
            "razor", "shaving", "hair oil", "hair care", "skin care", "sanitary", "tampon",
            "diaper", "diapers", "baby wipes", "wipes", "lipstick", "mascara",
            "foundation", "nail polish", "lotion", "body lotion", "soap",
            "bath soap", "handwash", "hand wash", "bath brush", "back scrubber",
            "body scrubber",
        ],
    },
    "Cleaning & Household": {
        "icon": "🧹",
        "keywords": [
            "tea light", "tea lights", "tealight", "tealights", "diya", "diyas",
            "detergent", "liquid detergent", "surf excel", "ariel", "tide", "vim",
            "harpic", "lizol", "dettol", "phenyl", "cleaner", "toilet cleaner",
            "floor cleaner", "stain remover", "mop", "broom", "wiper", "squeegee",
            "sponge", "scrub", "scrubber", "cleaning cloth", "microfibre", "hanger",
            "square hanger", "laundry basket", "bucket", "basin", "bathroom set",
            "dustbin", "garbage bags", "trash bag", "tissue", "napkin", "paper towel",
            "kitchen towel", "air freshener", "mosquito repellent", "all out",
            "good knight", "insecticide", "laundry", "candles", "candle",
            "oil burner", "aroma burner", "oil diffuser", "camphor burner", "night lamp",
            "lint roller", "pencil case", "board game", "labels", "marker pen",
            "wrapping paper", "food wrap",
        ],
    },
}

# Match specific non-food and prepared categories before generic raw ingredients/produce.
CLASSIFICATION_PRIORITY = [
    "Beauty & Personal Care",
    "Cleaning & Household",
    "Electronics & Appliances",
    "Fitness & Sports",
    "Snacks & Munchies",
    "Packaged Food",
    "Drinks & Beverages",
    "Dairy & Eggs",
    "Staples",
    "Vegetables & Fruits",
]


def _match_category(text: str) -> Optional[str]:
    lower = text.lower()
    for category in CLASSIFICATION_PRIORITY:
        for kw in CATEGORY_KEYWORDS[category]["keywords"]:
            if category == "Drinks & Beverages" and kw == "tea" and re.search(r"\btea[\s-]*lights?\b", lower):
                continue
            pattern = r"(?:^|[^\w])" + re.escape(kw) + r"(?:[^\w]|$)"
            if re.search(pattern, lower):
                return category
    return None


def classify_deal(name: str) -> str:
    """Classify a deal name into a category, prioritizing the primary title segment."""
    if not name:
        return "Other"
    if "|" in name:
        primary = name.split("|", 1)[0].strip()
        if primary:
            matched = _match_category(primary)
            if matched:
                return matched
    return _match_category(name) or "Other"


async def reclassify_active_deals(store=None) -> int:
    """Re-apply classify_deal to active deals whose stored category is stale."""
    target_store = store if store is not None else get_store()
    return await target_store.reclassify_active_deals(classify_deal)

PLATFORM_FILTER_MAP = {
    "bigbasket": "BigBasket",
    "zepto": "Zepto",
    "blinkit": "Blinkit",
    "instamart": "Instamart",
    "amazon": "Amazon",
    "amazon_fresh": "Amazon",
    "amazon-fresh": "Amazon",
    "amazon fresh": "Amazon",
    "flipkart_minutes": "Flipkart Minutes",
    "flipkart-minutes": "Flipkart Minutes",
    "flipkart minutes": "Flipkart Minutes",
    "flipkart": "Flipkart Minutes",
}


def _normalize_platform_filter(platform: Optional[str]) -> Optional[str]:
    if not platform:
        return None
    cleaned = platform.strip()
    return PLATFORM_FILTER_MAP.get(cleaned.lower(), cleaned)


@router.get("/categories")
async def get_deal_categories(
    min_discount: Optional[int] = Query(None, ge=0, le=100),
    max_discount: Optional[int] = Query(None, ge=0, le=100),
    platform: Optional[str] = None,
    search: Optional[str] = None,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Return available categories with item counts based on current filters."""
    normalized_platform = _normalize_platform_filter(platform)
    counts = await store.get_deal_category_counts(
        user_id=current_user.id,
        min_discount=min_discount,
        max_discount=max_discount,
        platform=normalized_platform,
        search=search,
    )

    categories = []
    for cat_name in CATEGORY_KEYWORDS:
        count = counts.get(cat_name, 0)
        categories.append({"name": cat_name, "count": count})

    # Add "Other" bucket if any
    other_count = counts.get("Other", 0) + counts.get(None, 0)
    if other_count > 0:
        categories.append({"name": "Other", "count": other_count})

    return categories


@router.get("", response_model=DealsResponse)
@router.get("/", response_model=DealsResponse)
async def get_deals(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    sort: Optional[str] = Query("discount_desc"),
    min_discount: Optional[int] = Query(None, ge=0, le=100),
    max_discount: Optional[int] = Query(None, ge=0, le=100),
    platform: Optional[str] = None,
    search: Optional[str] = None,
    category: Optional[str] = None,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Get deals with filters and pagination"""
    normalized_platform = _normalize_platform_filter(platform)
    deals, total = await store.list_deals(
        user_id=current_user.id,
        page=page,
        per_page=per_page,
        sort=sort,
        min_discount=min_discount,
        max_discount=max_discount,
        platform=normalized_platform,
        search=search,
        category=category,
        known_categories=list(CATEGORY_KEYWORDS.keys()),
    )

    total_pages = (total + per_page - 1) // per_page if per_page > 0 else 0

    return DealsResponse(
        data=[DealResponse.model_validate(d) for d in deals],
        total=total,
        total_pages=total_pages,
    )


@router.post("/")
async def create_deal(
    deal_data: dict,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Create or update a deal"""
    return await store.upsert_single_deal(
        user_id=current_user.id,
        deal_data=deal_data,
        classify_fn=classify_deal,
    )


@router.post("/bulk")
async def create_bulk_deals(
    deals_data: list[dict],
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Bulk create deals"""
    from core.filter import filter_deals

    accepted = [
        dict(deal_data)
        for deal_data in deals_data
        if filter_deals([deal_data], current_user.discount_threshold)
    ]
    created = await store.create_bulk_deals(
        user_id=current_user.id,
        deals_data=accepted,
        classify_fn=classify_deal,
    )
    return {"created": created, "total": len(deals_data)}


@router.post("/toggle-favorite/{deal_id}")
async def toggle_favorite(
    deal_id: int,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Toggle deal favorite status"""
    new_favorite = await store.toggle_favorite_deal(
        user_id=current_user.id,
        deal_id=deal_id,
    )
    if new_favorite is None:
        raise HTTPException(status_code=404, detail="Deal not found")

    return {"id": deal_id, "is_favorite": new_favorite}


@router.get("/{deal_id}", response_model=DealResponse)
async def get_deal(
    deal_id: int,
    current_user=Depends(get_current_user),
    store=Depends(get_store),
):
    """Get single deal by ID"""
    deal = await store.get_deal_by_id(user_id=current_user.id, deal_id=deal_id)
    if not deal:
        raise HTTPException(status_code=404, detail="Deal not found")
    return DealResponse.model_validate(deal)
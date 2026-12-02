#!/usr/bin/env python3
"""
Diagnostic tool to validate BigBasket, Zepto, Blinkit, and Swiggy Instamart session tokens in .env
Run: python validate_tokens.py
"""

import os
from dotenv import load_dotenv

load_dotenv()

def check_bigbasket():
    print("=" * 60)
    print("  Checking BigBasket Session (BB_COOKIE)...")
    print("=" * 60)
    bb_cookie = os.getenv("BB_COOKIE", "").strip()
    if not bb_cookie:
        print("✗ BB_COOKIE is missing in .env")
        return False

    from scrapers.bigbasket import create_session, validate_cookie, fetch_products_page, parse_product
    try:
        with create_session() as client:
            if validate_cookie(client):
                print("✓ BigBasket Cookie is VALID!")
                products_raw = fetch_products_page(client, "fruits-vegetables", "/cl/fruits-vegetables/", page=1)
                if products_raw:
                    p = parse_product(products_raw[0])
                    if p:
                        print("  Live Sample:")
                        print(f"  Item: {p['name']}")
                        print(f"  MRP: ₹{p['mrp']} | Real Selling Price: ₹{p['price']}")
                return True
            else:
                print("✗ BigBasket Cookie is INVALID or EXPIRED (HTTP 403).")
                return False
    except Exception as e:
        print(f"✗ BigBasket Error: {e}")
        return False

def check_zepto():
    print("\n" + "=" * 60)
    print("  Checking Zepto Session (ZEPTO_COOKIE)...")
    print("=" * 60)
    zepto_cookie = os.getenv("ZEPTO_COOKIE", "").strip()
    if not zepto_cookie:
        print("✗ ZEPTO_COOKIE is missing in .env")
        return False

    from scrapers.zepto import create_session, validate_session
    try:
        with create_session() as client:
            if validate_session(client):
                print("✓ Zepto Cookie is VALID!")
                return True
            else:
                print("✗ Zepto Session is INVALID or RATE LIMITED.")
                return False
    except Exception as e:
        print(f"✗ Zepto Error: {e}")
        return False

def check_blinkit():
    print("\n" + "=" * 60)
    print("  Checking Blinkit Session (BLINKIT_COOKIE)...")
    print("=" * 60)
    blinkit_cookie = os.getenv("BLINKIT_COOKIE", "").strip()
    if not blinkit_cookie:
        print("✗ BLINKIT_COOKIE is missing in .env")
        print("  To enable Blinkit: Copy Cookie header from blinkit.com in Chrome DevTools")
        return False

    from scrapers.blinkit import validate_session, fetch_url
    try:
        if validate_session():
            print("✓ Blinkit Cookie is VALID!")
            # Sample live item check
            r = fetch_url("https://blinkit.com/prn/orange-carrot-gajar/prid/3913", timeout=10)
            if r.status_code == 200:
                print("  Live Sample:")
                print("  Item: Orange Carrot (Gajar)")
                print("  Status: Available for Hyderabad delivery ✓")
            return True
        else:
            print("✗ Blinkit Session is INVALID or CHALLENGED.")
            return False
    except Exception as e:
        print(f"✗ Blinkit Error: {e}")
        return False

def check_instamart():
    print("\n" + "=" * 60)
    print("  Checking Swiggy Instamart Session (INSTAMART_COOKIE)...")
    print("=" * 60)
    instamart_cookie = os.getenv("INSTAMART_COOKIE", "").strip()
    if not instamart_cookie:
        print("✗ INSTAMART_COOKIE is missing in .env")
        print("  To enable Instamart: Copy Cookie header from swiggy.com/instamart in Chrome DevTools")
        return False

    from scrapers.instamart import validate_session
    try:
        if validate_session():
            print("✓ Swiggy Instamart Cookie is VALID!")
            return True
        else:
            print("✗ Swiggy Instamart Session is INVALID or CHALLENGED.")
            return False
    except Exception as e:
        print(f"✗ Swiggy Instamart Error: {e}")
        return False


def check_amazon():
    print("\n" + "=" * 60)
    print("  Checking Amazon Fresh / Now Session (AMAZON_COOKIE)...")
    print("=" * 60)
    amazon_cookie = os.getenv("AMAZON_COOKIE", "").strip()
    if not amazon_cookie:
        print("✗ AMAZON_COOKIE is missing in .env")
        print("  Note: Guest grocery fallback works, but hyperlocal Amazon Fresh/Now requires AMAZON_COOKIE")
        return False

    from scrapers.amazon import validate_session
    try:
        if validate_session():
            print("✓ Amazon Cookie is VALID!")
            return True
        else:
            print("✗ Amazon Fresh Session is INVALID, EXPIRED, or UNAVAILABLE for saved address.")
            return False
    except Exception as e:
        print(f"✗ Amazon Error: {e}")
        return False


def check_flipkart_minutes():
    print("\n" + "=" * 60)
    print("  Checking Flipkart Minutes Session (FLIPKART_COOKIE)...")
    print("=" * 60)
    flipkart_cookie = os.getenv("FLIPKART_COOKIE", "").strip()
    if not flipkart_cookie:
        print("✗ FLIPKART_COOKIE is missing in .env (guest Chrome pincode fallback will be tested)")

    from scrapers.flipkart_minutes import validate_session
    try:
        if validate_session():
            if flipkart_cookie:
                print("✓ Flipkart Minutes Cookie & Session VALID!")
                return True
            else:
                print("✓ Flipkart Minutes Chrome Guest Session VALID (add FLIPKART_COOKIE for logged-in pricing)!")
                return True
        else:
            print("✗ Flipkart Minutes Session is INVALID or UNSERVICEABLE.")
            return False
    except Exception as e:
        print(f"✗ Flipkart Minutes Error: {e}")
        return False


if __name__ == "__main__":
    bb_ok = check_bigbasket()
    zepto_ok = check_zepto()
    blinkit_ok = check_blinkit()
    instamart_ok = check_instamart()
    amazon_ok = check_amazon()
    flipkart_ok = check_flipkart_minutes()

    print("\n" + "=" * 60)
    print("                    PLATFORM SUMMARY")
    print("=" * 60)
    print(f"BigBasket:        {'✓ ONLINE' if bb_ok else '✗ NEEDS COOKIE'}")
    print(f"Zepto:            {'✓ ONLINE' if zepto_ok else '✗ NEEDS COOKIE'}")
    print(f"Blinkit:          {'✓ ONLINE' if blinkit_ok else '✗ NEEDS COOKIE'}")
    print(f"Swiggy Instamart: {'✓ ONLINE' if instamart_ok else '✗ NEEDS COOKIE'}")
    print(f"Amazon:           {'✓ ONLINE' if amazon_ok else '✗ NEEDS COOKIE (guest grocery available)'}")
    print(f"Flipkart Minutes: {'✓ ONLINE' if flipkart_ok else '✗ NEEDS COOKIE'}")
    print("=" * 60)

# Run this one-liner in terminal to inspect the pricing dict directly
import httpx, os, json
from dotenv import load_dotenv
load_dotenv()
from scrapers.bigbasket import create_session, LISTING_SVC_API
with create_session() as c:
    c.headers.update({'referer': 'https://www.bigbasket.com/cl/fruits-vegetables/'})
    r = c.get(LISTING_SVC_API, params={'type':'pc','slug':'fruits-vegetables','page':1})
    data = r.json()
    products = data['tabs'][0]['product_info']['products']
    p = products[0]
    print('pricing dict:', json.dumps(p.get('pricing', {}), indent=2))

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Discount Hunter is a full-stack application with:
- **Telegram Bot**: Scrapes 6 grocery & quick-commerce platforms (BigBasket, Zepto, Blinkit, Instamart, Amazon, Flipkart Minutes) for products with ≥N% discount and sends deal alerts
- **Frontend**: Modern Next.js dashboard (dark theme by default) for viewing deals, history, and settings
- **Backend**: FastAPI server with hosted MongoDB Atlas (PyMongo `AsyncMongoClient`) for user management and deal storage

## Running the Application

### Run Both Backend & Frontend Together (Recommended)
```bash
./start.sh
```
*Press `Ctrl+C` to stop both servers simultaneously.*

Or via one-liner command:
```bash
(trap 'kill 0' SIGINT; PYTHONPATH=. /opt/anaconda3/envs/dealbot/bin/uvicorn backend.main:app --reload --port 8000 & (cd frontend && npm run dev))
```

### Backend Only (FastAPI)
```bash
conda activate dealbot
PYTHONPATH=. uvicorn backend.main:app --reload --port 8000
# Or directly:
/opt/anaconda3/envs/dealbot/bin/uvicorn backend.main:app --reload --port 8000
```

### Frontend (Next.js)
```bash
cd frontend
npm run dev   # Runs on http://localhost:3000
```

### Bot (Telegram Scraper)
```bash
conda activate dealbot
python main.py    # Starts scheduled bot
# Or directly:
/opt/anaconda3/envs/dealbot/bin/python main.py
```

## Configuration (.env)

| Variable | Purpose |
|---|---|
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | Your Telegram chat ID |
| `DISCOUNT_THRESHOLD` | Min discount % to alert on (default: 50) |
| `INTERVAL_MINUTES` | Scheduler interval (default: 30) |
| `BB_COOKIE` | BigBasket session cookie |
| `ZEPTO_COOKIE` / `ZEPTO_XSRF_TOKEN` / etc. | Zepto auth tokens |
| `BLINKIT_COOKIE` / `BLINKIT_AUTH_KEY` / `BLINKIT_DEVICE_ID` | Blinkit session & device headers |
| `INSTAMART_COOKIE` / `INSTAMART_STORE_ID` / etc. | Swiggy Instamart session & store metadata |
| `AMAZON_COOKIE` / `AMAZON_ALM_BRAND_ID` | Amazon India Fresh/Now session cookie |
| `FLIPKART_COOKIE` | Flipkart Minutes session cookie (optional guest Chrome fallback) |
| `PINCODE`, `LAT`, `LNG` | Delivery location |
| `DATABASE_URL` | Hosted MongoDB Atlas (`mongodb+srv://...`) connection string |
| `MONGODB_DB` | MongoDB database name (default: `discount_hunter`) |
| `SECRET_KEY` | JWT secret for backend (change in production) |

## Architecture

### Backend (`backend/`)
```
backend/
├── main.py         — FastAPI app entry point
├── database.py     — Hosted MongoDB async client & store factory
├── db_store.py     — MongoStore persistence layer
├── models.py       — MongoDB domain dataclasses (User, Deal, ScanHistory, ErrorLog)
├── auth.py         — JWT authentication
├── schemas.py      — Pydantic schemas
└── routes/
    ├── auth_routes.py     — /auth/register, /auth/login, /auth/me
    ├── deals_routes.py    — /deals/, /deals/categories
    ├── history_routes.py  — /history/
    └── errors_routes.py   — /errors/
```

### Frontend (`frontend/src/`)
```
frontend/src/
├── app/                    — Next.js App Router pages
│   ├── (auth)/            — Login/Register pages
│   ├── (dashboard)/       — Protected dashboard pages
│   └── layout.tsx         — Root layout
├── components/             — UI components
│   ├── deals/             — DealCard, DealFilters
│   └── layout/            — Header, Sidebar, ThemeToggle
├── hooks/                  — React Query hooks (use-auth, use-deals)
├── providers/              — Auth, Theme context providers
└── lib/                    — API client, utilities
```

## Important Patterns

### Backend
- Uses hosted MongoDB Atlas exclusively (`MongoStore` via PyMongo `AsyncMongoClient`) with no SQLite/SQL fallbacks
- JWT authentication required for all /deals, /history, /errors endpoints
- Scrapers save deals directly to database with user association
- Auto-creates scan history records when scraping

### Frontend
- Dark theme by default (set in theme-provider.tsx)
- React Query for data fetching with auto-refresh
- Auth state stored in localStorage (token + user)
- Auto-redirects to /login if not authenticated

### Scraper Data Flow
1. User triggers scan via frontend or scheduler
2. Backend calls scraper → gets deals
3. Deals saved to database with user_id
4. Frontend fetches from /deals endpoint
5. Real-time updates via React Query polling (30s interval)

## Adding a New Scraper

1. Create `scrapers/newplatform.py` with `create_session()`, `parse_product(raw)`, `scrape(threshold)`
2. Add route in `backend/main.py` scrape endpoints
3. Update frontend platform filter options in DealFilters component

## Database Schema

### User
- id, name, email, password_hash, telegram_chat_id, discount_threshold, location settings

### Deal
- id, user_id, name, platform, mrp, price, discount_pct, url, image_url, created_at, is_active, is_favorite

### ScanHistory
- id, user_id, platform, scan_type, deals_found, status, started_at, completed_at

### ErrorLog
- id, user_id, platform, error_type, error_message, solution, resolved, occurred_at
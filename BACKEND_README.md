# WISE Analytics Backend - API Documentation

## Overview

This is a FastAPI-based backend for the WISE Analytics platform, providing endpoints for user authentication, market data retrieval, watchlist management, and administrative functions.

**Base URLs:**
- V1: `/api/v1`
- V2: `/api/v2`

---

## Table of Contents

1. [Authentication Endpoints](#authentication-endpoints)
2. [Market Data Endpoints](#market-data-endpoints)
3. [Screener Endpoints](#screener-endpoints)
4. [Users Endpoints](#users-endpoints)
5. [Live Feed (Websocket)](#live-feed-websocket)
6. [Messages Endpoints](#messages-endpoints)
7. [Admin Endpoints](#admin-endpoints)
8. [Market Connector Endpoints](#market-connector-endpoints)
9. [V2 Market Data Endpoints](#v2-market-data-endpoints)
10. [Option Chain Endpoints](#option-chain-endpoints)
    1. [Get Option Instruments](#1-get-option-instruments)
    2. [Get Expiries](#2-get-expiries)
    3. [Live Option Chain](#3-live-option-chain)
    4. [Option Chain — Open Interest (OI)](#4-option-chain--open-interest-oi)

---

## Authentication Endpoints

### 1. Login

**Endpoint:** `POST /auth/login`

**Description:** Authenticate user and receive JWT access token. Additionally sets an `httponly` refresh token cookie for session persistence.

**Parameters:**

- `username` (string, form data, required): User's email address
- `password` (string, form data, required): User's password

**Request Example:**

```json
{
  "username": "user@example.com",
  "password": "password123"
}
```

**Response (Success - 200):**

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

**Note:** A `refresh_token` cookie is also set in the response headers.

**Response (Error - 401):**

```json
{
  "detail": "Incorrect username or password"
}
```

**Headers Required:**

- `Content-Type: application/x-www-form-urlencoded`

---

### 2. Refresh Token

**Endpoint:** `POST /auth/refresh`

**Description:** Obtain a new access token using the refresh token stored in the cookie.

**Parameters:** None (requires `refresh_token` cookie)

**Response (Success - 200):**

```json
{
  "access_token": "new_access_token_here...",
  "token_type": "bearer"
}
```

**Response (Error - 401):**

```json
{
  "detail": "Refresh token missing"
}
```

---

### 3. Logout

**Endpoint:** `POST /auth/logout`

**Description:** Log out the user by clearing the refresh token cookie.

**Parameters:** None

**Response (Success - 200):**

```json
{
  "message": "Successfully logged out"
}
```

---

## Market Data Endpoints

### 1. Get Historical Data

**Endpoint:** `POST /market_data/historical`

**Description:** Fetch historical candle data (OHLCV) and precomputed technical indicators for a given symbol and timeframe.

**Parameters (Body):**

- `symbol_name` (string, required): Stock symbol (e.g., "RELIANCE")
- `exchange` (string, default: "NSE"): Stock exchange
- `instrument_type` (string, default: "EQ"): Instrument type
- `timeframe` (string, options: "1d", "15m", default: "1d"): Data interval
- `st_date` (string, ISO format, default: 30 days ago): Start date
- `end_date` (string, ISO format, default: now): End date

**Request Example:**

```json
{
  "symbol_name": "RELIANCE",
  "timeframe": "1d",
  "st_date": "2026-01-01T00:00:00Z"
}
```

**Response (Success - 200):**

```json
{
  "candles": [
    {
      "core": {
        "ts": "2026-01-01T00:00:00Z",
        "close": 2580.45,
        "pct_change": 1.2,
        "volume": 5400200
      },
      "indicators": {
        "rsi": 62.5,
        "ema_20": 2540.2,
        "ema_50": 2510.5
      }
    }
  ],
  "histogram": [
    {
      "label": "1.0 to 2.0",
      "count": 12
    }
  ]
}
```

**Authentication:** Required (JWT Token)

---

### 2. Get Broker Symbols

**Endpoint:** `GET /market_data/symbols/{broker_name}`

**Description:** Fetch available symbols for a specific broker.

**Parameters (Path):**

- `broker_name` (string, required): Name of the broker (e.g., "angelone")

**Parameters (Query):**

- `instrument` (string, optional, default: "ALL"): Filter by instrument type (e.g., "EQ", "OPT")

**Response (Success - 200):**

```json
[
  {
    "symbol_id": 1,
    "exchange": "NSE",
    "symbol": "RELIANCE-EQ",
    "instrumenttype": "EQ",
    "broker_symbol_id": "3045"
  }
]
```

**Authentication:** Required (JWT Token)

---

### 3. Get Available Stocks (V1)

**Endpoint:** `GET /market_data/instruments/`

**Description:** Return a list of available stock symbol names. Data is loaded from `db.inputs.external_inputs` and filtered through the broker symbol map.

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Retrieved all symbols name",
  "error": "",
  "data": ["RELIANCE", "TCS", "INFY", ...]
}
```

**Authentication:** Required (JWT Token)

---

## V2 Market Data Endpoints

V2 endpoints are powered by `broker_tokens.master_token_list` for broader instrument coverage including F&O, indices, and their metadata.

### 1. Get All Instruments (V2)

**Endpoint:** `GET /api/v2/market-data/instruments/`

**Description:** Return a list of all available instruments with all columns from `broker_tokens.master_token_list`. Data is loaded into an in-memory cache at startup via `load_symbols_v2()`. The cache is backed by Redis with automatic expiry at **7 AM daily**. If the in-memory list is empty (e.g., startup not yet complete), the endpoint falls back to a direct database query.

**Response (Success - 200):**

```json
{
  "success": true,
  "message": "Retrieved all instruments",
  "error": "",
  "data": [
    {
      "symboltoken": 12345,
      "tradingsymbol": "RELIANCE",
      "exchange": "NSE",
      "name": "RELIANCE INDUSTRIES LTD",
      "mappedname": "RELIANCE",
      "expiry": null,
      "strike": null,
      "ticksize": 0.05,
      "lot": 1,
      "instrumenttype": "EQ",
      "tradeable": "Y",
      "updated_at": "2026-07-05T06:30:00"
    },
    {
      "symboltoken": 67890,
      "tradingsymbol": "NIFTY",
      "exchange": "NSE",
      "name": "NIFTY 50",
      "mappedname": null,
      "expiry": null,
      "strike": null,
      "ticksize": 0.05,
      "lot": 1,
      "instrumenttype": "INDEX",
      "tradeable": "Y",
      "updated_at": "2026-07-05T06:30:00"
    },
    {
      "symboltoken": 99999,
      "tradingsymbol": "BANKNIFTY24JUL2633000PE",
      "exchange": "NFO",
      "name": "BANKNIFTY",
      "mappedname": null,
      "expiry": "2026-07-24",
      "strike": 33000.0,
      "ticksize": null,
      "lot": 15,
      "instrumenttype": "OPT",
      "tradeable": "Y",
      "updated_at": "2026-07-05T06:30:00"
    }
  ]
}
```

**Notes:**
- When the response is served from the DB fallback, the `message` field changes to `"Retrieved all instruments (from DB fallback)"`.
- When `load_symbols_v2()` is called (startup or cache refresh), all symbols are fetched from the DB and cached in Redis with TTL until the next 7 AM.
- If `broker_tokens.master_token_list` is updated via `uploadToMasterTokenList()`, the Redis cache is immediately refreshed with the latest data.

**Authentication:** Required (JWT Token)

---

### 2. Resolve Broker Tokens (V2)

**Endpoint:** `POST /api/v2/market-data/broker-tokens/`

**Description:** Resolve broker-specific trading tokens for a list of stock symbols and exchanges. The broker-token map is pre-loaded into memory at application startup (cached in Redis until 9 AM daily), so no database round-trip occurs at request time.

**Request Body:**

```json
{
  "symbols": ["RELIANCE", "TCS"],
  "exchanges": ["NSE", "NSE"],
  "broker_name": "angelone"
}
```

| Field         | Type     | Required | Description                                                    |
|---------------|----------|----------|----------------------------------------------------------------|
| `symbols`     | string[] | Yes      | List of stock trading symbols to resolve                       |
| `exchanges`   | string[] | Yes      | List of exchanges (one per symbol, or a single value broadcast to all symbols) |
| `broker_name` | string   | Yes      | Broker name (e.g. `angelone`, `zerodha`)                       |

**Response (Success — 200):**

```json
{
  "success": true,
  "message": "Resolved broker tokens",
  "error": "",
  "data": [
    {
      "tradingsymbol": "RELIANCE",
      "exchange": "NSE",
      "broker_token": "3045",
      "actual_symbol_name": "RELIANCE INDUSTRIES LTD"
    },
    {
      "tradingsymbol": "TCS",
      "exchange": "NSE",
      "broker_token": "11536",
      "actual_symbol_name": "TATA CONSULTANCY SERVICES LTD"
    }
  ]
}
```

**Notes:**
- Symbols that cannot be resolved (no matching entry in the broker-token map) are silently omitted from the response.
- The in-memory map is populated at startup via `_ensure_broker_tokens_v2()` and refreshed daily via Redis TTL.

**Authentication:** Not currently enforced (JWT dependency is commented out).

---

## Option Chain Endpoints

Endpoints for fetching option expiry dates and building live option chains with real-time pricing from broker APIs. All data is pre-loaded at startup from `broker_tokens.master_token_list`.

Base path: `/api/v1/option`

### 1. Get Option Instruments

**Endpoint:** `GET /api/v1/option/instruments`

**Description:** Returns a list of underlying instruments (`tradingsymbol`, `exchange`, `mappedname`) that have active options trading.

**Logic:**
1. Collects all unique `name` values from OPT records (~230 underlyings such as NIFTY, BANKNIFTY, RELIANCE, etc.).
2. From non-OPT/FUT records, only returns those whose `mappedname` matches one of those OPT names — i.e. only stocks/indexes/ETFs that actually have an options chain.
3. NSE entries are preferred when the same underlying appears on multiple exchanges.

This drastically reduces the response compared to returning every single non-OPT/FUT instrument, keeping only option-tradeable underlyings.

**No query parameters required.**

**Response (Success - 200):**

```json
{
  "success": true,
  "message": "Found 230 underlying instruments with options trading",
  "data": [
    {"tradingsymbol": "BANKNIFTY", "exchange": "NSE", "mappedname": "BANKNIFTY"},
    {"tradingsymbol": "NIFTY", "exchange": "NSE", "mappedname": "NIFTY"},
    {"tradingsymbol": "RELIANCE", "exchange": "NSE", "mappedname": "RELIANCE"}
  ]
}
```

**Authentication:** Required (JWT Token)

---

### 2. Get Expiries

**Endpoint:** `GET /api/v1/option/expiries`

**Description:** Returns a sorted list of unique expiry dates for a given symbol, exchange, and instrument type (OPT, FUT, etc.).

**Query Parameters:**

| Parameter    | Type   | Required | Description                                              |
|-------------|--------|----------|----------------------------------------------------------|
| `symbolname` | string | Yes      | Underlying asset name, e.g. `NIFTY`, `BANKNIFTY`, `RELIANCE` |
| `exchange`   | string | Yes      | Exchange, e.g. `NFO`                                      |
| `instrument` | string | Yes      | Instrument type, e.g. `OPT` or `FUT`                      |

**Response (Success - 200):**

```json
{
  "success": true,
  "message": "Expiries for NIFTY on NFO (OPT)",
  "data": {
    "symbolname": "NIFTY",
    "exchange": "NFO",
    "instrument": "OPT",
    "expiries": [
      "2026-06-30",
      "2026-07-07",
      "2026-07-14",
      "2026-07-21",
      "2026-07-28"
    ]
  }
}
```

**Error (404):**

```json
{
  "detail": "No expiries found for 'NIFTY' on exchange 'NFO' with instrument type 'OPT'"
}
```

**Authentication:** Required (JWT Token)

---

### 3. Live Option Chain

**Endpoint:** `GET /api/v1/option/option-chain`

**Description:** Builds a complete live option chain for an underlying asset. The endpoint:

1. **Fetches ATM price** — Looks up the nearest-expiry futures symbol for the given `name`, resolves its broker token, and gets the live LTP via the broker quote API. This LTP becomes the ATM price.
2. **Selects target expiry** — Uses the provided `expiry_date`, or defaults to the nearest available OPT expiry.
3. **Fetches live option quotes** — Resolves broker tokens for all CE/PE options within `±no_of_strikes` of the ATM strike and returns their current LTP, net change, % change, and open interest.

**Query Parameters:**

| Parameter      | Type    | Required | Default | Description                                                    |
|---------------|---------|----------|---------|----------------------------------------------------------------|
| `name`         | string  | Yes      | —       | Underlying asset name, e.g. `NIFTY`, `BANKNIFTY`               |
| `exchange`     | string  | Yes      | —       | Exchange, e.g. `NFO`                                            |
| `no_of_strikes`| integer | No       | `30`    | Number of strikes above and below the ATM strike to return      |
| `broker_name`  | string  | Yes      | —       | Broker name, e.g. `angelone`, `zerodha`                         |
| `clientcode`   | string  | Yes      | —       | Client code for the broker session (must be logged in)          |
| `expiry_date`  | string  | No       | —       | Specific expiry date (`YYYY-MM-DD`). Omit to use nearest expiry |

**Response (Success - 200):**

```json
{
  "success": true,
  "message": "Option chain for NIFTY on NFO — expiry 2026-06-30",
  "data": {
    "name": "NIFTY",
    "exchange": "NFO",
    "lotsize": 50,
    "atm_price": 23650.0,
    "atm_strike": 23650,
    "no_of_strikes": 30,
    "expiries": [
      "2026-06-30",
      "2026-07-07",
      "2026-07-14",
      "2026-07-21",
      "2026-07-28"
    ],
    "target_expiry": "2026-06-30",
    "strikes": [23500, 23550, 23600, 23650, 23700, 23750, 23800],
    "ce": [
      {
        "tradingsymbol": "NIFTY23650CE30JUN2026",
        "strike": 23650,
        "expiry": "2026-06-30",
        "lot": 50,
        "ltp": 125.50,
        "net_change": 5.25,
        "percent_change": 4.37,
        "oi": 425000
      }
    ],
    "pe": [
      {
        "tradingsymbol": "NIFTY23650PE30JUN2026",
        "strike": 23650,
        "expiry": "2026-06-30",
        "lot": 50,
        "ltp": 118.75,
        "net_change": -3.50,
        "percent_change": -2.86,
        "oi": 380000
      }
    ]
  }
}
```

**Error (401) — No active broker session:**

```json
{
  "detail": "No active session found for angelone client: CLIENT123. Please re-login."
}
```

**Error (404) — No data found:**

```json
{
  "detail": "No futures found for 'NIFTY' on exchange 'NFO'"
}
```

**Authentication:** Required (JWT Token)

---

### 4. Option Chain — Open Interest (OI)

**Endpoint:** `GET /api/v1/option/option-chain/oi`

**Description:** Fetches open interest for option strikes (in crores). Returns per-strike CE OI and PE OI with LTP, net change, and change percent, along with total aggregated OI metrics and the Put/Call Ratio (PCR).

The endpoint:
1. **Fetches ATM price** — Gets the nearest-expiry futures LTP as the ATM reference price.
2. **Selects target expiry** — Accepts a specific `expiry_date`, or defaults to the nearest available active expiry. Expiry dates before today are excluded.
3. **Fetches live quotes** — Resolves broker tokens for all CE/PE options within `±no_of_strikes` of the ATM strike and fetches quotes.
4. **Computes OI metrics** — For each strike returns `call_oi`, `put_oi` (in crores), `call_ltp`, `put_ltp`, `call_net_change`, `call_percent_change`, `put_net_change`, `put_percent_change`, plus total CE OI, total PE OI, and PCR.

**Query Parameters:**

| Parameter       | Type    | Required | Default | Description                                                        |
|----------------|---------|----------|---------|--------------------------------------------------------------------|
| `name`          | string  | Yes      | —       | Underlying asset name, e.g. `NIFTY`, `BANKNIFTY`                   |
| `exchange`      | string  | Yes      | —       | Exchange, e.g. `NFO`                                                |
| `broker_name`   | string  | Yes      | —       | Broker name, e.g. `angelone`, `zerodha`                             |
| `clientcode`    | string  | Yes      | —       | Client code for the broker session (must be logged in)              |
| `no_of_strikes` | integer | No       | `10`    | Number of strikes above and below the ATM strike to return          |
| `expiry_date`   | string  | No       | —       | Specific expiry date (`YYYY-MM-DD`). Omit to use nearest active expiry. Past dates are excluded. |

**Response (Success — 200):**

```json
{
  "success": true,
  "message": "OI chain for NIFTY on NFO — expiry 2026-06-30",
  "data": {
    "name": "NIFTY",
    "exchange": "NFO",
    "lotsize": 50,
    "atm_price": 23650.0,
    "atm_strike": 23650,
    "no_of_strikes": 10,
    "expiries": [
      "2026-06-30",
      "2026-07-07",
      "2026-07-14",
      "2026-07-21",
      "2026-07-28"
    ],
    "target_expiry": "2026-06-30",
    "strikes": [23500, 23600, 23650, 23700],
    "total_call_oi": 25123.45,
    "total_put_oi": 20456.78,
    "pcr": 0.81,
    "option_chain": [
      {
        "strike": 23500,
        "call_oi": 0.45,
        "put_oi": 0.32,
        "call_ltp": 185.25,
        "put_ltp": 42.10,
        "call_net_change": 5.25,
        "call_percent_change": 2.92,
        "put_net_change": -1.50,
        "put_percent_change": -3.44
      },
      {
        "strike": 23600,
        "call_oi": 0.52,
        "put_oi": 0.41,
        "call_ltp": 125.50,
        "put_ltp": 68.75,
        "call_net_change": 3.10,
        "call_percent_change": 2.53,
        "put_net_change": -2.25,
        "put_percent_change": -3.17
      },
      {
        "strike": 23650,
        "call_oi": 0.48,
        "put_oi": 0.43,
        "call_ltp": 98.30,
        "put_ltp": 95.20,
        "call_net_change": -1.70,
        "call_percent_change": -1.70,
        "put_net_change": 1.20,
        "put_percent_change": 1.28
      },
      {
        "strike": 23700,
        "call_oi": 0.36,
        "put_oi": 0.51,
        "call_ltp": 55.10,
        "put_ltp": 155.80,
        "call_net_change": -4.90,
        "call_percent_change": -8.17,
        "put_net_change": 8.30,
        "put_percent_change": 5.63
      }
    ]
  }
}
```

**Request Examples:**

With specific expiry:
```
GET /api/v1/option/option-chain/oi?name=NIFTY&exchange=NFO&broker_name=angelone&clientcode=CLIENT123&no_of_strikes=10&expiry_date=2026-06-30
```

Nearest expiry (omit `expiry_date`):
```
GET /api/v1/option/option-chain/oi?name=NIFTY&exchange=NFO&broker_name=angelone&clientcode=CLIENT123&no_of_strikes=10
```

**Error (401) — No active broker session:**

```json
{
  "detail": "No active session found for angelone client: CLIENT123. Please re-login."
}
```

**Error (404) — No data found:**

```json
{
  "detail": "No futures found for 'NIFTY' on exchange 'NFO'"
}
```

**Authentication:** Required (JWT Token)

---

## Screener Endpoints

### 1. Filter Indicators

**Endpoint:** `POST /screener/filter`

**Description:** Scan the market for stocks matching specific technical criteria.

**Parameters (Body):**

- `filters` (array, required): List of filter objects (`indicator`, `operator`, `value`)
- `combine_by` (string, options: "AND", "OR", default: "AND"): How to combine filters
- `timeframe` (string, default: "1d"): Timeframe for indicators
- `group_names` (array, optional): Filter results by specific sector/index groups

**Request Example:**

```json
{
  "filters": [
    {
      "indicator": "rsi",
      "operator": ">",
      "value": 70
    },
    {
      "indicator": "pct_change",
      "operator": ">",
      "value": 2
    }
  ],
  "combine_by": "AND"
}
```

**Request Example (Column Comparison):**

```json
{
  "filters": [
    {
      "indicator": "close_price",
      "operator": ">",
      "value": "ema_20"
    }
  ],
  "combine_by": "AND",
  "timeframe": "1d"
}
```

**Response (Success - 200):**

```json
[
  {
    "stock_name": "RELIANCE",
    "event_date": "2026-02-25T00:00:00Z",
    "pct_change": 2.5,
    "rsi": 72.1,
    "gap_pct": 0.5,
    "pct_day_range": 1.2,
    "return_5": 3.0,
    "return_10": 4.5,
    "return_30": 6.2,
    "return_6m": 15.0,
    "return_360": 28.5,
    "dist_52w_high": -1.5,
    "dist_52w_low": 12.0,
    "ema_20": 2860.0,
    "ema_50": 2855.0,
    "ema_100": 2845.0,
    "ema_200": 2830.0,
    "annualized_volatility": 18.5,
    "avgvol_10": 2500000
  }
]
```

**Authentication:** Required (JWT Token)

---

## Users Endpoints

### 1. Create New Account

**Endpoint:** `POST /users/accounts/new`

**Description:** Create a new user account

**Parameters (Body):**

- `user_name` (string, required): Username (min length: 2)
- `email_id` (string, required): Valid email address
- `password` (string, required): Password (min length: 8)
- `confirm_password` (string, required): Confirm password (must match password)

**Request Example:**

```json
{
  "user_name": "john_doe",
  "email_id": "john@example.com",
  "password": "SecurePass123",
  "confirm_password": "SecurePass123"
}
```

**Response (Success - 200):**

```json
{
  "status": "success",
  "data": {
    "user_id": 5,
    "email": "john@example.com",
    "username": "john_doe",
    "role": "user",
    "created_at": "2026-02-10T10:30:00"
  }
}
```

**Response (Error - Password Mismatch):**

```json
{
  "detail": "Passwords do not match"
}
```

---

### 2. Get Current User Profile

**Endpoint:** `GET /users/me`

**Description:** Get profile details of the currently authenticated user.

**Authentication:** Required (JWT Token)

---

### 3. Get User Watchlists

**Endpoint:** `GET /users/watchlists/`

**Description:** Fetch all watchlists for the authenticated user

**Parameters:** None

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Retrieved watchlist",
  "error": "",
  "data": [
    {
      "watchlist_id": 1,
      "watchlist_name": "My Favorites",
      "symbols": [
        {
          "symbol_name": "RELIANCE",
          "exchange": "NSE",
          "notes": "Strong support at 2500"
        },
        {
          "symbol_name": "TCS",
          "exchange": "NSE",
          "notes": null
        }
      ]
    }
  ]
}
```

**Authentication:** Required (JWT Token)

---

### 4. Add or Update Symbol Notes

**Endpoint:** `POST /users/watchlists-note/add`

**Description:** Add or update notes for a specific symbol within a watchlist. The symbol search is case-insensitive.

**Parameters (Body):**

- `watchlist_name` (string, required): Name of the watchlist
- `symbol_name` (string, required): Stock symbol
- `notes` (string, optional): Note content

**Request Example:**

```json
{
  "watchlist_name": "My Favorites",
  "symbol_name": "RELIANCE",
  "notes": "Entry point reached"
}
```

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Notes updated successfully",
  "error": "",
  "data": {
    "symbol_name": "RELIANCE",
    "notes": "Entry point reached"
  }
}
```

**Authentication:** Required (JWT Token)

---

### 5. Create New Watchlist

**Endpoint:** `POST /users/watchlists/{watchlist_name}`

**Description:** Create a new watchlist for the authenticated user

**Parameters (Path):**

- `watchlist_name` (string, required): Name of the watchlist (min length: 1)

**Request Example:**

```
POST /users/watchlists/My%20Tech%20Stocks
```

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Created watchlist",
  "error": "",
  "data": {
    "watchlist_id": 3,
    "user_id": 5,
    "watchlist_name": "My Tech Stocks",
    "created_at": "2026-02-10T12:00:00",
    "symbols": []
  }
}
```

**Authentication:** Required (JWT Token)

---

### 6. Add Symbol to Watchlist

**Endpoint:** `POST /users/watchlists/{watchlist_id}/symbols`

**Description:** Add one or more stock symbols to a specific watchlist. Symbols are automatically converted to uppercase.

**Parameters (Path):**

- `watchlist_id` (integer, required): ID of the watchlist (min: 0)

**Parameters (Body):**

- `symbol_name` (string or array of strings, required): Stock symbol(s) to add
- `exchange` (string, optional): Exchange name (e.g., `"NSE"`, `"BSE"`). When provided, the same exchange applies to all symbols.

**Request Example (Single Symbol):**

```json
{
  "symbol_name": "RELIANCE",
  "exchange": "NSE"
}
```

**Request Example (Multiple Symbols):**

```json
{
  "symbol_name": ["TCS", "INFY"],
  "exchange": "NSE"
}
```

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Added 2 symbols to watchlist",
  "error": "",
  "data": {
    "inserted_count": 2
  }
}
```

**Authentication:** Required (JWT Token)

---

### 7. Rename Watchlist

**Endpoint:** `PATCH /users/watchlists/{watchlist_id}`

**Description:** Rename an existing watchlist

**Parameters (Path):**

- `watchlist_id` (integer, required): ID of the watchlist (min: 1)

**Parameters (Body):**

- `watchlist_name` (string, required): New name for the watchlist

**Request Example:**

```json
{
  "watchlist_name": "Banking Stocks"
}
```

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Renamed watchlist",
  "error": "",
  "data": {
    "watchlist_id": 3,
    "watchlist_name": "Banking Stocks",
    "updated_at": "2026-02-10T12:10:00"
  }
}
```

**Authentication:** Required (JWT Token)

---

### 8. Delete Watchlist

**Endpoint:** `DELETE /users/watchlists/{watchlist_id}`

**Description:** Delete a watchlist and all its symbols

**Parameters (Path):**

- `watchlist_id` (integer, required): ID of the watchlist (min: 1)

**Request Example:**

```
DELETE /users/watchlists/3
```

**Response (Success - 204):** No Content

**Authentication:** Required (JWT Token)

---

### 9. Delete Symbol from Watchlist

**Endpoint:** `DELETE /users/watchlists/{watchlist_id}/symbols/{symbol_name}`

**Description:** Remove a symbol from a watchlist

**Parameters (Path):**

- `watchlist_id` (integer, required): ID of the watchlist (min: 1)
- `symbol_name` (string, required): Symbol to remove (1-20 characters)

**Request Example:**

```
DELETE /users/watchlists/3/symbols/RELIANCE
```

**Response (Success - 204):** No Content

**Authentication:** Required (JWT Token)

---

### 10. Change Password

**Endpoint:** `POST /users/change-password`

**Description:** Change user password for an authenticated session. Requires old password verification.

**Parameters (Body):**

- `email` (string, required): User's registered email
- `old_password` (string, required): Current password
- `new_password` (string, required): New password (min length: 8)
- `confirm_password` (string, required): Must match `new_password`

**Request Example:**

```json
{
  "email": "john@example.com",
  "old_password": "OldSecurePass123",
  "new_password": "NewSecurePass123",
  "confirm_password": "NewSecurePass123"
}
```

**Response (Success - 200):**

```json
{
  "success": "True",
  "message": "Password changed successfully"
}
```

**Authentication:** Required (JWT Token)

---

### 11. Request Delete Account OTP

**Endpoint:** `POST /users/delete/otp/request`

**Description:** Send a 6-digit OTP to user's email for account deletion verification.

**Authentication:** Required (JWT Token)

---

### 12. Validate Delete Account OTP

**Endpoint:** `POST /users/delete/otp/validate`

**Description:** Verify OTP and soft-delete (deactivate) user account.

**Parameters (Body):**

- `email_id` (string, required): User's email
- `input_otp` (string, 6 chars): OTP code

**Authentication:** Required (JWT Token)

---

### 13. Submit Feedback

**Endpoint:** `POST /users/feedback`

**Description:** Submit platform feedback.

**Parameters (Body):**

- `user_email` (string, required)
- `feedback_type` (string, optional)
- `feedback_text` (string, required)

---

## Live Feed (Websocket)

### 1. Market Data Stream

**Endpoint:** `WS /feed/ws`

**Description:** Real-time market data stream (LTP, OHLC, Volume).

**Handshake:** Authenticated via `token` query parameter or header.

---

### 2. Status Check

**Endpoint:** `WS /users/ws/status`

**Description:** Simple heartbeat/status check for websocket connectivity.

---

## Messages Endpoints

### 1. Store User Message

**Endpoint:** `POST /messages/user_message`

**Description:** Store user/assistant conversation history.

---

### 2. Get User Conversations

**Endpoint:** `GET /messages/conversations/{email_id}`

**Description:** Retrieve messages for a specific user.

---

## Admin Endpoints

### 1. Upload Master List

**Endpoint:** `POST /admin/upload-master-list`

**Description:** Upload CSV to update the global symbol master list.

**Authentication:** Admin Role Required

---

### 2. Trigger OHLCV Update

**Endpoint:** `POST /admin/update-ohlcv`

**Description:** Manually trigger background tasks to sync historical data.

**Authentication:** Admin Role Required

---

## Market Connector Endpoints

### 1. Broker Publisher Login

**Endpoint:** `GET /market-connector/login`

**Description:** Redirects the user to the broker's publisher login page. This is a broker-agnostic endpoint that generates the appropriate login URL and returns it.

**Parameters (Query):**

- `broker_name` (string, required): The name of the broker (e.g., `angelone`, `zerodha`).
- `api_key` (string, optional): Override the default API key for the broker.
- `api_secret` (string, optional): Override the default API secret (required for `zerodha`).

**Request Example:**

```bash
curl -X GET "http://localhost:8000/api/v1/market-connector/login?broker_name=zerodha&api_key=YOUR_KEY&api_secret=YOUR_SECRET" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**Response (Success - 200):**

```json
{
  "status": true,
  "message": "SUCCESS",
  "error_code": null,
  "data": "https://kite.zerodha.com/connect/login?v=3&api_key=YOUR_KEY",
  "broker": "zerodha"
}
```

**Authentication:** Required (JWT Token)


### 2. Broker Login by Credentials

**Endpoint:** `POST /market-connector/login-by-credentials`

**Description:** Authenticate with a broker using direct credentials (client code, password, and TOTP). The backend automatically handles security metadata like client IP and MAC address.

**Security Check:** Before attempting login, the backend verifies if the provided `clientcode` is already registered for the given `broker_name` by another user. If it is, a `400 Bad Request` is returned.

**Parameters (Body):**

- `broker_name` (string, required): The name of the broker (e.g., `angelone`).
- `clientcode` (string, required): User's client ID.
- `password` (string, required): User's PIN/Password.
- \`totp\` (string, required): 6-digit TOTP from an authenticator app.
- \`state\` (string, optional, default: "live"): Environment or state variable.
- \`api_key\` (string, optional): Override for the broker's API Key.
- \`store_api_key\` (boolean, optional, default: false): Whether to store/update the API key in the database for this user.

**Request Example:**


```json
{
  "broker_name": "angelone",
  "clientcode": "USER123",
  "password": "PIN",
  "totp": "123456",
  "store_api_key": true
}
```

**Response (Success - 200):**

```json
{
  "status": true,
  "message": "SUCCESS",
  "errorcode": "",
  "data": {
    "clientcode": "USER123",
    "name": "John Doe",
    "email": "john@example.com",
    "exchanges": ["NSE", "BSE", "NFO"],
    "lastlogintime": "...",
    "brokerid": "..."
  }
}
```

**Authentication:** Required (JWT Token)

### 3. Broker Callback Handler

**Endpoint:** `GET /market-connector/callback/{broker_name}`

**Description:** Generic endpoint to handle authentication callbacks from brokers (e.g., after a publisher login).

**Frontend Integration:** The frontend provides a dedicated callback page at `/broker/callback`. When a broker redirects to the backend callback, the backend should eventually redirect the user to:
`${FRONTEND_URL}/broker/callback?status=success` (or `?status=error&message=...`)

The frontend callback page handles:
- **Cross-Tab Communication**: Notifies the main dashboard tab via `BroadcastChannel` (`broker_channel`) and `postMessage`.
- **Automatic Sync**: The main tab refreshes session status and account details upon receiving the notification.
- **Auto-Close**: The callback window automatically closes after verification.

**Authentication:** Public (called by broker)


### 4. Broker Logout

**Endpoint:** `POST /market-connector/logout`

**Description:** Logs out from the broker and clears the associated session from Redis.

**Parameters (Body):**

- `broker_name` (string, required): The name of the broker.
- `clientcode` (string, required): User's client ID.

**Request Example (AngelOne):**

```json
{
  "broker_name": "angelone",
  "clientcode": "USER123"
}
```

**Request Example (Zerodha):**

```json
{
  "broker_name": "zerodha",
  "clientcode": "AB1234"
}
```

**Response Example (Success - 200):**

```json
{
  "status": true,
  "message": "SUCCESS",
  "error_code": null,
  "data": null,
  "broker": "angelone"
}
```

**Authentication:** Required (JWT Token)


### 5. Get Broker RMS Limit

**Endpoint:** `GET /market-connector/rms-limit`

**Description:** Fetch the RMS (Risk Management System) / Margin limits for a specific broker and client code. Requires an active broker session (previously established via login).

**Parameters (Query):**

- `broker_name` (string, required): The name of the broker (e.g., `angelone`).
- `clientcode` (string, required): User's client ID.

**Response (Success - 200):**

```json
{
  "status": true,
  "message": "SUCCESS",
  "error_code": null,
  "data": {
    "available_cash": 123456.78,
    "net_margin": 123456.78,
    "broker": "angelone"
  },
  "broker": "angelone"
}
```

**Authentication:** Required (JWT Token)


### 6. Get Broker Profile

**Endpoint:** `GET /market-connector/profile`

**Description:** Fetch the user's profile information from the broker. Requires an active broker session.

**Parameters (Query):**

- `broker_name` (string, required): The name of the broker (e.g., `angelone`).
- `clientcode` (string, required): User's client ID.

**Response Example (Success - 200):**

```json
{
  "status": true,
  "message": "SUCCESS",
  "error_code": null,
  "data": {
    "client_code": "USER123",
    "client_name": "John Doe",
    "client_email": "john@example.com",
    "broker": "angelone",
    "products": ["CNC", "MIS", "NRML"],
    "exchanges": ["NSE", "BSE", "NFO"]
  },
  "broker": "angelone"
}
```

**Authentication:** Required (JWT Token)


### 7. Broker Session Status

**Endpoint:** `GET /market-connector/session-status`

**Description:** Check if a broker session is still active in Redis and verify its validity by pinging the broker's API.

**Parameters (Query):**

- `broker_name` (string, required): The name of the broker.
- `clientcode` (string, required): User's client ID.

**Response Example (Success - Active):**

```json
{
  "status": "success",
  "active": true,
  "message": "Session is active and valid"
}
```

**Response Example (Success - Inactive/Expired):**

```json
{
  "status": "success",
  "active": false,
  "reason": "Broker session is invalid or expired"
}
```

**Authentication:** Required (JWT Token)


### 8. Get Stored Broker Accounts


**Endpoint:** `GET /market-connector/broker-accounts`

**Description:** Retrieve stored broker account information for the authenticated user.

**Authentication:** Required (JWT Token). Returns only the accounts associated with the logged-in user.

**Response Example (Success - 200):**

```json
{
  "status": "success",
  "data": [
    {
      "id": 1,
      "user_id": 123,
      "broker_name": "ANGELONE",
      "client_id": "ABC1234",
      "broker_username": "ABC1234",
      "api_key": "your_original_api_key",
      "created_at": "2024-05-12T10:00:00Z",
      "updated_at": "2024-05-12T10:00:00Z"
    }
  ]
}
```

### 9. Get Broker Holdings

**Endpoint:** `GET /market-connector/holdings`

**Description:** Fetch the user's holdings from the broker. Requires an active broker session. The response is standardized across different brokers.

**Parameters (Query):**

- `broker_name` (string, required): The name of the broker (e.g., `angelone`, `zerodha`).
- `clientcode` (string, required): User's client ID.

**Response Example (Success - 200):**

```json
{
  "status": true,
  "message": "SUCCESS",
  "error_code": null,
  "data": [
    {
      "symbol": "SBIN-EQ",
      "exchange": "NSE",
      "t1_quantity": 0,
      "quantity": 10,
      "product": "DELIVERY",
      "averagePrice": 573.1,
      "ltp": 579.05,
      "previousClose": 570.5,
      "pnl": 59.5,
      "pnlPercent": 1.04,
      "investedValue": 5731.0,
      "currentValue": 5790.5,
      "dayPnl": 85.5,
      "dayPnlPct": 1.5,
      "broker": "angelone"
    }
  ],
  "broker": "angelone"
}
```

**Authentication:** Required (JWT Token)

### 10. Delete Broker Account

**Endpoint:** `DELETE /market-connector/broker-accounts`

**Description:** Permanently delete a broker account from the database and clear any active session from Redis.

**Parameters (Query):**

- `broker_name` (string, required): The name of the broker (e.g., `angelone`).

**Authentication:** Required (JWT Token).


# app.py
"""
Streamlit app: F&O News Fetcher
- Fetches market/news API articles matching F&O-related queries or tickers
- Filters by timeframe: last 1 week / 3 months / 6 months (or custom date range)
- Shows results in table, preview, and allows CSV download
Requirements: streamlit, requests, pandas, python-dateutil
Install: pip install streamlit requests pandas python-dateutil
"""

import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta
from dateutil import parser
import os

st.set_page_config(page_title="F&O News Fetcher", layout="wide")

# -------------------------
# CONFIG: put your API keys here or use secrets
# -------------------------
NEWSAPI_KEY = st.secrets.get("NEWSAPI_KEY") if "NEWSAPI_KEY" in st.secrets else os.getenv("NEWSAPI_KEY", "")
STOCKNEWSAPI_KEY = st.secrets.get("STOCKNEWSAPI_KEY") if "STOCKNEWSAPI_KEY" in st.secrets else os.getenv("STOCKNEWSAPI_KEY", "")
FINNHUB_KEY = st.secrets.get("FINNHUB_KEY") if "FINNHUB_KEY" in st.secrets else os.getenv("FINNHUB_KEY", "")

# -------------------------
# Helpers: date range creation
# -------------------------
def get_date_range(option):
    now = datetime.utcnow()
    if option == "Last 1 week":
        start = now - timedelta(days=7)
    elif option == "Last 3 months":
        start = now - timedelta(days=90)
    elif option == "Last 6 months":
        start = now - timedelta(days=180)
    else:
        # default: last 1 week
        start = now - timedelta(days=7)
    return start.date().isoformat(), now.date().isoformat()

# -------------------------
# News fetchers
# - NewsAPI: easy to start (newsapi.org). Free tier has limits.
# - StockNewsAPI / Finnhub examples included (optional)
# -------------------------
def fetch_news_newsapi(api_key, q, from_date, to_date, page_size=100, language="en"):
    if not api_key:
        return pd.DataFrame()
    endpoint = "https://newsapi.org/v2/everything"
    all_articles = []
    page = 1
    while True:
        params = {
            "q": q,
            "from": from_date,
            "to": to_date,
            "language": language,
            "sortBy": "publishedAt",
            "pageSize": min(page_size, 100),
            "page": page,
            "apiKey": api_key,
        }
        resp = requests.get(endpoint, params=params, timeout=15)
        if resp.status_code != 200:
            st.warning(f"NewsAPI returned {resp.status_code}: {resp.text[:200]}")
            break
        data = resp.json()
        articles = data.get("articles", [])
        if not articles:
            break
        all_articles.extend(articles)
        # NewsAPI caps total results; break if pages exhausted
        if page * params["pageSize"] >= min(data.get("totalResults", 0), 1000):
            break
        page += 1
        if page > 5:  # safety limit
            break
    if not all_articles:
        return pd.DataFrame()
    df = pd.DataFrame([{
        "source": a.get("source", {}).get("name"),
        "title": a.get("title"),
        "description": a.get("description"),
        "url": a.get("url"),
        "publishedAt": a.get("publishedAt"),
        "content": a.get("content")
    } for a in all_articles])
    df["publishedAt"] = pd.to_datetime(df["publishedAt"], errors="coerce")
    df = df.sort_values("publishedAt", ascending=False).drop_duplicates(subset=["title", "url"])
    return df

def fetch_news_stocknewsapi(api_key, tickers_or_q, from_date, to_date, page_size=100):
    # OPTIONAL: StockNewsAPI example (needs API key)
    if not api_key:
        return pd.DataFrame()
    endpoint = "https://stocknewsapi.com/api/v1"
    # The exact endpoints depend on the provider; adjust if you have specific plan.
    params = {
        "tickers": tickers_or_q,
        "items": 50,
        "date": from_date,
        "token": api_key
    }
    resp = requests.get(f"{endpoint}/search", params=params, timeout=15)
    if resp.status_code != 200:
        st.warning(f"StockNewsAPI returned {resp.status_code}")
        return pd.DataFrame()
    data = resp.json()
    items = data.get("data", [])
    df = pd.DataFrame(items)
    if "publishedDate" in df.columns:
        df.rename(columns={"publishedDate":"publishedAt"}, inplace=True)
        df["publishedAt"] = pd.to_datetime(df["publishedAt"], errors="coerce")
    return df

def fetch_news_finnhub(api_key, query, from_date, to_date):
    # OPTIONAL: Finnhub market-news endpoint
    if not api_key:
        return pd.DataFrame()
    endpoint = "https://finnhub.io/api/v1/news"
    # Finnhub needs category or symbol; here we search general news by filtering on client side
    params = {"token": api_key}
    resp = requests.get(f"https://finnhub.io/api/v1/news?category=general", params=params, timeout=15)
    if resp.status_code != 200:
        st.warning("Finnhub returned error")
        return pd.DataFrame()
    items = resp.json()
    df = pd.DataFrame(items)
    if "datetime" in df.columns:
        df["publishedAt"] = pd.to_datetime(df["datetime"], unit='s')
    # filter query and dates
    if query:
        df = df[df.apply(lambda r: query.lower() in str(r.get("headline","")).lower() or query.lower() in str(r.get("summary","")).lower(), axis=1)]
    if from_date:
        df = df[df["publishedAt"] >= pd.to_datetime(from_date)]
    if to_date:
        df = df[df["publishedAt"] <= pd.to_datetime(to_date)]
    return df

# -------------------------
# Streamlit UI
# -------------------------
st.title("📈 F&O News Fetcher — Streamlit App")
st.markdown("""
Fetch recent Futures & Options related news (by keywords or tickers).
Choose timeframe: last 1 week, 3 months, or 6 months.  
Set your API key in Streamlit secrets or as environment variables (NEWSAPI_KEY, STOCKNEWSAPI_KEY, FINNHUB_KEY).
""")

with st.sidebar:
    st.header("Fetch settings")
    api_choice = st.selectbox("Primary news source (start here)", ["NewsAPI (default)", "StockNewsAPI (optional)", "Finnhub (optional)"])
    timeframe = st.selectbox("Timeframe", ["Last 1 week", "Last 3 months", "Last 6 months"])
    custom_from = st.date_input("Custom from date (optional)", value=None)
    custom_to = st.date_input("Custom to date (optional)", value=None)
    q_input = st.text_input("Keywords (e.g. 'F&O OR futures OR options OR 'Nifty' OR 'Bank Nifty')", value="F&O OR futures OR options OR Nifty OR 'Bank Nifty'")
    tickers_text = st.text_area("Optional: comma-separated tickers / symbols (e.g. RELIANCE.NS, INFY.NS)", value="")
    max_articles = st.slider("Max articles to show (approx)", 10, 500, 200)
    st.markdown("**API keys** (you can set via Streamlit secrets or env vars)")
    st.text("NEWSAPI_KEY: " + ("✔️ set" if NEWSAPI_KEY else "❌ not set"))

if custom_from and custom_to:
    from_date = custom_from.isoformat()
    to_date = custom_to.isoformat()
else:
    from_date, to_date = get_date_range(timeframe)

st.markdown(f"**Query:** `{q_input}` — **From:** {from_date} — **To:** {to_date}")

# Build final query: include tickers as OR if present
if tickers_text.strip():
    tickers = [t.strip() for t in tickers_text.split(",") if t.strip()]
    tickers_query = " OR ".join(tickers)
    combined_q = f"({q_input}) OR ({tickers_query})"
else:
    tickers = []
    combined_q = q_input

# Fetch button
if st.button("Fetch news"):
    with st.spinner("Fetching news..."):
        if api_choice == "NewsAPI (default)":
            df = fetch_news_newsapi(NEWSAPI_KEY, combined_q, from_date, to_date, page_size=100)
        elif api_choice == "StockNewsAPI (optional)":
            df = fetch_news_stocknewsapi(STOCKNEWSAPI_KEY, ",".join(tickers) if tickers else q_input, from_date, to_date)
        else:
            df = fetch_news_finnhub(FINNHUB_KEY, combined_q, from_date, to_date)

        if df.empty:
            st.info("No articles found or API key missing/limit reached.")
        else:
            # Trim to max_articles
            df = df.head(max_articles).copy()
            # Show table
            st.subheader(f"Found {len(df)} articles")
            # Convert publishedAt to local string
            df["publishedAt_str"] = df["publishedAt"].dt.tz_localize(None).astype(str)
            st.dataframe(df[["publishedAt_str", "source", "title", "description", "url"]].rename(columns={"publishedAt_str":"publishedAt"}))

            # Show a selected article preview
            idx = st.number_input("Preview article index (0 = newest)", min_value=0, max_value=max(0, len(df)-1), value=0)
            row = df.iloc[idx]
            st.markdown(f"### {row.get('title')}")
            st.write(f"**Source:** {row.get('source')}  •  **Published:** {row.get('publishedAt')}")
            st.write(row.get("description") or "")
            st.markdown(f"[Read full article]({row.get('url)

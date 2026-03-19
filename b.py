import streamlit as st
import pandas as pd
from fyers_apiv3 import fyersModel
import config
import requests

st.set_page_config(page_title="FYERS Nifty Option Chain", layout="wide")
st.title("📊 NIFTY 50 Option Chain (FYERS API V3)")

# FYERS credentials
CLIENT_ID = config.FYERS_API_KEY
ACCESS_TOKEN = config.FYERS_ACCESS_TOKEN

fyers = fyersModel.FyersModel(client_id=CLIENT_ID, is_async=False, token=ACCESS_TOKEN, log_path="")

@st.cache_data(ttl=3600)
def get_nifty_options_symbols():
    try:
        # Fetch NSE F&O master symbol list
        url = "https://public.fyers.in/sym_details/NSE_FO.csv"
        df = pd.read_csv(url, header=None, names=[
            'fyToken', 'symbolDetails', 'exchangeInstrumentId', 'minimumLotSize',
            'tickSize', 'isin', 'tradingSession', 'lastUpdateDate', 'expiryDate',
            'symbolTicker', 'exchange', 'segment', 'scripCode', 'underlyingScripCode',
            'strikePrice', 'optionType', 'underlyingFyToken'
        ])

        # Filter NIFTY Options (Segment 14 is F&O)
        options_df = df[(df['underlyingScripCode'] == 'NIFTY') &
                        (df['segment'] == 14) &
                        (df['optionType'].isin(['CE', 'PE']))].copy()

        # If no data, return an empty dataframe with the expected columns to prevent KeyErrors
        if options_df.empty:
            return pd.DataFrame(columns=['symbolTicker', 'expiry', 'strike', 'type'])

        # Convert epoch expiryDate to readable string format (e.g., 28-Mar-2024)
        options_df['expiry'] = pd.to_datetime(options_df['expiryDate'], unit='s').dt.strftime('%d-%b-%Y')
        options_df['strike'] = options_df['strikePrice']
        options_df['type'] = options_df['optionType']

        return options_df[['symbolTicker', 'expiry', 'strike', 'type']]

    except Exception as e:
        st.error(f"Error fetching symbols: {e}")
        return pd.DataFrame(columns=['symbolTicker', 'expiry', 'strike', 'type'])

symbols_df = get_nifty_options_symbols()

# Safe check for empty dataframe
if symbols_df.empty:
    st.warning("No NIFTY option symbols found. Check the master contract file or your internet connection.")
    st.stop() # Note: st.stop() works in 'streamlit run app.py', but may not halt a Jupyter Notebook cell.

# Filter expiry
expiry_list = sorted(symbols_df["expiry"].unique())
expiry_filter = st.selectbox("Select expiry", expiry_list)

# Get symbols for the selected expiry
filtered_symbols = symbols_df[symbols_df["expiry"] == expiry_filter]["symbolTicker"].tolist()

@st.cache_data(ttl=10)
def fetch_quotes(symbols):
    all_quotes = []
    try:
        # Break symbols into chunks of 50 (FYERS API limit)
        chunk_size = 50
        for i in range(0, len(symbols), chunk_size):
            chunk = symbols[i:i + chunk_size]
            symbols_str = ",".join(chunk)

            data = fyers.quotes({"symbols": symbols_str})

            if data.get("s") == "ok":
                all_quotes.extend(data["d"])
            else:
                st.warning(f"Failed to fetch some quotes: {data.get('message')}")

        return pd.DataFrame(all_quotes)
    except Exception as e:
        st.error(f"Error fetching quotes: {e}")
        return pd.DataFrame()

if not filtered_symbols:
    st.warning("No symbols available for this expiry.")
    st.stop()

# Fetch and process quotes
df_quotes = fetch_quotes(filtered_symbols)

if not df_quotes.empty:
    # Flatten the nested dictionary response
    df_quotes['symbol'] = df_quotes['n']
    df_quotes['ltp'] = df_quotes['v'].apply(lambda x: x.get('lp', 0))
    df_quotes['bid'] = df_quotes['v'].apply(lambda x: x.get('bid', 0))
    df_quotes['ask'] = df_quotes['v'].apply(lambda x: x.get('ask', 0))
    df_quotes['volume'] = df_quotes['v'].apply(lambda x: x.get('volume', 0))

    # Split CE / PE
    df_ce = df_quotes[df_quotes["symbol"].str.endswith("CE")].sort_values(by='symbol')
    df_pe = df_quotes[df_quotes["symbol"].str.endswith("PE")].sort_values(by='symbol')

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("🔹 Call Options (CE)")
        st.dataframe(df_ce[['symbol', 'ltp', 'bid', 'ask', 'volume']], use_container_width=True)

    with col2:
        st.subheader("🔸 Put Options (PE)")
        st.dataframe(df_pe[['symbol', 'ltp', 'bid', 'ask', 'volume']], use_container_width=True)
else:
    st.error("Could not fetch quote data from FYERS.")
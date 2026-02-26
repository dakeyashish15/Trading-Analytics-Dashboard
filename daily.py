import os
import datetime as dt
from typing import Dict, Any, Tuple, List, Optional


import streamlit as st
import pandas as pd
import numpy as np
import subprocess
import time
import re

# --------------------- IMPORT FROM pat4 ---------------------
try:
    from pat4 import (
        get_all_levels_for_fib,
        oh_df,
        formed_df,
        fib_map_by_key,
        
    )

except Exception as e:
    st.error(f"Failed to import required symbols from pat4.py: {e}")
    st.stop()


from utility import open_tabs_for_dataframe


FWD_LIST = [
    "e1_3.618",
    "e1_2.618",
    "e1_1.618",
    "ext_4.764",
    "ext_4.236",
    "ext_3.618",
    "ext_2.618",
    "ext_50_2.618",
    "ext_1.618",
    "ext_60_1.618",
    "4.236",
    "3.618",
    "2.618",
    "5026",
    "1.618",
    "L1",
    "0.618",
]

REV_LIST = [
    "rev_e1_3.618",
    "rev_e1_2.618",
    "rev_e1_1.618",
    "rev_E_4.764",
    "rev_E_4.236",
    "rev_E_3.618",
    "rev_E_2.618",
    "rev_E_50_2.618",
    "rev_E_1.618",
    "rev_E_60_1.618",
    "rev_4.236",
    "rev_3.618",
    "rev_2.618",
    "rev_5026",
    "rev_1.618",
    "L0",
    "0.618b",
]



# ---------------- CONFIG ----------------
SETS_FORMED_PATH = "data/sets_formed.csv"
SETS_NOT_FORMED_PATH = "data/sets_not_formed.csv"

INPUT_FILE = "data/OneHour.csv"



# --------------------- CHROME / TAB OPEN HELPERS ---------------------



def split_into_batches(df: pd.DataFrame, batch_size: int):
    """
    Split dataframe into chunks of size batch_size.
    Returns list of dataframes.
    """
    return [
        df.iloc[i : i + batch_size]
        for i in range(0, len(df), batch_size)
    ]

# ============================ caching =======================
@st.cache_data(show_spinner=False)
def build_sorted_fib_index():
    """
    Returns list of tuples:
    (fib_end_ts, fib_date)
    sorted DESC by fib_end_ts
    """
    items = []
    for (fib_date, fib_end_ts), _ in fib_map_by_key.items():
        if pd.isna(fib_end_ts):
            continue
        fib_end_ts = pd.to_datetime(fib_end_ts, utc=True)
        items.append((fib_end_ts, fib_date))

    # latest → oldest
    items.sort(key=lambda x: x[0], reverse=True)
    return items


SORTED_FIB_INDEX = build_sorted_fib_index()

def resolve_fib_for_timestamp(opp_ts):
    """
    Given opp candle timestamp X,
    return (fib_date, fib_end_ts) of the
    most recent fib strictly BEFORE X.
    """
    if opp_ts is None or pd.isna(opp_ts):
        return None, None

    opp_ts = pd.to_datetime(opp_ts, utc=True)

    for fib_end_ts, fib_date in SORTED_FIB_INDEX:
        if fib_end_ts < opp_ts:
            return fib_date, fib_end_ts

    return None, None

def classify_opp_candle_by_time(opp_ts, opp_close):
    if opp_close is None or pd.isna(opp_close):
        return "neutral", 999

    fib_date, fib_end_ts = resolve_fib_for_timestamp(opp_ts)
    if fib_date is None:
        return "neutral", 999

    levels = get_all_levels_for_fib(fib_date, fib_end_ts)
    if not levels:
        return "neutral", 999

    # forward
    for i, key in enumerate(FWD_LIST):
        v = levels.get(key)
        if v is not None and opp_close > v:
            return key, i

    # reverse
    for j, key in enumerate(REV_LIST):
        v = levels.get(key)
        if v is not None and opp_close < v:
            return key, len(FWD_LIST) + j

    return "neutral", 999

def get_pattern_counts(df: pd.DataFrame) -> pd.DataFrame:
    """
    Returns a DataFrame with each unique pattern and its count,
    sorted by highest count first.
    """
    if df is None or df.empty or "pattern" not in df.columns:
        return pd.DataFrame(columns=["pattern", "count"])

    counts = (
        df["pattern"]
        .value_counts(dropna=False)
        .rename_axis("pattern")
        .reset_index(name="count")
    )
    return counts


# ============================================================
# HELPERS
# ============================================================
def classify_with_fib_key(
    fib_src_date,
    fib_end_ts,
    close_price
):
    if close_price is None or pd.isna(close_price):
        return "neutral", 999

    levels = get_all_levels_for_fib(
        fib_src_date,
        fib_end_ts   # 🔑 THIS IS THE KEY FIX
    )

    if not levels:
        return "neutral", 999

    # forward
    for i, key in enumerate(FWD_LIST):
        v = levels.get(key)
        if v is not None and close_price > v:
            return key, i

    # reverse
    for j, key in enumerate(REV_LIST):
        v = levels.get(key)
        if v is not None and close_price < v:
            return key, len(FWD_LIST) + j

    return "neutral", 999


def candle_color(row) -> Optional[str]:
    if row["close"] > row["open"]:
        return "Green"
    if row["close"] < row["open"]:
        return "Red"
    return None

def find_first_opposite_candle(
    fib_end_ts,
    base_color
):
    """
    Scan OHLC forward from fib_end_ts
    and return the first opposite-color candle.
    """

    if pd.isna(fib_end_ts):
        return None

    fib_end_ts = pd.to_datetime(fib_end_ts, utc=True)

    after = oh_df[oh_df["timestamp"] > fib_end_ts] \
        .sort_values("timestamp")

    for _, r in after.iterrows():
        candle_color = "Green" if r["close"] > r["open"] else "Red"
        if candle_color != base_color:
            return r

    return None


@st.cache_data(show_spinner=True)
def build_enriched_table():
    rows = []

    for _, r in formed_df.iterrows():
        base_color = r["color"]
        end_ts = r["end_timestamp"]

        opp = find_first_opposite_candle(
            end_ts,
            base_color
        )

        opp_close = None
        opp_ts = None
        opp_class = "neutral"
        opp_priority = 999

        if opp is not None:
            opp_close = float(opp["close"])
            opp_ts = opp["timestamp"]

            opp_class, opp_priority = classify_opp_candle_by_time(
                opp_ts,
                opp_close
            )

        rows.append({
            **r.to_dict(),
            "opp_close": opp_close,
            "opp_timestamp": opp_ts,
            "opp_class": opp_class,
            "opp_priority": opp_priority,
        })

    return pd.DataFrame(rows)

# ============================================================
# BUILD DATA
# ============================================================
st.set_page_config(
    page_title="FD Analyzer",
    layout="wide"
)
st.title("Single day analyzer")
df = build_enriched_table()

# ============================================================
# GLOBAL pattern COUNT (NOT FILTERED)
# ============================================================
st.markdown("### 🌍 Global Pattern Counts (Unfiltered)")

global_pat_count_df = (
    df["pattern"]
    .value_counts()
    .rename_axis("pattern")
    .reset_index(name="count")
)

st.dataframe(global_pat_count_df, use_container_width=True)


# ============================================================
# GLOBAL SEQUENCE COUNT (NOT FILTERED)
# ============================================================
st.markdown("### 🌍 Global Sequence Counts (Unfiltered)")

global_sequence_count_df = (
    df["sequence"]
    .value_counts()
    .rename_axis("sequence")
    .reset_index(name="count")
)

st.dataframe(global_sequence_count_df, use_container_width=True)




# ============================================================
# FILTER UI
# ============================================================


color_sel = st.multiselect(
    "Filter by F5 / Formed Color",
    options=sorted(df["color"].dropna().unique()),
    default=sorted(df["color"].dropna().unique())
)

opp_class_sel = st.multiselect(
    "Filter by Opp Candle Classification",
    options=sorted(df["opp_class"].dropna().unique()),
    default=sorted(df["opp_class"].dropna().unique())
)

sequence_sel = st.multiselect(
    "Filter by Sequence",
    options=sorted(df["sequence"].dropna().unique()),
    default=sorted(df["sequence"].dropna().unique())
)

pat_sel = st.multiselect(
    "Filter by Pattern",
    options=sorted(df["pattern"].dropna().unique()),
    default=sorted(df["pattern"].dropna().unique())
)


filtered = df.copy()

if color_sel:
    filtered = filtered[filtered["color"].isin(color_sel)]

if opp_class_sel:
    filtered = filtered[filtered["opp_class"].isin(opp_class_sel)]

if sequence_sel:
    filtered = filtered[filtered["sequence"].isin(sequence_sel)]

if pat_sel:
    filtered = filtered[filtered["pattern"].isin(pat_sel)]






# ============================================================
# SEQUENCE COUNT TABLE
# ============================================================
st.markdown("### 🔢 Sequence Counts")

sequence_count_df = (
    filtered["sequence"]
    .value_counts()
    .rename_axis("sequence")
    .reset_index(name="count")
)

st.dataframe(sequence_count_df, use_container_width=True)




# ============================================================
# OPEN TABS
# ============================================================
st.markdown("### 🚀 Open Charts")


BATCH_SIZE = 50   # change if you want

batches = split_into_batches(filtered, BATCH_SIZE)

if not batches:
    st.warning("No rows available after filtering.")
    st.stop()

batch_labels = [
    f"Batch {i+1} ({len(b)} rows)"
    for i, b in enumerate(batches)
]

selected_label = st.selectbox(
    "Select batch to open",
    options=batch_labels,
    key="batch_selector"
)

selected_index = batch_labels.index(selected_label)
selected_batch = batches[selected_index]

# Open tabs for filtered set
if st.button("Open tabs for filtered rows"):
    open_tabs_for_dataframe(selected_batch)


# ============================================================
# MAIN TABLE
# ============================================================
st.markdown("### 📋 Enriched Formed Table")

st.dataframe(
    filtered.sort_values(["date", "opp_priority"]),
    use_container_width=True,
    height=520
)


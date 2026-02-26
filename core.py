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
        oh_df,
        oh_by_date,
        open_tabs_for_dataframe,
        build_scan_window,
        get_all_levels_for_fib,
        fib_map_by_key
    )
except Exception as e:
    st.error(f"Failed to import required symbols from pat4.py: {e}")
    st.stop()


# --------------------- STREAMLIT CONFIG ---------------------
st.set_page_config(page_title="Simple FD Scanner — new pattern logic", layout="wide")
st.title("Simple FD Scanner — latest fib + 1.618 / rev_1.618 pattern logic")


# --------------------- CONSTANTS & PATHS ---------------------
RESULT_DIR = "data/simple_fd_results"
os.makedirs(RESULT_DIR, exist_ok=True)


MAIN_FILE = os.path.join(RESULT_DIR, "simple_fd_main.csv")


GLOBAL_MAX_YEAR = max(d.year for d in oh_by_date.keys())
st.write("Global max data year:", GLOBAL_MAX_YEAR)


FIB_INSTANCE_CSV = "data/sets_formed.csv"

# --------------------- LEVEL DEFINITIONS ---------------------
# FWD / REV order = priority (leftmost highest) FOR F5 CLOSE CATEGORY ONLY


FWD_LIST = [
    "e2_4.764",
    "e2_3.618",
    "e2_1.618",
    "e1_4.764",
    "e1_3.618",
    "e1_2.618",
    "e1_1.618",
    "ext_3.618",
    "ext_0.500_3.618",
    "ext_2.618",
    "ext_0.500_2.618",
    "ext_1.618",
    "ext_0.500_1.618",
    "4.236",
    "0.500_2.618",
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
    "rev_E_1.618",
    "rev_4.236",
    "rev_0.618_3.618",
    "rev_0.500_2.618",
    "rev_0.500_1.618",  
    "L0",
    "0.618b",
]




FIB_BEHAVIOR_FILE = os.path.join(RESULT_DIR, "fib_behavior_table.csv")



# ------------------------------------

def load_fib_instance_patterns():
    df = pd.read_csv(FIB_INSTANCE_CSV)

    df["fib_date"] = pd.to_datetime(df["fib_date"]).dt.date


    return df

fib_instance_df = load_fib_instance_patterns()

def trading_day_start(cur_date: dt.date) -> pd.Timestamp:
    return pd.Timestamp.combine(
        cur_date, dt.time(21, 0)
    ).tz_localize("UTC")

# --------------------- F5 COLOR & CATEGORY ---------------------

# only based on f5 at 21:00 from the updated mask time for 15mins
def compute_f5_color_and_close(cur_date):
    """
    FINAL F5 LOGIC:

    - F5 candle = previous date (D-1) at exactly 21:00
    - F5_close = close of that candle
    - F5_color = color of that candle
    """

    prev_date = cur_date - dt.timedelta(days=1)
    prev_rows = oh_by_date.get(prev_date)

    if prev_rows is None or prev_rows.empty:
        return None, None

    prev_rows = prev_rows.sort_values("timestamp").reset_index(drop=True)

    candle_21 = prev_rows[
        (prev_rows["timestamp"].dt.hour == 21) &
        (prev_rows["timestamp"].dt.minute == 0)
    ]

    if candle_21.empty:
        return None, None

    row = candle_21.iloc[-1]

    o = float(row["open"])
    c = float(row["close"])

    if c > o:
        color = "Green"
    elif c < o:
        color = "Red"
    else:
        color = "Green"

    return c, color

# continuation of f5 until first opp candle appears!
def compute_f5_color_and_close1(cur_date):
    """
    FINAL F5 LOGIC (REFINED):

    - Anchor candle = previous date (D-1) at exactly 21:00
    - F5_color = color of the 21:00 candle
    - Scan forward in time
    - Continue while candles remain SAME color as anchor
    - Stop at FIRST opposite-color candle
    - F5_close = close of the LAST same-color candle before the flip
    """

    prev_date = cur_date - dt.timedelta(days=1)
    prev_rows = oh_by_date.get(prev_date)

    if prev_rows is None or prev_rows.empty:
        return None, None

    prev_rows = prev_rows.sort_values("timestamp").reset_index(drop=True)

    # --- locate 21:00 candle ---
    idx_21_list = prev_rows.index[
        (prev_rows["timestamp"].dt.hour == 21) &
        (prev_rows["timestamp"].dt.minute == 0)
    ]

    if idx_21_list.empty:
        return None, None

    idx_21 = idx_21_list[-1]
    row_21 = prev_rows.loc[idx_21]

    o21 = float(row_21["open"])
    c21 = float(row_21["close"])

    # F5 color is based ONLY on 21:00 candle
    f5_color = "Green" if c21 >= o21 else "Red"

    last_same_close = c21  # start with 21:00 close

    # --- scan forward until color flips ---
    for i in range(idx_21 + 1, len(prev_rows)):
        row = prev_rows.loc[i]

        o = float(row["open"])
        c = float(row["close"])
        cur_color = "Green" if c >= o else "Red"

        if cur_color != f5_color:
            # first opposite candle → stop
            return float(last_same_close), f5_color

        # still same color → update last close
        last_same_close = c

    # no opposite candle ever appeared
    return None, None


def classify_f5(fib_src_date, f5_close: Optional[float]) -> Tuple[str, int]:
    """
    Generic close classifier using **fib_src** and the full FWD_LIST / REV_LIST.








    - For forward: require close > level
    - For reverse: require close < level








    First condition that becomes true (left to right) is chosen.
    If none match -> "neutral", priority = 999.








    NOTE: Although named classify_f5, we reuse this for:
      - F5 close
      - Opposite-color close
    """
    if fib_src_date is None or pd.isna(fib_src_date) or f5_close is None:
        return "neutral", 999

    levels = get_all_levels_for_fib(fib_src_date)
    if not levels:
        return "neutral", 999

    # forward: close > level
    for i, key in enumerate(FWD_LIST):
        v = levels.get(key)
        if v is not None and f5_close > v:
            return key, i

    # reverse: close < level
    for j, key in enumerate(REV_LIST):
        v = levels.get(key)
        if v is not None and f5_close < v:
            return key, len(FWD_LIST) + j

    return "neutral", 999



# --------------------- CORE: FIND PATTERN FOR SINGLE DATE ---------------------
def find_pattern_for_date(cur_date) -> Dict[str, Any]:
    """
    Pattern assignment using PRECOMPUTED fib-instance CSV.

    Pattern assignment using PRECOMPUTED fib-instance CSV.
    A fib is assignable only from fib_date + 2 onward.
    """


 

    eligible = fib_instance_df[
        (fib_instance_df["pattern"] != "neutral") &
        (
            fib_instance_df["fib_date"]
            <= (cur_date - dt.timedelta(days=1))
        )
    ]

    if eligible.empty:
        return {
            "date": cur_date,
            "fd_src_date": None,
            "fib_src": None,
            "pattern": "neutral",
        }

    # latest fib wins (descending fib_end_ts)
    row = eligible.sort_values(
        "fib_date", ascending=False
    ).iloc[0]

    return {
        "date": cur_date,
        "fd_src_date": row["fib_date"],   # source fib date
        "fib_src": row["fib_date"],       # used for F5 classification (unchanged)
        "pattern": row["pattern"],
        "sequence": row["sequence"],
       
    }

# --------------------- ENRICH & SORT ---------------------


def enrich_and_sort(df: pd.DataFrame) -> pd.DataFrame:

    """
    Single-pass enrichment:
      - F5 close + color
      - F5 classification
      - Opposite candle classification
      - L0 structural breach check
      - Sorting




    This replaces:
      - enrich_and_sort()
      - enrich_with_L0_breach()
    """

    if df is None or df.empty:
        return df

    out = df.copy()

    # --- collected columns ---
    f5_closes = []
    f5_colors = []
    categories = []
    priorities = []

    opp_closes = []
    opp_colors = []
    opp_categories = []
    opp_priorities = []


    for _, row in out.iterrows():
        cd = row["date"]
        fd_src_date = row.get("fib_src", None)

        # =====================
        # F5 close & color
        # =====================
        f5_close, f5_color = compute_f5_color_and_close(cd)
        f5_closes.append(f5_close)
        f5_colors.append(f5_color)

        # =====================
        # F5 classification
        # =====================
        cat, pr = classify_f5(fd_src_date, f5_close)
        categories.append(cat)
        priorities.append(pr)

        # =====================
        # Opposite candle logic
        # =====================
        opp_close = None
        opp_color = None
        opp_cat = "neutral"
        opp_pr = 999

        day_rows = oh_by_date.get(cd)

        if (
            day_rows is not None
            and not day_rows.empty
            and f5_color is not None
            and fd_src_date is not None
            and not pd.isna(fd_src_date)
        ):
            day_rows = day_rows.sort_values("timestamp").reset_index(drop=True)

            if len(day_rows) > 1:
                target_color = (
                    "Red"
                    if f5_color == "Green"
                    else "Green"
                    if f5_color == "Red"
                    else None
                )

                if target_color:
                    for _, r2 in day_rows.iloc[1:].iterrows():
                        o2 = float(r2["open"])
                        c2 = float(r2["close"])

                        c_col = "Green" if c2 >= o2 else "Red"

                        if c_col == target_color:
                            opp_close = c2
                            opp_color = c_col
                            opp_cat, opp_pr = classify_f5(fd_src_date, opp_close)
                            break

        opp_closes.append(opp_close)
        opp_colors.append(opp_color)
        opp_categories.append(opp_cat)
        opp_priorities.append(opp_pr)

        # =====================
        # L0 structural check
        # =====================

    # =====================
    # Attach columns
    # =====================
    out["F5_close"] = f5_closes
    out["F5_color"] = f5_colors
    out["F5_close_category"] = categories
    out["priority"] = priorities

    out["Opp_close"] = opp_closes
    out["Opp_color"] = opp_colors
    out["Opp_close_category"] = opp_categories
    out["Opp_priority"] = opp_priorities


    # =====================
    # Sorting
    # =====================
    out["color_sort"] = out["F5_color"].map({"Green": 0, "Red": 1}).fillna(2)
    out = out.sort_values(["color_sort", "priority", "date"]).reset_index(drop=True)
    out = out.drop(columns=["color_sort"])

    # =====================
    # Column order
    # =====================
    cols = [
        "date",
        "fd_src_date",
        "fib_src",
        "sequence",
        "pattern",
        "F5_close",
        "F5_color",
        "F5_close_category",
        "priority",
        "Opp_close",
        "Opp_color",
        "Opp_close_category",
        "Opp_priority",
        "closed_below_L0",
        "trigger_ts",
    ]

    out = out[[c for c in cols if c in out.columns]]

    return out


# --------------------- COMPUTE FOR ALL DATES ---------------------
def compute_main_table() -> pd.DataFrame:
    """Compute patterns for all dates in oh_by_date."""
    dates = sorted(oh_by_date.keys())
    rows = []

    for d in dates:
        rows.append(find_pattern_for_date(d))

    raw_df = pd.DataFrame(rows)
    enriched = enrich_and_sort(raw_df)
    return enriched


# --------------------- PERSISTENCE ---------------------
def save_main_csv(df: pd.DataFrame) -> str:
    """Overwrite the main CSV file."""
    df.to_csv(MAIN_FILE, index=False)
    return MAIN_FILE


def load_main_csv() -> Optional[pd.DataFrame]:
    """Load the main CSV if it exists."""
    if not os.path.exists(MAIN_FILE):
        return None

    df = pd.read_csv(MAIN_FILE)

    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"]).dt.date
    if "fd_src_date" in df.columns:
        df["fd_src_date"] = pd.to_datetime(df["fd_src_date"], errors="coerce").dt.date
    if "fib_src" in df.columns:
        df["fib_src"] = pd.to_datetime(df["fib_src"], errors="coerce").dt.date

    return df


def compute_and_save_main() -> pd.DataFrame:
    """Compute main table, save to disk, and return it."""
    main_df = compute_main_table()
    path = save_main_csv(main_df)
    st.success(f"Computed and saved main table → {os.path.basename(path)}")
    return main_df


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


def get_sequence_counts(df: pd.DataFrame) -> pd.DataFrame:
    """
    Returns a DataFrame with each unique sequence and its count,
    sorted by highest count first.
    """
    if df is None or df.empty or "sequence" not in df.columns:
        return pd.DataFrame(columns=["sequence", "count"])

    counts = (
        df["sequence"]
        .value_counts(dropna=False)
        .rename_axis("sequence")
        .reset_index(name="count")
    )

    return counts



# --------------------- LOAD OR COMPUTE ---------------------
st.markdown("### Step 1 — Load existing results or compute new")


main_df = load_main_csv()


col1, col2 = st.columns(2)


with col1:
    if main_df is None:
        st.warning("No saved simple FD table found yet.")
        if st.button("Compute simple FD patterns (first time)"):
            main_df = compute_and_save_main()
    else:
        st.success(f"Loaded existing main table with {len(main_df)} rows.")


with col2:
    if st.button("Recompute AND overwrite file"):
        main_df = compute_and_save_main()


if main_df is None:
    st.stop()


# ---------------------  SUMMARY ---------------------
st.markdown("## 📊 Pattern Count Summary")


pattern_counts_df = get_pattern_counts(main_df)


if pattern_counts_df.empty:
    st.info("No patterns found in the main table.")
else:
    st.dataframe(pattern_counts_df, use_container_width=True, height=300)


# --------------------- SEQUENCE COUNT SUMMARY ---------------------
st.markdown("## 🔢 Sequence Count Summary")

sequence_counts_df = get_sequence_counts(main_df)

if sequence_counts_df.empty:
    st.info("No sequence data found.")
else:
    st.dataframe(sequence_counts_df, use_container_width=True, height=300)



# --------------------- MAIN TABLE ---------------------
st.markdown("## Main Simple-FD Table")


st.write(f"Total rows (before any filter): **{len(main_df)}**")


# Pattern options (dropdown)
pattern_values = sorted(main_df["pattern"].dropna().unique().tolist())
pattern_options = ["(All patterns)"] + pattern_values
selected_pattern = st.selectbox("Pattern filter", pattern_options, index=0)


# F5 filters from main table
all_colors = sorted(main_df["F5_color"].dropna().unique().tolist())
all_categories = sorted(main_df["F5_close_category"].dropna().unique().tolist())
all_opp_categories = (
    sorted(main_df["Opp_close_category"].dropna().unique().tolist())
    if "Opp_close_category" in main_df.columns
    else []
)

# Sequence options
sequence_values = (
    sorted(main_df["sequence"].dropna().unique().tolist())
    if "sequence" in main_df.columns
    else []
)




c1, c2 = st.columns(2)
with c1:
    sel_colors = st.multiselect(
        "Filter by F5_color",
        options=all_colors,
        default=all_colors,
        key="main_color_filter",
    )
with c2:
    sel_cats = st.multiselect(
        "Filter by F5_close_category",
        options=all_categories,
        default=all_categories,
        key="main_cat_filter",
    )

sel_sequences = st.multiselect(
    "Filter by sequence",
    options=sequence_values,
    default=sequence_values,
    key="sequence_filter",
)


filtered_df = main_df.copy()


# Apply pattern filter
if selected_pattern != "(All patterns)":
    filtered_df = filtered_df[filtered_df["pattern"] == selected_pattern]


# Apply F5_color filter
if sel_colors:
    filtered_df = filtered_df[filtered_df["F5_color"].isin(sel_colors)]


# Apply F5_close_category filter
if sel_cats:
    filtered_df = filtered_df[filtered_df["F5_close_category"].isin(sel_cats)]

# Apply sequence filter
if sel_sequences:
    filtered_df = filtered_df[filtered_df["sequence"].isin(sel_sequences)]



st.write(f"Rows after filters: **{len(filtered_df)}**")


# ---------------- CUSTOM MULTI-SORT SECTION ----------------
st.markdown("### 🔽 Sorting Options")


# Allowed sort columns (only include if they exist)
sort_candidates = []
if "Opp_close_category" in filtered_df.columns:
    sort_candidates.append("Opp_close_category")
if "F5_close_category" in filtered_df.columns:
    sort_candidates.append("F5_close_category")


if sort_candidates:
    colA, colB = st.columns(2)

    with colA:
        sort_primary = st.selectbox(
            "Primary sort column",
            sort_candidates,
            index=0,
            key="sort_primary",
        )

    with colB:
        sort_primary_order = st.radio(
            "Primary sort order",
            ["Ascending", "Descending"],
            index=0,
            horizontal=True,
            key="sort_primary_order",
        )

    sort_cols = [sort_primary]
    ascending_list = [True if sort_primary_order == "Ascending" else False]

    filtered_df = filtered_df.sort_values(
        sort_cols,
        ascending=ascending_list,
    ).reset_index(drop=True)


st.dataframe(filtered_df, use_container_width=True, height=400)


# F5_close_category counts for filtered subset
if not filtered_df.empty:
    counts = filtered_df["F5_close_category"].value_counts(dropna=False)
    st.markdown("### 📊 F5 Close Category Counts (filtered subset)")
    st.write(counts.to_frame(name="count"))


st.download_button(
    "Download filtered table (CSV)",
    filtered_df.to_csv(index=False),
    file_name="simple_fd_main_filtered.csv",
    mime="text/csv",
)


# Open tabs for filtered set
if st.button("Open tabs for filtered rows"):
    open_tabs_for_dataframe(filtered_df)


# ============================================================
# DEBUG SECTION — inspect one date in detail
# ============================================================
# st.markdown("---")
st.markdown("## 🔍 Debug a single date")


debug_date = st.date_input("Pick a date to debug", value=None)


if st.button("Run Debug"):
    if debug_date is None:
        st.error("Please pick a date first.")
    else:
        row = main_df[main_df["date"] == debug_date]
        if row.empty:
            st.error("No data found for that date in main table.")
        else:
            row = row.iloc[0]
            fd_src = row["fd_src_date"]
            fib_src = row["fib_src"]
            pattern = row["pattern"]

            st.write(f"### Debug for {debug_date}")
            st.write(f"**FD Source Date (pattern):** {fd_src}")
            st.write(f"**Fib Source (F5 / Opp classification):** {fib_src}")
            st.write(f"**Pattern:** {pattern}")
            st.write(f"**F5_close:** {row.get('F5_close')}")
            st.write(f"**F5_color:** {row.get('F5_color')}")
            st.write(f"**F5_close_category:** {row.get('F5_close_category')}")
            st.write(f"**Opp_close:** {row.get('Opp_close')}")
            st.write(f"**Opp_color:** {row.get('Opp_color')}")
            st.write(f"**Opp_close_category:** {row.get('Opp_close_category')}")

            if pd.isna(fib_src):
                st.info("No fib_src date (no fib < current date) — no fib levels.")
            else:
                # FIB LEVELS from fib_src (since that's used for classification)
                levels = get_all_levels_for_fib(fib_src)
                lvl_df = pd.DataFrame(
                    [{"level": k, "value": v} for k, v in levels.items()]
                ).sort_values("level")

                st.markdown("### 📐 Fibonacci Levels (from fib_src)")
                st.dataframe(lvl_df, use_container_width=True, height=400)

                # SCAN WINDOW from fd_src (if exists) for pattern
                if not pd.isna(fd_src):
                    scan_start, scan_end, err = build_scan_window(fd_src, debug_date)
                    if err:
                        st.error(f"build_scan_window() failed: {err}")
                    else:
                        scan_rows = (
                            oh_df[
                                (oh_df["timestamp"] >= scan_start)
                                & (oh_df["timestamp"] <= scan_end)
                            ]
                            .sort_values("timestamp")
                            .reset_index(drop=True)
                        )

                        if scan_rows.empty:
                            st.warning("Scan window is empty.")
                        else:


                            st.markdown("### 🕒 Scan Window Candles (pattern FD logic)")
                            st.dataframe(
                                scan_rows, use_container_width=True, height=450
                            )

                            st.download_button(
                                "Download scan window",
                                scan_rows.to_csv(index=False),
                                file_name=f"debug_scan_{debug_date}.csv",
                                mime="text/csv",
                            )


# sanity check
st.markdown("---")
st.write("Latest date in oh_by_date:", max(oh_by_date.keys()))
st.write("Latest date in loaded main_df:", max(main_df["date"]))

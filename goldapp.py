import streamlit as st
import pandas as pd
from utility import (

        open_tabs_for_dataframe,

    )

import streamlit as st
import pandas as pd

# ============================================================
# CONFIG
# ============================================================
CSV_PATH = "data/sets_formed.csv"
BATCH_SIZE = 50

st.set_page_config(page_title="Sets Formed", layout="wide")

# ============================================================
# LOAD DATA
# ============================================================
@st.cache_data
def load_data():
    df = pd.read_csv(CSV_PATH)

    # required = {"F5_color", "F5_classification"}
    # missing = required - set(df.columns)
    # if missing:
    #     st.error(f"Missing required columns: {missing}")
    #     st.stop()

    return df


df = load_data()

st.title("📊 Sets Formed Viewer")
# ============================================================
# SUMMARY TABLES
# ============================================================
# st.markdown("## 📊 F5 Summary")

s1, s2 = st.columns(2)

# ---- F5 COLOR COUNT TABLE ----
with s1:
    st.markdown("### 🎨 Color Count")

    f5_ccolor_count = (
        df["color"]
        .value_counts(dropna=False)
        .rename_axis("F5_color")
        .reset_index(name="count")
    )

    st.dataframe(
        f5_ccolor_count,
        use_container_width=True,
        hide_index=True
    )



st.markdown("### 🧭 Pattern Count")

f5_cpattern_count = (
        df["pattern"]
        .fillna("NA")
        .value_counts()
        .rename_axis("pattern")
        .reset_index(name="count")
    )

st.dataframe(
        f5_cpattern_count,
        use_container_width=True,
        hide_index=True
    )

st.markdown("### Sequence Count")

f5_cseq_count = (
        df["sequence"]
        .fillna("NA")
        .value_counts()
        .rename_axis("sequence")
        .reset_index(name="count")
    )

st.dataframe(
        f5_cseq_count,
        use_container_width=True,
        hide_index=True
    )

# ============================================================
# FILTER UI
# ============================================================
st.markdown("## 🔎 Filters")

st.markdown("### base pattern")
f5_pattern = sorted(df["pattern"].dropna().unique())

selected_pattern = st.multiselect(
            "Select Pattern",
            options=f5_pattern,
            default=f5_pattern,
            key="f5_pattern",
        )

st.caption(f"Selected: {len(selected_pattern)} / {len(f5_pattern)}")



st.markdown("### Sequence")
f5_sequence = sorted(df["sequence"].dropna().unique())

selected_sequence = st.multiselect(
            "Select sequence",
            options=f5_sequence,
            default=f5_sequence,
            key="f5_sequence",
        )

st.caption(f"Selected: {len(selected_sequence)} / {len(f5_sequence)}")


st.markdown("### 🎨 Color")
f5_color_options = sorted(df["color"].dropna().unique())

selected_f5_colors = st.multiselect(
    "Select colors",
    options=f5_color_options,
    default=f5_color_options,
    key="f5_color_filter",
)

st.caption(f"Selected: {len(selected_f5_colors)} / {len(f5_color_options)}")

# st.markdown("### 🧭 F5 Classification")

# f5_class_options = sorted(df["F5_classification"].dropna().unique())

# selected_f5_classes = st.multiselect(
#     "Select F5 classifications",
#     options=f5_class_options,
#     default=f5_class_options,
#     key="f5_class_filter",
# )

# st.caption(f"Selected: {len(selected_f5_classes)} / {len(f5_class_options)}")


# ============================================================
# APPLY FILTERS
# ============================================================
filtered = df.copy()

if selected_f5_colors:
    filtered = filtered[filtered["color"].isin(selected_f5_colors)]

# if selected_f5_classes:
#     filtered = filtered[filtered["F5_classification"].isin(selected_f5_classes)]

if selected_pattern:
    filtered = filtered[filtered["pattern"].isin(selected_pattern)]

if selected_sequence:
    filtered = filtered[filtered["sequence"].isin(selected_sequence)]

st.markdown(
    f"### ✅ Filtered rows: **{len(filtered)}** / {len(df)}"
)



# ============================================================
# OPEN TABS
# ============================================================
st.markdown("## 🚀 Open Charts")

def split_into_batches(df: pd.DataFrame, batch_size: int):
    return [
        df.iloc[i : i + batch_size]
        for i in range(0, len(df), batch_size)
    ]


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

if st.button("Open tabs for filtered rows"):
    open_tabs_for_dataframe(selected_batch)


# ============================================================
# SUMMARY TABLES
# ============================================================
# st.markdown("## 📊 F5 Summary")







# ---- F5 COLOR COUNT TABLE ----
st.markdown("### 🎨 Color Count")

f5_color_count = (
    filtered["color"]
    .value_counts(dropna=False)
    .rename_axis("F5_color")
    .reset_index(name="count")
)

st.dataframe(
    f5_color_count,
    use_container_width=True,
    hide_index=True
)

st.markdown("### Sequence Count")

f5_cseq_count = (
        filtered["sequence"]
        .fillna("NA")
        .value_counts()
        .rename_axis("sequence")
        .reset_index(name="count")
    )

st.dataframe(
        f5_cseq_count,
        use_container_width=True,
        hide_index=True
    )

st.markdown("### 🧭 Pattern Count")

f5_pattern_count = (
        filtered["pattern"]
        .fillna("NA")
        .value_counts()
        .rename_axis("pattern")
        .reset_index(name="count")
    )

st.dataframe(
        f5_pattern_count,
        use_container_width=True,
        hide_index=True
    )



st.dataframe(filtered, use_container_width=True)
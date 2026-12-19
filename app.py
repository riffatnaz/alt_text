import os
import time
import uuid

import streamlit as st

from describer import completeness_check, describe_image

MAX_IMAGES = 1

st.set_page_config(page_title="Image Alt-Text Generator", page_icon="🖼️", layout="wide")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Nastaliq+Urdu&display=swap');
    textarea[aria-label^="Urdu"] {
        direction: rtl;
        text-align: right;
        font-family: 'Noto Nastaliq Urdu', serif;
        line-height: 2.2;
        font-size: 1.1rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def secret(name: str, default: str | None = None) -> str | None:
    try:
        return st.secrets[name]
    except Exception:
        return os.environ.get(name, default)


provider = (secret("PROVIDER", "gemini") or "gemini").lower()
key_name = "GROQ_API_KEY" if provider == "groq" else "GEMINI_API_KEY"
api_key = secret(key_name)
model = secret("MODEL_NAME")
fallback = secret("FALLBACK_MODEL")

if "results" not in st.session_state:
    st.session_state.results = []

st.title("Image Alt-Text Generator")
st.caption("Upload charts, diagrams or infographics. Get a description in Urdu and English. Check it, edit it, copy it.")
st.info(
    "Review every description before you post it. The model can misread small details. "
    "Upload only images you are happy to send to a third-party AI service."
)

if not api_key:
    st.error(f"No API key found. Add {key_name} to Streamlit secrets. See the README.")
    st.stop()

files = st.file_uploader(
    f"Upload up to {MAX_IMAGES} images",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)

col_a, col_b = st.columns(2)
language = col_a.radio("Language", ["Both", "English", "Urdu"], horizontal=True)
length = col_b.radio("Length", ["Both", "Short alt text", "Long description"], horizontal=True)

if files and len(files) > MAX_IMAGES:
    st.warning(f"Only the first {MAX_IMAGES} images will be processed.")
    files = files[:MAX_IMAGES]

c1, c2 = st.columns([1, 5])
generate = c1.button("Generate", type="primary", disabled=not files)
if c2.button("Clear results"):
    st.session_state.results = []
    st.rerun()

if generate and files:
    st.session_state.results = []
    progress = st.progress(0.0, text="Starting")
    for i, f in enumerate(files):
        progress.progress(i / len(files), text=f"Describing {f.name} ({i + 1} of {len(files)})")
        raw = f.getvalue()
        item = {"id": uuid.uuid4().hex[:8], "name": f.name, "image": raw}
        try:
            data = describe_image(raw, api_key, model, fallback, provider)
            item["data"] = data
            item["missing_numbers"] = completeness_check(data)
        except Exception as exc:
            item["error"] = str(exc)
        st.session_state.results.append(item)
        time.sleep(1)  # gentle on free-tier rate limits
    progress.progress(1.0, text="Done")

for item in st.session_state.results:
    st.divider()
    left, right = st.columns([1, 2])
    left.image(item["image"], caption=item["name"], use_container_width=True)

    if "error" in item:
        right.error(f"Could not describe this image. {item['error']}")
        continue

    data = item["data"]
    right.markdown(f"**Image type:** {data.image_type}")

    if item["missing_numbers"]:
        right.warning(
            "Numbers found in the image text but missing from the long descriptions: "
            + ", ".join(item["missing_numbers"])
            + ". Check these."
        )
    if data.uncertain_parts:
        right.warning("The model was unsure about: " + "; ".join(data.uncertain_parts))

    fields = []
    if language in ("Both", "English"):
        if length in ("Both", "Short alt text"):
            fields.append(("English short alt text", data.short_alt_en, 80))
        if length in ("Both", "Long description"):
            fields.append(("English long description", data.long_desc_en, 220))
    if language in ("Both", "Urdu"):
        if length in ("Both", "Short alt text"):
            fields.append(("Urdu short alt text", data.short_alt_ur, 100))
        if length in ("Both", "Long description"):
            fields.append(("Urdu long description", data.long_desc_ur, 260))

    for label, value, height in fields:
        text = right.text_area(label, value=value, height=height, key=f"{item['id']}_{label}")
        with right.expander(f"Copy: {label}"):
            st.code(text, language=None, wrap_lines=True)

    if data.visible_text:
        with right.expander("Text the model read from the image"):
            for line in data.visible_text:
                st.write(f"- {line}")

import os
import time
import uuid

import streamlit as st

from branding import LOGO_PATH, NAME, show_header, show_welcome
from describer import completeness_check, describe_image
from results_view import LANGUAGES, LONG, SHORT, STYLES, render_result

MAX_IMAGES = 1

st.set_page_config(page_title=NAME, page_icon=str(LOGO_PATH), layout="wide")

show_welcome()
st.markdown(STYLES, unsafe_allow_html=True)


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

show_header()
st.markdown("Upload a chart, diagram or infographic to get a description in English and Urdu. Then check it, edit it, copy it or listen to it.")
st.info(
    "Review every description before you post it. The model can misread small details. "
    "Upload only images you are happy to send to a third-party AI service."
)

if not api_key:
    st.error(f"No API key found. Add {key_name} to Streamlit secrets. See the README.")
    st.stop()

st.header("1. Upload an image", anchor=False)
files = st.file_uploader(
    f"Image file (up to {MAX_IMAGES})",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)

st.header("2. Choose your description", anchor=False)
col_a, col_b = st.columns(2)
language = col_a.radio("Language", ["Both", "English", "Urdu"], horizontal=True)
length = col_b.radio("Length", ["Both", "Short alt text", "Long description"], horizontal=True)

if files and len(files) > MAX_IMAGES:
    st.warning(f"Only the first {MAX_IMAGES} images will be processed.")
    files = files[:MAX_IMAGES]

actions = st.container(horizontal=True, key="actions")
generate = actions.button("Generate description", type="primary", disabled=not files)
clear = actions.button("Clear results")
# One element either way, so the results below keep their place
st.caption("Upload an image to turn on the Generate description button." if not files else "")
if clear:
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

languages = [code for code, info in LANGUAGES.items() if language in ("Both", info["name"])]
kinds = {"Both": [SHORT, LONG], "Short alt text": [SHORT], "Long description": [LONG]}[length]

for item in st.session_state.results:
    st.divider()
    render_result(item, languages, kinds)

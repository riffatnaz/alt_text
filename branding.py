"""Altify name and logo: the welcome screen, the page header and the styles of the main page."""
import base64
from pathlib import Path

import streamlit as st

NAME = "Altify"
TAGLINE = "Making Every Image Accessible"
LOGO_PATH = Path(__file__).parent / "assets" / "altify-logo.svg"
_LOGO = "data:image/svg+xml;base64," + base64.b64encode(LOGO_PATH.read_bytes()).decode()

_STYLES = """
<style>
/* Welcome screen: covers the page for 2 seconds, then fades out by itself. It needs no script, so
   the app loads behind it, and a Streamlit rerun does not play it again. */
.altify-splash {
    position: fixed;
    inset: 0;
    z-index: 9999999;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 1.5rem;
    text-align: center;
    background: #ffffff;
    color: #172033;
    animation: altify-leave 2s ease-in-out forwards;
}
.altify-splash > * { animation: altify-enter 0.5s ease-out both; }
.altify-splash img { width: 8rem; height: 8rem; }
.altify-splash .name { margin-top: 1.25rem; font-size: 3rem; font-weight: 700; line-height: 1.2; }
.altify-splash .tagline { margin-top: 0.5rem; font-size: 1.375rem; line-height: 1.5; }
@keyframes altify-enter { from { opacity: 0; } }
@keyframes altify-leave {
    0%, 80% { opacity: 1; visibility: visible; }
    100% { opacity: 0; visibility: hidden; }
}
@media (prefers-color-scheme: dark) {
    .altify-splash { background: #0f172a; color: #ffffff; }
}
@media (prefers-reduced-motion: reduce) {
    .altify-splash { animation-timing-function: step-end; }
    .altify-splash > * { animation: none; }
}

/* Page header */
.altify-header { display: flex; align-items: center; gap: 1rem; }
.altify-header img { width: 3.5rem; height: 3.5rem; flex: none; }
.altify-header h1 { margin: 0; padding: 0; font-size: 2.25rem; line-height: 1.2; }
.altify-header p { margin: 0; font-size: 1.125rem; line-height: 1.5; }

/* Main page */
[data-testid="stMainBlockContainer"] { max-width: 75rem; padding-top: 4rem; }
[data-testid="stMain"] h2 { padding: 0.5rem 0 0; font-size: 1.5rem; line-height: 1.3; }
[data-testid="stWidgetLabel"] p, [role="radiogroup"] label p { font-size: 1rem; }
[data-testid="stWidgetLabel"] p { font-weight: 600; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: inherit !important; opacity: 1; font-size: 1rem; }
[class*="st-key-actions"] button { min-height: 2.75rem; padding-inline: 1.25rem; }
[class*="st-key-actions"] button p { font-size: 1rem; font-weight: 600; }
</style>
"""


def show_welcome() -> None:
    """Draw the welcome screen. Call it first, and on every run, so the elements below keep their place."""
    # Hidden from screen readers, which find the same name and tagline in the header straight away
    st.markdown(
        f"""{_STYLES}
<div class="altify-splash" aria-hidden="true">
<img src="{_LOGO}" alt=""><div class="name">{NAME}</div><div class="tagline">{TAGLINE}</div>
</div>""",
        unsafe_allow_html=True,
    )


def show_header() -> None:
    st.html(
        f'<header class="altify-header"><img src="{_LOGO}" alt="">'
        f"<div><h1>{NAME}</h1><p>{TAGLINE}</p></div></header>"
    )

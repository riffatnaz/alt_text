"""Layout of the results section: header, preview, language tabs, cards and detected text.

This file only presents what describer.py returns. It does not change any generated text.
"""
import base64
import html
from functools import partial

import streamlit as st

from speech import speech_controls
from tts import SpeechError, synthesize_urdu

SHORT, LONG = "short", "long"
TITLES = {SHORT: "Short Alt Text", LONG: "Detailed Image Description"}
LANGUAGES = {
    "en": {"name": "English", "tab": "English", "dir": "ltr"},
    "ur": {"name": "Urdu", "tab": "اردو", "dir": "rtl"},
}
EDIT_HEIGHT = {SHORT: 120, LONG: 280}

# Backgrounds and borders are translucent greys so they work in the light and dark themes.
STYLES = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Nastaliq+Urdu:wght@400;600&display=swap');

.alt-badge {
    display: inline-block;
    padding: 0.2rem 0.75rem;
    border-radius: 999px;
    background: rgba(128, 132, 149, 0.18);
    font-size: 1rem;
    line-height: 1.5;
    overflow-wrap: anywhere;
}
.alt-text {
    max-width: 70ch;
    font-size: 1.125rem;
    line-height: 1.7;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}
.alt-text[lang="ur"], [class*="st-key-edit_ur_"] textarea {
    direction: rtl;
    text-align: right;
    font-family: 'Noto Nastaliq Urdu', 'Jameel Noori Nastaleeq', 'Urdu Typesetting', serif;
    font-size: 1.25rem;
    line-height: 2.4;
}
.alt-text[lang="ur"] { max-width: none; }
[class*="st-key-edit_en_"] textarea { font-size: 1.125rem; line-height: 1.7; }

.alt-list { margin: 0; padding-inline: 1.5rem; font-size: 1.0625rem; line-height: 2; }
.alt-list li { font-family: "Source Sans", "Source Sans Pro", 'Noto Nastaliq Urdu', sans-serif; }
.alt-list li { margin: 0.25rem 0; overflow-wrap: anywhere; }

/* Cards */
[class*="st-key-card_"] {
    background: rgba(128, 132, 149, 0.07);
    border-radius: 0.75rem;
}
[class*="st-key-card_"] h3 { margin: 0; padding: 0; font-size: 1.25rem; line-height: 1.4; }

/* Card header: title on one side, Edit and Copy on the other, also on phones */
[class*="st-key-card_"] [data-testid="stHorizontalBlock"] {
    flex-flow: row nowrap;
    align-items: center;
    gap: 0.5rem;
}
[class*="st-key-card_"] [data-testid="stColumn"] { width: 5rem; min-width: 0; flex: 0 0 auto; }
[class*="st-key-card_"] [data-testid="stColumn"]:first-child { width: auto; flex: 1 1 0; }
[class*="st-key-toggle_"], [class*="st-key-toggle_"] .stButton { width: 100%; }
[class*="st-key-toggle_"] button {
    width: 100%;
    min-height: 2.5rem;
    padding-inline: 0;
    border: 1px solid rgba(128, 132, 149, 0.6);
    background: transparent;
}
[class*="st-key-toggle_"] button:hover { background: rgba(128, 132, 149, 0.18); }
[class*="st-key-toggle_"] button p { font-size: 1rem; }

/* Bold part of the Edit label names the field for screen readers only */
[class*="st-key-toggle_"] button strong {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
}

[data-testid="stTabs"] [role="tab"] { min-height: 2.75rem; padding-inline: 1rem; }
[data-testid="stTabs"] [role="tab"] p { font-size: 1.125rem; font-weight: 600; }
/* Full-strength text colour: the underline already marks the selected tab */
[data-testid="stTabs"] [role="tab"], [data-testid="stTabs"] [role="tab"] p { color: inherit; }
[class*="st-key-preview_"] [data-testid="stImageCaption"],
[class*="st-key-preview_"] [data-testid="stImageCaption"] * { color: inherit; opacity: 1; }
[data-testid="stExpander"] summary p { font-size: 1.125rem; font-weight: 600; }
[data-testid="stTabs"] [role="tab"]:focus-visible { outline: 3px solid currentColor; outline-offset: -3px; }
</style>
"""

# Streamlit has no copy button with a text label, so this small component adds one. It reads the
# text from its own card when pressed, which means edits that are still being typed are copied too.
# It also covers what Streamlit cannot do: setting lang on the Urdu tab and text box, setting alt
# on the preview image, and keeping keyboard focus in the card when Edit or Done is pressed.
COPY_HTML = '<button type="button"></button><span role="status"></span>'

COPY_CSS = """
button {
    box-sizing: border-box;
    width: 100%;
    min-height: 2.5rem;
    border: 1px solid rgba(128, 132, 149, 0.6);
    border-radius: 0.5rem;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
}
button:hover { background: rgba(128, 132, 149, 0.18); }
button:focus-visible { outline: 3px solid currentColor; outline-offset: 1px; }
span { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
"""

COPY_JS = """
async function copy(text) {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch (error) {
        // Clipboard API is blocked, for example on a plain http address
        const focused = document.activeElement;
        const box = document.createElement("textarea");
        box.value = text;
        box.style.cssText = "position:fixed;opacity:0";
        document.body.append(box);
        box.select();
        const copied = document.execCommand("copy");
        box.remove();
        focused?.focus();
        return copied;
    }
}

export default function ({ parentElement, data }) {
    const button = parentElement.querySelector("button");
    const status = parentElement.querySelector("span");
    const host = parentElement.host ?? parentElement;
    const card = host.closest('[class*="st-key-card_"]');
    let timer;

    const rest = () => {
        button.textContent = "Copy";
        button.setAttribute("aria-label", "Copy " + data.label);
        status.textContent = "";
    };

    const sync = () => {
        const box = card.querySelector("textarea");
        if (box) { box.lang = data.lang; box.dir = data.dir; }
        const tabs = card.closest('[data-testid="stTabs"]')?.querySelectorAll('[role="tab"]') ?? [];
        for (const tab of tabs) {
            if (tab.textContent.trim() === data.urduTab) tab.lang = "ur";
        }

        const image = document.querySelector(`.st-key-${data.preview} img`);
        if (image) image.alt = data.imageAlt;

        // Runs once the card has switched between reading and editing
        const mode = box ? "edit" : "read";
        if (card.dataset.mode && card.dataset.mode !== mode && document.activeElement === document.body) {
            (box ?? card.querySelector('[class*="st-key-toggle_"] button'))?.focus();
        }
        card.dataset.mode = mode;
    };

    button.onclick = async () => {
        const box = card.querySelector("textarea");
        const copied = await copy(box ? box.value : card.querySelector(".alt-text").textContent);
        button.textContent = copied ? "Copied" : "Failed";
        button.removeAttribute("aria-label");
        status.textContent = copied
            ? data.label + " copied"
            : "Could not copy. Select the text and copy it yourself.";
        clearTimeout(timer);
        timer = setTimeout(rest, 2500);
    };

    rest();
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(card, { childList: true, subtree: true });
    return () => { observer.disconnect(); clearTimeout(timer); };
}
"""

copy_button = st.components.v2.component("altify_copy", html=COPY_HTML, css=COPY_CSS, js=COPY_JS)


def _original_text(data, lang: str, kind: str) -> str:
    return getattr(data, f"{'short_alt' if kind == SHORT else 'long_desc'}_{lang}")


def _save_edit(item: dict, field: str, widget_key: str) -> None:
    if widget_key in st.session_state:
        item.setdefault("edits", {})[field] = st.session_state[widget_key]


def _toggle_edit(item: dict, field: str, widget_key: str) -> None:
    _save_edit(item, field, widget_key)
    editing = item.setdefault("editing", set())
    editing.symmetric_difference_update({field})


def _current_text(item: dict, lang: str, kind: str) -> str:
    return item.get("edits", {}).get(f"{lang}_{kind}", _original_text(item["data"], lang, kind))


def _speak_urdu(item: dict, kind: str, widget_key: str, request: str) -> None:
    """Make the audio for one press of Play. Text that was read before is not made again."""
    field = f"ur_{kind}"
    _save_edit(item, field, widget_key)
    text = _current_text(item, "ur", kind)
    made = item.setdefault("urdu_audio", {})
    clip = {"request": request}
    try:
        if text not in made:
            audio, note = synthesize_urdu(text)
            made[text] = {"audio": base64.b64encode(audio).decode(), "note": note}
        clip.update(made[text])
    except SpeechError as exc:
        clip["error"] = str(exc)
    item.setdefault("clips", {})[field] = clip


def _description_card(item: dict, lang: str, kind: str) -> None:
    info = LANGUAGES[lang]
    title = TITLES[kind]
    label = f"{info['name']} {title}"
    field = f"{lang}_{kind}"
    key = f"{field}_{item['id']}"
    widget_key = f"edit_{key}"
    editing = field in item.get("editing", set())
    text = _current_text(item, lang, kind)

    with st.container(border=True, key=f"card_{key}"):
        heading, edit, copy = st.columns([4, 1, 1])
        with heading:
            st.html(f"<h3>{title}</h3>")
        edit.button(
            f"{'Done' if editing else 'Edit'} **{'editing ' if editing else ''}{label}**",
            key=f"toggle_{key}",
            on_click=_toggle_edit,
            args=(item, field, widget_key),
        )
        with copy:
            copy_button(
                data={
                    "label": label,
                    "lang": lang,
                    "dir": info["dir"],
                    "urduTab": LANGUAGES["ur"]["tab"],
                    "preview": f"preview_{item['id']}",
                    "imageAlt": f"Uploaded image: {item['name']}",
                },
                key=f"copy_{key}",
            )
        speech_controls(
            key,
            label,
            info["name"],
            clip=item.get("clips", {}).get(field),
            on_speak=partial(_speak_urdu, item, kind, widget_key) if lang == "ur" else None,
        )

        if editing:
            st.text_area(
                label,
                value=text,
                height=EDIT_HEIGHT[kind],
                key=widget_key,
                label_visibility="collapsed",
                on_change=_save_edit,
                args=(item, field, widget_key),
            )
        else:
            st.html(
                f'<section class="alt-text" lang="{lang}" dir="{info["dir"]}" '
                f'aria-label="{label}">{html.escape(text)}</section>'
            )


def _warnings(item: dict) -> None:
    if item["missing_numbers"]:
        st.warning(
            "Numbers found in the image text but missing from the long descriptions: "
            + ", ".join(item["missing_numbers"])
            + ". Check these."
        )
    if item["data"].uncertain_parts:
        st.warning("The model was unsure about: " + "; ".join(item["data"].uncertain_parts))


def _detected_text(lines: list[str]) -> None:
    with st.expander("Text Detected in Image"):
        rows = "".join(f'<li dir="auto">{html.escape(line)}</li>' for line in lines)
        st.html(f'<ul class="alt-list" aria-label="Text detected in image">{rows}</ul>')


def render_result(item: dict, languages: list[str], kinds: list[str]) -> None:
    """Draw one result. languages and kinds hold what the user chose to see."""
    st.header("Image Analysis Results", anchor=False)
    preview, results = st.columns([1, 3], gap="large")

    with preview.container(border=True, key=f"preview_{item['id']}"):
        st.image(item["image"], caption=item["name"], width="stretch")

    with results:
        if "error" in item:
            st.error(f"Could not describe this image. {item['error']}")
            return

        data = item["data"]
        st.html(f'<span class="alt-badge">Image type: <strong>{html.escape(data.image_type)}</strong></span>')
        _warnings(item)

        # The key makes Streamlit remember the open tab when Play or Edit reruns the app
        tabs = st.tabs([LANGUAGES[code]["tab"] for code in languages], key=f"tabs_{item['id']}")
        for lang, tab in zip(languages, tabs):
            with tab:
                for kind in kinds:
                    _description_card(item, lang, kind)

        if data.visible_text:
            _detected_text(data.visible_text)

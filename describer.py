import base64
import io
import json
import re
import time

from PIL import Image
from pydantic import BaseModel

from prompts import SYSTEM_PROMPT, USER_PROMPT

# (main model, fallback model) for each provider. Model names change.
# Override them with MODEL_NAME and FALLBACK_MODEL in Streamlit secrets.
DEFAULTS = {
    "gemini": ("gemini-2.5-flash", "gemini-2.5-flash-lite"),
    "groq": ("qwen/qwen3.8-27b", "openai/gpt-oss-120b"),
}

JSON_FIELDS_NOTE = (
    "\n\nReturn only one JSON object with exactly these fields: "
    "image_type (string), visible_text (list of strings), short_alt_en (string), "
    "long_desc_en (string), short_alt_ur (string), long_desc_ur (string), "
    "uncertain_parts (list of strings). Use an empty list when there is nothing to report."
)


class AltTextResult(BaseModel):
    image_type: str
    visible_text: list[str]
    short_alt_en: str
    long_desc_en: str
    short_alt_ur: str
    long_desc_ur: str
    uncertain_parts: list[str]


def prepare_image(raw: bytes, max_side: int = 1600) -> tuple[bytes, str]:
    """Resize large images and flatten transparency so the API call stays small."""
    img = Image.open(io.BytesIO(raw))
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, "white")
        background.paste(img, mask=img.split()[-1])
        img = background
    else:
        img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue(), "image/jpeg"


def parse_json_reply(text: str) -> AltTextResult:
    """Pull the JSON object out of a model reply, even if it adds thinking text or fences."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object in the model reply.")
    return AltTextResult.model_validate_json(text[start:end + 1])


def _call_gemini(image_bytes: bytes, mime: str, api_key: str, model: str) -> AltTextResult:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=[types.Part.from_bytes(data=image_bytes, mime_type=mime), USER_PROMPT],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=AltTextResult,
            temperature=0.2,
        ),
    )
    if getattr(response, "parsed", None):
        return response.parsed
    return parse_json_reply(response.text)


def _call_groq(image_bytes: bytes, mime: str, api_key: str, model: str) -> AltTextResult:
    from groq import Groq

    client = Groq(api_key=api_key)
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT + JSON_FIELDS_NOTE},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": USER_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            },
        ],
        temperature=0.2,
        max_completion_tokens=4096,
        response_format={"type": "json_object"},
    )
    return parse_json_reply(response.choices[0].message.content)


def describe_image(raw: bytes, api_key: str, model: str | None = None,
                   fallback: str | None = None, provider: str = "gemini") -> AltTextResult:
    """Send one image to the chosen provider and return structured descriptions."""
    provider = (provider or "gemini").lower()
    if provider not in DEFAULTS:
        raise ValueError(f"Unknown provider '{provider}'. Use 'gemini' or 'groq'.")
    call = _call_groq if provider == "groq" else _call_gemini
    main_default, fallback_default = DEFAULTS[provider]

    image_bytes, mime = prepare_image(raw)
    models = [m for m in (model or main_default, fallback or fallback_default) if m]
    last_error = None

    for name in models:
        for _ in range(2):
            try:
                return call(image_bytes, mime, api_key, name)
            except Exception as exc:  # rate limit, bad JSON, network
                last_error = exc
                time.sleep(3)
    raise RuntimeError(f"All models failed. Last error: {last_error}")


_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _numbers(text: str) -> set[str]:
    text = text.translate(_DIGITS).replace(",", "")
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def completeness_check(result: AltTextResult) -> list[str]:
    """Return numbers that appear in the image text but not in either long description.
    This is a simple code check. It does not prove the description is complete."""
    seen = _numbers(" ".join(result.visible_text))
    described = _numbers(result.long_desc_en) | _numbers(result.long_desc_ur)
    return sorted(seen - described)

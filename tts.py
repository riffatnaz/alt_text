"""Turns Urdu text into MP3 audio with Tiny-Voca Urdu, an open-source model that runs on this computer.

The code in tiny_voca/ is the model's official inference code, unchanged. This file downloads the
model once, prepares text for it, and keeps it in memory between requests. No text leaves the app.
"""
import hashlib
import io
import logging
import os
import re
import threading
import unicodedata
from pathlib import Path

import requests

VOICES = ("ur_female", "ur_male")
SAMPLE_RATE = 24000
MAX_CHARACTERS = 6000  # keeps one press of Play from using the processor for minutes

# A fixed revision and checksum, so the app never loads a file that differs from the tested one
MODEL_URL = (
    "https://huggingface.co/steptu/tiny-voca-urdu/resolve/"
    "8a360947842baf059ffaee3005b69788db5181bd/tiny-voca-urdu.pt"
)
MODEL_SHA256 = "a358abd86e0ac48beb2b241592c738c8eca6af8c5006fcf105cbe1287e303d8b"
MODEL_PATH = Path(__file__).parent / "models" / "tiny-voca-urdu.pt"

log = logging.getLogger(__name__)
_lock = threading.Lock()  # one request at a time: each already uses all processor cores
_model = None


class SpeechError(Exception):
    """A problem described in words that are safe to show to the user."""


# ---------------------------------------------------------------- Text

_LETTER_NAMES = dict(zip(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "اے بی سی ڈی ای ایف جی ایچ آئی جے کے ایل ایم این او پی کیو آر ایس ٹی یو وی ڈبلیو ایکس وائی زیڈ".split(),
))
_DIGIT_NAMES = "صفر ایک دو تین چار پانچ چھ سات آٹھ نو".split()
_CURRENCIES = {"$": "ڈالر", "€": "یورو", "£": "پاؤنڈ", "₹": "روپے", "Rs": "روپے", "PKR": "روپے", "USD": "ڈالر"}
_UNITS = {
    "km": "کلومیٹر", "cm": "سینٹی میٹر", "mm": "ملی میٹر", "kg": "کلوگرام", "mg": "ملی گرام",
    "ml": "ملی لیٹر", "°C": "ڈگری سینٹی گریڈ", "°F": "ڈگری فارن ہائیٹ",
}
_SYMBOLS = {
    "&": "اور", "+": "جمع", "=": "برابر", "×": "ضرب", "÷": "تقسیم", "@": "ایٹ", "#": "ہیش", "%": "فیصد",
    "°": "ڈگری", "→": "سے", "²": "مربع", "³": "مکعب", **{k: v for k, v in _CURRENCIES.items() if len(k) == 1},
}
_PAUSES = "،,.؟?!:;؛"
_SILENT = "|~^`"  # symbols used as decoration; brackets, quotes and dashes are silent too
_LATIN = "A-Za-zÀ-ɏ"
_WORD = rf"[{_LATIN}]+(?:['’][{_LATIN}]+)*"
_NUMBER = r"\d+(?:\.\d+)?"
_SCALE = r"(?:ہزار|لاکھ|کروڑ|ارب|ملین|بلین|thousand|million|billion)"
_KEEP_PHRASE = "\u061c"  # invisible and silent; see _prepare


def _spell_digits(match: re.Match) -> str:
    return " " + " ".join(_DIGIT_NAMES[int(digit)] for digit in match.group()) + " "


def _read_latin(match: re.Match) -> str:
    """Short capitals are read as letters (AI, GDP), unless they belong to a title in capitals."""
    run = match.group()
    if re.search(r"[A-Z]{4,}", run):
        return run
    return re.sub(
        r"(?<![A-Za-z'’])[A-Z]{1,3}(?![A-Za-z'’])",
        lambda word: " ".join(_LETTER_NAMES[letter] for letter in word.group()),
        run,
    )


def _prepare(text: str) -> tuple[str, list[str], list[str]]:
    """Return the text to speak, its English words, and the characters that cannot be spoken.

    The model reads Urdu script only and drops what it does not know without saying so. Here
    everything is either put in a form that it can say, or reported.
    """
    for mark in "²³":  # before NFKC, which would turn them into plain digits
        text = text.replace(mark, f" {_SYMBOLS[mark]} ")
    text = unicodedata.normalize("NFKC", text)
    # Invisible direction marks and joiners; a non-joiner only separates letters
    text = "".join(char for char in text if unicodedata.category(char) != "Cf")
    text = re.sub(r"\d", lambda digit: str(unicodedata.digit(digit.group())), text)

    # Numbers: the model loses leading zeros, very long numbers and the commas of 1,00,000
    text = re.sub(r"(?<![\d,٬])\d{1,3}(?:[,٬]\d{2,3})*[,٬]\d{3}(?!\d)", lambda m: re.sub("[,٬]", "", m.group()), text)
    text = text.replace("٫", ".").replace("٪", "%")
    text = re.sub(r"(?<![\d.])(?:0\d+|\d{14,})", _spell_digits, text)
    money = "|".join(re.escape(sign) for sign in _CURRENCIES)
    text = re.sub(
        rf"(?<![{_LATIN}])({money})\.?\s*({_NUMBER})(\s*{_SCALE})?",
        lambda m: f"{m.group(2)}{m.group(3) or ''} {_CURRENCIES[m.group(1)]} ",
        text,
    )
    units = "|".join(re.escape(unit) for unit in _UNITS)
    text = re.sub(rf"(?<=\d)\s*({units})(?![{_LATIN}])", lambda m: f" {_UNITS[m.group(1)]} ", text)
    text = re.sub(rf"(?<![\d\-–/])(\d+)\s*[-–]\s*(\d+)(?![\d\-–/])", r"\1 سے \2", text)  # 10-20
    text = re.sub(rf"(?<![\d/])(\d+)\s*/\s*(\d+)(?![\d/])", r"\1 بٹا \2", text)  # 3/4
    text = re.sub(rf"(?:(?<=\s)|^)[-−]\s?(?=\d)", " منفی ", text)
    text = re.sub(rf"<\s*({_NUMBER})", r"\1 سے کم ", text)
    text = re.sub(rf">\s*({_NUMBER})", r"\1 سے زیادہ ", text)
    text = re.sub(r"(?<=\d)\+(?!\s*\d)", " سے زیادہ ", text)

    # English words are kept: eSpeak NG, inside the model's code, knows how they sound
    text = re.sub(r"\b(?:[A-Z]\.){2,}", lambda m: m.group().replace(".", "") + " ", text)  # U.S.
    english = list(dict.fromkeys(re.findall(_WORD, text)))
    text = re.sub(rf"(?<=[{_LATIN}])\.(?=[{_LATIN}])", " ڈاٹ ", text)  # who.int
    text = re.sub(rf"{_WORD}(?:[ \-]+{_WORD})*", _read_latin, text)

    unreadable = []
    spoken = ""
    for char in text:
        kind = unicodedata.category(char)
        if char in _SYMBOLS:
            char = f" {_SYMBOLS[char]} "
        elif char in _PAUSES or char in "٬\n" or char.isspace() or char.isdigit():
            pass
        elif char == "۔":  # the model splits sentences at ".", which it reads the same way
            char = ". "
        elif "\u0600" <= char <= "\u06ff" or re.match(rf"[{_LATIN}'’]", char):
            pass
        elif kind[0] in "PZ" or char in _SILENT or kind == "Mn":
            char = " "
        else:
            if char not in unreadable:
                unreadable.append(char)
            char = " "
        spoken += char
    # A new line ends a sentence, even without a full stop
    spoken = ". ".join(line.strip().rstrip(".") for line in spoken.splitlines() if line.strip())

    # The model drops a phrase with no Urdu letter in it, such as a title in English. The added
    # character counts as one, but makes no sound.
    phrases = re.split(rf"([{re.escape(_PAUSES)}]+)", spoken)
    spoken = "".join(
        f"{phrase} {_KEEP_PHRASE}"
        if re.search(rf"[{_LATIN}]", phrase) and not re.search(r"[\u0600-\u06ff]", phrase)
        else phrase
        for phrase in phrases
    )
    return spoken, english, unreadable


def _note(english: list[str], unreadable: list[str]) -> str:
    """Tell the listener what may have sounded wrong or was left out."""
    parts = []
    if english:
        shown = ", ".join(english[:5]) + (f" and {len(english) - 5} more" if len(english) > 5 else "")
        parts.append(f"The Urdu voice only approximates English words: {shown}.")
    if unreadable:
        parts.append(f"These characters could not be read aloud: {' '.join(unreadable[:10])}")
    return " ".join(parts)


# ---------------------------------------------------------------- Model

def _checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _model_file() -> Path:
    """Path of the model file. Downloads it (18 MB) if it is missing or damaged."""
    if MODEL_PATH.exists() and _checksum(MODEL_PATH) == MODEL_SHA256:
        return MODEL_PATH
    partial = MODEL_PATH.with_suffix(f".{os.getpid()}.part")
    try:
        MODEL_PATH.parent.mkdir(exist_ok=True)
        with requests.get(MODEL_URL, stream=True, timeout=30) as response:
            response.raise_for_status()
            with partial.open("wb") as file:
                for chunk in response.iter_content(1 << 20):
                    file.write(chunk)
        if _checksum(partial) != MODEL_SHA256:
            raise SpeechError("The Urdu voice was not downloaded correctly. Press Play to try again.")
        partial.replace(MODEL_PATH)
    except (requests.RequestException, OSError) as exc:
        log.warning("Urdu speech: model download failed (%s)", type(exc).__name__)
        raise SpeechError(
            "The Urdu voice could not be downloaded. Check the internet connection and try again."
        ) from exc
    finally:
        partial.unlink(missing_ok=True)
    return MODEL_PATH


def _load():
    """Load the model on first use. Python keeps this module, and so the model, across Streamlit reruns."""
    global _model
    if _model is None:
        try:
            import soundfile  # noqa: F401  checked here, used in synthesize_urdu
            import espeakng_loader  # noqa: F401
            from tiny_voca import text as front_end
            from tiny_voca.infer import load_model
        except (ImportError, OSError) as exc:  # OSError: PyTorch's own libraries failed to load
            log.warning("Urdu speech: packages missing (%s)", exc)
            raise SpeechError("Urdu audio is not installed. Run: pip install -r requirements.txt") from exc
        # English vowels that the model has no single sound for, built from those it has
        front_end._SPLIT.update({
            "iə": ("iː", "ə"), "eə": ("eː", "ə"), "ʊə": ("uː", "ə"), "ɔɪ": ("oː", "ɪ"),
            "aɪə": ("aː", "ɪ", "ə"), "aʊə": ("aː", "ʊ", "ə"),
        })
        _model = load_model(_model_file())
    return _model


def synthesize_urdu(text: str) -> tuple[bytes, str]:
    """Return MP3 audio of the text and a note for the listener, which is empty if all is well.

    Raises SpeechError if there is no audio. Audio is never written to disk.
    """
    if not text.strip():
        raise SpeechError("There is no text to read.")
    if len(text) > MAX_CHARACTERS:
        raise SpeechError("This text is too long to read aloud. Shorten it and try again.")
    spoken, english, unreadable = _prepare(text)
    if not any(char.isalnum() for char in spoken):
        raise SpeechError("There is nothing in this text that the Urdu voice can read.")

    voice = os.environ.get("URDU_VOICE", VOICES[0])
    if voice not in VOICES:
        raise SpeechError(f"URDU_VOICE must be {' or '.join(VOICES)}.")
    with _lock:
        try:
            model = _load()
            import soundfile
            from tiny_voca.infer import speak_text

            wave, _ = speak_text(model, spoken, voice)
            audio = io.BytesIO()
            soundfile.write(audio, wave.numpy(), SAMPLE_RATE, format="MP3")
        except SpeechError:
            raise
        except MemoryError as exc:
            raise SpeechError("There is not enough memory to make the Urdu audio.") from exc
        except Exception as exc:  # whatever goes wrong in the model, the rest of the page must keep working
            log.exception("Urdu speech: the model failed")
            raise SpeechError("The Urdu audio could not be made. Try again, or edit the text.") from exc
    return audio.getvalue(), _note(english, unreadable)

"""Urdu front end: text -> phoneme tokens with a stress feature.

Same interface as the Egyptian and Persian front ends it replaces, so the model, annotation and training code are unchanged.

  text -> ur_normalize.normalize (numbers in words, letter forms) -> phrases (split at pause punctuation, kept as tokens)
       -> eSpeak NG's Urdu voice per phrase (IPA, one separator between phonemes, stress marks) -> tokens

* eSpeak NG comes from the espeakng-loader wheel (library + data), so the phonemes do not depend on a system install.
  Its version is part of the runtime identity recorded by annotation.
* A token is one phoneme. eSpeak's IPA is mapped to the inventory: its short a / ʌ / ə are one vowel ə; e o i u ɛ ɔ
  (eSpeak's short spellings of the long vowels) are eː oː iː uː ɛː ɔː; nasal vowels are long (ãː ẽː õː ĩː ũː); the
  Arabic-letter sounds ʂ ʐ ð (ص ض ظ ذ) are s z z; r. (eSpeak's flap) is ɽ; ɹ ɾ are r; w is ʋ; tʃ dʒ are c ɟ.
  A geminate (kː) is two identical tokens. Diphthongs aɪ aʊ are aː ɪ / aː ʊ.
* Stress is eSpeak's primary stress, a parallel feature on the vowel that carries it (1 = primary).
* Punctuation, word boundaries and the utterance edges are tokens that may last zero frames.
"""

from dataclasses import dataclass, field
import ctypes
import hashlib
import json
import os
import re
import threading
import unicodedata

from .ur_normalize import normalize

FRONTEND_VERSION = "ur-1"
FRONTENDS = ("ur",)
FRONTEND_VARIABLE = "TINY_VOCA_FRONTEND"
_frontend = "ur"

PAD, BOS, EOS, SP, UNK = "<pad>", "<bos>", "<eos>", "<sp>", "<unk>"
SPECIALS = (PAD, BOS, EOS, SP, UNK)
PUNCTUATION = (",", ".", "?", "!", ";", ":", "…")
PAUSE_PUNCT = "،,۔.؟?!:;؛…"
_PUNCT_MAP = {"،": ",", ",": ",", "۔": ".", ".": ".", "؟": "?", "?": "?", "!": "!", "؛": ";", ";": ";", ":": ":", "…": "…"}
CONSONANTS = ("p", "b", "t", "d", "ʈ", "ɖ", "k", "ɡ", "q", "pʰ", "bʰ", "tʰ", "dʰ", "ʈʰ", "ɖʰ", "kʰ", "ɡʰ",
              "c", "ɟ", "cʰ", "ɟʰ", "f", "s", "z", "ʃ", "ʒ", "x", "ɣ", "h", "m", "n", "ŋ", "l", "r", "ɽ", "ɽʰ", "j", "ʋ")
VOWELS = ("ə", "ɪ", "ʊ", "aː", "iː", "uː", "eː", "oː", "ɛː", "ɔː", "ãː", "ẽː", "õː", "ĩː", "ũː")
_nfc = lambda x: unicodedata.normalize("NFC", x)
CONSONANTS, VOWELS = tuple(map(_nfc, CONSONANTS)), tuple(map(_nfc, VOWELS))
PHONES = CONSONANTS + VOWELS
# Append-only: changing the order or removing a symbol invalidates checkpoints.
SYMBOLS = SPECIALS + PUNCTUATION + PHONES
SYMBOL_TO_ID = {symbol: index for index, symbol in enumerate(SYMBOLS)}
PHONE_SET = frozenset(PHONES)
PHONE_IDS = frozenset(SYMBOL_TO_ID[p] for p in PHONES) | {SYMBOL_TO_ID[UNK]}
VOICELESS = frozenset(("p", "t", "ʈ", "k", "q", "pʰ", "tʰ", "ʈʰ", "kʰ", "c", "cʰ", "f", "s", "ʃ", "x", "h"))
VOWEL_SET = frozenset(VOWELS)

_MAP = {"a": "ə", "ʌ": "ə", "ɐ": "ə", "e": "eː", "o": "oː", "i": "iː", "u": "uː", "ɛ": "ɛː", "ɔ": "ɔː", "ɪː": "iː",
        "ʊː": "uː", "ẽ": "ẽː", "ã": "ãː", "õ": "õː", "ĩ": "ĩː", "ũ": "ũː", "ɛ̃": "ẽː", "ɛ̃ː": "ẽː",
        "ʂ": "s", "ʐ": "z", "ð": "z", "θ": "s", "r.": "ɽ", "r.ʰ": "ɽʰ", "ɹ": "r", "ɾ": "r", "w": "ʋ", "v": "ʋ", "ɦ": "h",
        "tʃ": "c", "dʒ": "ɟ", "tʃʰ": "cʰ", "dʒʰ": "ɟʰ", "ɑ": "aː", "ɑː": "aː", "æ": "ɛː", "ɜː": "ə", "ɒ": "ɔː"}
_MAP = {_nfc(k): _nfc(v) for k, v in _MAP.items()}
_SPLIT = {"aɪ": ("aː", "ɪ"), "aʊ": ("aː", "ʊ"), "əl": ("ə", "l"), "eɪ": ("eː",), "oʊ": ("oː",), "əʊ": ("oː",)}
_UR_WORD = re.compile(r"[؀-ۿ]+")


class NothingToPronounce(ValueError):
    """The text has no Urdu word to say."""


@dataclass(frozen=True)
class Phonemized:
    symbols: tuple
    ids: tuple
    stress: tuple
    unknown: tuple
    optional: tuple = field(default=())
    diacritized: tuple = field(default=())  # here: eSpeak's IPA of each phrase, for inspection

    def __len__(self):
        return len(self.ids)


def frontend():
    return _frontend


def set_frontend(name):
    if name not in FRONTENDS:
        raise ValueError(f"front end must be one of {FRONTENDS}, not {name!r}")


def _espeak_version():
    try:
        import importlib.metadata as md
        return md.version("espeakng-loader")
    except Exception:
        return "unknown"


def frontend_identity():
    return {"frontend_version": FRONTEND_VERSION, "phonemizer": "eSpeak NG ur (IPA) via espeakng-loader + inventory map",
            "symbols": list(SYMBOLS)}


def frontend_runtime():
    h = hashlib.sha256()
    for name in ("text.py", "ur_normalize.py"):
        h.update(open(os.path.join(os.path.dirname(__file__), name), "rb").read())
    return {"phonemizer": h.hexdigest(), "espeakng_loader": _espeak_version()}


def frontend_fingerprint():
    return hashlib.sha256(json.dumps(frontend_identity(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


_lib = None
_lock = threading.Lock()
_mem = {}
_MODE = 0x02 | (ord("_") << 8)   # IPA, "_" between phonemes


def _espeak():
    global _lib
    if _lib is None:
        import espeakng_loader
        lib = ctypes.cdll.LoadLibrary(espeakng_loader.get_library_path())
        lib.espeak_Initialize.restype = ctypes.c_int
        if lib.espeak_Initialize(0x02, 0, espeakng_loader.get_data_path().encode(), 0) <= 0:
            raise RuntimeError("eSpeak NG failed to initialize")
        if lib.espeak_SetVoiceByName(b"ur") != 0:
            raise RuntimeError("eSpeak NG has no Urdu voice")
        lib.espeak_TextToPhonemes.restype = ctypes.c_char_p
        lib.espeak_TextToPhonemes.argtypes = [ctypes.POINTER(ctypes.c_char_p), ctypes.c_int, ctypes.c_int]
        _lib = lib
    return _lib


def _ipa(phrase):
    """eSpeak IPA of one phrase: words separated by spaces, phonemes by '_'."""
    if phrase in _mem:
        return _mem[phrase]
    with _lock:
        lib = _espeak()
        buf = ctypes.c_char_p(phrase.encode()); ptr = ctypes.pointer(buf); out = []
        while ptr.contents.value:
            r = lib.espeak_TextToPhonemes(ptr, 1, _MODE)
            if r:
                out.append(r.decode())
    res = " ".join(" ".join(out).split())
    _mem[phrase] = res
    return res


def prefetch(texts):
    """Interface parity (eSpeak is fast; nothing to batch)."""


def sentence_addressee(text):
    """Interface parity with the Egyptian front end."""
    return None


def passage_addressee(text):
    return None


def split_phrases(text):
    """[(phrase, punct)] split at pause punctuation; punct is the closing mark or '' at the end."""
    parts = re.split(f"([{re.escape(PAUSE_PUNCT)}]+)", text)
    out = []
    for i in range(0, len(parts), 2):
        ph = " ".join(parts[i].split()); pu = parts[i + 1][0] if i + 1 < len(parts) else ""
        if ph and _UR_WORD.search(ph):
            out.append((ph, pu))
        elif pu and out:
            out[-1] = (out[-1][0], out[-1][1] or pu)
    return out


def _word_tokens(word):
    """eSpeak word ('k_ɪ_t_ˈaː_b') -> (symbols, stress, unknown)."""
    symbols, stress, unknown = [], [], []
    word = re.sub(r"\([a-z]+\)", "", word)   # language-switch markers
    for raw in word.split("_"):
        primary = "ˈ" in raw
        p = re.sub("ː+", "ː", _nfc(raw.replace("ˈ", "").replace("ˌ", "").replace("ʲ", "")))
        if not p:
            continue
        gem = p.endswith("ː") and p[:-1] in CONSONANTS
        if gem:
            p = p[:-1]
        seq = _SPLIT.get(p) or (_MAP.get(p, p),)
        for k, s in enumerate(seq):
            if s not in PHONE_SET:
                symbols.append(UNK); stress.append(0); unknown.append(raw); continue
            symbols.append(s); stress.append(1 if primary and k == 0 and s in VOWEL_SET else 0)
        if gem:
            symbols.append(symbols[-1]); stress.append(0)
    if sum(stress) > 1:   # one primary per word: keep the last
        last = max(i for i, v in enumerate(stress) if v)
        stress = [1 if i == last else 0 for i in range(len(stress))]
    return symbols, stress, unknown


def tokenize_ipa(ipa):
    symbols, stress, unknown = [], [], []
    for word in ipa.split():
        s, st, unk = _word_tokens(word)
        if not s:
            continue
        if symbols:
            symbols.append(SP); stress.append(0)
        symbols += s; stress += st; unknown += unk
    return symbols, stress, unknown


def phonemize(text, addressee=None):
    """``addressee`` is accepted for interface parity and ignored."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must not be empty")
    parts = split_phrases(normalize(text))
    if not parts:
        raise NothingToPronounce("the text has nothing to pronounce")
    symbols, stress, unknown, shown = [BOS], [0], [], []
    for phrase, pu in parts:
        r = _ipa(phrase)
        s, st, unk = tokenize_ipa(r)
        if not s:
            continue
        if symbols[-1] != BOS and symbols[-1] not in PUNCTUATION:
            symbols.append(SP); stress.append(0)
        symbols += s; stress += st; unknown += unk; shown.append(r)
        if pu:
            symbols.append(_PUNCT_MAP.get(pu, ",")); stress.append(0)
    symbols.append(EOS); stress.append(0)
    if not any(s in PHONE_SET for s in symbols):
        raise NothingToPronounce("the text has nothing to pronounce")
    return Phonemized(tuple(symbols), tuple(SYMBOL_TO_ID[s] for s in symbols), tuple(stress), tuple(unknown),
                      tuple(0 for _ in symbols), tuple(shown))


def drop(ph, remove):
    """Copy of ``ph`` without the token positions in ``remove`` (interface parity; no optional tokens here)."""
    remove = set(remove)
    keep = [i for i in range(len(ph.symbols)) if i not in remove]
    pick = lambda seq: tuple(seq[i] for i in keep) if seq else seq
    return Phonemized(pick(ph.symbols), pick(ph.ids), pick(ph.stress), ph.unknown, pick(ph.optional), ph.diacritized)


def is_phone(token_ids):
    return [int(i) in PHONE_IDS for i in token_ids]

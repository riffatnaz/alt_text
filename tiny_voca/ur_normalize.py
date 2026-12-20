"""Urdu text normalization shared by the corpus builder and the front end.

normalize(text): Arabic letter forms -> Urdu (ي ى -> ی, ك -> ک, ه -> ہ, ة -> ۃ, ۂ -> ۂ), Urdu/Arabic digits -> ASCII,
tatweel, zero-width joiners and direction marks removed, spaces squeezed, and every number written out in words (South Asian
scales: ہزار لاکھ کروڑ ارب; 1100-1999 read in hundreds like years, انیس سو پچانوے; decimals with اعشاریہ; percent with فیصد).
Short-vowel marks (zabar, zer, pesh ...) are kept: espeak-ng uses them when they are written.
"""
import re

# 0..99: Urdu number words are irregular, so all of them are listed.
_UNITS = ("صفر ایک دو تین چار پانچ چھ سات آٹھ نو دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس بیس "
          "اکیس بائیس تئیس چوبیس پچیس چھبیس ستائیس اٹھائیس انتیس تیس اکتیس بتیس تینتیس چونتیس پینتیس چھتیس سینتیس "
          "اڑتیس انتالیس چالیس اکتالیس بیالیس تینتالیس چوالیس پینتالیس چھیالیس سینتالیس اڑتالیس انچاس پچاس اکاون باون "
          "ترپن چون پچپن چھپن ستاون اٹھاون انسٹھ ساٹھ اکسٹھ باسٹھ تریسٹھ چونسٹھ پینسٹھ چھیاسٹھ سڑسٹھ اڑسٹھ انہتر ستر "
          "اکہتر بہتر تہتر چوہتر پچھتر چھہتر ستتر اٹھہتر اناسی اسی اکیاسی بیاسی تراسی چوراسی پچاسی چھیاسی ستاسی اٹھاسی "
          "نواسی نوے اکانوے بانوے ترانوے چورانوے پچانوے چھیانوے ستانوے اٹھانوے ننانوے").split()
assert len(_UNITS) == 100
_SCALES = [(10 ** 11, "کھرب"), (10 ** 9, "ارب"), (10 ** 7, "کروڑ"), (10 ** 5, "لاکھ"), (1000, "ہزار"), (100, "سو")]


def number_words(n):
    """Cardinal in words: 250 -> دو سو پچاس, 1995 -> انیس سو پچانوے, 2006 -> دو ہزار چھ, 150000 -> ایک لاکھ پچاس ہزار."""
    if n < 100:
        return _UNITS[n]
    if 1100 <= n < 2000 and n % 100:
        return f"{_UNITS[n // 100]} سو" + (f" {_UNITS[n % 100]}" if n % 100 else "")
    parts = []
    for value, name in _SCALES:
        if n >= value:
            parts.append(f"{number_words(n // value)} {name}"); n %= value
    if n:
        parts.append(_UNITS[n])
    return " ".join(parts)


_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ة": "ۃ", "ـ": None, "‌": None, "‍": None,
                          "‏": None, "‎": None, "‪": None, "‬": None, "﻿": None})
_THOUSANDS = re.compile(r"(?<=\d)[,٬](?=\d{3}\b)")
_DECIMAL = re.compile(r"(\d+)[.٫](\d+)")
_PERCENT = re.compile(r"(\d+(?:[.٫]\d+)?)\s*[%٪]")
_NUMBER = re.compile(r"\d+")


def _decimal(m):
    return f"{number_words(int(m.group(1)))} اعشاریہ " + " ".join(_UNITS[int(d)] for d in m.group(2))


def numbers_to_words(text):
    text = _THOUSANDS.sub("", text)
    text = _PERCENT.sub(lambda m: m.group(1) + " فیصد", text)
    text = _DECIMAL.sub(_decimal, text)
    return _NUMBER.sub(lambda m: f" {number_words(int(m.group()))} " if len(m.group()) <= 13 else " ", text)


def normalize(text):
    text = text.translate(_LETTERS).translate(_DIGITS).replace("ۂ", "ۂ").replace("ۀ", "ۂ")
    text = numbers_to_words(text)
    text = re.sub(r"\s+([،۔؟!؛:])", r"\1", text)
    return " ".join(text.split())

"""Run every image in tests/images through the model and write tests/results.csv.
Then open the CSV and fill the last three columns by hand.

Usage:
    export GEMINI_API_KEY="your-key"      # or GROQ_API_KEY with PROVIDER=groq
    python evaluate.py
    PROVIDER=groq GROQ_API_KEY="your-key" python evaluate.py   # to test Groq
"""
import csv
import os
import time
from pathlib import Path

from describer import completeness_check, describe_image

provider = os.environ.get("PROVIDER", "gemini").lower()
key_name = "GROQ_API_KEY" if provider == "groq" else "GEMINI_API_KEY"
key = os.environ.get(key_name)
if not key:
    raise SystemExit(f"Set {key_name} first.")

images = sorted(p for p in Path("tests/images").iterdir()
                if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
if not images:
    raise SystemExit("Put test images in tests/images/ first.")

header = ["filename", "image_type", "visible_text", "short_alt_en", "long_desc_en",
          "short_alt_ur", "long_desc_ur", "uncertain_parts", "missing_numbers",
          "correct_en (yes/no)", "correct_ur (yes/no)", "notes"]

with open("tests/results.csv", "w", newline="", encoding="utf-8-sig") as out:
    writer = csv.writer(out)
    writer.writerow(header)
    for path in images:
        print("Running", path.name)
        try:
            r = describe_image(path.read_bytes(), key, provider=provider)
            writer.writerow([
                path.name, r.image_type, " | ".join(r.visible_text), r.short_alt_en,
                r.long_desc_en, r.short_alt_ur, r.long_desc_ur,
                " | ".join(r.uncertain_parts), ", ".join(completeness_check(r)), "", "", "",
            ])
        except Exception as exc:
            writer.writerow([path.name, f"ERROR: {exc}"] + [""] * 10)
        time.sleep(4)
print("Saved tests/results.csv")

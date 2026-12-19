# Image Alt-Text Generator

A small web app that writes accessible descriptions (alt text) for charts, diagrams and
infographics in Urdu and English. The user reviews and edits the text before using it.

## Choose a provider

The app supports Gemini (default) and Groq. 

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit interface |
| `describer.py` | Image resizing, model call, completeness check |
| `prompts.py` | The prompt. Edit it here without touching the interface |
| `evaluate.py` | Runs the test images and writes a CSV to score by hand |
| `requirements.txt` | Library and Model Requirements |

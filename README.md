# Image Alt-Text Generator

A small web app that writes accessible descriptions (alt text) for charts, diagrams and
infographics in Urdu and English. The user reviews and edits the text before using it.

## Choose a provider

The app supports Gemini (default) and Groq. 

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit interface |
| `branding.py` | Altify logo, welcome screen, page header and page styles |
| `results_view.py` | Layout of the results: language tabs, description cards, detected text |
| `speech.py` | Play, pause, resume and stop controls. Reads English aloud in the browser |
| `tts.py` | Makes the Urdu audio: downloads and runs the speech model, prepares text for it |
| `tiny_voca/` | Official Tiny-Voca Urdu inference code, unchanged (Apache-2.0, see its `LICENSE`) |
| `describer.py` | Image resizing, model call, completeness check |
| `prompts.py` | The prompt. Edit it here without touching the interface |
| `evaluate.py` | Runs the test images and writes a CSV to score by hand |
| `requirements.txt` | Library and Model Requirements |

## Listening to descriptions

English is read by the browser's own speech engine.

Urdu is read by [Tiny-Voca Urdu](https://huggingface.co/steptu/tiny-voca-urdu), a small open-source
model that runs on the computer that hosts the app. It is free, needs no account or key, and does not
send the text anywhere. Audio is made only when someone presses Play, and is kept in memory only.

### Set up

```
pip install -r requirements.txt
```

This installs the CPU version of PyTorch, which takes about 620 MB on disk on Windows. The first press of Play on an Urdu
card downloads the model (18 MB) to `models/`, so that press needs internet. Later ones do not. To
prepare a computer that is offline, download
[this exact file](https://huggingface.co/steptu/tiny-voca-urdu/resolve/8a360947842baf059ffaee3005b69788db5181bd/tiny-voca-urdu.pt)
and save it as `models/tiny-voca-urdu.pt`. The app checks the file and replaces it if it is damaged.

The voice is female. For the male voice, set `URDU_VOICE = "ur_male"` in Streamlit secrets or as an
environment variable, then restart the app.

### Limits

- English words are read with an approximate accent, because the model learned only Urdu sounds. The
  app names those words when the audio stops, and also any characters that it could not read aloud.
- Urdu is normally written without short vowels, so an unusual word can be mispronounced. Adding
  zabar, zer or pesh to the word with Edit corrects it.
- The model uses [eSpeak NG](https://github.com/espeak-ng/espeak-ng) (GPL-3.0), installed by
  `espeakng-loader`. Check that this suits you before you distribute the app in a package.

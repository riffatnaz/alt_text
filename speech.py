"""Playback controls for the descriptions, with one player for both languages.

English is spoken by the browser's own speech engine (Web Speech API) and never leaves the player.
Urdu audio is made on the server (see tts.py): Play sends a request number to Python, which answers
with a clip for that request. Like the Copy button, the player finds the text in its own card.
"""
import streamlit as st

SPEECH_HTML = """
<div class="controls" role="group">
    <button type="button" class="main"></button>
    <button type="button" class="stop" hidden>Stop</button>
    <span class="state"></span>
</div>
<p class="message" role="status"></p>
"""

SPEECH_CSS = """
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
button {
    box-sizing: border-box;
    min-width: 5.5rem;
    min-height: 2.75rem;
    padding: 0 1rem;
    border: 1px solid rgba(128, 132, 149, 0.6);
    border-radius: 0.5rem;
    background: transparent;
    color: inherit;
    font: inherit;
    cursor: pointer;
}
button[hidden] { display: none; }
button:hover { background: rgba(128, 132, 149, 0.18); }
button:focus-visible { outline: 3px solid currentColor; outline-offset: 1px; }
.message { margin: 0.5rem 0 0; line-height: 1.5; }
.message:empty { margin: 0; }
"""

SPEECH_JS = r"""
const VOICE_WAIT = 2000;   // browsers load their voice list late
const START_WAIT = 8000;   // online voices can take a few seconds to begin
const MAX_PART = 200;      // Chrome cuts off long utterances, so text is spoken in parts

// One player for the whole page, so that only one description is ever heard. Streamlit may run
// this module more than once.
function createPlayer() {
    const synth = window.speechSynthesis;
    const views = new Map();
    const refocus = new Map();
    const messages = new Map();  // kept so that a Streamlit rerun does not clear them
    let session = null;
    let focused = null;  // the card whose buttons the keyboard is on

    const supported = Boolean(synth && window.SpeechSynthesisUtterance);

    const show = (id, state, message = "") => {
        messages.set(id, message);
        views.get(id)?.(state, message);
    };

    function silence() {
        // resume() clears a leftover pause, which would otherwise hold back the next speech
        synth?.cancel();
        synth?.resume();
    }

    function end(message) {
        if (!session) return;
        const { id, timer, audio, note } = session;
        clearTimeout(timer);
        session = null;  // first, so that events from the cancelled speech are ignored
        silence();
        if (audio) {
            audio.pause();
            URL.revokeObjectURL(audio.src);
        }
        show(id, "idle", message ?? note ?? "");
    }

    function findVoice(lang) {
        const code = (voice) => voice.lang.toLowerCase().replace("_", "-");
        const wanted = lang.toLowerCase();
        const base = wanted.split("-")[0];
        const voices = synth.getVoices().filter((voice) => code(voice).split("-")[0] === base);
        return voices.find((voice) => voice.default)
            ?? voices.find((voice) => code(voice) === wanted)
            ?? voices[0];
    }

    function waitForVoice(lang) {
        return new Promise((resolve) => {
            const check = () => {
                const voice = findVoice(lang);
                if (voice) finish(voice);
            };
            const finish = (voice) => {
                clearTimeout(timer);
                synth.removeEventListener?.("voiceschanged", check);
                resolve(voice);
            };
            const timer = setTimeout(() => finish(findVoice(lang)), VOICE_WAIT);
            synth.addEventListener?.("voiceschanged", check);
            check();
        });
    }

    // End of the part that starts at `from`: the sentence end, or a space if it is too long
    function partEnd(text, from) {
        const sentence = /[.!?؟](?=\s)|[۔\n]/g;
        sentence.lastIndex = from;
        const match = sentence.exec(text);
        const stop = match ? match.index + 1 : text.length;
        if (stop - from <= MAX_PART) return stop;
        const space = text.lastIndexOf(" ", from + MAX_PART);
        return space > from ? space + 1 : from + MAX_PART;
    }

    function speakNext() {
        const current = session;
        const { text, id } = current;
        while (current.position < text.length && /\s/.test(text[current.position])) current.position++;
        if (current.position >= text.length) return end();

        const from = current.position;
        const to = partEnd(text, from);
        const utterance = new SpeechSynthesisUtterance(text.slice(from, to));
        const live = () => session === current && current.utterance === utterance;
        // Online voices fail now and then, so each part gets a second try from the last word
        const fail = (message) => {
            if (current.retried) return end(message);
            current.retried = true;
            current.utterance = null;
            show(id, current.state = "loading");
            silence();
            speakNext();
        };
        utterance.lang = current.lang;
        utterance.voice = current.voice;
        utterance.onstart = () => {
            if (!live()) return;
            clearTimeout(current.timer);
            if (current.state !== "paused") show(id, current.state = "playing");
        };
        utterance.onboundary = (event) => {
            if (live()) current.position = from + event.charIndex;
        };
        utterance.onend = () => {
            if (!live()) return;
            current.position = to;
            current.retried = false;
            // Some browsers end the speech when it is paused; Resume then starts the next part
            if (current.state === "paused") current.utterance = null;
            else speakNext();
        };
        utterance.onerror = (event) => {
            if (live()) fail(`Playback failed (${event.error}). Try again, or try another browser.`);
        };
        current.utterance = utterance;
        clearTimeout(current.timer);
        current.timer = setTimeout(() => {
            if (live()) fail("The voice did not start. Check your connection and sound settings, then try again.");
        }, START_WAIT);
        synth.speak(utterance);
    }

    // Urdu: ask Python for the audio. It arrives through deliver().
    function requestClip({ id, language, request }, text) {
        session = { id, text, state: "loading", request: crypto.randomUUID?.() ?? String(Math.random()) };
        show(id, "loading", `Preparing ${language} audio. The first time can take longer.`);
        request(session.request);
    }

    function deliver(id, clip) {
        const current = session;
        // Ignore clips for speech that was stopped or replaced while it was being prepared
        if (!clip || current?.id !== id || current.request !== clip.request || current.audio) return;
        if (clip.error) return end(clip.error);

        const bytes = Uint8Array.from(atob(clip.audio), (char) => char.charCodeAt(0));
        const audio = current.audio = new Audio(URL.createObjectURL(new Blob([bytes], { type: "audio/mpeg" })));
        const live = () => session === current;
        // Shown when the audio stops, so that a screen reader does not talk over it
        current.note = clip.note;
        audio.onplaying = () => { if (live()) show(id, current.state = "playing"); };
        audio.onended = () => { if (live()) end(); };
        audio.onerror = () => { if (live()) end("This browser could not play the audio."); };
        startAudio(current);
    }

    function startAudio(current) {
        current.audio.play().catch((error) => {
            // Some browsers block sound that starts a while after the button was pressed
            if (session === current && error.name === "NotAllowedError") {
                end("The audio is ready. Press Play again to hear it.");
            }
        });
    }

    async function play(target, text) {
        const { id, lang, language } = target;
        end();
        if (!text.trim()) return show(id, "idle", "There is no text to read.");
        if (target.server) return requestClip(target, text);
        const current = session = { id, lang, text, position: 0, state: "loading" };
        show(id, "loading");
        current.voice = await waitForVoice(lang);
        if (session !== current) return;  // stopped or replaced while waiting
        if (!current.voice) {
            return end(`This browser has no ${language} voice, so the text cannot be read aloud here. `
                + "You can add one in your device's speech settings.");
        }
        silence();
        speakNext();
    }

    function pause() {
        clearTimeout(session.timer);
        session.state = "paused";
        if (session.audio) {
            session.audio.pause();
            return show(session.id, "paused");
        }
        // Chrome cannot reliably resume online voices, and Android ignores pause. There the
        // speech is cancelled and Resume continues from the last word or sentence reached.
        if (session.voice.localService && !/Android/i.test(navigator.userAgent)) {
            synth.pause();
        } else {
            session.utterance = null;
            silence();
        }
        show(session.id, "paused");
    }

    function resume(target, text) {
        if (text !== session.text) return play(target, text);  // edited while paused
        if (session.audio) {
            show(session.id, session.state = "playing");
            startAudio(session);
        } else if (session.utterance) {
            show(session.id, session.state = "playing");
            synth.resume();
        } else {
            show(session.id, session.state = "loading");
            silence();
            speakNext();
        }
    }

    if (supported) {
        synth.getVoices();  // asks the browser to start loading its voices
        // Speech would otherwise carry on after the page is closed or reloaded
        window.addEventListener("pagehide", () => end());
    }
    for (const type of ["focusin", "pointerdown"]) {
        document.addEventListener(type, () => { focused = null; }, true);
    }

    return {
        supported,
        deliver,
        stop: (id) => { if (session?.id === id) end(); },
        press(target, text) {
            const state = session?.id === target.id ? session.state : "idle";
            if (state === "playing") pause();
            else if (state === "paused") resume(target, text);
            else if (state === "idle") play(target, text);
        },
        focus: (id) => { focused = id; },
        attach(id, view, takeFocus) {
            views.set(id, view);
            refocus.set(id, () => keepFocus());
            // Streamlit sometimes rebuilds the card, which drops the focus of the button just pressed
            const keepFocus = () => {
                if (focused === id && views.get(id) === view && document.activeElement === document.body) takeFocus();
            };
            setTimeout(keepFocus);
            view(session?.id === id ? session.state : "idle", messages.get(id) ?? "");
            return () => {
                if (views.get(id) === view) views.delete(id);
                setTimeout(() => refocus.get(id)?.());
                // Streamlit may remount the card at once. If it does not, the card is gone,
                // for example after Clear results, so its speech must stop too.
                setTimeout(() => { if (session?.id === id && !views.has(id)) end(); }, 300);
            };
        },
    };
}

const ACTIONS = { idle: "Play", loading: "Play", playing: "Pause", paused: "Resume" };
const STATES = { idle: "", loading: "Starting…", playing: "Playing", paused: "Paused" };

export default function ({ parentElement, data, setTriggerValue }) {
    const player = window.altifySpeech ??= createPlayer();
    const find = (selector) => parentElement.querySelector(selector);
    const main = find(".main");
    const stop = find(".stop");
    const card = (parentElement.host ?? parentElement).closest('[class*="st-key-card_"]');
    find(".controls").setAttribute("aria-label", "Listen to " + data.label);
    stop.setAttribute("aria-label", "Stop " + data.label);

    const view = (state, message) => {
        main.textContent = ACTIONS[state];
        main.setAttribute("aria-label", ACTIONS[state] + " " + data.label);
        find(".state").textContent = STATES[state];
        find(".message").textContent = message;
        const focused = stop.getRootNode().activeElement === stop;
        stop.hidden = state === "idle";
        if (stop.hidden && focused) main.focus();
    };

    if (!data.server && !player.supported) {
        view("idle", "This browser cannot read text aloud. Try a current version of Edge, Chrome, Safari or Firefox.");
        main.disabled = true;
        return;
    }

    main.onclick = () => {
        const box = card.querySelector("textarea");
        const target = { ...data, request: (number) => setTriggerValue("speak", number) };
        player.press(target, box ? box.value : card.querySelector(".alt-text")?.textContent ?? "");
    };
    stop.onclick = () => player.stop(data.id);

    // Streamlit keeps a tab that was opened before on the page, only hidden. Stop its speech, as
    // the buttons that control it can no longer be reached.
    const hidden = new ResizeObserver(() => {
        if (main.isConnected && !main.getClientRects().length) player.stop(data.id);
    });
    hidden.observe(main);
    for (const button of [main, stop]) button.addEventListener("focusin", () => player.focus(data.id));
    const detach = player.attach(data.id, view, () => main.focus());
    player.deliver(data.id, data.clip);
    return () => { hidden.disconnect(); detach(); };
}
"""

_player = st.components.v2.component("altify_speech", html=SPEECH_HTML, css=SPEECH_CSS, js=SPEECH_JS)


def speech_controls(key: str, label: str, language: str, clip: dict | None = None, on_speak=None) -> None:
    """Draw Play, Pause, Resume and Stop for the description card this is called in.

    Without on_speak the browser speaks, in English. With it, Play calls on_speak(request), and the
    next run must pass a clip: {"request": request} plus "audio" (base64 MP3) and "note" (text), or "error" (text).
    """
    widget_key = f"speech_{key}"

    def speak() -> None:
        request = st.session_state[widget_key].get("speak")
        if request and on_speak:
            on_speak(request)

    _player(
        data={
            "id": key,
            "label": label,
            "lang": "en-US",
            "language": language,
            "server": on_speak is not None,
            "clip": clip,
        },
        key=widget_key,
        on_speak_change=speak,
    )

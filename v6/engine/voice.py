"""
StudyMate - narration audio (local, offline) with a cache.

  piper   (default) fast on CPU, ~0.1-0.3x real time.  pip install piper-tts
          voice: en_US-lessac-medium.onnx (+ .onnx.json). v4 looks in
          Engine/voices/, then ~/Downloads, or pass --voice path\\to\\voice.onnx
          get one: python -m piper.download_voices en_US-lessac-medium
  kokoro  nicer, more natural voice.   pip install kokoro-onnx soundfile
          kokoro-onnx runs on Python 3.10-3.13, needs no PyTorch, and brings its own espeak-ng.
          The model (about 120 MB) is downloaded once into Engine/voices from the kokoro-onnx GitHub
          release; or put kokoro-v1.0.int8.onnx + voices-v1.0.bin there yourself.
          Voices: af_heart (default), af_bella, af_nicole, am_michael, am_fenrir, bf_emma, bm_george ...
          If kokoro-onnx is missing but the PyTorch "kokoro" package is installed, that is used.
  none    silent video (captions only)

Each text is synthesised once: wav files are cached by a hash of
(engine, voice, speed, text) in Engine/Output/.tts_cache, so re-runs and
repeated slides cost nothing. One voice model is loaded per worker thread.
"""
import hashlib
import re
import subprocess
import urllib.request
import threading
import wave
from pathlib import Path

import paths  # noqa: E402


KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = [("kokoro-v1.0.int8.onnx", "kokoro-v1.0.onnx"), ("voices-v1.0.bin", None)]
_DL = threading.Lock()


def kokoro_files():
    """(model, voices) paths in Engine/voices, downloading them once if missing."""
    d = paths.VOICES
    d.mkdir(parents=True, exist_ok=True)
    found = []
    with _DL:
        for name, alt in KOKORO_FILES:
            p = d / name
            if not p.exists() and alt and (d / alt).exists():
                p = d / alt                                   # the full-precision model works too
            if not p.exists():
                print(f"[voice] downloading {name} for Kokoro (once) ...", flush=True)
                tmp = p.with_suffix(p.suffix + ".part")
                urllib.request.urlretrieve(KOKORO_URL + name, tmp)
                tmp.replace(p)
            found.append(p)
    return found


def _chunks(text, limit=280):
    """Kokoro reads up to ~500 phonemes at a time: split long narration at sentence ends."""
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?;:])\s+", text):
        if cur and len(cur) + len(sent) + 1 > limit:
            parts.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
        while len(cur) > limit * 1.6:                        # one very long sentence
            cut = cur.rfind(",", 0, limit) + 1 or cur.rfind(" ", 0, limit) + 1 or limit
            parts.append(cur[:cut].strip())
            cur = cur[cut:].strip()
    if cur:
        parts.append(cur)
    return [p for p in parts if p.strip()]


def find_piper_voice(name="en_US-lessac-medium"):
    for d in (paths.VOICES, Path.home() / "Downloads", Path.cwd()):
        p = d / f"{name}.onnx"
        if p.exists():
            return p
    return None


class Voice:
    def __init__(self, engine="piper", voice=None, speed=1.0, cache_dir=None):
        self.engine = engine
        self.speed = speed
        if engine == "piper":
            self.voice = Path(voice) if voice else find_piper_voice()
            if not self.voice or not Path(self.voice).exists():
                raise SystemExit("Piper voice not found. Put en_US-lessac-medium.onnx (+ .onnx.json) "
                                 "in Engine/voices or pass --voice. "
                                 "Get it: python -m piper.download_voices en_US-lessac-medium")
        else:
            self.voice = voice or "af_heart"
        if engine == "kokoro":
            try:                                              # fail now, not after an hour of AI work
                import kokoro_onnx  # noqa: F401
                import soundfile  # noqa: F401
                self.backend = "onnx"
                kokoro_files()
            except ImportError:
                try:
                    import kokoro  # noqa: F401
                    import soundfile  # noqa: F401
                    self.backend = "torch"
                except ImportError:
                    raise SystemExit("Kokoro is not installed. Run:  python -m pip install kokoro-onnx soundfile\n"
                                     "(or use --tts piper / --tts none)")
        self.cache = Path(cache_dir or paths.CACHE / "tts")
        self.cache.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()

    def _model(self):
        m = getattr(self._local, "m", None)
        if m is None:
            if self.engine == "piper":
                from piper import PiperVoice
                m = PiperVoice.load(str(self.voice))
            elif self.engine == "kokoro" and self.backend == "onnx":
                from kokoro_onnx import Kokoro
                model, voices = kokoro_files()
                m = Kokoro(str(model), str(voices))
            elif self.engine == "kokoro":
                from kokoro import KPipeline
                m = KPipeline(lang_code="a")
            self._local.m = m
        return m

    def key(self, text):
        h = hashlib.sha1(f"{self.engine}|{self.voice}|{self.speed}|{text}|v3".encode()).hexdigest()
        return self.cache / f"{h[:20]}.wav"

    def say(self, text, out_wav=None):
        """text -> wav path (cached). Returns (path, seconds, cache_hit)."""
        if self.engine == "none" or not text.strip():
            return None, 0.0, True
        wav = self.key(text)
        hit = wav.exists() and wav.stat().st_size > 1000
        if not hit:
            tmp = wav.with_suffix(f".{threading.get_ident()}.tmp")
            if self.engine == "piper":
                from piper import SynthesisConfig
                cfg = SynthesisConfig(length_scale=1.0 / self.speed)
                m = self._model()
                rate = int(getattr(getattr(m, "config", None), "sample_rate", 22050) or 22050)
                say = speakable(text)
                try:
                    with wave.open(str(tmp), "wb") as w:
                        w.setnchannels(1)
                        w.setsampwidth(2)
                        w.setframerate(rate)
                        if say:
                            m.synthesize_wav(say, w, syn_config=cfg, set_wav_format=False)
                        else:
                            w.writeframes(b"\x00\x00" * int(rate * 0.4))
                except TypeError:                      # older piper without set_wav_format
                    with wave.open(str(tmp), "wb") as w:
                        w.setnchannels(1)
                        w.setsampwidth(2)
                        w.setframerate(rate)
                        if say:
                            m.synthesize_wav(say, w, syn_config=cfg)
                        if w.getnframes() == 0:
                            w.writeframes(b"\x00\x00" * int(rate * 0.4))
            elif self.engine == "kokoro":
                import numpy as np
                import soundfile as sf
                say = speakable(text)
                m = self._model()
                pieces, gap = [], np.zeros(int(24000 * 0.12), dtype="float32")
                for part in _chunks(say) or ["."]:
                    if self.backend == "onnx":
                        a, sr = m.create(part, voice=self.voice, speed=self.speed, lang="en-us")
                        pieces += [np.asarray(a, dtype="float32"), gap]
                    else:
                        pieces += [np.asarray(x, dtype="float32") for _, _, x in m(part, voice=self.voice,
                                                                                    speed=self.speed)] + [gap]
                audio = np.concatenate(pieces) if pieces else np.zeros(int(24000 * 0.4), dtype="float32")
                sf.write(str(tmp), audio, 24000, format="WAV", subtype="PCM_16")
            tmp.replace(wav)
        return wav, duration(wav), hit


SAY = {"≈": " about ", "≤": " at most ", "≥": " at least ", "≠": " not equal to ", "→": " to ", "←": " from ",
       "×": " times ", "÷": " divided by ", "√": " square root of ", "π": " pi ", "∞": " infinity ", "Σ": " sum ",
       "θ": " theta ", "λ": " lambda ", "μ": " mu ", "σ": " sigma ", "Δ": " change in ", "°": " degrees ",
       "²": " squared ", "³": " cubed ", "±": " plus or minus ", "%": " percent", "&": " and ", "=": " equals ", "+": " plus "}


# abbreviations a voice reads letter by letter or wrongly ("cont" -> "kont"); checked in order
ABBREV = [
    (r"\b(cont(?:'d|’d|d|inued)?\.?)(?=[\s,;:)\]]|$)", "continued"),
    (r"\be\.\s?g\.(?=\W|$)", "for example"), (r"\bi\.\s?e\.(?=\W|$)", "that is"),
    (r"\betc\.(?=\W|$)", "et cetera"), (r"\bw\.r\.t\.?(?=\W|$)", "with respect to"),
    (r"\bvs\.?(?=\s)", "versus"), (r"\bapprox\.(?=\s)", "approximately"),
    (r"\bfigs?\.(?=\s*\d)", "figure"), (r"\beqn?s?\.(?=\s*\(?\d)", "equation"),
    (r"\bex\.(?=\s*\d)", "example"), (r"\bch\.(?=\s*\d)", "chapter"), (r"\bsec\.(?=\s*\d)", "section"),
    (r"\bpp\.(?=\s*\d)", "pages"), (r"\bp\.(?=\s*\d)", "page"), (r"\bno\.(?=\s*\d)", "number"),
    (r"\bdef\.(?=\s)", "definition"), (r"\bthm\.(?=\s)", "theorem"), (r"\bprop\.(?=\s*\d)", "proposition"),
    (r"\bQ(\d{1,3})\b", r"question \1"),
]
ABBREV = [(re.compile(a, re.I if not a.startswith("\\bQ") else 0), b) for a, b in ABBREV]


def expand_abbrev(s):
    """'Question 3 (cont.)' -> 'Question 3 (continued)'; keeps a capital at the start of a word."""
    for rx, rep in ABBREV:
        def sub(m, rep=rep):
            out = m.expand(rep)
            return out[:1].upper() + out[1:] if m.group(0)[:1].isupper() and not rep.startswith("question") else out
        s = rx.sub(sub, s)
    return s


def speakable(text):
    """Text a TTS voice can say: symbols spelled out, emoji and stray marks dropped."""
    s = expand_abbrev(str(text))
    for k, v in SAY.items():
        s = s.replace(k, v)
    s = "".join(ch if ch.isalnum() or ch in " .,;:!?'\"-()/\n" else " " for ch in s)
    s = " ".join(s.split())
    return s if any(c.isalpha() for c in s) else ""


def duration(wav):
    try:
        with wave.open(str(wav)) as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(wav)], capture_output=True, text=True)
        return float(out.stdout.strip() or 0)

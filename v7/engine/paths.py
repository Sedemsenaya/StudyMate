"""
Every folder StudyMate uses, in one place. Nothing here is tied to one person's computer.

    CODE      this folder (the engine's .py files, the drawing web page, the AWS icons)
    ASSETS    big downloads the setup script fetches once: icon libraries, voice model
    HOME      the user's own StudyMate folder: uploads, finished videos, caches

HOME is  ~/StudyMate  (C:\\Users\\<you>\\StudyMate on Windows) unless STUDYMATE_HOME is set,
e.g. on a web server:  STUDYMATE_HOME=/data
"""
import os
from pathlib import Path

CODE = Path(__file__).resolve().parent
ASSETS = Path(os.environ.get("STUDYMATE_ASSETS", CODE / "assets"))
HOME = Path(os.environ.get("STUDYMATE_HOME", Path.home() / "StudyMate"))

WEB = CODE / "web"                                   # the Excalidraw page Chromium draws scenes in
VOICES = ASSETS / "voices"                           # Kokoro voice model (downloaded on first use)
EXCALIDRAW_LIBS = ASSETS / "excalidraw-libraries"    # git clone of excalidraw/excalidraw-libraries
BIOICONS = ASSETS / "bioicons"                       # git clone of duerrsimon/bioicons
NODE_MODULES = ASSETS / "node_modules"               # npm install of the @iconify-json icon sets

OUTPUT = HOME / "Output"                             # lesson videos and their logs
UPLOADS = HOME / "uploads"                           # PDFs people pick in the app
CACHE = HOME / "cache"                               # AI answers, voices, LaTeX: re-runs are faster

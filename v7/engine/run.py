"""
StudyMate v6 engine: PDF(s) -> narrated, hand-drawn, animated lesson videos.

    python engine/run.py lecture.pdf                                   # AI on this PC (Ollama)
    python engine/run.py lecture.pdf --ollama-host https://xxxx.trycloudflare.com   # AI on Kaggle
    python engine/run.py lecture.pdf --ai off                          # no AI, fastest
    python engine/run.py lecture.pdf --pages 13-16 --mode pages

Videos go to ~/StudyMate/Output (or $STUDYMATE_HOME/Output). Every option: python engine/run.py -h
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from batch import main  # noqa: E402

if __name__ == "__main__":
    main()

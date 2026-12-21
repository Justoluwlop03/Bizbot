"""Download the free voice models ahead of time (otherwise the first voice note does it).

    python -m scripts.voice_models
"""
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import voice  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")

if __name__ == "__main__":
    t = time.time()
    voice.warm_up()
    print(f"Voice models ready in {voice.get_settings().voice_models_dir} ({time.time() - t:.0f}s)")

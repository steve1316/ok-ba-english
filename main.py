"""Start the ok-ba-english GUI.

Run `python main.py`. A frozen build keeps its configs beside the exe and writes `error.log` there on a crash.
"""

import os
import sys
import traceback
from pathlib import Path

import ok

from src.config import config

if __name__ == "__main__":
    exe_dir = Path(sys.executable).parent
    try:
        if getattr(sys, "frozen", False):
            os.chdir(sys._MEIPASS)
            config["config_folder"] = str(exe_dir / "configs")
        ok.OK(config).start()
    except Exception as e:
        (exe_dir / "error.log").write_text(f"Error: {e}\n\n{traceback.format_exc()}", encoding="utf-8")
        raise

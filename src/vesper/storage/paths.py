import os
from pathlib import Path

from platformdirs import user_data_path


def data_dir() -> Path:
    override = os.getenv("VESPER_HOME")
    return Path(override).expanduser() if override else user_data_path("Vesper", appauthor=False)

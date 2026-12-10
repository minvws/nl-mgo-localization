from pathlib import Path
from typing import Final

APP_NAME = "LOAD"

ROOT_PATH: Final[Path] = Path(__file__).parents[1]
RESOURCES_PATH: Final[Path] = ROOT_PATH / "resources"
TMP_PATH: Final[Path] = ROOT_PATH / "tmp"
STATIC_PATH: Final[Path] = ROOT_PATH / "static"

from pathlib import Path
from typing import Final

from app.constants import RESOURCES_PATH, STATIC_PATH, TMP_PATH

SEARCH_INDEX_OUTPUT_PATH: Final[Path] = STATIC_PATH / "search"
SEARCH_INDEX_TEMP_PATH: Final[Path] = TMP_PATH / "search_index"

SEARCH_INDEX_OUTPUT_ZORGAB_ORGANIZATIONS_FILENAME: Final[str] = "organizations.json"
SEARCH_INDEX_OUTPUT_ZORGAB_ADDRESSING_FILENAME: Final[str] = "endpoints.json"
SEARCH_INDEX_OUTPUT_MOCK_ORGANIZATIONS_FILENAME: Final[str] = "mock-organizations.json"

SEARCH_INDEX_RESOURCES_MOCK_PATH: Final[Path] = RESOURCES_PATH / "search_index"
SEARCH_INDEX_RESOURCES_MOCK_ORGANIZATIONS_FILENAME: Final[str] = "mock-organizations.json"
SEARCH_INDEX_RESOURCES_MOCK_ADDRESSING_FILENAME: Final[str] = "mock-endpoints.json"

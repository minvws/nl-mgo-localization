from argparse import Namespace
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import inject
import orjson
import pytest
from pytest_mock import MockerFixture

from app.cli.commands.update_mock_search_index_command import UpdateMockSearchIndexCommand
from app.config.models import Config
from app.search_indexation.constants import (
    SEARCH_INDEX_OUTPUT_MOCK_ORGANIZATIONS_FILENAME,
    SEARCH_INDEX_RESOURCES_MOCK_ADDRESSING_FILENAME,
)
from app.search_indexation.models import EncryptedEndpoints, NormalizedOrganizations
from tests.utils import configure_bindings


@dataclass(slots=True)
class SearchIndexResult:
    normalized_organizations: NormalizedOrganizations
    encrypted_endpoints: EncryptedEndpoints


class TestUpdateMockSearchIndexCommandFunctional:
    MOCK_ENDPOINT_IDS = {"1", "9999999990000001", "9999999990000002", "9999999990000003"}

    @pytest.fixture
    def paths(self, tmp_path: Path, test_resources_path: Path, test_snapshots_path: Path) -> dict[str, Path]:
        test_resources_path = Path(__file__).parents[3] / "_resources"
        test_snapshots_path = test_resources_path / "snapshots"

        return {
            "mock_organization_snapshot_file": test_snapshots_path / "mock-search-index-organizations.json",
            "search_index_output_path": tmp_path / "static/search",
            "search_index_temp_path": tmp_path / "tmp/search_index",
            "test_resources_path": test_resources_path,
            "search_index_resources_mock_path": test_resources_path / "search_index",
        }

    @pytest.fixture(autouse=True)
    def configure_app(self, config: Config, paths: dict[str, Path], mocker: MockerFixture) -> None:
        config.app.mock_base_url = "https://dva-mock.url"

        mocker.patch("app.bindings.SEARCH_INDEX_OUTPUT_PATH", paths["search_index_output_path"])
        mocker.patch("app.bindings.SEARCH_INDEX_RESOURCES_MOCK_PATH", paths["search_index_resources_mock_path"])
        mocker.patch("app.bindings.SEARCH_INDEX_TEMP_PATH", paths["search_index_temp_path"])

        configure_bindings(config=config)

    def test_organizations_match_snapshot(self, paths: dict[str, Path]) -> None:
        self._execute_search_index_command()

        search_index_result: SearchIndexResult = self._parse_search_index_result(paths)
        normalized_organizations: NormalizedOrganizations = self._load_normalized_organizations_from_file(
            paths["mock_organization_snapshot_file"],
        )

        assert search_index_result.normalized_organizations == normalized_organizations

    def test_dva_mock_url_placeholders_are_encrypted(self, paths: dict[str, Path]) -> None:
        self._execute_search_index_command()

        search_index_result: SearchIndexResult = self._parse_search_index_result(paths=paths)
        assert set[str](search_index_result.encrypted_endpoints.keys()) == self.MOCK_ENDPOINT_IDS

        for endpoint_id in self.MOCK_ENDPOINT_IDS:
            assert not search_index_result.encrypted_endpoints[endpoint_id].startswith("https://")

    @staticmethod
    def _execute_search_index_command() -> None:
        command = inject.instance(UpdateMockSearchIndexCommand)
        command.run(Namespace())

    def _parse_search_index_result(self, paths: dict[str, Path]) -> SearchIndexResult:
        organizations_file: Path = paths["search_index_output_path"] / SEARCH_INDEX_OUTPUT_MOCK_ORGANIZATIONS_FILENAME
        addressing_file: Path = paths["search_index_output_path"] / SEARCH_INDEX_RESOURCES_MOCK_ADDRESSING_FILENAME

        return SearchIndexResult(
            normalized_organizations=self._load_normalized_organizations_from_file(organizations_file),
            encrypted_endpoints=self._load_encrypted_endpoints_from_file(addressing_file),
        )

    @staticmethod
    def _load_normalized_organizations_from_file(file: Path) -> NormalizedOrganizations:
        data = orjson.loads(file.read_bytes())

        if not isinstance(data, list):
            raise ValueError(f"Expected a list of normalized organizations in {file}")

        return sorted(
            cast(NormalizedOrganizations, data),
            key=lambda organization: str(organization["id"]),
        )

    @staticmethod
    def _load_encrypted_endpoints_from_file(file: Path) -> EncryptedEndpoints:
        data = orjson.loads(file.read_bytes())

        if not isinstance(data, dict):
            raise ValueError(f"Expected a dictionary of encrypted endpoints in {file}")

        return cast(EncryptedEndpoints, data)

from collections.abc import Iterator
from pathlib import Path
from typing import Self

import orjson
import pytest
from pytest_mock import MockerFixture

from app.db.repositories import EndpointRepository
from app.normalization.models import NormalizedOrganization
from app.search_indexation.models import EncryptedEndpoints
from app.search_indexation.repositories import (
    EncryptedEndpointsFilesystemRepository,
    MockNormalizedOrganizationFilesystemReadRepository,
    MockRawEndpointsRepository,
    NormalizedOrganizationsFilesystemRepository,
    ZorgABRawEndpointsRepository,
)
from app.search_indexation.writer import AtomicFileWriter


class FailingIterator(Iterator[NormalizedOrganization]):
    def __iter__(self) -> Self:
        return self

    def __next__(self) -> NormalizedOrganization:
        raise RuntimeError("stream error")


class TestNormalizedOrganizationsFilesystemRepository:
    def test_save_writes_json_array_to_output_path(
        self,
        tmp_path: Path,
    ) -> None:
        temp_dir = tmp_path / "tmp"
        output_file = tmp_path / "index.json"
        entries: list[NormalizedOrganization] = [
            {"id": "1", "name": "Org 1"},
            {"id": "2", "name": "Org 2"},
        ]

        repo = NormalizedOrganizationsFilesystemRepository(output_path=output_file, temp_path=temp_dir)
        repo.save(iter(entries))

        assert output_file.exists()
        result = orjson.loads(output_file.read_bytes())
        assert result == entries

    def test_save_replaces_existing_file(
        self,
        tmp_path: Path,
    ) -> None:
        temp_dir = tmp_path / "tmp"
        output_file = tmp_path / "index.json"
        output_file.write_bytes(b"old content")
        entries: list[NormalizedOrganization] = [{"id": "1", "name": "New"}]

        repo = NormalizedOrganizationsFilesystemRepository(output_path=output_file, temp_path=temp_dir)
        repo.save(iter(entries))

        result = orjson.loads(output_file.read_bytes())
        assert result == entries

    def test_save_writes_empty_array_when_no_entries(
        self,
        tmp_path: Path,
    ) -> None:
        temp_dir = tmp_path / "tmp"
        output_file = tmp_path / "index.json"

        repo = NormalizedOrganizationsFilesystemRepository(output_path=output_file, temp_path=temp_dir)
        repo.save(iter([]))

        result = orjson.loads(output_file.read_bytes())
        assert result == []

    def test_save_propagates_exception(
        self,
        tmp_path: Path,
    ) -> None:
        temp_dir = tmp_path / "tmp"
        output_file = tmp_path / "index.json"

        repo = NormalizedOrganizationsFilesystemRepository(output_path=output_file, temp_path=temp_dir)

        with pytest.raises(RuntimeError, match="stream error"):
            repo.save(FailingIterator())

    def test_save_cleans_up_temp_file_on_error(
        self,
        tmp_path: Path,
    ) -> None:
        temp_dir = tmp_path / "tmp"
        output_file = tmp_path / "index.json"

        repo = NormalizedOrganizationsFilesystemRepository(output_path=output_file, temp_path=temp_dir)

        with pytest.raises(RuntimeError):
            repo.save(FailingIterator())

        leftover = list(temp_dir.glob("search_index_*")) if temp_dir.exists() else []
        assert leftover == []


class TestEncryptedEndpointsFilesystemRepository:
    def test_save_calls_writer_with_expected_arguments(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        temp_dir = tmp_path / "encrypted-endpoints"
        target_file = tmp_path / "endpoints.json"
        file_writer = mocker.Mock(spec=AtomicFileWriter)
        endpoints = EncryptedEndpoints({"1": "encrypted-url-1", "2": "encrypted-url-2"})

        repo = EncryptedEndpointsFilesystemRepository(
            output_path=target_file, temp_path=temp_dir, file_writer=file_writer
        )
        repo.save(endpoints)

        file_writer.write.assert_called_once_with(
            orjson.dumps(endpoints, option=orjson.OPT_NON_STR_KEYS),
            output_path=target_file,
            temp_path=temp_dir,
            prefix="encrypted_endpoints_",
        )

    def test_save_propagates_writer_exception(
        self,
        tmp_path: Path,
        mocker: MockerFixture,
    ) -> None:
        temp_dir = tmp_path / "encrypted-endpoints"
        target_file = tmp_path / "endpoints.json"
        file_writer = mocker.Mock(spec=AtomicFileWriter)
        file_writer.write.side_effect = RuntimeError("writer failed")

        repo = EncryptedEndpointsFilesystemRepository(
            output_path=target_file, temp_path=temp_dir, file_writer=file_writer
        )

        endpoints = EncryptedEndpoints({"1": "encrypted-url-1"})

        with pytest.raises(RuntimeError, match="writer failed"):
            repo.save(endpoints)


class TestMockNormalizedOrganizationFilesystemReadRepository:
    def test_get_mock_organizations_raises_when_payload_not_list(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-organizations.json"
        mock_file.write_bytes(orjson.dumps({"id": "9999999990000001", "name": "https://mock.example/resource"}))

        repo = MockNormalizedOrganizationFilesystemReadRepository(mock_organizations_path=mock_file)
        with pytest.raises(ValueError, match="Expected mock organizations JSON array"):
            repo.get_mock_organizations()

    def test_get_mock_organizations_raises_when_missing_id_field(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-organizations.json"
        mock_file.write_bytes(orjson.dumps([{"name": "https://mock.example/resource"}]))

        repo = MockNormalizedOrganizationFilesystemReadRepository(mock_organizations_path=mock_file)
        with pytest.raises(ValueError, match=r"Invalid mock organization at index 0: missing 'id' field"):
            repo.get_mock_organizations()

    def test_get_mock_organizations_raises_when_payload_not_dict(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-organizations.json"
        mock_file.write_bytes(orjson.dumps(["not-a-dict"]))

        repo = MockNormalizedOrganizationFilesystemReadRepository(mock_organizations_path=mock_file)
        with pytest.raises(ValueError, match="Expected mock organizations to be a list of dicts"):
            repo.get_mock_organizations()

    def test_get_mock_organizations_raises_when_file_not_found(self, tmp_path: Path) -> None:
        repo = MockNormalizedOrganizationFilesystemReadRepository(
            mock_organizations_path=tmp_path / "nonexistent.json",
        )

        with pytest.raises(FileNotFoundError, match="Mock organizations file not found"):
            repo.get_mock_organizations()

    def test_get_mock_organizations_returns_valid_list(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-organizations.json"
        mock_organizations = [{"id": "agb:1", "name": "Org 1"}, {"id": "agb:2", "name": "Org 2"}]
        mock_file.write_bytes(orjson.dumps(mock_organizations))

        repo = MockNormalizedOrganizationFilesystemReadRepository(
            mock_organizations_path=mock_file,
        )

        assert repo.get_mock_organizations() == mock_organizations


class TestMockRawEndpointsRepository:
    DVA_MOCK_URL = "https://dva-mock.example"

    def test_find_all_parses_string_keys_to_int(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-endpoints.json"
        mock_file.write_bytes(orjson.dumps({"9999999990000001": "https://mock.example/resource"}))

        repo = MockRawEndpointsRepository(mock_addressing_path=mock_file, dva_mock_url=self.DVA_MOCK_URL)
        assert repo.find_all() == {"9999999990000001": "https://mock.example/resource"}

    def test_find_all_resolves_dva_mock_url_placeholder(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-endpoints.json"
        mock_file.write_bytes(orjson.dumps({"1": "{{DVA_MOCK_URL}}/auth", "2": "https://keep.example/token"}))

        repo = MockRawEndpointsRepository(mock_addressing_path=mock_file, dva_mock_url=self.DVA_MOCK_URL)
        assert repo.find_all() == {"1": "https://dva-mock.example/auth", "2": "https://keep.example/token"}

    def test_find_all_raises_when_file_not_found(self, tmp_path: Path) -> None:
        repo = MockRawEndpointsRepository(
            mock_addressing_path=tmp_path / "nonexistent.json",
            dva_mock_url=self.DVA_MOCK_URL,
        )
        with pytest.raises(FileNotFoundError, match="Mock addressing file not found"):
            repo.find_all()

    def test_find_all_raises_when_payload_not_dict(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-endpoints.json"
        mock_file.write_bytes(orjson.dumps(["not-a-dict"]))

        repo = MockRawEndpointsRepository(mock_addressing_path=mock_file, dva_mock_url=self.DVA_MOCK_URL)
        with pytest.raises(ValueError, match="Expected mock addressing JSON object"):
            repo.find_all()

    def test_find_all_raises_when_url_is_empty(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-endpoints.json"
        mock_file.write_bytes(orjson.dumps({"1": ""}))

        repo = MockRawEndpointsRepository(mock_addressing_path=mock_file, dva_mock_url=self.DVA_MOCK_URL)
        with pytest.raises(RuntimeError, match="Invalid mock endpoint URL for id"):
            repo.find_all()

    def test_find_all_returns_valid_dict(self, tmp_path: Path) -> None:
        mock_file = tmp_path / "mock-endpoints.json"
        endpoints = {"1": "https://mock.example/resource", "2": "https://mock.example/token"}
        mock_file.write_bytes(orjson.dumps({str(endpoint_id): url for endpoint_id, url in endpoints.items()}))

        repo = MockRawEndpointsRepository(mock_addressing_path=mock_file, dva_mock_url=self.DVA_MOCK_URL)
        assert repo.find_all() == endpoints


class TestZorgABRawEndpointsRepository:
    def test_find_all_converts_db_endpoints_to_raw(self, mocker: MockerFixture) -> None:
        from app.db.models import Endpoint

        endpoint_repository = mocker.Mock(spec=EndpointRepository)
        endpoint_repository.find_all.return_value = [
            Endpoint(id=1, url="https://db.example/auth"),
            Endpoint(id=2, url="https://db.example/token"),
        ]

        repo = ZorgABRawEndpointsRepository(endpoint_repository=endpoint_repository)
        result = repo.find_all()

        assert result == {"1": "https://db.example/auth", "2": "https://db.example/token"}
        endpoint_repository.find_all.assert_called_once_with()

from typing import TypeAlias

import pytest
from fastapi.testclient import TestClient
from pytest_mock import MockerFixture, MockType

from app.zal_importer.services import ExpiredImportsCleaner

MocksTypeAlias: TypeAlias = tuple[ExpiredImportsCleaner, MockType]


class TestExpiredImportsCleaner:
    @pytest.fixture
    def mocks(self, mocker: MockerFixture) -> MocksTypeAlias:
        mock_organisation_repository = mocker.Mock()

        return (
            ExpiredImportsCleaner(
                organisation_repository=mock_organisation_repository,
            ),
            mock_organisation_repository,
        )

    @pytest.mark.parametrize(
        "expiry_threshold, expected_deleted_refs",
        [
            (2, ["import_ref_3", "import_ref_4"]),
            (1, ["import_ref_2", "import_ref_3", "import_ref_4"]),
        ],
    )
    def test_clean_expired_imports(
        self, test_client: TestClient, mocks: MocksTypeAlias, expiry_threshold: int, expected_deleted_refs: list[str]
    ) -> None:
        expired_imports_cleaner, mock_organisation_repository = mocks

        mock_organisation_repository.get_import_refs.return_value = [
            "import_ref_1",
            "import_ref_2",
            "import_ref_3",
            "import_ref_4",
        ]

        expired_imports_cleaner.clean_expired_imports(expiry_threshold=expiry_threshold)

        mock_organisation_repository.delete_by_import_refs.assert_called_once_with(expected_deleted_refs)

    def test_clean_expired_imports_no_deletion_when_threshold_exceeds(
        self, test_client: TestClient, mocks: MocksTypeAlias
    ) -> None:
        expired_imports_cleaner, mock_organisation_repository = mocks

        mock_organisation_repository.get_import_refs.return_value = [
            "import_ref_1",
            "import_ref_2",
            "import_ref_3",
            "import_ref_4",
        ]

        expired_imports_cleaner.clean_expired_imports(expiry_threshold=5)

        mock_organisation_repository.delete_by_import_refs.assert_not_called()

    def test_clean_expired_imports_counts_organisations_correctly(
        self, test_client: TestClient, mocks: MocksTypeAlias
    ) -> None:
        expired_imports_cleaner, mock_organisation_repository = mocks

        mock_organisation_repository.get_import_refs.return_value = [
            "import_ref_1",
            "import_ref_2",
            "import_ref_3",
            "import_ref_4",
        ]

        expired_imports_cleaner.clean_expired_imports(expiry_threshold=2)

        mock_organisation_repository.count_by_import_ref.assert_any_call("import_ref_3")
        mock_organisation_repository.count_by_import_ref.assert_any_call("import_ref_4")

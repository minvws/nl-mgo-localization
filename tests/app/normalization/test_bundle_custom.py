import pytest
from fhir.resources.STU3.bundle import Bundle, BundleEntry
from fhir.resources.STU3.fhirtypes import ResourceType
from fhir.resources.STU3.organization import Organization
from pytest_mock import MockerFixture

from app.fhir_uris import FHIR_STRUCTUREDEFINITION_GEOLOCATION
from app.metrics.progress import ProgressReporter
from app.normalization.bundle import BundleNormalizer
from app.normalization.bundle_iterator import BundleIterator
from app.normalization.organization import OrganizationNormalizer


def make_organization(
    organization_id: str,
    name: str,
    city: str,
    postal_code: str,
    x_coordinate: float | None = None,
    y_coordinate: float | None = None,
) -> Organization:
    org_dict = {
        "resourceType": "Organization",
        "id": organization_id,
        "type": [{"coding": [{"display": "Huisartsen"}]}],
        "name": name,
        "address": [
            {
                "line": ["Mainstreet 1"],
                "city": city,
                "postalCode": postal_code,
                "extension": (
                    [
                        {
                            "url": FHIR_STRUCTUREDEFINITION_GEOLOCATION,
                            "extension": [
                                {"url": "latitude", "valueDecimal": x_coordinate},
                                {"url": "longitude", "valueDecimal": y_coordinate},
                            ],
                        }
                    ]
                    if x_coordinate is not None and y_coordinate is not None
                    else []
                ),
            }
        ],
    }

    return Organization.model_validate(org_dict)


def _make_bundle(resources: list[ResourceType], total: int | None = None) -> Bundle:
    entries = [BundleEntry(resource=resource) for resource in resources]
    return Bundle(type="collection", entry=entries, total=total)


def _make_bundle_with_organizations(organizations: list[Organization]) -> Bundle:
    entries = [BundleEntry(resource=organization) for organization in organizations]
    return Bundle(type="collection", entry=entries)


class TestBundleCustom:
    def test_bundle_iterator_counts_and_iterates_resources_and_handles_empty_entry_list(self) -> None:
        organization_a = Organization.model_validate({"resourceType": "Organization", "id": "one"})
        organization_b = Organization.model_validate({"resourceType": "Organization", "id": "two"})
        bundle = Bundle(
            type="collection",
            entry=[
                BundleEntry(resource=organization_a),
                BundleEntry(resource=organization_b),
                BundleEntry(resource=None),
            ],
        )

        iterator = BundleIterator(bundle)

        resources = list(iterator.iterate_resources())
        assert len(resources) == 2
        assert iterator.count_resources() == 2

        empty_bundle = Bundle(type="collection", entry=None)
        empty_iterator = BundleIterator(empty_bundle)
        assert list(empty_iterator.iterate_resources()) == []
        assert empty_iterator.count_resources() == 0

    def test_bundle_normalizer_processes_organizations_and_reports_progress_and_total(
        self, mocker: MockerFixture
    ) -> None:
        organization_a = Organization.model_validate({"resourceType": "Organization", "id": "org-1"})
        organization_b = Organization.model_validate({"resourceType": "Organization", "id": "org-2"})
        bundle = _make_bundle([organization_a, organization_b], total=123)

        mock_organization_normalizer = mocker.Mock(OrganizationNormalizer)
        mock_organization_normalizer.normalize.side_effect = lambda org: {"id": org.id}
        mock_progress_reporter = mocker.Mock(spec=ProgressReporter)

        bundle_normalizer = BundleNormalizer(
            organization_normalizer=mock_organization_normalizer,
            progress_reporter=mock_progress_reporter,
        )
        result = bundle_normalizer.normalize(bundle)

        assert result == [{"id": "org-1"}, {"id": "org-2"}]
        assert mock_progress_reporter.report.call_count == 2
        assert mock_progress_reporter.report.call_args_list == [mocker.call(1, 123), mocker.call(2, 123)]

    def test_bundle_normalizer_skips_non_organization_resources_and_logs_error(
        self,
        mocker: MockerFixture,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(BundleIterator, "count_resources", lambda self: 1)
        monkeypatch.setattr(BundleIterator, "iterate_resources", lambda self: iter([object()]))

        logged_errors: list[str] = []
        monkeypatch.setattr(
            "app.normalization.bundle.logger.error",
            lambda message: logged_errors.append(message),
        )

        bundle = Bundle(type="collection", entry=None)

        mock_organization_normalizer = mocker.Mock(OrganizationNormalizer)
        mock_progress_reporter = mocker.Mock(spec=ProgressReporter)

        bundle_normalizer = BundleNormalizer(
            organization_normalizer=mock_organization_normalizer, progress_reporter=mock_progress_reporter
        )

        result = bundle_normalizer.normalize(bundle)

        assert result == []
        assert mock_progress_reporter.report.call_count == 0
        assert logged_errors == ["Skipped normalization of resource; resource is not an organisation"]

    def test_bundles_with_duplicate_entries_not_be_deduplicated(self, mocker: MockerFixture) -> None:
        mock_organization_normalizer = mocker.Mock(OrganizationNormalizer)
        mock_organization_normalizer.normalize.side_effect = lambda org: {"id": org.id}
        mock_progress_reporter = mocker.Mock(spec=ProgressReporter)
        bundle_normalizer = BundleNormalizer(
            organization_normalizer=mock_organization_normalizer,
            progress_reporter=mock_progress_reporter,
        )

        # Custom top-level list with mixed list/dict values and duplicates
        organization_a = make_organization("A", "Huisartsenpraktijk Alpha", "UTRECHT", "3511AA", 122000.0, 480000.0)
        organization_b = make_organization("B", "Huisartsenpraktijk Beta", "AMSTERDAM", "1011AB")
        organization_b_duplicate = make_organization("B", "Huisartsenpraktijk Beta", "AMSTERDAM", "1011AB")

        bundle = _make_bundle_with_organizations([organization_a, organization_b, organization_b_duplicate])
        normalized_bundle = bundle_normalizer.normalize(bundle)

        # Three results: duplicates are not removed as the input resources are already de-duplicated
        assert len(normalized_bundle) == 3

        organization_ids = [organization["id"] for organization in normalized_bundle]
        assert organization_ids.count("A") == 1  # raw id retained when no identifiers present
        # Duplicate resource id 'B' should appear twice in the normalized output
        assert organization_ids.count("B") == 2

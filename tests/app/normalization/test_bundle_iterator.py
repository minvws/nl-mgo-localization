from fhir.resources.STU3.bundle import Bundle, BundleEntry
from fhir.resources.STU3.organization import Organization

from app.normalization.bundle_iterator import BundleIterator


class TestBundleIterator:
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

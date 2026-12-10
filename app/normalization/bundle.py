import logging

import inject
from fhir.resources.STU3.bundle import Bundle
from fhir.resources.STU3.organization import Organization

from app.metrics.progress import ProgressReporter
from app.normalization.bundle_iterator import BundleIterator
from app.normalization.models import NormalizedOrganization
from app.normalization.organization import OrganizationNormalizer

logger = logging.getLogger(__name__)


class BundleNormalizer:
    @inject.autoparams("organization_normalizer", "progress_reporter")
    def __init__(self, organization_normalizer: OrganizationNormalizer, progress_reporter: ProgressReporter) -> None:
        self.__organization_normalizer = organization_normalizer
        self.__progress_reporter = progress_reporter

    def normalize(self, bundle: Bundle) -> list[NormalizedOrganization]:
        """Normalize all organization resources in a FHIR bundle.

        Iterates through the bundle, filters out non-organization resources,
        normalizes each organization, and optionally reports progress.

        Args:
            bundle: The FHIR bundle to normalize.
            progress_callback: Optional function called with (processed, total) counts.

        Returns:
            A list of normalized organization dictionaries ready to use as search index in Orama.
        """
        bundle_iterator = BundleIterator(bundle)

        results: list[NormalizedOrganization] = []
        processed_count = 0

        total_resources = bundle.total or bundle_iterator.count_resources()
        logger.info("Normalizing a bundle with %d resources...", total_resources)

        for resource in bundle_iterator.iterate_resources():
            if not isinstance(resource, Organization):
                logger.error("Skipped normalization of resource; resource is not an organisation")
                continue

            results.append(self.__organization_normalizer.normalize(resource))

            processed_count += 1

            self.__progress_reporter.report(processed_count, total_resources)

        logger.info("Successfully normalized %s resources", total_resources)

        return results

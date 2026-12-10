import logging

import inject

from app.db.repositories import OrganisationRepository

logger = logging.getLogger(__name__)


class ExpiredImportsCleaner:
    @inject.autoparams()
    def __init__(self, organisation_repository: OrganisationRepository) -> None:
        self.__organisation_repository = organisation_repository

    def clean_expired_imports(self, expiry_threshold: int) -> None:
        logger.info("Cleaning up expired imported organisations.")
        logger.info("Retaining threshold: %d", expiry_threshold)

        import_refs = self.__organisation_repository.get_import_refs()
        import_refs_to_delete = import_refs[expiry_threshold:]

        if len(import_refs_to_delete) == 0:
            logger.info("Found %d import refs. Nothing to delete", len(import_refs))
            return

        logger.info("Deleting %d/%d import refs", len(import_refs_to_delete), len(import_refs))

        deletion_overview = {
            import_ref: self.__organisation_repository.count_by_import_ref(import_ref)
            for import_ref in import_refs_to_delete
        }

        self.__organisation_repository.delete_by_import_refs(import_refs_to_delete)

        import_ref_header = "Import Ref"
        deleted_count_header = "Deleted Organization Count"
        import_ref_width = max(len(import_ref_header), *(len(import_ref) for import_ref in deletion_overview))
        deleted_count_width = max(len(deleted_count_header), *(len(str(count)) for count in deletion_overview.values()))
        dotted_line = f"{'-' * import_ref_width}-+-{'-' * deleted_count_width}"

        lines = [
            dotted_line,
            f"{import_ref_header:<{import_ref_width}} | {deleted_count_header:>{deleted_count_width}}",
            dotted_line,
        ]

        for import_ref, count in deletion_overview.items():
            lines.append(f"{import_ref:<{import_ref_width}} | {str(count):>{deleted_count_width}}")

        lines.append(dotted_line)

        logger.info("Deletion overview:\n%s\n", "\n".join(lines))

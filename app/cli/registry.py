from collections.abc import Callable

import inject

from cli import Command, CommandRegistry

from .commands.cleanup_expired_imported_organisations_command import (
    CleanupExpiredImportedOrganisationsCommand,
)
from .commands.normalization_command import NormalizationCommand
from .commands.update_mock_search_index_command import UpdateMockSearchIndexCommand
from .commands.update_zorgab_search_index_command import UpdateZorgABSearchIndexCommand
from .commands.zal_importer_command import OrganisationImportCommand
from .commands.zorgab_healthcare_scrape_command import ZorgABHealthcareScrapeCommand


def seed_command_registry(registry: CommandRegistry) -> None:
    def create_command(command_class: type[Command]) -> Callable[[], Command]:
        return lambda: inject.instance(command_class)

    registry.register(
        CleanupExpiredImportedOrganisationsCommand.NAME,
        CleanupExpiredImportedOrganisationsCommand,
        create_command(CleanupExpiredImportedOrganisationsCommand),
    )
    registry.register(
        NormalizationCommand.NAME,
        NormalizationCommand,
        create_command(NormalizationCommand),
    )
    registry.register(
        OrganisationImportCommand.NAME,
        OrganisationImportCommand,
        create_command(OrganisationImportCommand),
    )
    registry.register(
        UpdateMockSearchIndexCommand.NAME,
        UpdateMockSearchIndexCommand,
        create_command(UpdateMockSearchIndexCommand),
    )
    registry.register(
        UpdateZorgABSearchIndexCommand.NAME,
        UpdateZorgABSearchIndexCommand,
        create_command(UpdateZorgABSearchIndexCommand),
    )
    registry.register(
        ZorgABHealthcareScrapeCommand.NAME,
        ZorgABHealthcareScrapeCommand,
        create_command(ZorgABHealthcareScrapeCommand),
    )

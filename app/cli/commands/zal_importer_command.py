import logging
from argparse import Namespace
from typing import Final

import inject
from defusedxml.ElementTree import fromstring

from app.xml.services import ElementTraverser
from app.zal_importer.enums import ImportType
from app.zal_importer.exceptions import CouldNotImportOrganisations
from app.zal_importer.factories import OrganisationImporterFactory
from cli import Command, SubParsers

logger = logging.getLogger(__name__)


class OrganisationImportCommand(Command):
    """
    Import organisation from MedMij ZAL XML file.
    """

    NAME: Final[str] = "organisation:import"

    @inject.autoparams("organisation_importer_factory", "progress_reporter")
    def __init__(self, organisation_importer_factory: OrganisationImporterFactory) -> None:
        self.__organisation_importer_factory = organisation_importer_factory

    @classmethod
    def init_arguments(cls, subparser: SubParsers) -> None:
        parser = subparser.add_parser(cls.NAME, help="imports XML files from MedMij")
        parser.add_argument("path", type=str, help="Path to the XML file to import")

    def run(self, args: Namespace) -> int:
        with open(args.path, "r") as f:
            data = f.read()

        xml = fromstring(data)
        traverser = ElementTraverser(xml)
        organisation_importer = self.__organisation_importer_factory.create_importer(
            importer_type=ImportType(traverser.get_root_element_name()),
        )

        try:
            organisation_importer.process_xml(traverser)
        except CouldNotImportOrganisations:
            logger.exception("Organization import aborted")
            return Command.FAILURE

        logger.info("Organization import completed successfully")
        return Command.SUCCESS

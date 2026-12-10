from argparse import Namespace
from logging import Logger
from typing import Final

import inject
from fhir.resources.STU3.bundle import Bundle, BundleEntry

from app.zorgab_scraper.config import IdentifierSource
from app.zorgab_scraper.repositories import ZorgABJsonFileRepository
from app.zorgab_scraper.scraper import ZorgabScraper
from cli import Command, ListType, SubParsers


class ZorgABHealthcareScrapeCommand(Command):
    NAME: Final[str] = "zorgab:scrape"

    @inject.autoparams("scraper", "writer", "logger")
    def __init__(self, scraper: ZorgabScraper, writer: ZorgABJsonFileRepository, logger: Logger) -> None:
        self.__scraper = scraper
        self.__writer = writer
        self.__logger = logger

    @classmethod
    def init_arguments(cls, subparser: SubParsers) -> None:
        parser = subparser.add_parser(
            cls.NAME,
            help="Scrape ZorgAB for organizations by URA from zakl.xml",
        )
        parser.add_argument(
            "--limit",
            "-l",
            type=int,
            default=0,
            help="Maximum number of identifiers to process; set to 0 or negative for no limit",
        )
        parser.add_argument(
            "--workers",
            "-w",
            type=int,
            default=4,
            help="Number of concurrent workers to use; set to 1 to disable concurrency",
        )
        parser.add_argument(
            "--identifier-sources",
            "-s",
            type=ListType(IdentifierSource),
            default=list(IdentifierSource),
            help="Comma-separated list of identifier sources",
        )

    def run(self, args: Namespace) -> None:
        entries = self.__scraper.run(
            scrape_limit=args.limit,
            workers=args.workers,
            identifier_sources=args.identifier_sources,
        )
        bundle = Bundle(
            type="collection",
            entry=[BundleEntry(fullUrl=e.full_url, resource=e.resource) for e in entries],
        )
        filename = self.__writer.write(bundle)
        self.__logger.info("Zorgab scrape saved to %s", filename)

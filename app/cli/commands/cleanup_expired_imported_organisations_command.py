from argparse import Namespace
from typing import Final

import inject

from app.zal_importer.services import ExpiredImportsCleaner
from cli import Command, SubParsers


class CleanupExpiredImportedOrganisationsCommand(Command):
    """
    Clean up expired imported organisations.
    """

    NAME: Final[str] = "organisation:cleanup-expired"
    EXPIRED_AFTER_NUM_OF_IMPORTS: Final[int] = 2

    @inject.autoparams("cleaner")
    def __init__(self, cleaner: ExpiredImportsCleaner) -> None:
        self.__cleaner = cleaner

    @classmethod
    def init_arguments(cls, subparser: SubParsers) -> None:
        help_text = (
            "Delete expired (older than %d imports ago) imported organisations" % cls.EXPIRED_AFTER_NUM_OF_IMPORTS
        )

        subparser.add_parser(cls.NAME, help=help_text)

    def run(self, args: Namespace) -> None:
        self.__cleaner.clean_expired_imports(self.EXPIRED_AFTER_NUM_OF_IMPORTS)

from abc import ABC, abstractmethod
from argparse import Namespace
from typing import Final

from cli.utils import SubParsers


class Command(ABC):
    SUCCESS: Final[int] = 0
    FAILURE: Final[int] = 1

    @classmethod
    @abstractmethod
    def init_arguments(cls, subparser: SubParsers) -> None: ...

    @abstractmethod
    def run(self, args: Namespace) -> int | None: ...

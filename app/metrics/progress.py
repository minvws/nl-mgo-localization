from sys import stdout
from typing import Final, Protocol


class ProgressReporter(Protocol):
    def report(self, current: int, total: int) -> None: ...


class ConsoleProgressReporter:
    DEFAULT_BAR_LENGTH: Final[int] = 40

    def __init__(self, bar_length: int = DEFAULT_BAR_LENGTH) -> None:
        self.__bar_length = bar_length

    def report(self, current: int, total: int) -> None:
        if total == 0:
            total = 1
            current = 1

        block = int(round(self.__bar_length * current / total))

        stdout.write(f"\rProgress: [{'#' * block + '-' * (self.__bar_length - block)}] {current}/{total}")

        if current >= total:
            stdout.write("\n")

        stdout.flush()

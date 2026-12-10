from collections.abc import Callable, Iterator
from dataclasses import dataclass

from cli.command import Command


@dataclass(frozen=True)
class CommandEntry:
    command_class: type[Command]
    command_factory: Callable[[], Command]


class CommandRegistry:
    def __init__(self) -> None:
        self.__entries: dict[str, CommandEntry] = {}

    def register(
        self,
        name: str,
        command_class: type[Command],
        command_factory: Callable[[], Command],
    ) -> None:
        self.__entries[name] = CommandEntry(command_class, command_factory)

    def create(self, name: str) -> Command:
        return self._get_entry(name).command_factory()

    def get_entry(self, name: str) -> CommandEntry:
        return self._get_entry(name)

    def get_class(self, name: str) -> type[Command]:
        return self._get_entry(name).command_class

    def __contains__(self, name: object) -> bool:
        return name in self.__entries

    def __iter__(self) -> Iterator[str]:
        return iter(self.__entries)

    def entries(self) -> Iterator[CommandEntry]:
        return iter(self.__entries.values())

    def command_classes(self) -> Iterator[type[Command]]:
        return (entry.command_class for entry in self.entries())

    def _get_entry(self, name: str) -> CommandEntry:
        return self.__entries[name]

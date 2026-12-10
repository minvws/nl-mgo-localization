import argparse

import pytest
from pytest_mock import MockerFixture

from app.cli.commands.zal_importer_command import OrganisationImportCommand
from app.cli.registry import seed_command_registry
from cli.command import Command
from cli.main import init_command, run_cli
from cli.registry import CommandRegistry
from cli.utils import SubParsers


@pytest.fixture
def seeded_registry() -> CommandRegistry:
    registry = CommandRegistry()
    seed_command_registry(registry)
    return registry


def test_main_with_valid_command(mocker: MockerFixture, seeded_registry: CommandRegistry) -> None:
    command = mocker.Mock(Command)
    mocker.patch(
        "argparse.ArgumentParser.parse_args", return_value=mocker.MagicMock(command=OrganisationImportCommand.NAME)
    )
    mocker.patch("cli.main.init_command", return_value=command)

    with pytest.raises(SystemExit):
        run_cli(seeded_registry)

    command.run.assert_called_once()


def test_command_get_with_non_existing_command() -> None:
    with pytest.raises(ValueError, match="Unknown command: non_existing_command"):
        init_command("non_existing_command", CommandRegistry())


def test_command_interface(mocker: MockerFixture) -> None:
    parsed_args = mocker.MagicMock(return_value=mocker.MagicMock(command="validObject"))
    mocker.patch("argparse.ArgumentParser.parse_args", parsed_args)

    class ImporterInstance(Command):
        def run(self, args: argparse.Namespace) -> None:
            pass

        @classmethod
        def init_arguments(cls, subparser: SubParsers) -> None:
            return None

    registry = CommandRegistry()
    registry.register("validObject", ImporterInstance, lambda: ImporterInstance())

    with pytest.raises(SystemExit) as context:
        run_cli(registry)

    assert context.value.code == 0


def test_run_with_command_registry(mocker: MockerFixture) -> None:
    class ImporterInstance(Command):
        def run(self, args: argparse.Namespace) -> None:
            pass

        @classmethod
        def init_arguments(cls, subparser: SubParsers) -> None:
            return None

    parsed_args = mocker.MagicMock(return_value=mocker.MagicMock(command="validObject"))
    mocker.patch("argparse.ArgumentParser.parse_args", parsed_args)

    registry = CommandRegistry()
    registry.register("validObject", ImporterInstance, lambda: ImporterInstance())

    with pytest.raises(SystemExit) as context:
        run_cli(registry)

    assert context.value.code == 0


def test_run_help(mocker: MockerFixture, seeded_registry: CommandRegistry) -> None:
    mocker.patch("argparse.ArgumentParser.parse_args", mocker.MagicMock(return_value=mocker.MagicMock(command="help")))

    with pytest.raises(SystemExit) as context:
        run_cli(seeded_registry)

    assert context.value.code == 0

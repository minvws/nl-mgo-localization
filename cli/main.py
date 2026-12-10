import argparse
import logging

from cli.command import Command
from cli.registry import CommandRegistry
from cli.utils import SubParsers

logger = logging.getLogger(__name__)


def show_help(command_registry: CommandRegistry) -> None:
    print("""
Usage: python -m app.cli <command> [args]

Commands:
    help
        Show this help message or help for a specific command
""")
    for command_name in command_registry:
        doc = command_registry.get_class(command_name).__doc__ or "No description available."
        print(f"    {command_name}")
        print(f"        {doc.strip()}\n")


def run_cli(command_registry: CommandRegistry) -> None:
    parser = argparse.ArgumentParser(description="Application command-line interface")
    subparser: SubParsers = parser.add_subparsers(
        dest="command",
        title="Available commands",
    )

    # Add help command
    subparser.add_parser("help", help="Show this help message or help for a specific command")

    for command_class in command_registry.command_classes():
        command_class.init_arguments(subparser)

    args = parser.parse_args()

    if not args.command or args.command == "help":
        show_help(command_registry)
        exit(0)

    # Run command
    logger.info("Running command %s", args.command)
    command = init_command(args.command, command_registry)
    exit_code = command.run(args)

    if exit_code is None:
        exit(Command.SUCCESS)
    else:
        exit(exit_code)


def init_command(name: str, command_registry: CommandRegistry) -> Command:
    if name not in command_registry:
        raise ValueError(f"Unknown command: {name}")

    return command_registry.create(name)

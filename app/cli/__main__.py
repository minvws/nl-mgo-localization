import inject

from app.bindings import configure_bindings
from app.cli.registry import seed_command_registry
from app.config.factories import get_config
from cli import CommandRegistry, run_cli


def main() -> None:
    if not inject.is_configured():
        config = get_config(config_file="app.conf")
        inject.configure(
            lambda binder: configure_bindings(
                binder=binder,
                config=config,
            ),
        )

    command_registry = CommandRegistry()
    seed_command_registry(command_registry)

    run_cli(command_registry)


if __name__ == "__main__":
    main()

import argparse
from typing import Any, Protocol


class SubParsers(Protocol):
    """Wrapper class used to prevent having to type hint private (_prefixed) argparse types."""

    def add_parser(self, name: str, **kwargs: Any) -> argparse.ArgumentParser: ...  # type: ignore[explicit-any]

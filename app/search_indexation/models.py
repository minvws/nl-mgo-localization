from dataclasses import dataclass
from typing import Iterable, TypeAlias

from app.normalization.models import NormalizedOrganization

# key value pairs of endpoint ids and raw urls
RawEndpoints: TypeAlias = dict[str, str]
# key value pairs of endpoint ids and encrypted urls
EncryptedEndpoints: TypeAlias = dict[str, str]
NormalizedOrganizations: TypeAlias = Iterable[NormalizedOrganization]


@dataclass(slots=True)
class SearchIndex:
    entries: list[NormalizedOrganization]

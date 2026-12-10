import logging
from os import fsync, makedirs, path, replace, unlink
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol, cast

import inject
import orjson

from app.db.repositories import EndpointRepository
from app.search_indexation.models import EncryptedEndpoints, NormalizedOrganizations, RawEndpoints
from app.search_indexation.writer import AtomicFileWriter

logger = logging.getLogger(__name__)


class NormalizedOrganizationsRepository(Protocol):
    """The base interface for a repository that persists normalized organizations used as search index."""

    def save(self, normalized_organizations: NormalizedOrganizations) -> None: ...


class MockNormalizedOrganizationsRepository(NormalizedOrganizationsRepository, Protocol):
    """Persists normalized organizations used as search index for mocking."""

    pass


class ZorgABNormalizedOrganizationsRepository(NormalizedOrganizationsRepository, Protocol):
    """Persists normalized organizations used as search index for ZorgAB."""

    pass


class EncryptedEndpointsRepository(Protocol):
    """The base interface for a repository that persists encrypted endpoints used for addressing the organizations."""

    def save(self, endpoints: EncryptedEndpoints) -> None: ...


class MockEncryptedEndpointsRepository(EncryptedEndpointsRepository, Protocol):
    """Persists encrypted endpoints used for addressing mock organizations."""

    pass


class ZorgABEncryptedEndpointsRepository(EncryptedEndpointsRepository, Protocol):
    """Persists encrypted endpoints used for addressing ZorgAB organizations."""

    pass


class EncryptedEndpointsFilesystemRepository(EncryptedEndpointsRepository):
    """Persists encrypted endpoints used for addressing the organizations on the filesystem."""

    @inject.autoparams("output_path", "temp_path", "file_writer")
    def __init__(self, output_path: Path, temp_path: Path, file_writer: AtomicFileWriter) -> None:
        self.__output_path = output_path
        self.__temp_path = temp_path
        self.__writer = file_writer

    def save(self, endpoints: EncryptedEndpoints) -> None:
        logger.debug("Writing encrypted endpoints to disk %s", self.__output_path)

        try:
            data = orjson.dumps(
                endpoints,
                option=orjson.OPT_NON_STR_KEYS,
            )
            self.__writer.write(
                data,
                output_path=self.__output_path,
                temp_path=self.__temp_path,
                prefix="encrypted_endpoints_",
            )

            logger.debug(
                "Encrypted endpoints written successfully to %s (%d endpoints)",
                self.__output_path,
                len(endpoints),
            )
        except Exception:
            logger.exception("Failed to persist encrypted endpoints to %s", self.__output_path)
            raise


class MockNormalizedOrganizationReadRepository(Protocol):
    """Provides normalized mock organizations read from a source."""

    def get_mock_organizations(self) -> NormalizedOrganizations: ...


class MockNormalizedOrganizationFilesystemReadRepository(MockNormalizedOrganizationReadRepository):
    """Reads normalized mock organizations from a file on the filesystem."""

    def __init__(self, mock_organizations_path: Path) -> None:
        self.__mock_organizations_path = mock_organizations_path

    def get_mock_organizations(self) -> NormalizedOrganizations:
        if not self.__mock_organizations_path.exists() or not self.__mock_organizations_path.is_file():
            raise FileNotFoundError(f"Mock organizations file not found: {self.__mock_organizations_path}")

        payload = orjson.loads(self.__mock_organizations_path.read_bytes())

        if not isinstance(payload, list):
            raise ValueError(f"Expected mock organizations JSON array in {self.__mock_organizations_path}")

        # validate if payload is a list of dicts matching the structure of NormalizedOrganization
        for idx, org in enumerate(payload):
            if not isinstance(org, dict):
                raise ValueError("Expected mock organizations to be a list of dicts")

            if "id" not in org:
                raise ValueError(f"Invalid mock organization at index {idx}: missing 'id' field")

        return cast(NormalizedOrganizations, payload)


class RawEndpointsRepository(Protocol):
    """The base interface for a repository that provides raw (unencrypted) endpoints keyed by endpoint id."""

    def find_all(self) -> RawEndpoints: ...


class MockRawEndpointsRepository(RawEndpointsRepository):
    """
    Provides mock endpoints read from a file on the filesystem.
    Resolves base URL placeholders in endpoints before returning them.
    """

    def __init__(self, mock_addressing_path: Path, dva_mock_url: str) -> None:
        self.__mock_addressing_path = mock_addressing_path
        self.__dva_mock_url = dva_mock_url

    def find_all(self) -> RawEndpoints:
        if not self.__mock_addressing_path.exists() or not self.__mock_addressing_path.is_file():
            raise FileNotFoundError(f"Mock addressing file not found: {self.__mock_addressing_path}")

        payload = orjson.loads(self.__mock_addressing_path.read_bytes())

        if not isinstance(payload, dict):
            raise ValueError(f"Expected mock addressing JSON object in {self.__mock_addressing_path}")

        endpoints: RawEndpoints = {}

        for raw_id, raw_url in payload.items():
            endpoint_id = str(raw_id)

            if not isinstance(raw_url, str) or not raw_url:
                raise RuntimeError(f"Invalid mock endpoint URL for id {raw_id} in {self.__mock_addressing_path}")

            endpoints[endpoint_id] = raw_url.replace("{{DVA_MOCK_URL}}", self.__dva_mock_url)

        return endpoints


class ZorgABRawEndpointsRepository(RawEndpointsRepository):
    """
    Repository that fetches endpoints from the database and returns them as raw (unencrypted) endpoint URLs.
    """

    @inject.autoparams("endpoint_repository")
    def __init__(self, endpoint_repository: EndpointRepository) -> None:
        self.__endpoint_repository = endpoint_repository

    def find_all(self) -> RawEndpoints:
        mapping: RawEndpoints = {}
        for endpoint in self.__endpoint_repository.find_all():
            mapping[str(endpoint.id)] = endpoint.url

        return mapping


class NormalizedOrganizationsFilesystemRepository(NormalizedOrganizationsRepository):
    """Persists normalized organizations used as search index on the filesystem."""

    def __init__(self, output_path: Path, temp_path: Path) -> None:
        self.__output_path = output_path
        self.__temp_path = temp_path

    def save(self, normalized_organizations: NormalizedOrganizations) -> None:
        count = 0
        tmp_file_path: str | None = None

        makedirs(self.__temp_path, exist_ok=True)
        makedirs(self.__output_path.parent, exist_ok=True)

        try:
            with NamedTemporaryFile("wb", dir=self.__temp_path, prefix="search_index_", delete=False) as tmp_file:
                tmp_file_path = tmp_file.name
                tmp_file.write(b"[")
                first = True

                for normalized_organization in normalized_organizations:
                    if not first:
                        tmp_file.write(b",")

                    tmp_file.write(orjson.dumps(normalized_organization))

                    count += 1
                    first = False

                tmp_file.write(b"]")
                tmp_file.flush()

                fsync(tmp_file.fileno())

            replace(tmp_file_path, self.__output_path)
            tmp_file_path = None

            logger.debug("SearchIndex written successfully to %s (%d entries)", self.__output_path, count)

        except Exception:
            logger.exception("Failed to persist SearchIndex to %s", self.__output_path)

            raise

        finally:
            if tmp_file_path and path.exists(tmp_file_path):
                try:
                    unlink(tmp_file_path)
                except Exception:
                    logger.debug("Failed to clean up temp file %s", tmp_file_path)

                tmp_file_path = None

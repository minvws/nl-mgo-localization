from pathlib import Path
from typing import Generator

import inject
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config.models import Config
from app.db.db import Database
from app.db.repositories import (
    DataServiceRepository,
    EndpointRepository,
    IdentifyingFeatureRepository,
    OrganisationRepository,
    SystemRoleRepository,
)
from app.main import create_fastapi_app

from .utils import clear_bindings, configure_bindings, load_config


@pytest.fixture()
def bindings() -> Generator[None, None, None]:
    configure_bindings()
    yield
    clear_bindings()


@pytest.fixture()
def test_client() -> Generator[TestClient, None, None]:
    configure_bindings()
    yield TestClient(create_fastapi_app())
    clear_bindings()


@pytest.fixture(scope="function")
def db_wrapper() -> Generator[Database, None, None]:
    database: Database = inject.instance(Database)
    database.generate_tables()
    yield database
    database.drop_tables()


@pytest.fixture(scope="function")
def db_session(db_wrapper: Database) -> Generator[Session, None, None]:
    session = Session(db_wrapper.engine)
    yield session
    session.rollback()
    session.close()


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture()
def config() -> Config:
    return load_config()


@pytest.fixture(scope="session")
def test_resources_path() -> Path:
    return Path(__file__).parent / "_resources"


@pytest.fixture(scope="session")
def test_stubs_path(test_resources_path: Path) -> Path:
    return test_resources_path / "stubs"


@pytest.fixture(scope="session")
def test_snapshots_path(test_resources_path: Path) -> Path:
    return test_resources_path / "snapshots"


@pytest.fixture(scope="session")
def test_identifier_sources_path(test_resources_path: Path) -> Path:
    return test_resources_path / "identifier_sources"


""" Repository fixtures"""


@pytest.fixture(scope="function")
def organisation_repository(db_session: Session) -> OrganisationRepository:
    repository: OrganisationRepository = OrganisationRepository(db_session)
    return repository


@pytest.fixture(scope="function")
def identifying_feature_repository(db_session: Session) -> IdentifyingFeatureRepository:
    repository: IdentifyingFeatureRepository = IdentifyingFeatureRepository(db_session)
    return repository


@pytest.fixture(scope="function")
def data_service_repository(db_session: Session) -> DataServiceRepository:
    repository: DataServiceRepository = DataServiceRepository(db_session)
    return repository


@pytest.fixture(scope="function")
def system_role_repository(db_session: Session) -> SystemRoleRepository:
    repository: SystemRoleRepository = SystemRoleRepository(db_session)
    return repository


@pytest.fixture(scope="function")
def endpoint_repository(db_session: Session) -> EndpointRepository:
    repository: EndpointRepository = EndpointRepository(db_session)
    return repository

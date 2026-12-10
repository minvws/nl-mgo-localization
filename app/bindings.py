import logging

import inject
from inject import Binder
from mgo_keystore_repositories import (
    FilesystemJWKRepository as FilesystemJWKStoreRepository,
)
from mgo_keystore_repositories import JWKRepository as KeyStoreRepository
from mgo_metric_service import MetricsClient, NoopBackend, StatsDBackend
from sqlalchemy.orm import Session, scoped_session, sessionmaker

from app.addressing.factories import EndpointJWEFactory, EndpointJWTFactory
from app.benchmark.zorgab.benchmark import (
    BenchmarkOutputWriter,
    BenchmarkQueryLoader,
    DefaultBenchmarkQueryLoader,
    FileLoader,
    JsonFileOutputWriter,
)
from app.metrics.progress import ConsoleProgressReporter, ProgressReporter
from app.search_indexation.constants import (
    SEARCH_INDEX_OUTPUT_MOCK_ORGANIZATIONS_FILENAME,
    SEARCH_INDEX_OUTPUT_PATH,
    SEARCH_INDEX_OUTPUT_ZORGAB_ADDRESSING_FILENAME,
    SEARCH_INDEX_OUTPUT_ZORGAB_ORGANIZATIONS_FILENAME,
    SEARCH_INDEX_RESOURCES_MOCK_ADDRESSING_FILENAME,
    SEARCH_INDEX_RESOURCES_MOCK_ORGANIZATIONS_FILENAME,
    SEARCH_INDEX_RESOURCES_MOCK_PATH,
    SEARCH_INDEX_TEMP_PATH,
)
from app.search_indexation.repositories import (
    EncryptedEndpointsFilesystemRepository,
    MockEncryptedEndpointsRepository,
    MockNormalizedOrganizationFilesystemReadRepository,
    MockNormalizedOrganizationReadRepository,
    MockNormalizedOrganizationsRepository,
    MockRawEndpointsRepository,
    NormalizedOrganizationsFilesystemRepository,
    ZorgABEncryptedEndpointsRepository,
    ZorgABNormalizedOrganizationsRepository,
    ZorgABRawEndpointsRepository,
)
from app.search_indexation.services import (
    MockEncryptedEndpointsProvider,
    ZorgABEncryptedEndpointsProvider,
    ZorgABNormalizedOrganizationsProvider,
)
from app.zorgab_scraper.config import IdentifierSource, ZorgABScraperConfig
from app.zorgab_scraper.repositories import (
    AgbCsvIdentifierRepository,
    ZaklXmlIdentifierRepository,
)
from app.zorgab_scraper.services import IdentifierProvider

from .addressing.addressing_service import AddressingAdapter
from .addressing.mock.mock_adapter import AddressingMockAdapter
from .addressing.zal.zal_adapter import AddressingZalAdapter
from .config.models import AddressingAdapterType, AppEnvironment, Config, HealthcareAdapterType, StatsDMetricConfig
from .db.db import Database
from .exceptions.config_exception import ConfigException
from .healthcarefinder.factory import HealthcareFinderAdapterFactory
from .healthcarefinder.healthcarefinder import HealthcareFinder
from .healthcarefinder.interface import HealthcareFinderAdapter
from .healthcarefinder.mock.adapter import MockHealthcareFinderAdapter
from .healthcarefinder.zorgab_mock.zorgab_mock import ZorgABMockHydrationAdapter
from .logger.factory import create_logger
from .normalization.services import DutchGridTransformerFactory, GeoCoordinateService
from .version.models import VersionInfo
from .version.services import read_version_info


def configure_bindings(binder: Binder, config: Config) -> None:
    """
    Configure dependency bindings for the application.
    """
    binder.bind(Config, config)
    binder.bind(VersionInfo, read_version_info())
    binder.bind(AppEnvironment, config.app.env)

    __bind_logger(binder, config)
    __bind_zorgab_scraper_config(binder, config)
    __bind_db(binder, config)
    __bind_addressing_finder_adapter(binder, config)
    __bind_healthcare_finder(binder, config)
    __bind_healthcare_finder_adapter(binder, config)
    __bind_mock_healthcare_finder_adapter(binder, config)
    __bind_zorgab_mock_hydration_adapter(binder)
    __bind_geo_coordinate_service(binder)
    __bind_benchmark_services(binder)
    __bind_identifier_provider(binder)
    __bind_key_repository(binder, config)
    __bind_mock_normalized_organization_read_repository(binder)
    __bind_mock_raw_endpoints_repository(binder, config)
    __bind_mock_encrypted_endpoints_provider(binder)
    __bind_mock_search_index_repositories(binder)
    __bind_search_index_zorgab_repositories(binder)
    __bind_zorgab_normalized_organizations_provider(binder, config)
    __bind_zorgab_raw_endpoints_repository(binder)
    __bind_zorgab_encrypted_endpoints_provider(binder, config)
    __bind_metrics_client(binder, config)
    binder.bind_to_constructor(ProgressReporter, ConsoleProgressReporter)


def __bind_logger(binder: Binder, config: Config) -> None:
    binder.bind(logging.Logger, create_logger(config))


def __bind_db(binder: Binder, app_config: Config) -> None:
    database = Database(dsn=app_config.database.dsn, logger=create_logger(app_config))
    binder.bind(Database, database)

    session_factory = sessionmaker(bind=database.engine)
    # scoped_session helps manage connections, transactions, and handles cleanup automatically.
    scoped_session_factory = scoped_session(session_factory)

    binder.bind(Session, scoped_session_factory)


def __bind_addressing_finder_adapter(binder: Binder, config: Config) -> None:
    if config.app.addressing_adapter == AddressingAdapterType.mock:
        binder.bind_to_constructor(
            AddressingAdapter,
            lambda: AddressingMockAdapter(  # type: ignore[call-arg]
                mock_base_url=config.app.mock_base_url,
            ),
        )
    elif config.app.addressing_adapter == AddressingAdapterType.zal:
        binder.bind_to_constructor(
            AddressingAdapter,
            lambda: AddressingZalAdapter(),  # type: ignore[call-arg]
        )
    else:
        raise ConfigException("Unknown addressing adapter")


def __bind_healthcare_finder(binder: Binder, config: Config) -> None:
    binder.bind_to_provider(
        HealthcareFinder,
        lambda: HealthcareFinder(allow_search_bypass=config.healthcarefinder.allow_search_bypass),  # type: ignore[call-arg]
    )


def __bind_healthcare_finder_adapter(binder: Binder, config: Config) -> None:
    binder.bind_to_provider(
        HealthcareFinderAdapter,
        lambda: HealthcareFinderAdapterFactory().create(healthcare_adapter=config.app.healthcare_adapter),  # type: ignore[call-arg]
    )


def __bind_mock_healthcare_finder_adapter(binder: Binder, config: Config) -> None:
    binder.bind_to_provider(
        MockHealthcareFinderAdapter,
        lambda: HealthcareFinderAdapterFactory().create(healthcare_adapter=HealthcareAdapterType.mock),  # type: ignore[call-arg]
    )


def __bind_zorgab_mock_hydration_adapter(binder: Binder) -> None:
    binder.bind_to_constructor(ZorgABMockHydrationAdapter, lambda: ZorgABMockHydrationAdapter())


def __bind_key_repository(binder: Binder, config: Config) -> None:
    key_store_repository = FilesystemJWKStoreRepository()

    key_store_repository.add_pem_key_from_path(EndpointJWTFactory.JWT_KEY_LABEL, config.jwe.signing_private_key_path)
    key_store_repository.add_pem_key_from_path(EndpointJWEFactory.JWE_KEY_LABEL, config.jwe.encryption_public_key_path)

    binder.bind(KeyStoreRepository, key_store_repository)


def __bind_geo_coordinate_service(binder: Binder) -> None:
    binder.bind_to_constructor(
        GeoCoordinateService,
        lambda: GeoCoordinateService(dutch_grid_transformer=DutchGridTransformerFactory().create_transformer()),
    )


def __bind_benchmark_services(binder: Binder) -> None:
    binder.bind_to_provider(
        BenchmarkQueryLoader,
        lambda: DefaultBenchmarkQueryLoader(
            file_loader=inject.instance(FileLoader),
            config=inject.instance(Config),
        ),
    )
    binder.bind_to_provider(
        BenchmarkOutputWriter,
        lambda: JsonFileOutputWriter(),  # type: ignore[call-arg]
    )


def __bind_zorgab_scraper_config(binder: Binder, config: Config) -> None:
    binder.bind_to_constructor(
        ZorgABScraperConfig,
        lambda: config.zorgab_scraper,
    )


def __bind_identifier_provider(binder: Binder) -> None:
    binder.bind_to_constructor(
        IdentifierProvider,
        lambda: IdentifierProvider(
            repositories={
                IdentifierSource.zakl_xml: ZaklXmlIdentifierRepository(),  # type: ignore[call-arg]
                IdentifierSource.agb_csv: AgbCsvIdentifierRepository(),  # type: ignore[call-arg]
            }
        ),  # pylint: disable=no-value-for-parameter
    )


def __bind_mock_normalized_organization_read_repository(binder: Binder) -> None:
    binder.bind_to_constructor(
        MockNormalizedOrganizationReadRepository,
        lambda: MockNormalizedOrganizationFilesystemReadRepository(
            mock_organizations_path=SEARCH_INDEX_RESOURCES_MOCK_PATH
            / SEARCH_INDEX_RESOURCES_MOCK_ORGANIZATIONS_FILENAME,
        ),
    )


def __bind_mock_raw_endpoints_repository(binder: Binder, config: Config) -> None:
    binder.bind_to_constructor(
        MockRawEndpointsRepository,
        lambda: MockRawEndpointsRepository(
            mock_addressing_path=SEARCH_INDEX_RESOURCES_MOCK_PATH / SEARCH_INDEX_RESOURCES_MOCK_ADDRESSING_FILENAME,
            dva_mock_url=config.app.mock_base_url,
        ),
    )


def __bind_mock_encrypted_endpoints_provider(binder: Binder) -> None:
    binder.bind_to_constructor(
        MockEncryptedEndpointsProvider,
        lambda: MockEncryptedEndpointsProvider(),  # type: ignore[call-arg]
    )


def __bind_mock_search_index_repositories(binder: Binder) -> None:
    binder.bind_to_constructor(
        MockNormalizedOrganizationsRepository,
        lambda: NormalizedOrganizationsFilesystemRepository(
            output_path=SEARCH_INDEX_OUTPUT_PATH / SEARCH_INDEX_OUTPUT_MOCK_ORGANIZATIONS_FILENAME,
            temp_path=SEARCH_INDEX_TEMP_PATH,
        ),
    )

    binder.bind_to_constructor(
        MockEncryptedEndpointsRepository,
        lambda: EncryptedEndpointsFilesystemRepository(  # type: ignore[call-arg]
            output_path=SEARCH_INDEX_OUTPUT_PATH / SEARCH_INDEX_RESOURCES_MOCK_ADDRESSING_FILENAME,
            temp_path=SEARCH_INDEX_TEMP_PATH,
        ),
    )


def __bind_search_index_zorgab_repositories(binder: Binder) -> None:
    binder.bind_to_constructor(
        ZorgABNormalizedOrganizationsRepository,
        lambda: NormalizedOrganizationsFilesystemRepository(
            output_path=SEARCH_INDEX_OUTPUT_PATH / SEARCH_INDEX_OUTPUT_ZORGAB_ORGANIZATIONS_FILENAME,
            temp_path=SEARCH_INDEX_TEMP_PATH,
        ),
    )

    binder.bind_to_constructor(
        ZorgABEncryptedEndpointsRepository,
        lambda: EncryptedEndpointsFilesystemRepository(  # type: ignore[call-arg]
            output_path=SEARCH_INDEX_OUTPUT_PATH / SEARCH_INDEX_OUTPUT_ZORGAB_ADDRESSING_FILENAME,
            temp_path=SEARCH_INDEX_TEMP_PATH,
        ),
    )


def __bind_zorgab_normalized_organizations_provider(binder: Binder, config: Config) -> None:
    binder.bind_to_constructor(
        ZorgABNormalizedOrganizationsProvider,
        lambda: ZorgABNormalizedOrganizationsProvider(  # type: ignore[call-arg]
            include_mock_organizations=config.search_indexation.include_mock_organizations,
        ),
    )


def __bind_zorgab_raw_endpoints_repository(binder: Binder) -> None:
    binder.bind_to_constructor(
        ZorgABRawEndpointsRepository,
        lambda: ZorgABRawEndpointsRepository(),  # type: ignore[call-arg]
    )


def __bind_zorgab_encrypted_endpoints_provider(binder: Binder, config: Config) -> None:
    binder.bind_to_constructor(
        ZorgABEncryptedEndpointsProvider,
        lambda: ZorgABEncryptedEndpointsProvider(  # type: ignore[call-arg]
            include_mock_organizations=config.search_indexation.include_mock_organizations,
        ),
    )


def __bind_metrics_client(binder: Binder, config: Config) -> None:  # pragma: no cover
    if isinstance(config.metric, StatsDMetricConfig):
        binder.bind(
            MetricsClient,
            MetricsClient(
                StatsDBackend(
                    host=config.metric.host,
                    port=config.metric.port,
                    prefix=f"load.{config.app.env.value}",
                )
            ),
        )
    else:
        binder.bind(MetricsClient, MetricsClient(NoopBackend()))

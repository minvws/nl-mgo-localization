import pytest
from fhir.resources.STU3.organization import Organization
from pydantic import ValidationError
from pytest_mock import MockerFixture

from app.fhir_uris import FHIR_STRUCTUREDEFINITION_GEOLOCATION
from app.normalization.services import DutchGridTransformerFactory, GeoCoordinateService
from app.normalization.utils import (
    _as_float,
    extract_dutch_grid_coordinates,
    find_physical_address,
    remove_initial_separator_dots,
)

DUTCH_GRID_X_COORDINATE = 103341.519
DUTCH_GRID_Y_COORDINATE = 488300.24

EXPECTED_LATITUDE = 52.38013417449228
EXPECTED_LONGITUDE = 4.628503471930447


class TestNormalizationUtils:
    def test_dutch_grid_to_wgs84_conversion(self) -> None:
        transformer = DutchGridTransformerFactory.create_transformer()
        service = GeoCoordinateService(transformer)
        result = service.convert_dutch_grid_to_wgs84({"x": DUTCH_GRID_X_COORDINATE, "y": DUTCH_GRID_Y_COORDINATE})
        assert result is not None, "Conversion should return a result"
        latitude, longitude = result
        # Allow a small tolerance for floating point conversion
        assert latitude == pytest.approx(EXPECTED_LATITUDE, abs=1e-12)
        assert longitude == pytest.approx(EXPECTED_LONGITUDE, abs=1e-12)

    def test_dutch_grid_to_wgs84_rejects_none(self) -> None:
        transformer = DutchGridTransformerFactory.create_transformer()
        service = GeoCoordinateService(transformer)
        with pytest.raises(ValueError):
            service.convert_dutch_grid_to_wgs84(None)  # type: ignore[arg-type]

    def test_as_float_handles_supported_and_invalid_values(self) -> None:
        assert _as_float(None) is None
        assert _as_float(1) == 1.0
        assert _as_float("2.5") == 2.5
        assert _as_float("not-a-number") is None

    def test_extract_dutch_grid_coordinates_handles_invalid_shapes(self) -> None:
        assert extract_dutch_grid_coordinates(None) is None
        assert extract_dutch_grid_coordinates({"extension": "not-a-list"}) is None
        assert extract_dutch_grid_coordinates({"extension": [{"url": "not-geolocation"}]}) is None

        assert (
            extract_dutch_grid_coordinates(
                {
                    "extension": [
                        {
                            "url": FHIR_STRUCTUREDEFINITION_GEOLOCATION,
                            "extension": "not-a-list",
                        }
                    ]
                }
            )
            is None
        )

        assert (
            extract_dutch_grid_coordinates(
                {
                    "extension": [
                        {
                            "url": FHIR_STRUCTUREDEFINITION_GEOLOCATION,
                            "extension": [
                                {"url": "latitude", "valueDecimal": "100"},
                                {"url": "not-longitude", "valueDecimal": "200"},
                            ],
                        }
                    ]
                }
            )
            is None
        )

        assert (
            extract_dutch_grid_coordinates(
                {
                    "extension": [
                        {
                            "url": FHIR_STRUCTUREDEFINITION_GEOLOCATION,
                            "extension": [
                                "not-a-dict",
                                {"url": "latitude", "valueDecimal": "100"},
                            ],
                        }
                    ]
                }
            )
            is None
        )

    def test_extract_dutch_grid_coordinates_returns_xy_when_lat_and_lng_present(self) -> None:
        assert extract_dutch_grid_coordinates(
            {
                "extension": [
                    {
                        "url": FHIR_STRUCTUREDEFINITION_GEOLOCATION,
                        "extension": [
                            {"url": "latitude", "valueDecimal": "100"},
                            {"url": "longitude", "valueDecimal": "200"},
                        ],
                    }
                ]
            }
        ) == {"x": 100.0, "y": 200.0}

    def test_remove_initial_separator_dots_removes_dots_from_initials(self) -> None:
        assert remove_initial_separator_dots("J.C. van Andel") == "JC van Andel"

    def test_find_physical_address_prefers_physical_and_falls_back_to_first_valid(self) -> None:
        organization_with_physical = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "with-physical",
                "address": [
                    {"type": "postal", "city": "Alpha", "line": ["Alpha 1"]},
                    {"type": "Physical", "city": "Bravo", "line": ["Bravo 2"]},
                ],
            }
        )
        assert find_physical_address(organization_with_physical) == {
            "line": ["Bravo 2"],
            "city": "Bravo",
            "type": "Physical",
        }

        organization_without_physical = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "without-physical",
                "address": [
                    {"type": "postal", "city": "Alpha", "line": ["Alpha 1"]},
                    {"type": "practice", "city": "Bravo", "line": ["Bravo 2"]},
                ],
            }
        )
        assert find_physical_address(organization_without_physical) == {
            "line": ["Alpha 1"],
            "city": "Alpha",
            "type": "postal",
        }

    def test_find_physical_address_skips_invalid_items_and_returns_none_for_no_address(
        self,
        mocker: MockerFixture,
    ) -> None:
        organization = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "x",
                "address": [{"city": "A"}, {"city": "B", "line": ["B 1"], "type": "physical"}],
            }
        )

        mock_model_validate = mocker.patch("app.normalization.utils.FhirAddress.model_validate")
        mock_model_validate.side_effect = [
            ValidationError.from_exception_data("Address", []),
            type("AddressLike", (), {"type": "physical", "model_dump": lambda self, **_: {"city": "B"}})(),
        ]
        assert find_physical_address(organization) == {"city": "B"}

        mock_model_validate = mocker.patch("app.normalization.utils.FhirAddress.model_validate")
        mock_model_validate.side_effect = ValidationError.from_exception_data("Address", [])
        assert find_physical_address(organization) is None

        organization_without_address = Organization.model_validate({"resourceType": "Organization", "id": "no-address"})
        assert find_physical_address(organization_without_address) is None

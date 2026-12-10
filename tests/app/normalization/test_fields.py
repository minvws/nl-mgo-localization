import pytest
from fhir.resources.STU3.organization import Organization
from pytest_mock import MockerFixture

from app.fhir_uris import FHIR_NAMINGSYSTEM_AGB_Z, FHIR_NAMINGSYSTEM_URA, FHIR_STRUCTUREDEFINITION_GEOLOCATION
from app.normalization.fields import (
    AddressNormalizer,
    AliasesNormalizer,
    CareTypeNormalizer,
    FieldNormalizer,
    LowerCaseArrayNormalizer,
    LowercaseNormalizer,
    PostalCodeNormalizer,
    StripNormalizer,
    extract_address,
    extract_aliases,
    extract_care_type,
    extract_city,
    extract_external_id,
    extract_geo_lat,
    extract_geo_lng,
    extract_name,
    extract_postal_code,
)
from app.normalization.services import GeoCoordinateService


class TestFieldNormalizers:
    def test_field_normalizer_not_implemented(self) -> None:
        class Dummy(FieldNormalizer):
            pass

        with pytest.raises(TypeError):
            Dummy("example_field")  # type: ignore[abstract]

    def test_basic_field_normalizers(self) -> None:
        # StripNormalizer: non-str value should be returned unchanged
        assert StripNormalizer("field_name").normalize(123) == 123
        assert StripNormalizer("field_name").normalize(" abc ") == "abc"

        # LowercaseNormalizer: non-str returns unchanged, str becomes lower
        assert LowercaseNormalizer("field_name").normalize(123) == 123
        assert LowercaseNormalizer("field_name").normalize("AbC") == "abc"

        # LowerCaseArrayNormalizer: non-list returns unchanged, list items lowered when str
        assert LowerCaseArrayNormalizer("field_name").normalize("not-a-list") == "not-a-list"
        assert LowerCaseArrayNormalizer("field_name").normalize(["A", "b", 3]) == ["a", "b", 3]

        # AliasesNormalizer: filters falsy and strips values
        assert AliasesNormalizer().normalize(["  X  ", None, "", "Y"]) == ["X", "Y"]
        assert AliasesNormalizer().normalize(None) == []

        # PostalCodeNormalizer: removes internal whitespace
        assert PostalCodeNormalizer().normalize(" 1234 AB ") == "1234AB"

        # AddressNormalizer: empty or wrong type -> None, list -> joined/stripped
        assert AddressNormalizer("field_name").normalize(None) is None  # type: ignore[arg-type]
        assert AddressNormalizer("field_name").normalize([]) is None
        assert AddressNormalizer("field_name").normalize(["  Street ", None, "10"]) == "Street 10"

        # CareTypeNormalizer: removes specific suffix and strips
        assert (
            CareTypeNormalizer("care_type").normalize("Huisartspraktijk (zelfstandig of groepspraktijk)  ")
            == "Huisartspraktijk"
        )

    def test_extractors_return_expected_values_for_complete_organization(self, mocker: MockerFixture) -> None:
        organization = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "fallback-id",
                "identifier": [{"system": FHIR_NAMINGSYSTEM_AGB_Z, "value": "01234567"}],
                "name": " Test Name ",
                "alias": [None, " Alias A "],
                "type": [{"coding": [{"display": "Type A"}]}],
                "address": [
                    {
                        "line": [" Main St. 1 "],
                        "city": "Amsterdam",
                        "postalCode": "1000 AA",
                        "extension": [
                            {
                                "url": FHIR_STRUCTUREDEFINITION_GEOLOCATION,
                                "extension": [
                                    {"url": "latitude", "valueDecimal": 100.0},
                                    {"url": "longitude", "valueDecimal": 200.0},
                                ],
                            }
                        ],
                    }
                ],
            }
        )

        assert extract_external_id(organization) == "agb:01234567"
        assert extract_name(organization) == " Test Name "
        assert extract_aliases(organization) == [" Alias A "]
        assert extract_care_type(organization) == "Type A"
        assert extract_city(organization) == "Amsterdam"
        assert extract_postal_code(organization) == "1000 AA"
        assert extract_address(organization) == [" Main St. 1 "]

        latitude = 100.5
        longitude = 200.25
        mock_geo_service = mocker.Mock(spec=GeoCoordinateService)
        mock_geo_service.convert_dutch_grid_to_wgs84.return_value = (latitude, longitude)

        assert extract_geo_lat(organization, mock_geo_service) == latitude
        assert extract_geo_lng(organization, mock_geo_service) == longitude

    def test_extract_external_id_returns_ura_identifier_when_present(self) -> None:
        organization = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "fallback-id",
                "identifier": [{"system": FHIR_NAMINGSYSTEM_URA, "value": "123"}],
            }
        )

        assert extract_external_id(organization) == "ura:123"

    def test_extractors_return_address_and_id_fallbacks_when_data_missing(self) -> None:
        organization = Organization.model_validate({"resourceType": "Organization", "id": "fallback"})

        assert extract_external_id(organization) == "fallback"
        assert extract_city(organization) == ""
        assert extract_postal_code(organization) == ""
        assert extract_address(organization) == []

    def test_extract_external_id_uses_first_known_identifier_after_unknown(self) -> None:
        organization = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "multi",
                "identifier": [
                    {"system": "https://example.invalid/system", "value": "x"},
                    {"system": FHIR_NAMINGSYSTEM_AGB_Z, "value": "7654321"},
                ],
            }
        )

        assert extract_external_id(organization) == "agb:7654321"

    def test_extract_external_id_falls_back_when_only_unknown_identifier_exists(self) -> None:
        organization = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "fallback-after-loop",
                "identifier": [{"system": "https://example.invalid/system", "value": "x"}],
            }
        )

        assert extract_external_id(organization) == "fallback-after-loop"

    def test_extractors_return_defaults_for_empty_or_none_values(self, mocker: MockerFixture) -> None:
        organization = Organization.model_validate(
            {
                "resourceType": "Organization",
                "id": "defaults",
                "type": [{"coding": [{"display": None}]}],
                "name": None,
                "address": [{}],
            }
        )

        mock_geo_service = mocker.Mock(spec=GeoCoordinateService)
        mock_geo_service.convert_dutch_grid_to_wgs84.return_value = (None, None)

        assert extract_name(organization) == ""
        assert extract_aliases(organization) == []
        assert extract_care_type(organization) == ""
        assert extract_city(organization) == ""
        assert extract_postal_code(organization) == ""
        assert extract_address(organization) == []
        assert extract_geo_lat(organization, mock_geo_service) is None
        assert extract_geo_lng(organization, mock_geo_service) is None

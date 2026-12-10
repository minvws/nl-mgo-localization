from pytest_mock import MockerFixture

from app.healthcarefinder.healthcarefinder import HealthcareFinder
from app.healthcarefinder.interface import HealthcareFinderAdapter
from app.healthcarefinder.mock.adapter import MockHealthcareFinderAdapter
from app.healthcarefinder.models import SearchRequest, SearchResponse


def test_search_organizations_bypass(
    mocker: MockerFixture,
) -> None:
    mock_healthcarefinder_adapter = mocker.Mock(MockHealthcareFinderAdapter)
    mock_healthcarefinder_adapter.search_organizations.return_value = SearchResponse()
    healthcare_finder_adapter_mock: HealthcareFinderAdapter = mocker.Mock(spec=HealthcareFinderAdapter)
    finder = HealthcareFinder(
        adapter=healthcare_finder_adapter_mock,
        mock_adapter=mock_healthcarefinder_adapter,
        allow_search_bypass=True,
    )
    search_request = SearchRequest(name="test", city="test")
    response: SearchResponse | None = finder.search_organizations(search=search_request)

    mock_healthcarefinder_adapter.search_organizations.assert_called_once_with(search=search_request)
    assert isinstance(response, SearchResponse)


def test_search_organizations_no_bypass(mocker: MockerFixture) -> None:
    search_response = SearchResponse()

    mock_adapter = mocker.Mock(spec=HealthcareFinderAdapter)
    mock_adapter.search_organizations.return_value = search_response

    mock_mock_adapter = mocker.Mock(spec=MockHealthcareFinderAdapter)

    finder = HealthcareFinder(
        adapter=mock_adapter,
        mock_adapter=mock_mock_adapter,
        allow_search_bypass=False,
    )
    search_request = SearchRequest(name="not_test", city="not_test")
    response = finder.search_organizations(search=search_request)

    mock_adapter.search_organizations.assert_called_once_with(search=search_request)
    mock_mock_adapter.search_organizations.assert_not_called()
    assert response is search_response


def test_search_organizations_bypass_triggered_on_certain_search_request(mocker: MockerFixture) -> None:
    mock_adapter = mocker.Mock(spec=HealthcareFinderAdapter)
    mock_mock_adapter = mocker.Mock(spec=MockHealthcareFinderAdapter)

    finder = HealthcareFinder(adapter=mock_adapter, mock_adapter=mock_mock_adapter, allow_search_bypass=True)

    finder.search_organizations(SearchRequest(name="test", city="test"))

    assert mock_adapter.search_organizations.called is False
    assert mock_mock_adapter.search_organizations.called is True

    mock_adapter.reset_mock()
    mock_mock_adapter.reset_mock()

    finder.search_organizations(SearchRequest(name="not_test", city="not_test"))

    assert mock_adapter.search_organizations.called is True
    assert mock_mock_adapter.search_organizations.called is False

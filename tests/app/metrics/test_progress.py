import io

from pytest import mark
from pytest_mock import MockerFixture

from app.metrics.progress import ConsoleProgressReporter


class TestConsoleProgressReporter:
    @mark.parametrize(
        "progress, total, expected_output",
        [
            (0, 100, "\rProgress: [----------------------------------------] 0/100"),
            (50, 100, "\rProgress: [####################--------------------] 50/100"),
            (100, 100, "\rProgress: [########################################] 100/100"),
            (0, 0, "\rProgress: [########################################] 1/1"),
        ],
    )
    def test_report_outputs_progress_bar(
        self,
        progress: int,
        total: int,
        expected_output: str,
        mocker: MockerFixture,
    ) -> None:
        mock_stdout = io.StringIO()
        sut = ConsoleProgressReporter()

        mocker.patch("app.metrics.progress.stdout", new=mock_stdout)

        sut.report(progress, total)

        assert expected_output in mock_stdout.getvalue()

    @mark.parametrize(
        "bar_length, expected_output",
        [
            (10, "\rProgress: [#####-----] 50/100"),
            (
                80,
                "\rProgress: [########################################----------------------------------------] 50/100",
            ),
        ],
    )
    def test_report_when_bar_length_is_customized_outputs_progress_bar_accordingly(
        self,
        bar_length: int,
        expected_output: str,
        mocker: MockerFixture,
    ) -> None:
        progress = 50
        total = 100
        mock_stdout = io.StringIO()
        sut = ConsoleProgressReporter(bar_length=bar_length)

        mocker.patch("app.metrics.progress.stdout", new=mock_stdout)

        sut.report(progress, total)

        assert expected_output in mock_stdout.getvalue()

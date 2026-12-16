import os
import shutil
import subprocess
import sys
from pathlib import Path

from tests.qt_test_environment import WEBENGINE_CACHE_ERRORS


def test_qml_with_qt_quick_test(tmp_path):
    directory = Path(__file__).parent / "quicktest"
    for qml_test in directory.glob("tst_*.qml"):
        shutil.copy2(qml_test, tmp_path)
    environment = os.environ.copy()
    environment.setdefault("QT_QPA_PLATFORM", "offscreen")
    environment.setdefault(
        "QTWEBENGINE_CHROMIUM_FLAGS",
        "--use-gl=angle --use-angle=swiftshader --enable-webgl "
        "--enable-unsafe-swiftshader",
    )
    result = subprocess.run(
        [sys.executable, str(directory / "quicktest_runner.py"), "settings.ini"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    report_path = tmp_path / "quicktest-results.txt"
    report = (
        report_path.read_text(encoding="utf-8", errors="replace")
        if report_path.exists()
        else ""
    )
    assert result.returncode == 0, f"{report}\n{result.stdout}\n{result.stderr}"
    assert 'Detected function "onSavedSearchesLoaded"' not in (
        report + result.stdout + result.stderr
    ), report
    for line in (report + result.stdout + result.stderr).splitlines():
        assert not (
            "AboutDialog.qml:" in line and "Cannot read property 'districts'" in line
        ), line
        assert not (
            "DataSourcePanel.qml:" in line
            and "Unable to assign [undefined] to bool" in line
        ), line
    for error in WEBENGINE_CACHE_ERRORS:
        assert error not in result.stdout + result.stderr, (
            f"{result.stdout}\n{result.stderr}"
        )
    expected_cases = (
        "About::test_licenseViewResetsOnClose",
        "About::test_updateControlsFollowState",
        "DataSource::test_busyAndWorkflowDisableControls",
        "DataSource::test_switchAndRequestDatabase",
        "ErrorDialog::test_detailsAndClose",
        "ExportConfirmation::test_cancelDoesNotConfirm",
        "ExportConfirmation::test_confirmWithMaps",
        "ExportConfirmation::test_roadRequiresDownloadedNetwork",
        "ExportHistory::test_entriesWarningAndClose",
        "ExportOptions::test_compressionAndCancel",
        "ExportOptions::test_passwordValidationAndCleanup",
        "LogViewer::test_filterRawTextAndPagination",
        "LogViewer::test_unavailableViewModel",
        "MapSelectionState::test_selectionRejectsOtherLevelsAndCopiesCodes",
        "OfflineSummary::test_emptyAndPopulatedLocations",
        "ResultsPage::test_runningAndCancelledStatus",
        "ResultsPage::test_switchBetweenMapAndTable",
        "SavedSearchImport::test_mergeRejectsExistingAndIncomingDuplicates",
        "SavedSearchImport::test_portableSearchesPreservesFields",
        "SchoolDetails::test_copyAddressAndNavigation",
        "SchoolDetails::test_missingCoordinates",
        "SchoolDetails::test_qrCollapsedAndResetsForAnotherSchool",
        "SchoolDetails::test_missingAddressCannotBeCopied",
        "SchoolDetails::test_settlement",
        "SchoolDetails::test_closeAndReopenResetsQr",
        "SchoolDetails::test_schoolOfferDelegateDisplaysModelData",
        "SchoolDetails::test_zeroCoordinatesAreValid",
        "SearchActionBar::test_progressAndCancellation",
        "SearchActionBar::test_reviewAvailabilityAndSignal",
        "SearchConfiguration::test_criteriaRequiredAndClearDoesNotRemoveSearches",
        "SearchConfiguration::test_duplicateSearchIsRejected",
        "SearchConfiguration::test_reviewAndReturnPreserveSearch",
        "SearchConfiguration::test_changingDepartmentClearsDependentSelections",
        "SearchConfiguration::test_switchingLocationTabsUsesActiveSelection",
        "SearchConfiguration::test_clearLocationResetsCombosButKeepsSearches",
        "SearchConfiguration::test_invalidMapLevelDoesNotChangeSearches",
        "SearchConfiguration::test_renameSearchTrimsAndRejectsEmptyName",
        "SearchConfiguration::test_removeAndClearSavedSearches",
        "SearchConfiguration::test_showAllDialogOpensAndCloses",
        "TravelSuggestions::test_invalidSuggestionsCannotBeApplied",
        "TravelSuggestions::test_selectSortAndApply",
    )
    for case in expected_cases:
        assert f"PASS   : eduescale::{case}(" in report, (
            f"Missing pass: {case}\n{report}"
        )

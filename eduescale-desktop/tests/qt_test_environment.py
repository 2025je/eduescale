from uuid import uuid4

from PySide6.QtCore import QCoreApplication, QStandardPaths

WEBENGINE_CACHE_ERRORS = (
    "Unable to move the cache",
    "Unable to create cache",
    "Gpu Cache Creation failed",
)


def isolate_qt_test_storage():
    QStandardPaths.setTestModeEnabled(True)
    QCoreApplication.setOrganizationName("EduEscaleTests")
    QCoreApplication.setApplicationName(f"test-{uuid4().hex}")

import json
from xml.etree import ElementTree

import pytest

from scripts.maintenance import compile_resources, resource_fingerprint


def test_qml_manifest_rejects_missing_component(tmp_path, monkeypatch):
    gui = tmp_path / "gui"
    qml = gui / "qml"
    qml.mkdir(parents=True)
    (qml / "Main.qml").write_text("Item {}", encoding="utf-8")
    (qml / "New.qml").write_text("Item {}", encoding="utf-8")
    monkeypatch.setattr(compile_resources, "RESOURCE_DIRECTORY", gui)
    manifest = ElementTree.ElementTree(
        ElementTree.fromstring("<RCC><file>qml/Main.qml</file></RCC>")
    )
    with pytest.raises(ValueError, match="New.qml"):
        compile_resources.validate_qml_manifest(manifest)


def test_fingerprint_detects_source_and_bundle_changes(tmp_path, monkeypatch):
    gui = tmp_path / resource_fingerprint.GUI
    gui.mkdir(parents=True)
    source = tmp_path / "source.qml"
    source.write_text("before", encoding="utf-8")
    bundle = tmp_path / resource_fingerprint.RESOURCE
    bundle.write_bytes(b"bundle")
    monkeypatch.setattr(
        resource_fingerprint, "input_files", lambda root: {source.relative_to(root)}
    )

    resource_fingerprint.write_fingerprint(tmp_path)
    assert resource_fingerprint.stale_reason(tmp_path) is None
    source.write_text("after", encoding="utf-8")
    assert resource_fingerprint.stale_reason(tmp_path)
    source.write_text("before", encoding="utf-8")
    bundle.write_bytes(b"other")
    assert resource_fingerprint.stale_reason(tmp_path)
    (tmp_path / resource_fingerprint.FINGERPRINT).write_text(
        json.dumps({}), encoding="utf-8"
    )
    assert resource_fingerprint.stale_reason(tmp_path)

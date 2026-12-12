# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from importlib.util import find_spec

from PyInstaller.utils.hooks import collect_all, copy_metadata

PROJECT_ROOT = Path(SPECPATH).parent

datas = [
    (str(PROJECT_ROOT / 'eduescale' / 'gui' / 'resources.rcc'), 'eduescale/gui'),
]
datas += copy_metadata('eduescale')
datas += copy_metadata('APScheduler')
valhalla_binaries = []
valhalla_imports = []
if find_spec('valhalla') is not None:
    valhalla_data, valhalla_binaries, valhalla_imports = collect_all('valhalla')
    datas += valhalla_data


a = Analysis(
    [str(PROJECT_ROOT / 'eduescale' / 'gui' / 'application.py')],
    pathex=[str(PROJECT_ROOT)],
    binaries=valhalla_binaries,
    datas=datas,
    hiddenimports=[
        'dependency_injector.errors',
        'dependency_injector.wiring',
        'PySide6.QtWebChannel',
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineQuick',
        'apscheduler.executors.pool',
        'apscheduler.jobstores.memory',
        'apscheduler.triggers.interval',
    ] + valhalla_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    module_collection_mode={
        'eduescale.gui.cli_tools': 'pyz+py',
        'eduescale.infrastructure.runtime.logging_config': 'pyz+py',
    },
    optimize=0,
)
a.binaries = [
    binary
    for binary in a.binaries
    if not binary[0].lower().replace('\\', '/').endswith(
        '/plugins/designer/qwebengineview.dll'
    )
]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='eduescale-gui',
    icon=str(PROJECT_ROOT / 'eduescale' / 'gui' / 'assets' / 'edutrack-logo.ico'),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='eduescale-gui',
)

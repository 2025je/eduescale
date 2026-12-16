import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from nox import Session, options, session

options.default_venv_backend = "uv"

REPO_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = REPO_ROOT / "eduescale-desktop"
DOWNLOADER_ROOT = REPO_ROOT / "eduescale-downloader"
CONTRACTS_ROOT = REPO_ROOT / "eduescale-contracts"
MOBILE_ROOT = REPO_ROOT / "eduescale-mobile"


def _sync_project(
    session: Session,
    project: Path,
    group: str,
    *,
    additional_groups: tuple[str, ...] = (),
    non_editable: tuple[str, ...] = (),
) -> None:
    session.env["UV_PROJECT_ENVIRONMENT"] = session.virtualenv.location
    session.env["UV_PYTHON"] = session.virtualenv.location
    args = [
        "uv",
        "sync",
        "--project",
        str(project),
        "--locked",
        "--no-default-groups",
    ]
    for selected_group in (group, *additional_groups):
        args.extend(("--group", selected_group))
    if non_editable:
        args.append("--no-editable")
        for package in non_editable:
            args.extend(("--reinstall-package", package))
    session.run_install(*args)


def _find_inno_compiler() -> str | None:
    for executable in ("ISCC.exe", "ISCC"):
        compiler = shutil.which(executable)
        if compiler:
            return compiler

    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        program_files = os.environ.get(variable)
        if not program_files:
            continue
        compiler = Path(program_files) / "Inno Setup 6" / "ISCC.exe"
        if compiler.is_file():
            return str(compiler)

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        compiler = Path(local_app_data) / "Programs" / "Inno Setup 6" / "ISCC.exe"
        if compiler.is_file():
            return str(compiler)
    return None


def _sha256_files(paths: tuple[Path, ...] | list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(PROJECT_ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _javascript_lock_digest() -> str:
    return _sha256_files(
        [PROJECT_ROOT / "package.json", PROJECT_ROOT / "package-lock.json"]
    )


def _maplibre_build_inputs() -> list[Path]:
    source_directory = (
        PROJECT_ROOT / "eduescale" / "gui" / "assets" / "maplibre" / "src"
    )
    return [
        PROJECT_ROOT / "package.json",
        PROJECT_ROOT / "package-lock.json",
        PROJECT_ROOT / "scripts" / "maplibre" / "build.mjs",
        PROJECT_ROOT / "scripts" / "geo" / "build.mjs",
        PROJECT_ROOT / "scripts" / "geo" / "entry.mjs",
        *source_directory.glob("*.ts"),
    ]


def _maplibre_build_outputs() -> list[Path]:
    output_directory = PROJECT_ROOT / ".map-build"
    generated_directory = output_directory / "generated"
    return [
        *(
            generated_directory / f"{name}.js"
            for name in (
                "map-styles",
                "map-boundaries",
                "map-layers",
                "map-schools",
                "map-travel",
                "map",
            )
        ),
        output_directory / "eduescale-geo.js",
    ]


def _maplibre_outputs_are_current(
    marker: Path, input_digest: str, outputs: list[Path]
) -> bool:
    try:
        manifest = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return False
    if not isinstance(manifest, dict):
        return False
    if manifest.get("inputs") != input_digest or not all(
        output.is_file() for output in outputs
    ):
        return False
    output_digests = {
        output.relative_to(PROJECT_ROOT).as_posix(): _sha256_files([output])
        for output in outputs
    }
    return manifest.get("outputs") == output_digests


def _ensure_javascript_dependencies(session: Session, npm: str) -> None:
    node_modules = PROJECT_ROOT / "node_modules"
    marker = node_modules / ".eduescale-lock.sha256"
    lock_digest = _javascript_lock_digest()
    required_packages = ("esbuild", "eslint", "typescript", "vitest")
    if (
        all((node_modules / package).is_dir() for package in required_packages)
        and marker.is_file()
        and marker.read_text(encoding="ascii").strip() == lock_digest
    ):
        return

    session.log("Installing JavaScript dependencies from package-lock.json.")
    session.run(npm, "ci", external=True)
    marker.write_text(f"{lock_digest}\n", encoding="ascii")


def _run_desktop_tests(session: Session) -> None:
    session.run(
        "pytest",
        "tests",
        "--cov=eduescale",
        "--cov-report=term-missing",
        *session.posargs,
    )


def _run_javascript_tests(session: Session, npm: str, *posargs: str) -> None:
    session.run(
        npm,
        "exec",
        "--",
        "vitest",
        "run",
        "--coverage",
        *posargs,
        external=True,
    )


def _write_sha256_sidecar(path: Path) -> None:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    sidecar = path.with_name(f"{path.name}.sha256")
    sidecar.write_text(
        f"{digest.hexdigest()}  {path.name}\n", encoding="ascii", newline="\n"
    )


def _package_windows(session: Session, compiler: str) -> None:
    session.run(
        "pyinstaller",
        "--noconfirm",
        "--clean",
        str(PROJECT_ROOT / "packaging" / "eduescale-gui.spec"),
    )
    session.run(
        "pyinstaller",
        "--noconfirm",
        "--clean",
        str(PROJECT_ROOT / "packaging" / "eduescale-downloader.spec"),
    )
    version = session.run(
        "uv",
        "version",
        "--short",
        external=True,
        silent=True,
    )
    if not version or not version.strip():
        session.error("Could not read the project version with `uv version --short`.")
    version = version.strip()
    session.run(
        compiler,
        f"/DAppVersion={version}",
        str(PROJECT_ROOT / "installer" / "eduescale.iss"),
        external=True,
    )
    installer = PROJECT_ROOT / "dist" / "installer" / f"EduEscale-Setup-{version}.exe"
    if not installer.is_file():
        session.error(f"The Windows installer was not generated at {installer}.")
    _write_sha256_sidecar(installer)


@session
def tests(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "test")
    _prepare_maplibre(session)
    _compile_resources(session)
    session.run(
        "pytest",
        "-c",
        str(PROJECT_ROOT / "pyproject.toml"),
        "tests",
        "../eduescale-downloader/tests",
        "../eduescale-contracts/tests",
        "../eduescale-mobile/tools/tests",
        "--cov=eduescale",
        "--cov=eduescale_downloader",
        "--cov=eduescale_contracts",
        "--cov-report=term-missing",
        *session.posargs,
    )


@session(default=False)
def tests_desktop(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "test")
    _prepare_maplibre(session)
    _compile_resources(session)
    _run_desktop_tests(session)


@session(default=False)
def release_desktop(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    compiler = _find_inno_compiler()
    if compiler is None:
        session.error(
            "Inno Setup 6 is required to build the Windows installer. "
            "Install it and make ISCC.exe available on PATH."
        )
    _sync_project(
        session,
        PROJECT_ROOT,
        "test",
        additional_groups=("build",),
    )
    npm = _prepare_maplibre(session)
    _compile_resources(session)
    _run_desktop_tests(session)
    _run_javascript_tests(session, npm)
    _package_windows(session, compiler)


@session(default=False)
def tests_unit(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "test")
    session.run(
        "pytest",
        "-c",
        str(PROJECT_ROOT / "pyproject.toml"),
        "tests/unit",
        "../eduescale-downloader/tests/unit",
        "../eduescale-contracts/tests",
        "--cov=eduescale",
        "--cov=eduescale_downloader",
        "--cov=eduescale_contracts",
        "--cov-report=term-missing",
        *session.posargs,
    )


@session(default=False)
def tests_integration(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "test")
    _prepare_maplibre(session)
    _compile_resources(session)
    session.run(
        "pytest",
        "-c",
        str(PROJECT_ROOT / "pyproject.toml"),
        "tests/integration",
        "../eduescale-downloader/tests/integration",
        "--cov=eduescale",
        "--cov=eduescale_downloader",
        "--cov=eduescale_contracts",
        "--cov-report=term-missing",
        *session.posargs,
    )


@session(default=False)
def validate_geo(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "test")
    _prepare_maplibre(session)
    _compile_resources(session)
    session.run(
        "pytest",
        "tests/integration/infrastructure/test_geo_commands.py",
        "tests/integration/gui/maps/test_district_map_data.py",
        *session.posargs,
    )


@session(default=False)
def benchmarks(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "test")
    session.run(
        "pytest",
        "tests/benchmarks",
        "--benchmark-enable",
        "--benchmark-columns=min,mean,max,rounds",
        *session.posargs,
    )


@session(venv_backend="none", default=False)
def js_tests(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    npm = _prepare_maplibre(session)
    _run_javascript_tests(session, npm, *session.posargs)


@session(default=False)
def tests_downloader(session: Session) -> None:
    session.chdir(DOWNLOADER_ROOT)
    _sync_project(
        session,
        DOWNLOADER_ROOT,
        "test",
        non_editable=("eduescale-downloader", "eduescale-contracts"),
    )
    session.run("pytest", "tests", *session.posargs)


@session(default=False)
def tests_contracts(session: Session) -> None:
    session.chdir(CONTRACTS_ROOT)
    _sync_project(
        session, CONTRACTS_ROOT, "test", non_editable=("eduescale-contracts",)
    )
    session.run("pytest", "tests", *session.posargs)


@session
def tests_architecture(session: Session) -> None:
    session.chdir(REPO_ROOT)
    _sync_project(session, REPO_ROOT, "test")
    session.run("pytest", "tests", *session.posargs)


def _gradle(session: Session, *tasks: str) -> None:
    wrapper = MOBILE_ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew")
    session.run(str(wrapper), *tasks, *session.posargs, external=True)


@session(venv_backend="none", default=False)
def tests_contracts_kotlin(session: Session) -> None:
    session.chdir(MOBILE_ROOT)
    _gradle(session, "-p", str(CONTRACTS_ROOT / "kotlin"), "test", "ktlintCheck")


@session(venv_backend="none", default=False)
def tests_mobile(session: Session) -> None:
    session.chdir(MOBILE_ROOT)
    _gradle(session, ":app:testCompleteDebugUnitTest", ":app:testLiteDebugUnitTest")


@session(venv_backend="none", default=False)
def build_mobile(session: Session) -> None:
    session.chdir(MOBILE_ROOT)
    _gradle(session, ":app:assembleCompleteDebug", ":app:assembleLiteDebug")


@session
def lint(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "lint")
    session.run(
        "ruff",
        "check",
        ".",
        "../eduescale-downloader",
        "../eduescale-contracts",
        str(REPO_ROOT / "noxfile.py"),
        str(REPO_ROOT / "tests"),
    )
    session.run(
        "ruff",
        "format",
        "--check",
        ".",
        "../eduescale-downloader",
        "../eduescale-contracts",
        str(REPO_ROOT / "noxfile.py"),
        str(REPO_ROOT / "tests"),
    )
    session.run(
        "mypy",
        "eduescale",
        "../eduescale-downloader/eduescale_downloader",
        "../eduescale-contracts/python/eduescale_contracts",
    )
    _lint_desktop_extras(session)


@session(default=False)
def lint_desktop(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "lint")
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", ".")
    session.run("mypy", "eduescale")
    _lint_desktop_extras(session)


@session(default=False)
def lint_downloader(session: Session) -> None:
    session.chdir(DOWNLOADER_ROOT)
    _sync_project(
        session,
        DOWNLOADER_ROOT,
        "lint",
        non_editable=("eduescale-downloader", "eduescale-contracts"),
    )
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", ".")
    session.run("mypy", "eduescale_downloader")


@session(default=False)
def lint_contracts(session: Session) -> None:
    session.chdir(CONTRACTS_ROOT)
    _sync_project(
        session, CONTRACTS_ROOT, "lint", non_editable=("eduescale-contracts",)
    )
    session.run("ruff", "check", ".")
    session.run("ruff", "format", "--check", ".")
    session.run("mypy", "python/eduescale_contracts")


def _lint_desktop_extras(session: Session) -> None:
    session.run("vulture")
    _lint_qml(session)
    _lint_javascript(session)


def _lint_qml(session: Session) -> None:
    qml_files = sorted((PROJECT_ROOT / "eduescale" / "gui" / "qml").rglob("*.qml"))
    qml_files += sorted(
        (PROJECT_ROOT / "tests" / "integration" / "gui" / "qml" / "quicktest").rglob(
            "*.qml"
        )
    )
    if not qml_files:
        session.error("No QML files found to lint.")
    resource_file = PROJECT_ROOT / "eduescale" / "gui" / "resources.qrc"
    with tempfile.TemporaryDirectory(prefix="eduescale-qmllint-") as directory:
        import_path = Path(directory)
        for resource in ElementTree.parse(resource_file).iter("file"):
            alias = resource.get("alias", "")
            if not alias.startswith("qml/EduEscale/") or not alias.endswith(
                (".qml", "/qmldir")
            ):
                continue
            destination = import_path.joinpath(*alias.split("/")[1:])
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(resource_file.parent / resource.text, destination)
        session.run(
            "pyside6-qmllint",
            "--resource",
            str(resource_file),
            "-I",
            str(import_path),
            "--max-warnings",
            "0",
            *(str(path) for path in qml_files),
        )


def _lint_javascript(session: Session) -> None:
    npm = shutil.which("npm")
    if npm is None:
        if os.environ.get("CI"):
            session.error("npm is required to lint JavaScript with ESLint.")
        session.warn("npm no está instalado; se omite el chequeo TypeScript y ESLint.")
        return
    _prepare_maplibre(session)
    session.run(npm, "run", "lint:js", external=True)


def _prepare_maplibre(session: Session) -> str:
    npm = shutil.which("npm")
    if npm is None:
        session.error("Node.js/npm is required to build the desktop map scripts.")
    session.chdir(PROJECT_ROOT)
    _ensure_javascript_dependencies(session, npm)
    session.run(npm, "run", "typecheck:maplibre", external=True)
    inputs = _maplibre_build_inputs()
    outputs = _maplibre_build_outputs()
    input_digest = _sha256_files(inputs)
    marker = PROJECT_ROOT / ".map-build" / "build-manifest.json"
    if not _maplibre_outputs_are_current(marker, input_digest, outputs):
        session.run(npm, "run", "build:maplibre", external=True)
        session.run(npm, "run", "build:geo", external=True)
        output_digests = {
            output.relative_to(PROJECT_ROOT).as_posix(): _sha256_files([output])
            for output in outputs
        }
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps(
                {"inputs": input_digest, "outputs": output_digests},
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    else:
        session.log("Reusing map scripts built from the current lockfile and sources.")
    return npm


def _compile_resources(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    session.run("python", "-m", "scripts.maintenance.compile_resources")


@session(default=False)
def format(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "lint")
    session.run(
        "ruff",
        "check",
        "--fix",
        ".",
        str(REPO_ROOT / "noxfile.py"),
        str(REPO_ROOT / "tests"),
    )
    session.run(
        "ruff", "format", ".", str(REPO_ROOT / "noxfile.py"), str(REPO_ROOT / "tests")
    )


@session(default=False)
def build(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "build")
    compiler = _find_inno_compiler()
    if compiler is None:
        session.error(
            "Inno Setup 6 is required to build the Windows installer. "
            "Install it and make ISCC.exe available on PATH."
        )

    _prepare_maplibre(session)
    _compile_resources(session)
    _package_windows(session, compiler)


@session(default=False)
def build_wheels(session: Session) -> None:
    session.chdir(REPO_ROOT)
    if len(session.posargs) > 1:
        session.error("Pass at most one output directory to build_wheels.")
    output = (
        Path(session.posargs[0]).resolve()
        if session.posargs
        else REPO_ROOT / "dist" / "python-wheels"
    )
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "build")
    _prepare_maplibre(session)
    _compile_resources(session)
    for project in (CONTRACTS_ROOT, DOWNLOADER_ROOT, PROJECT_ROOT):
        session.run(
            "uv",
            "build",
            "--project",
            str(project),
            "--wheel",
            "--out-dir",
            str(output),
            external=True,
        )


@session(default=False)
def update_maplibre(session: Session) -> None:
    session.chdir(PROJECT_ROOT)
    _sync_project(session, PROJECT_ROOT, "build")
    session.run("python", "scripts/maintenance/update_maplibre.py")
    _prepare_maplibre(session)
    _compile_resources(session)

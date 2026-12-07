import logging
import math
import os
import sqlite3
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx
from eduescale_contracts.events import (
    EVENT_MARKER,
    ProgressEvent,
    SchoolBatchEvent,
    TotalEvent,
    encode_event,
)
from eduescale_contracts.schools import SchoolFilters, SchoolRecord
from protego import Protego

from eduescale_downloader.infrastructure.escale.client import (
    API_URL,
    build_search_params,
    parse_institutions_page,
)
from eduescale_downloader.infrastructure.http_client import (
    MAX_RESPONSE_BYTES,
    EscaleHttpClient,
    RequestBudget,
    RequestFailure,
    ResponseFailure,
    RetryAfterTooLongFailure,
)
from eduescale_downloader.infrastructure.persistence.checkpoints import (
    DownloadCheckpoint,
)
from eduescale_downloader.infrastructure.persistence.snapshot_writer import (
    SchoolDataWriter,
)

LOGGER = logging.getLogger(__name__)
PAGE_SIZE = 50
PAGE_VALIDATION_RETRIES = 3
HTTP_RETRIES = 5
MAX_PAGE_REQUESTS = 6
CONCURRENT_REQUESTS = 4
DOWNLOAD_DELAY = 0.25
DOWNLOAD_TIMEOUT = 45
USER_AGENT = "eduescale/0.1 (consulta educativa; contacto: usuario local)"
RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504, 522, 524})
RECORD_FIELDS = (
    "nombre",
    "direccion",
    "localidad",
    "cp",
    "turno",
    "alumnos",
    "secciones",
    "longitud",
    "latitud",
    "distrito",
    "provincia",
    "region",
    "gestion",
    "gestion_dependencia",
    "nivel",
    "codigo_local",
)


@dataclass(frozen=True)
class PageResult:
    filter_index: int
    offset: int
    source_count: int
    records: list[dict[str, object]]
    retries: int
    validation_retries: int
    error: str | None = None


class SchoolFetcher:
    def __init__(
        self,
        output: Path,
        filters: list[SchoolFilters],
        *,
        checkpoint_dir: Path | None = None,
        checkpoint_fingerprint: str | None = None,
        client: httpx.Client | None = None,
        download_delay: float = DOWNLOAD_DELAY,
    ):
        self.output = output
        self.filters: list[SchoolFilters] = []
        seen_filters: set[tuple[tuple[str, str], ...]] = set()
        for item in filters:
            key = tuple(sorted(build_search_params(item)))
            if key not in seen_filters:
                seen_filters.add(key)
                self.filters.append(item)
        if not self.filters:
            raise ValueError("Se requiere al menos una combinación de filtros.")
        if (checkpoint_dir is None) != (checkpoint_fingerprint is None):
            raise ValueError(
                "El directorio y la huella del checkpoint son obligatorios."
            )
        self._checkpoint = (
            DownloadCheckpoint(checkpoint_dir, checkpoint_fingerprint)
            if checkpoint_dir is not None and checkpoint_fingerprint is not None
            else None
        )
        if self._checkpoint is not None:
            self._checkpoint.discard_pages()
        self._client = client
        self._robots: Protego | None = None
        self._http = EscaleHttpClient(
            retries=HTTP_RETRIES,
            retry_statuses=RETRY_STATUSES,
            user_agent=USER_AGENT,
            max_response_bytes=MAX_RESPONSE_BYTES,
            download_delay=download_delay,
        )
        self._seen_store: sqlite3.Connection | None = None
        self._seen_store_path: Path | None = None
        self.count_received = False
        self.expected_total = 0
        self.items_received = 0
        self.accepted_items_received = 0
        self.unique_items_received = 0
        self.pages_received = 0
        self.pages_retried = 0
        self.resumed_pages = 0
        self.failed_pages: dict[tuple[int, int], str] = {}
        self.started_monotonic = time.monotonic()

    def run(self) -> None:
        client = self._client or httpx.Client(
            timeout=DOWNLOAD_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
            limits=httpx.Limits(max_connections=CONCURRENT_REQUESTS),
        )
        writer = SchoolDataWriter(self)
        writer_open = False
        try:
            self._check_robots(client)
            with ThreadPoolExecutor(max_workers=CONCURRENT_REQUESTS) as executor:
                counts = list(
                    executor.map(lambda item: self._count(client, item), self.filters)
                )
                self.expected_total = sum(counts)
                self.count_received = True
                if self._checkpoint is not None and self._checkpoint.set_filter_totals(
                    counts
                ):
                    LOGGER.warning(
                        "El total de resultados de ESCALE cambió; "
                        "se reiniciará la descarga desde cero."
                    )
                LOGGER.info(
                    "%s%s",
                    EVENT_MARKER,
                    encode_event(TotalEvent(total=self.expected_total)),
                )
                writer.open()
                writer_open = True
                pages = (
                    (index, offset, total)
                    for index, total in enumerate(counts)
                    for offset in range(0, total, PAGE_SIZE)
                )
                pending: set[Future[PageResult]] = set()

                def submit_page() -> bool:
                    try:
                        index, offset, total = next(pages)
                    except StopIteration:
                        return False
                    pending.add(
                        executor.submit(self._page, client, index, offset, total)
                    )
                    return True

                for _ in range(CONCURRENT_REQUESTS):
                    if not submit_page():
                        break
                while pending:
                    completed, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for future in completed:
                        result = future.result()
                        self._accept_page(result, writer)
                        submit_page()
            writer.finish()
            writer_open = False
        finally:
            if writer_open:
                writer.abort()
            if self._checkpoint is not None and self.failed_pages:
                self._checkpoint.record_failures(
                    [
                        f"filtro {index + 1}, offset {offset}: {failure}"
                        for (index, offset), failure in sorted(
                            self.failed_pages.items()
                        )
                    ]
                )
            self._close_seen_store()
            if self._client is None:
                client.close()

    def _check_robots(self, client: httpx.Client) -> None:
        parts = urlsplit(API_URL)
        url = f"{parts.scheme}://{parts.netloc}/robots.txt"
        try:
            response, _ = self._request(client, url)
        except ResponseFailure:
            raise
        except RequestFailure as error:
            LOGGER.warning("No se pudo consultar robots.txt: %s", error)
            return
        if response.status_code in {401, 403}:
            raise RuntimeError("robots.txt no permite consultar ESCALE.")
        if response.status_code >= 400:
            LOGGER.info("robots.txt no disponible (HTTP %d).", response.status_code)
            return
        self._robots = Protego.parse(response.text)
        if not self._robots.can_fetch(f"{API_URL}/instituciones", USER_AGENT):
            raise RuntimeError("robots.txt no permite consultar ESCALE.")

    def _request(
        self,
        client: httpx.Client,
        url: str,
        params: list[tuple[str, str]] | None = None,
        *,
        budget: RequestBudget | None = None,
    ) -> tuple[httpx.Response, int]:
        if self._robots is not None and not self._robots.can_fetch(url, USER_AGENT):
            raise RequestFailure(f"robots.txt no permite consultar {url}.", 0)
        return self._http.get(client, url, params, budget=budget)

    def _count(self, client: httpx.Client, filters: SchoolFilters) -> int:
        response, _ = self._request(
            client, f"{API_URL}/instituciones/cuenta", build_search_params(filters)
        )
        if response.status_code != 200:
            raise RuntimeError(
                f"ESCALE respondió con HTTP {response.status_code} al contar resultados."
            )
        try:
            total = int(response.text.strip())
        except ValueError as error:
            raise ValueError(
                "ESCALE devolvió una cantidad de resultados no válida."
            ) from error
        if total < 0:
            raise ValueError("ESCALE devolvió una cantidad de resultados no válida.")
        return total

    def _page(
        self, client: httpx.Client, index: int, offset: int, total: int
    ) -> PageResult:
        retries = 0
        budget = RequestBudget(MAX_PAGE_REQUESTS)
        for validation_attempt in range(PAGE_VALIDATION_RETRIES + 1):
            try:
                response, request_retries = self._request(
                    client,
                    f"{API_URL}/instituciones",
                    build_search_params(self.filters[index], offset),
                    budget=budget,
                )
            except RetryAfterTooLongFailure:
                raise
            except RequestFailure as error:
                return PageResult(
                    index,
                    offset,
                    0,
                    [],
                    retries + error.retries,
                    validation_attempt,
                    str(error),
                )
            retries += request_retries
            if response.status_code != 200:
                return PageResult(
                    index,
                    offset,
                    0,
                    [],
                    retries,
                    validation_attempt,
                    f"ESCALE respondió con HTTP {response.status_code}.",
                )
            try:
                source_count, records = parse_institutions_page(response.content)
                expected = min(PAGE_SIZE, total - offset)
                if source_count != expected:
                    raise ValueError(
                        f"ESCALE entregó {source_count} registros; se esperaban {expected}."
                    )
            except (ElementTree.ParseError, ValueError) as error:
                reason = f"Página no válida: {error}"
                if (
                    validation_attempt == PAGE_VALIDATION_RETRIES
                    or not budget.remaining
                ):
                    return PageResult(
                        index, offset, 0, [], retries, validation_attempt, reason
                    )
                retries += 1
                LOGGER.warning("Reintentando página offset=%d: %s", offset, reason)
                continue
            return PageResult(
                index, offset, source_count, records, retries, validation_attempt
            )
        raise RuntimeError("No se pudo validar la página de ESCALE.")

    def _accept_page(self, page: PageResult, writer: SchoolDataWriter) -> None:
        self.pages_retried += page.retries
        if self._checkpoint is not None:
            for _ in range(page.validation_retries):
                self._checkpoint.record_retry()
        if page.error is not None:
            self.failed_pages[(page.filter_index, page.offset)] = page.error
            LOGGER.error(
                "Falló la página offset=%d del filtro %d: %s",
                page.offset,
                page.filter_index + 1,
                page.error,
            )
        else:
            self.pages_received += 1
            self.items_received += page.source_count
            self.accepted_items_received += len(page.records)
            unique = []
            for record in page.records:
                if not self._is_new_record(record):
                    continue
                self.unique_items_received += 1
                writer.append(record)
                unique.append(record)
            if unique:
                batch: list[SchoolRecord] = []
                batch_size = 0
                for item in unique:
                    school = SchoolRecord.model_validate(item)
                    size = len(school.model_dump_json().encode("utf-8"))
                    if batch and batch_size + size > 1024 * 1024:
                        LOGGER.info(
                            "%s%s",
                            EVENT_MARKER,
                            encode_event(SchoolBatchEvent(schools=batch)),
                        )
                        batch = []
                        batch_size = 0
                    batch.append(school)
                    batch_size += size
                if batch:
                    LOGGER.info(
                        "%s%s",
                        EVENT_MARKER,
                        encode_event(SchoolBatchEvent(schools=batch)),
                    )
        event = ProgressEvent(
            received=self.items_received,
            total=self.expected_total,
            accepted=self.accepted_items_received,
            unique=self.unique_items_received,
            pages=self.pages_received,
            resumed=self.resumed_pages,
            retried=self.pages_retried,
            failed=len(self.failed_pages),
        )
        LOGGER.info("%s%s", EVENT_MARKER, encode_event(event))

    def _is_new_record(self, record: dict[str, object]) -> bool:
        values = []
        for field in RECORD_FIELDS:
            value = record[field]
            if isinstance(value, float):
                if not math.isfinite(value):
                    raise ValueError("Los campos numéricos deben ser finitos.")
                value = 0.0 if value == 0.0 else value
            values.append(value)
        if self._seen_store is None:
            descriptor, path = tempfile.mkstemp(
                prefix=".eduescale-dedupe-", suffix=".sqlite3", dir=self.output.parent
            )
            os.close(descriptor)
            self._seen_store_path = Path(path)
            self._seen_store = sqlite3.connect(path)
            self._seen_store.execute("PRAGMA journal_mode=OFF")
            self._seen_store.execute("PRAGMA synchronous=OFF")
            self._seen_store.execute("PRAGMA cache_size=-4096")
            self._seen_store.execute(
                "CREATE TABLE seen_records (record_key TEXT PRIMARY KEY) WITHOUT ROWID"
            )
        cursor = self._seen_store.execute(
            "INSERT OR IGNORE INTO seen_records (record_key) VALUES (?)",
            (repr(tuple(values)),),
        )
        return cursor.rowcount == 1

    def _close_seen_store(self) -> None:
        try:
            if self._seen_store is not None:
                self._seen_store.close()
                self._seen_store = None
        finally:
            if self._seen_store_path is not None:
                self._seen_store_path.unlink(missing_ok=True)
                self._seen_store_path = None

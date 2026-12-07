import gzip
import logging
import threading
import time
import zlib
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO

import httpx
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    retry_if_result,
    stop_after_attempt,
    stop_any,
)
from tenacity.stop import stop_base

from eduescale_downloader.infrastructure.http_retry import (
    RetryAfterTooLong,
    retry_after_seconds,
)

LOGGER = logging.getLogger(__name__)
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_RETRY_AFTER_SECONDS = 30.0
RETRY_AFTER_STOP_MESSAGE = (
    "ESCALE solicitó esperar más de "
    f"{MAX_RETRY_AFTER_SECONDS:g} segundos; se detuvo la descarga."
)


class RequestFailure(Exception):
    def __init__(self, message: str, retries: int):
        super().__init__(message)
        self.retries = retries


class ResponseFailure(RequestFailure):
    pass


class ResponseTooLargeFailure(ResponseFailure):
    pass


class RetryAfterTooLongFailure(ResponseFailure):
    pass


class ResponseTooLargeError(ValueError):
    def __init__(self, limit: int):
        super().__init__(f"La respuesta de ESCALE supera el límite de {limit} bytes.")


@dataclass
class RequestBudget:
    remaining: int

    def consume(self) -> None:
        if self.remaining <= 0:
            raise ResponseFailure("Se agotó el límite de solicitudes de la página.", 0)
        self.remaining -= 1


@dataclass(frozen=True)
class _StopWhenBudgetExhausted(stop_base):
    budget: RequestBudget | None

    def __call__(self, retry_state: RetryCallState) -> bool:
        return self.budget is not None and self.budget.remaining == 0


def read_bounded(chunks: Iterable[bytes], limit: int) -> bytes:
    body = bytearray()
    for chunk in chunks:
        if len(chunk) > limit - len(body):
            raise ResponseTooLargeError(limit)
        body.extend(chunk)
    return bytes(body)


def _log_retry(state: RetryCallState) -> None:
    outcome = state.outcome
    if outcome is None:
        raise RuntimeError("No hay resultado de la solicitud para reintentar.")
    if outcome.failed:
        LOGGER.warning("Reintentando solicitud de ESCALE: %s", outcome.exception())
    else:
        LOGGER.warning(
            "Reintentando solicitud de ESCALE: HTTP %d", outcome.result().status_code
        )


def _last_retry_result(state: RetryCallState) -> httpx.Response:
    if state.outcome is None:
        raise RuntimeError("No hay resultado de la solicitud de ESCALE.")
    return state.outcome.result()


class EscaleHttpClient:
    def __init__(
        self,
        *,
        retries: int,
        retry_statuses: frozenset[int],
        user_agent: str,
        max_response_bytes: int,
        download_delay: float = 0,
        first_retry_immediate: bool = False,
    ):
        self._retries = retries
        self._retry_statuses = retry_statuses
        self._user_agent = user_agent
        self._max_response_bytes = max_response_bytes
        self._download_delay = download_delay
        self._first_retry_immediate = first_retry_immediate
        self._rate_lock = threading.Lock()
        self._next_request = 0.0
        self._stopped = threading.Event()

    def _retry_wait(self, state: RetryCallState) -> float:
        delay = min(0.5 * (2 ** (state.attempt_number - 1)), 8.0)
        if self._first_retry_immediate and state.attempt_number == 1:
            delay = 0.0
        outcome = state.outcome
        if outcome is not None and not outcome.failed:
            response = outcome.result()
            try:
                server_delay = retry_after_seconds(
                    response.headers.get("Retry-After", ""), MAX_RETRY_AFTER_SECONDS
                )
            except RetryAfterTooLong as error:
                self._stopped.set()
                raise RetryAfterTooLongFailure(RETRY_AFTER_STOP_MESSAGE, 0) from error
            except ValueError:
                LOGGER.warning("Cabecera Retry-After no válida de ESCALE.")
            else:
                if server_delay is not None:
                    delay = max(delay, server_delay)
        return delay

    def _sleep_retry(self, delay: float) -> None:
        if self._stopped.wait(delay):
            raise RetryAfterTooLongFailure(RETRY_AFTER_STOP_MESSAGE, 0)

    def get(
        self,
        client: httpx.Client,
        url: str,
        params: list[tuple[str, str]] | dict[str, str] | None = None,
        *,
        budget: RequestBudget | None = None,
    ) -> tuple[httpx.Response, int]:
        retry = Retrying(
            stop=stop_any(
                stop_after_attempt(self._retries + 1),
                _StopWhenBudgetExhausted(budget),
            ),
            retry=retry_if_exception_type(httpx.TransportError)
            | retry_if_result(
                lambda response: response.status_code in self._retry_statuses
            ),
            wait=self._retry_wait,
            before_sleep=_log_retry,
            retry_error_callback=_last_retry_result,
            sleep=self._sleep_retry,
        )
        try:
            response = retry(self._get_response, client, url, params, budget)
        except httpx.TransportError as error:
            raise RequestFailure(
                str(error), retry.statistics["attempt_number"] - 1
            ) from error
        except ResponseFailure as error:
            error.retries = retry.statistics["attempt_number"] - 1
            raise
        return response, retry.statistics["attempt_number"] - 1

    def _response_too_large(self) -> ResponseTooLargeFailure:
        return ResponseTooLargeFailure(
            f"La respuesta de ESCALE supera el límite de "
            f"{self._max_response_bytes} bytes.",
            0,
        )

    def _decode_response(self, body: bytes, encoding: str) -> bytes:
        limit = self._max_response_bytes
        if encoding in {"", "identity"}:
            return body
        if encoding == "gzip":
            try:
                with gzip.GzipFile(fileobj=BytesIO(body)) as stream:
                    decoded = stream.read(limit + 1)
            except (OSError, EOFError, zlib.error) as error:
                raise ResponseFailure(
                    "Respuesta gzip no válida de ESCALE.", 0
                ) from error
        elif encoding == "deflate":
            for window_bits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
                try:
                    decoder = zlib.decompressobj(window_bits)
                    decoded = decoder.decompress(body, limit + 1)
                except zlib.error:
                    continue
                if len(decoded) > limit or decoder.unconsumed_tail:
                    raise self._response_too_large()
                if not decoder.eof:
                    raise ResponseFailure("Respuesta deflate incompleta de ESCALE.", 0)
                break
            else:
                raise ResponseFailure("Respuesta deflate no válida de ESCALE.", 0)
        else:
            raise ResponseFailure(
                f"Compresión no admitida en la respuesta de ESCALE: {encoding}.", 0
            )
        if len(decoded) > limit:
            raise self._response_too_large()
        return decoded

    def _get_response(
        self,
        client: httpx.Client,
        url: str,
        params: list[tuple[str, str]] | dict[str, str] | None,
        budget: RequestBudget | None,
    ) -> httpx.Response:
        current_url = httpx.URL(url)
        for redirect in range(client.max_redirects + 1):
            with self._rate_lock:
                if self._stopped.is_set():
                    raise RetryAfterTooLongFailure(RETRY_AFTER_STOP_MESSAGE, 0)
                delay = self._next_request - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                if self._stopped.is_set():
                    raise RetryAfterTooLongFailure(RETRY_AFTER_STOP_MESSAGE, 0)
                if budget is not None:
                    budget.consume()
                self._next_request = time.monotonic() + self._download_delay
            query = tuple(params.items()) if isinstance(params, dict) else params
            with client.stream(
                "GET",
                current_url,
                params=httpx.QueryParams(tuple(query)) if query is not None else None,
                headers={
                    "User-Agent": self._user_agent,
                    "Accept-Encoding": "gzip, deflate",
                },
                follow_redirects=False,
            ) as response:
                if response.has_redirect_location:
                    if redirect == client.max_redirects:
                        raise ResponseFailure("Demasiadas redirecciones de ESCALE.", 0)
                    destination = response.url.join(response.headers["Location"])
                    if (
                        destination.scheme != response.url.scheme
                        or destination.raw_host != response.url.raw_host
                        or destination.port != response.url.port
                        or destination.username
                        or destination.password
                    ):
                        raise ResponseFailure(
                            "Redirección no permitida: otro origen o credenciales.", 0
                        )
                    current_url = destination
                    params = None
                    continue
                if response.status_code >= 400:
                    return httpx.Response(
                        response.status_code,
                        headers=response.headers,
                        request=response.request,
                    )
                encoding = response.headers.get("Content-Encoding", "").strip().lower()
                length = response.headers.get("Content-Length", "")
                if length.isascii() and length.isdigit():
                    try:
                        if int(length) > self._max_response_bytes:
                            raise self._response_too_large()
                    except ValueError as error:
                        raise ResponseFailure(
                            "Tamaño de respuesta no válido de ESCALE.", 0
                        ) from error
                already_decoded = response.is_stream_consumed
                chunks = (
                    response.iter_bytes()
                    if already_decoded or encoding in {"", "identity"}
                    else response.iter_raw()
                )
                try:
                    content = read_bounded(chunks, self._max_response_bytes)
                except ResponseTooLargeError as error:
                    raise self._response_too_large() from error
                if not already_decoded:
                    content = self._decode_response(content, encoding)
                headers = httpx.Headers(response.headers)
                headers.pop("Content-Encoding", None)
                headers["Content-Length"] = str(len(content))
                return httpx.Response(
                    response.status_code,
                    headers=headers,
                    content=content,
                    request=response.request,
                )
        raise RuntimeError("No se pudo completar la solicitud de ESCALE.")

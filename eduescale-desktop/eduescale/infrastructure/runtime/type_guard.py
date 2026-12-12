"""Runtime type validation for data that crosses untrusted boundaries."""

import warnings
from collections.abc import Callable
from typing import Any, TypeVar

from typeguard import InstrumentationWarning, TypeCheckError, check_type
from typeguard import typechecked as _typechecked

T = TypeVar("T", bound=Callable[..., Any] | type)


def conforms(value: object, expected_type: Any) -> bool:
    try:
        check_type(value, expected_type)
    except TypeCheckError:
        return False
    return True


def typechecked(target: T) -> T:
    """Validate annotated arguments and returns at call time.

    Typeguard needs the function source; packaged builds without it keep the
    function unchanged instead of warning on every import.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", InstrumentationWarning)
        return _typechecked(target)

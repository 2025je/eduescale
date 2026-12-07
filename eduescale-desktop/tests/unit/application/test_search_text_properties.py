import string
import unicodedata

from hypothesis import given
from hypothesis import strategies as st

from eduescale.domain.search_text import normalize_search_text


@given(
    st.text(
        alphabet=string.ascii_letters + "áéíóúÁÉÍÓÚñÑ \t\n",
        max_size=100,
    )
)
def test_search_normalization_is_idempotent_and_unicode_form_independent(text):
    normalized = normalize_search_text(text)
    assert normalize_search_text(normalized) == normalized
    assert normalize_search_text(unicodedata.normalize("NFD", text)) == normalized
    assert normalize_search_text(text.upper()) == normalized


@given(st.text(alphabet=string.ascii_letters, min_size=1, max_size=40))
def test_search_normalization_preserves_spanish_n_tilde(text):
    assert normalize_search_text(f"  {text}  NIÑO  ") == (f"{text.lower()} niño")

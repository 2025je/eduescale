import hashlib
import zlib

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from eduescale_contracts.eduescale.encryption import HEADER, MAGIC, encrypt_file
from eduescale_contracts.eduescale.schools import school_record


def test_school_record_keeps_contract_fields_and_optional_management():
    item = {"nombre": "Colegio", "longitud": -73.2, "ignorado": 1}

    record = school_record("Loreto", "Maynas", "Iquitos", item)

    assert record["departamento"] == "Loreto"
    assert record["nombre"] == "Colegio"
    assert record["direccion"] is None
    assert "ignorado" not in record
    assert "gestion_dependencia" not in record
    item["gestion_dependencia"] = "A4"
    assert school_record("L", "M", "I", item)["gestion_dependencia"] == "A4"


def test_encrypted_envelope_can_be_decoded(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "schools.eduescale"
    source.write_bytes(b'{"formato":"eduescale","version":1,"colegios":[]}')

    encrypt_file(source, output, "contraseña segura")

    data = output.read_bytes()
    header = data[: HEADER.size]
    magic, version, iterations, salt, nonce = HEADER.unpack(header)
    assert (magic, version) == (MAGIC, 1)
    key = hashlib.pbkdf2_hmac(
        "sha256", "contraseña segura".encode(), salt, iterations, dklen=32
    )
    plaintext = AESGCM(key).decrypt(nonce, data[HEADER.size :], header)
    assert zlib.decompress(plaintext) == source.read_bytes()


def test_encryption_rejects_short_password_without_creating_output(tmp_path):
    source = tmp_path / "source.json"
    output = tmp_path / "schools.eduescale"
    source.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="al menos"):
        encrypt_file(source, output, "short")

    assert not output.exists()

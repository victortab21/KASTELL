import pytest

from kastell.privacy import pseudonymize


def test_same_input_same_id():
    assert pseudonymize("192.168.1.20", "k1") == pseudonymize("192.168.1.20", "k1")


def test_different_key_different_id():
    assert pseudonymize("192.168.1.20", "k1") != pseudonymize("192.168.1.20", "k2")


def test_raw_identifier_is_not_in_output():
    pid = pseudonymize("192.168.1.20", "k1")
    assert pid.startswith("dev-")
    assert "192.168" not in pid


def test_empty_key_is_rejected():
    with pytest.raises(ValueError):
        pseudonymize("192.168.1.20", "")

import pytest

from deepmine import store, worker


@pytest.fixture(autouse=True)
def temp(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(store, "URL", None)
    monkeypatch.setattr(store, "FIRESTORE_PROJECT", None)
    monkeypatch.setenv("DM_ADMIN_CODE", "secret-code")

import pytest

from deepmine import store, worker


@pytest.fixture(autouse=True)
def temp(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "ROOT", tmp_path)
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(store, "URL", None)
    monkeypatch.setattr(store, "FIRESTORE_PROJECT", None)
    monkeypatch.setenv("DM_ADMIN_CODE", "secret-code")
    for variable in [
        "DM_BUCKET",
        "DM_BATCH_PROFILES",
        "DM_WORKER_IMAGE",
        "DM_SPECTATORS",
        "DM_GPU",
        "DM_LOBBY_IP",
        "DM_ARENA_IP",
        "DM_LOBBY_NAMES",
        "DM_LOBBY_SUB",
    ]:
        monkeypatch.delenv(variable, raising=False)

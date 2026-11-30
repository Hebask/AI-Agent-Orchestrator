from concurrent.futures import ThreadPoolExecutor
from os import environ
from uuid import uuid4

import pytest

from app.repositories.local_json_store import LocalJsonStore
from app.repositories.mongo_store import MongoStore


def test_local_store_coordinates_parallel_run_and_chat_writes(tmp_path):
    store = LocalJsonStore(str(tmp_path))

    def write(index: int) -> None:
        run_id = store.create_run("fixture-user", f"question {index}")
        store.append_run_step(run_id, "intent", {"index": index})
        store.finalize_run(run_id, f"reply {index}", ["intent"], 0.5)
        store.append_chat("fixture-user", "user", f"question {index}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write, range(20)))

    runs = store.list_runs("fixture-user", limit=30)
    assert len(runs) == 20
    assert all(run["status"] == "completed" and len(run["steps"]) == 1 for run in runs)
    assert len(store.get_recent_chats("fixture-user", limit=30)) == 20


@pytest.mark.mongo
def test_mongo_store_retrieval_and_failure_record():
    uri = environ.get("TEST_MONGO_URI")
    if not uri:
        pytest.skip("set TEST_MONGO_URI to a disposable local MongoDB instance")
    database = f"orchestrator_test_{uuid4().hex}"
    store = MongoStore(uri, database)
    try:
        user = "fixture-user"
        file_id = store.create_file(user, "example.pdf", "application/pdf")
        store.add_chunk(user, file_id, "example.pdf", 0, "The greenhouse is open.")
        hits = store.search(user, "greenhouse")
        assert len(hits) == 1 and hits[0]["file_id"] == file_id
        assert store.search("other-user", "greenhouse") == []
        store.delete_file(user, file_id)
        assert store.search(user, "greenhouse") == []

        run_id = store.create_run(user, "question")
        store.append_run_step(run_id, "intent", {"route": "question"})
        store.fail_run(run_id, ["intent"], "model_timeout")
        run = store.get_run(run_id)
        assert run is not None and run["status"] == "failed"
        assert run["error_code"] == "model_timeout"
        assert store.list_runs("other-user") == []
    finally:
        store.client.drop_database(database)
        store.client.close()

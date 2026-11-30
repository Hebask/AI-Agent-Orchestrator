from __future__ import annotations

from threading import Lock

from app.core.config import settings
from app.repositories.base import Store

_store: Store | None = None
_store_lock = Lock()


def get_store() -> Store:
    global _store

    with _store_lock:
        if _store is not None:
            return _store

        if settings.mongo_uri:
            from pymongo.errors import PyMongoError

            from app.repositories.mongo_store import MongoStore

            try:
                _store = MongoStore(settings.mongo_uri.get_secret_value(), settings.mongo_db)
            except PyMongoError:
                raise RuntimeError("MongoDB storage could not be initialized.") from None
        elif settings.require_mongo:
            raise RuntimeError("MongoDB is required but MONGO_URI is not set.")
        else:
            from app.repositories.local_json_store import LocalJsonStore

            _store = LocalJsonStore(settings.storage_dir)

        return _store

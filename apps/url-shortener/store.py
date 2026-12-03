"""Storage backends for the URL shortener: Apache Pegasus or in-memory."""

import asyncio
import json
import secrets
import threading
import time
from abc import ABC, abstractmethod

from twisted.internet import reactor
from twisted.python.failure import Failure

from pypegasus.pgclient import Pegasus
from pypegasus.base.ttypes import error_types

HASH_KEY = "shortener"
ERR_OK = error_types.ERR_OK.value
ERR_NOT_FOUND = error_types.ERR_OBJECT_NOT_FOUND.value

_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

_reactor_thread = None


def start_reactor():
    global _reactor_thread
    if _reactor_thread and _reactor_thread.is_alive():
        return
    _reactor_thread = threading.Thread(
        target=reactor.run,
        kwargs={"installSignalHandlers": False},
        daemon=True,
    )
    _reactor_thread.start()


def deferred_to_future(deferred):
    loop = asyncio.get_running_loop()
    future = loop.create_future()

    def _deliver(result):
        def _apply():
            if future.done():
                return
            if isinstance(result, Failure):
                future.set_exception(result.value)
            else:
                future.set_result(result)

        loop.call_soon_threadsafe(_apply)

    deferred.addBoth(_deliver)
    return future


class BaseStore(ABC):
    @abstractmethod
    async def connect(self):
        ...

    @abstractmethod
    async def close(self):
        ...

    @abstractmethod
    async def put(self, code, record):
        ...

    @abstractmethod
    async def get(self, code):
        ...

    @abstractmethod
    async def update(self, code, record):
        ...


class MemoryStore(BaseStore):
    def __init__(self):
        self._data = {}

    async def connect(self):
        return True

    async def close(self):
        pass

    async def put(self, code, record):
        self._data[code] = json.loads(json.dumps(record))
        return True

    async def get(self, code):
        record = self._data.get(code)
        return json.loads(json.dumps(record)) if record else None

    async def update(self, code, record):
        if code not in self._data:
            return False
        self._data[code] = json.loads(json.dumps(record))
        return True


class PegasusStore(BaseStore):
    def __init__(self, meta_list, table):
        self._meta_list = meta_list
        self._table = table
        self._client = None

    async def connect(self):
        start_reactor()
        self._client = Pegasus(self._meta_list, self._table)
        ok = await deferred_to_future(self._client.init())
        if not ok:
            raise ConnectionError(
                f"Cannot connect to Pegasus cluster {self._meta_list}, table {self._table}"
            )
        return ok

    async def close(self):
        self._client = None

    async def put(self, code, record):
        code, _ = await deferred_to_future(
            self._client.set(HASH_KEY, code, json.dumps(record).encode())
        )
        return code == ERR_OK

    async def get(self, code):
        code, value = await deferred_to_future(self._client.get(HASH_KEY, code))
        if code != ERR_OK or not value:
            return None
        return json.loads(value)

    async def update(self, code, record):
        return await self.put(code, record)


def new_code(length=7):
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def new_record(url):
    return {"url": url, "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "clicks": 0}

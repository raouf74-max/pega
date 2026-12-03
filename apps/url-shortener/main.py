"""URL shortener REST API backed by Apache Pegasus."""

import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel

from pypegasus.base.ttypes import error_types

from store import (
    HASH_KEY,
    BaseStore,
    MemoryStore,
    PegasusStore,
    deferred_to_future,
    new_code,
    new_record,
)

ERR_OK = error_types.ERR_OK.value

app = FastAPI(title="Pegasus URL Shortener", version="1.0.0")
store: BaseStore = MemoryStore()


class LinkCreate(BaseModel):
    url: str


@app.on_event("startup")
async def startup():
    global store
    meta_list_env = os.environ.get("PEGASUS_META_LIST", "").strip()
    table = os.environ.get("PEGASUS_TABLE", "shortener").strip()
    if meta_list_env:
        meta_list = [m.strip() for m in meta_list_env.split(",") if m.strip()]
        store = PegasusStore(meta_list, table)
    await store.connect()


@app.on_event("shutdown")
async def shutdown():
    await store.close()


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", "index.html"))


@app.get("/health")
async def health():
    backend = "pegasus" if isinstance(store, PegasusStore) else "memory"
    return {"status": "ok", "backend": backend}


@app.post("/api/links", status_code=201)
async def create_link(body: LinkCreate):
    url = body.url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(status_code=422, detail="url must start with http:// or https://")
    record = new_record(url)
    code = new_code()
    while not await store.put(code, record):
        code = new_code()
    return {"code": code, "url": url, "created_at": record["created_at"]}


@app.get("/api/links/{code}")
async def link_stats(code: str):
    record = await store.get(code)
    if record is None:
        raise HTTPException(status_code=404, detail="link not found")
    return {"code": code, **record}


@app.delete("/api/links/{code}")
async def delete_link(code: str):
    if isinstance(store, PegasusStore):
        code, _ = await deferred_to_future(store._client.remove(HASH_KEY, code))
        if code != ERR_OK:
            raise HTTPException(status_code=404, detail="link not found")
    else:
        if await store.get(code) is None:
            raise HTTPException(status_code=404, detail="link not found")
        await store.update(code, {})
    return {"deleted": True}


@app.get("/{code}", response_class=RedirectResponse)
async def redirect_link(code: str):
    record = await store.get(code)
    if record is None:
        raise HTTPException(status_code=404, detail="link not found")
    record["clicks"] += 1
    await store.update(code, record)
    return RedirectResponse(url=record["url"], status_code=307)

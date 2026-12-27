"""Documents, in Cosmos DB or in memory. Both refuse a write when someone else changed the document first.

That refusal is what lets several agents share the work: they all may try, and one of them wins.
"""
import asyncio
import copy
import secrets
from collections.abc import Callable
from typing import Any, NamedTuple

# Container: the field it is partitioned by. infra/main.bicep creates them.
CONTAINERS = {"items": "id", "releases": "itemId", "hops": "stream"}


class Conflict(Exception):
    """It exists already, or it changed since it was read."""


class Unavailable(Exception):
    """The database can't be reached, or is too busy."""


class Query(NamedTuple):
    kind: str
    where: str
    order: str
    test: Callable[[dict, dict], bool]


# Each query twice: for Cosmos DB, and for memory. Keep the two the same.
QUERIES = {
    "due": Query("items", "c.next = @step and c.claimUntil < @now", "rank", lambda d, p: d.get("next") == p["step"] and d["claimUntil"] < p["now"]),
    "same": Query("items", "c.contentHash = @hash and c.arrival < @arrival and c.arrival > @since", "arrival",
                  lambda d, p: d["contentHash"] == p["hash"] and p["since"] < d["arrival"] < p["arrival"]),
    "unfinished": Query("items", "c.next != null and c.arrival <= @tick", "arrival", lambda d, p: d.get("next") is not None and d["arrival"] <= p["tick"]),
    "hops": Query("hops", "c.type = 'hop' and c.seq > @seq", "seq", lambda d, p: d["type"] == "hop" and d["seq"] > p["seq"]),
    "cases": Query("hops", "c.type = 'case'", "number", lambda d, p: d["type"] == "case"),
    "subjects": Query("hops", "c.type = 'subject'", "number", lambda d, p: d["type"] == "subject"),
    "reviews": Query("items", "(c.review.state = 'open' or c.review.state = 'trying') and c.arrival > @since", "rank",
                     lambda d, p: (d.get("review") or {}).get("state") in ("open", "trying") and d["arrival"] > p["since"]),
    "alerts": Query("items", "(c.route.alert = true or c.steps.intake.danger = true) and not is_defined(c.alertSeen) and c.arrival > @since", "arrival",
                    lambda d, p: bool((d.get("route") or {}).get("alert") or (d["steps"].get("intake") or {}).get("danger")) and "alertSeen" not in d and d["arrival"] > p["since"]),
    "lessons": Query("releases", "c.type = 'lesson'", "rank", lambda d, p: d["type"] == "lesson"),
    "told": Query("releases", "c.type = 'release'", "createdAt", lambda d, p: d["type"] == "release"),
    "waiting": Query("releases", "c.type = 'release' and c.status = 'waiting'", "rank", lambda d, p: d["type"] == "release" and d["status"] == "waiting"),
}


# What a wipe deletes. The counter stays, so that no message number is used twice, and so does today's count of what the models were asked.
WIPE = {
    "items": Query("items", "c.arrival <= @tick", "id", lambda d, p: d["arrival"] <= p["tick"]),
    "releases": Query("releases", "not is_defined(c.createdAt) or c.createdAt <= @at", "id", lambda d, p: d.get("createdAt", "") <= p["at"]),
    "messages": Query("hops", "c.type = 'hop' and c.seq <= @seq", "id", lambda d, p: d["type"] == "hop" and d["seq"] <= p["seq"]),
    "people": Query("hops", "c.stream = 'people' and c.type != 'case' and c.type != 'seeded'", "id", lambda d, p: d["stream"] == "people" and d["type"] not in ("case", "seeded")),
}


class Shelf:
    """Recordings, in memory. A path starts with the moment it was made, so that a wipe knows which ones are older."""

    def __init__(self):
        self.files: dict[str, bytes] = {}

    async def put(self, path: str, data: bytes, mime: str) -> None:
        self.files[path] = data

    async def get(self, path: str) -> bytes | None:
        return self.files.get(path)

    async def wipe(self, tick: int) -> int:
        old = [p for p in self.files if _made(p) <= tick]
        for p in old:
            del self.files[p]
        return len(old)


def _made(path: str) -> int:
    return int(path.partition("/")[0])


class Blobs:
    """Recordings, in a private container of Azure Blob Storage. Only the API and the transcriber can open them."""

    def __init__(self, url: str):
        self.url = url

    async def open(self, who) -> None:
        from azure.storage.blob.aio import ContainerClient
        self.box = ContainerClient.from_container_url(self.url, credential=who)

    async def close(self) -> None:
        await self.box.close()

    async def _try(self, work):
        from azure.core.exceptions import AzureError, ResourceNotFoundError
        try:
            return await work
        except ResourceNotFoundError as e:
            if e.error_code == "BlobNotFound":
                return None
            raise Unavailable(f"recordings: {e.error_code}") from None
        except AzureError as e:
            raise Unavailable(f"recordings: {type(e).__name__}") from None

    async def put(self, path: str, data: bytes, mime: str) -> None:
        from azure.storage.blob import ContentSettings
        await self._try(self.box.upload_blob(path, data, content_settings=ContentSettings(content_type=mime)))

    async def get(self, path: str) -> bytes | None:
        async def read():
            return await (await self.box.download_blob(path)).readall()
        return await self._try(read())

    async def wipe(self, tick: int) -> int:
        async def names():
            return [b.name async for b in self.box.list_blobs()]
        old = [n for n in await self._try(names()) or [] if _made(n) <= tick]
        for n in old:
            await self._try(self.box.delete_blob(n))
        return len(old)


class Memory:
    """For tests and for trying things out on one machine. Forgets everything when it stops."""

    def __init__(self):
        self.docs: dict[str, dict[str, dict]] = {k: {} for k in CONTAINERS}
        self.version = 0
        self.hop_lock, self.budget_lock = asyncio.Lock(), asyncio.Lock()
        self.audio = Shelf()

    async def open(self) -> None: ...
    async def close(self) -> None: ...
    async def ping(self) -> None: ...

    async def get(self, kind: str, id: str, partition: str) -> dict | None:
        await asyncio.sleep(0)  # others may run here, as they can with a real database
        d = self.docs[kind].get(id)
        return copy.deepcopy(d) if d and d[CONTAINERS[kind]] == partition else None

    async def write(self, kind: str, partition: str, create: list[dict] = (), replace: list[dict] = ()) -> None:
        """All of it, or none."""
        await asyncio.sleep(0)
        have = self.docs[kind]
        if any(d["id"] in have for d in create) or any(have.get(d["id"], {}).get("_etag") != d["_etag"] for d in replace):
            raise Conflict
        for d in (*create, *replace):
            assert d[CONTAINERS[kind]] == partition
            have[d["id"]] = {**copy.deepcopy(d), "_etag": secrets.token_hex(8)}
        self.version += 1

    async def find(self, name: str, limit: int = 100, partition: str | None = None, **params: Any) -> list[dict]:
        await asyncio.sleep(0)
        q = QUERIES[name]
        rows = [d for d in self.docs[q.kind].values() if q.test(d, params) and (partition is None or d[CONTAINERS[q.kind]] == partition)]
        return copy.deepcopy(sorted(rows, key=lambda d: d[q.order])[:limit])

    async def wipe(self, name: str, **params: Any) -> int:
        """Deletes for good. Only store.wipe calls it."""
        q = WIPE[name]
        gone = [i for i, d in self.docs[q.kind].items() if q.test(d, params)]
        for i in gone:
            del self.docs[q.kind][i]
        return len(gone)

    async def changed(self, bookmark: str | None) -> tuple[bool, str]:
        """Has any item changed since the bookmark?"""
        now = str(self.version)
        return bookmark is not None and now != bookmark, now


class Cosmos:
    """Signs in with its own identity. There is no key."""

    def __init__(self, url: str, database: str = "dragnet", recordings_url: str | None = None):
        self.url, self.name = url, database
        self.hop_lock, self.budget_lock = asyncio.Lock(), asyncio.Lock()
        self.audio = Blobs(recordings_url) if recordings_url else None  # None: recordings are switched off

    async def open(self) -> None:
        from azure.cosmos.aio import CosmosClient
        from azure.identity.aio import DefaultAzureCredential
        self.who = DefaultAzureCredential()
        self.client = CosmosClient(self.url, credential=self.who)
        self.box = {k: self.client.get_database_client(self.name).get_container_client(k) for k in CONTAINERS}
        # The library leaves the bookmark on the client, where any other call would replace it. So the feed has one of its own.
        self.feed_client = CosmosClient(self.url, credential=self.who)
        self.feed = self.feed_client.get_database_client(self.name).get_container_client("items")
        if self.audio:
            await self.audio.open(self.who)

    async def close(self) -> None:
        await self.client.close()
        await self.feed_client.close()
        if self.audio:
            await self.audio.close()
        await self.who.close()

    async def _try(self, work):
        from azure.core.exceptions import AzureError
        from azure.cosmos.exceptions import CosmosBatchOperationError, CosmosHttpResponseError, CosmosResourceNotFoundError
        try:
            return await work
        except CosmosResourceNotFoundError:
            return None
        except (CosmosBatchOperationError, CosmosHttpResponseError) as e:
            if e.status_code in (409, 412):
                raise Conflict from None
            if e.status_code in (400, 413):
                raise  # our own mistake
            raise Unavailable(f"{type(e).__name__} {e.status_code}") from None
        except AzureError as e:
            raise Unavailable(type(e).__name__) from None

    async def ping(self) -> None:
        await self.find("hops", 1, partition="all", seq=0)

    async def get(self, kind: str, id: str, partition: str) -> dict | None:
        return await self._try(self.box[kind].read_item(id, partition_key=partition))

    async def write(self, kind: str, partition: str, create: list[dict] = (), replace: list[dict] = ()) -> None:
        ops = [("create", (d,)) for d in create] + [("replace", (d["id"], d), {"if_match_etag": d["_etag"]}) for d in replace]
        await self._try(self.box[kind].execute_item_batch(ops, partition_key=partition))

    async def find(self, name: str, limit: int = 100, partition: str | None = None, **params: Any) -> list[dict]:
        q = QUERIES[name]

        async def rows():
            where = {} if partition is None else {"partition_key": partition}
            found = self.box[q.kind].query_items(f"select * from c where {q.where} order by c.{q.order} offset 0 limit {int(limit)}",
                                                 parameters=[{"name": f"@{k}", "value": v} for k, v in params.items()], **where)
            return [d async for d in found]
        return await self._try(rows()) or []

    async def wipe(self, name: str, **params: Any) -> int:
        """Deletes for good, ten at a time. If it stops halfway, calling it again does the rest."""
        q, key, gate = WIPE[name], None, asyncio.Semaphore(10)
        key = CONTAINERS[q.kind]
        names = [{"name": f"@{k}", "value": v} for k, v in params.items() if f"@{k}" in q.where]

        async def rows():
            return [d async for d in self.box[q.kind].query_items(f"select c.id, c.{key} from c where {q.where}", parameters=names)]

        async def one(d: dict):
            async with gate:
                await self._try(self.box[q.kind].delete_item(d["id"], partition_key=d[key]))  # already gone is fine
        found = await self._try(rows()) or []
        await asyncio.gather(*(one(d) for d in found))
        return len(found)

    async def changed(self, bookmark: str | None) -> tuple[bool, str | None]:
        """Reads the change feed of the items. The first call only marks the place."""
        async def rows():
            start = {"continuation": bookmark} if bookmark else {"start_time": "Now"}
            return [d async for d in self.feed.query_items_change_feed(**start)]
        found = await self._try(rows())
        return bool(found), self.feed.client_connection.last_response_headers.get("etag") or bookmark

"""Puts finished drawings in Blob Storage and shows them on the case. The drawing job's last step. The API never does this.

    python -m dragnet.images 21 face.jpg arrest.jpg     or, when drawing failed:  python -m dragnet.images 21 --failed

Needs COSMOS_URL and IMAGES_URL. Only for faces made by tools/faces/. Never for a photo.
"""
import asyncio
import sys
from pathlib import Path

from .db import Conflict
from .people import HERE
from .store import _pause

MAX_IMAGE = 2_000_000


async def finish(db, put, number: int, files: dict[str, bytes]) -> bool:
    """put(path, bytes) stores one image. The case changes only after every image is stored. No files: drawing failed."""
    for name, data in files.items():
        if name not in ("face", "arrest") or not data.startswith(b"\xff\xd8\xff") or len(data) > MAX_IMAGE:
            raise ValueError(f"{name} must be a JPEG under 2 MB")
    paths = {name: f"{number}/{name}.jpg" for name in files}
    if not any(d["number"] == number for d in await db.find("subjects", 1000, partition=HERE)):
        return False
    for name, data in files.items():
        await put(paths[name], data)
    for attempt in range(20):
        d = next(d for d in await db.find("subjects", 1000, partition=HERE) if d["number"] == number)
        d["images"] = {**d["images"], **paths, "status": "ready" if files else "failed"}
        try:
            await db.write("hops", HERE, replace=[d])
            return True
        except Conflict:
            await _pause(attempt)
    raise Conflict(f"subject {number}")


async def main(number: int, files: dict[str, bytes]) -> None:
    from azure.identity.aio import DefaultAzureCredential
    from azure.storage.blob import ContentSettings
    from azure.storage.blob.aio import ContainerClient

    from .settings import Settings
    s = Settings.from_env()
    if not s.images_url:
        sys.exit("IMAGES_URL is needed")
    db = s.database()
    await db.open()
    try:
        async with DefaultAzureCredential() as who, ContainerClient.from_container_url(s.images_url, credential=who) as box:
            async def put(path, data):
                await box.upload_blob(path, data, overwrite=True, content_settings=ContentSettings(content_type="image/jpeg", cache_control="public, max-age=300"))
            print("Done" if await finish(db, put, number, files) else f"There is no subject {number}")
    finally:
        await db.close()


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) not in (2, 3) or not a[0].isdigit():
        sys.exit(__doc__)
    asyncio.run(main(int(a[0]), {} if a[1] == "--failed" else {k: Path(p).read_bytes() for k, p in zip(("face", "arrest"), a[1:])}))

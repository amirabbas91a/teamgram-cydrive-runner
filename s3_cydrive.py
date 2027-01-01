import asyncio
import hashlib
import os
import sqlite3
import urllib.parse
from pathlib import Path
from xml.sax.saxutils import escape

import aiohttp
from aiohttp import web

PORT = int(os.environ.get("S3_PORT", "9000"))
DB_PATH = os.environ.get("S3_DB_PATH", "./s3_index.db")
CACHE_DIR = Path(os.environ.get("S3_CACHE_DIR", "/tmp/s3cache"))
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_STORAGE_CHAT_ID", "")

CACHE_DIR.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect(DB_PATH)
conn.execute(
    """
    CREATE TABLE IF NOT EXISTS objects (
        bucket TEXT NOT NULL,
        key TEXT NOT NULL,
        tg_file_id TEXT,
        size INTEGER NOT NULL,
        etag TEXT NOT NULL,
        content_type TEXT NOT NULL,
        local_path TEXT,
        created_at INTEGER NOT NULL,
        PRIMARY KEY (bucket, key)
    )
    """
)
conn.execute("CREATE TABLE IF NOT EXISTS buckets (name TEXT PRIMARY KEY)")
for b in ("documents", "photos", "videos", "encryptedfiles"):
    conn.execute("INSERT OR IGNORE INTO buckets (name) VALUES (?)", (b,))
conn.commit()


async def upload_to_telegram(session: aiohttp.ClientSession, data: bytes, filename: str) -> str | None:
    if not BOT_TOKEN or not CHAT_ID or len(data) > 48 * 1024 * 1024:
        return None
    form = aiohttp.FormData()
    form.add_field("chat_id", CHAT_ID)
    form.add_field("document", data, filename=filename, content_type="application/octet-stream")
    async with session.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendDocument", data=form) as resp:
        res = await resp.json()
        if not res.get("ok"):
            return None
        r = res.get("result", {})
        for field in ("document", "video", "audio", "animation", "sticker"):
            if field in r and "file_id" in r[field]:
                return r[field]["file_id"]
        if "photo" in r and r["photo"]:
            return r["photo"][-1]["file_id"]
    return None


async def download_from_telegram(session: aiohttp.ClientSession, file_id: str) -> bytes | None:
    if not BOT_TOKEN or not file_id:
        return None
    async with session.get(
        f"https://api.telegram.org/bot{BOT_TOKEN}/getFile", params={"file_id": file_id}
    ) as resp:
        info = await resp.json()
        if not info.get("ok"):
            return None
        file_path = info["result"]["file_path"]
    async with session.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}") as fresp:
        if fresp.status != 200:
            return None
        return await fresp.read()


async def handle_s3(request: web.Request) -> web.Response:
    path = request.path.lstrip("/")
    parts = path.split("/", 1)
    bucket = urllib.parse.unquote(parts[0]) if parts[0] else ""
    key = urllib.parse.unquote(parts[1]) if len(parts) > 1 else ""

    if request.method == "GET" and not bucket:
        rows = conn.execute("SELECT name FROM buckets").fetchall()
        buckets_xml = "".join(f"<Bucket><Name>{escape(r[0])}</Name></Bucket>" for r in rows)
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f"<ListAllMyBucketsResult><Buckets>{buckets_xml}</Buckets></ListAllMyBucketsResult>"
        )
        return web.Response(text=xml, content_type="application/xml")

    if bucket and not key:
        if request.method in ("PUT", "HEAD"):
            conn.execute("INSERT OR IGNORE INTO buckets (name) VALUES (?)", (bucket,))
            conn.commit()
            return web.Response(status=200)
        if request.method == "GET":
            prefix = request.query.get("prefix", "")
            rows = conn.execute(
                "SELECT key, size, etag FROM objects WHERE bucket = ? AND key LIKE ?",
                (bucket, f"{prefix}%"),
            ).fetchall()
            contents = "".join(
                f"<Contents><Key>{escape(r[0])}</Key><Size>{r[1]}</Size><ETag>\"{r[2]}\"</ETag></Contents>"
                for r in rows
            )
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                f"<ListBucketResult><Name>{escape(bucket)}</Name>{contents}</ListBucketResult>"
            )
            return web.Response(text=xml, content_type="application/xml")

    if not bucket or not key:
        return web.Response(status=400)

    if request.method == "PUT":
        data = await request.read()
        etag = hashlib.md5(data).hexdigest()
        ctype = request.headers.get("Content-Type", "application/octet-stream")
        safe_name = hashlib.sha256(f"{bucket}/{key}".encode()).hexdigest()
        local_file = CACHE_DIR / safe_name
        local_file.write_bytes(data)

        tg_file_id = await upload_to_telegram(request.app["http"], data, f"{bucket}_{key.replace('/', '_')}")
        conn.execute(
            """
            INSERT OR REPLACE INTO objects (bucket, key, tg_file_id, size, etag, content_type, local_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, strftime('%s', 'now'))
            """,
            (bucket, key, tg_file_id, len(data), etag, ctype, str(local_file)),
        )
        conn.commit()
        return web.Response(status=200, headers={"ETag": f'"{etag}"'})

    if request.method in ("GET", "HEAD"):
        row = conn.execute(
            "SELECT tg_file_id, size, etag, content_type, local_path FROM objects WHERE bucket = ? AND key = ?",
            (bucket, key),
        ).fetchone()
        if not row:
            return web.Response(status=404)
        tg_file_id, size, etag, ctype, local_path = row
        headers = {
            "ETag": f'"{etag}"',
            "Content-Length": str(size),
            "Content-Type": ctype,
        }
        if request.method == "HEAD":
            return web.Response(status=200, headers=headers)

        if local_path and Path(local_path).exists():
            return web.Response(body=Path(local_path).read_bytes(), headers=headers)

        data = await download_from_telegram(request.app["http"], tg_file_id)
        if data is None:
            return web.Response(status=404)
        if local_path:
            Path(local_path).write_bytes(data)
        return web.Response(body=data, headers=headers)

    if request.method == "DELETE":
        conn.execute("DELETE FROM objects WHERE bucket = ? AND key = ?", (bucket, key))
        conn.commit()
        return web.Response(status=204)

    return web.Response(status=405)


async def on_startup(app: web.Application) -> None:
    app["http"] = aiohttp.ClientSession()


async def on_cleanup(app: web.Application) -> None:
    await app["http"].close()


def main() -> None:
    app = web.Application(client_max_size=1024 * 1024 * 100)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    app.router.add_route("*", "/{tail:.*}", handle_s3)
    print(f"S3-CyDrive bridge listening on 0.0.0.0:{PORT}")
    web.run_app(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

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

    if request.method == "PUT" or request.get("_complete_multipart"):
        if "_assembled_body" in request:
            data = request["_assembled_body"]
        else:
            data = decode_aws_chunked(await request.read(), request.headers)
        etag = hashlib.md5(data).hexdigest()
        ctype = request.get("_override_content_type") or request.headers.get("Content-Type", "application/octet-stream")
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

    return web.Response(status=405, text="Method Not Allowed")


import email.utils
import json as _json
import os as _os
import shutil as _shutil
import uuid as _uuid
import xml.etree.ElementTree as _ET
from xml.sax.saxutils import escape as _xml_escape

_MULTIPART_DIR = "/tmp/s3_cydrive_multipart"


def decode_aws_chunked(raw: bytes, headers) -> bytes:
    sha_hdr = headers.get("x-amz-content-sha256", "")
    ce = headers.get("content-encoding", "").lower()
    if not sha_hdr.startswith("STREAMING-") and "aws-chunked" not in ce:
        return raw
    out = bytearray()
    pos = 0
    n = len(raw)
    while pos < n:
        line_end = raw.find(b"\r\n", pos)
        if line_end == -1:
            break
        size_token = raw[pos:line_end].split(b";", 1)[0].strip()
        if not size_token:
            pos = line_end + 2
            continue
        chunk_len = int(size_token, 16)
        pos = line_end + 2
        if chunk_len == 0:
            break
        out.extend(raw[pos:pos + chunk_len])
        pos += chunk_len + 2
    return bytes(out)


def _ensure_s3_headers(headers: dict) -> dict:
    if not any(k.lower() == "last-modified" for k in headers):
        headers["Last-Modified"] = email.utils.formatdate(usegmt=True)
    if not any(k.lower() == "accept-ranges" for k in headers):
        headers["Accept-Ranges"] = "bytes"
    return headers


def _parse_range_header(range_hdr: str, total: int):
    if not range_hdr or not range_hdr.startswith("bytes=") or total <= 0:
        return None
    spec = range_hdr[len("bytes="):].split(",", 1)[0].strip()
    if "-" not in spec:
        return None
    start_s, end_s = spec.split("-", 1)
    if not start_s:
        suffix = int(end_s)
        start = max(0, total - suffix)
        end = total - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else total - 1
    if start < 0 or start >= total:
        return None
    end = min(end, total - 1)
    if end < start:
        return None
    return start, end


async def handle_s3_compat(request: web.Request) -> web.StreamResponse:
    tail = request.match_info.get("tail", "").lstrip("/")
    parts = tail.split("/", 1)
    bucket = parts[0] if parts and parts[0] else ""
    key = parts[1] if len(parts) > 1 else ""
    query = request.query

    # S3 GetBucketLocation (?location)
    if request.method == "GET" and bucket and not key and "location" in query:
        xml = '<?xml version="1.0" encoding="UTF-8"?><LocationConstraint xmlns="http://s3.amazonaws.com/doc/2006-03-01/">us-east-1</LocationConstraint>'
        return web.Response(status=200, text=xml, content_type="application/xml")

    # S3 InitiateMultipartUpload (POST /{bucket}/{key}?uploads)
    if request.method == "POST" and bucket and key and "uploads" in query:
        upload_id = _uuid.uuid4().hex
        up_dir = _os.path.join(_MULTIPART_DIR, upload_id)
        _os.makedirs(up_dir, exist_ok=True)
        meta = {
            "bucket": bucket,
            "key": key,
            "content_type": request.headers.get("Content-Type", "application/octet-stream"),
        }
        with open(_os.path.join(up_dir, "meta.json"), "w") as f:
            _json.dump(meta, f)
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<InitiateMultipartUploadResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f"<Bucket>{_xml_escape(bucket)}</Bucket>"
            f"<Key>{_xml_escape(key)}</Key>"
            f"<UploadId>{upload_id}</UploadId>"
            "</InitiateMultipartUploadResult>"
        )
        return web.Response(status=200, text=xml, content_type="application/xml")

    # S3 UploadPart (PUT /{bucket}/{key}?partNumber=...&uploadId=...)
    if request.method == "PUT" and bucket and key and "uploadId" in query and "partNumber" in query:
        upload_id = query["uploadId"]
        part_num = int(query["partNumber"])
        up_dir = _os.path.join(_MULTIPART_DIR, upload_id)
        if not _os.path.isdir(up_dir):
            return web.Response(status=404, text="NoSuchUpload")
        raw = await request.read()
        data = decode_aws_chunked(raw, request.headers)
        etag = hashlib.md5(data).hexdigest()
        part_path = _os.path.join(up_dir, f"{part_num:08d}.part")
        with open(part_path, "wb") as f:
            f.write(data)
        return web.Response(status=200, headers={"ETag": f'"{etag}"'})

    # S3 CompleteMultipartUpload (POST /{bucket}/{key}?uploadId=...)
    if request.method == "POST" and bucket and key and "uploadId" in query:
        upload_id = query["uploadId"]
        up_dir = _os.path.join(_MULTIPART_DIR, upload_id)
        if not _os.path.isdir(up_dir):
            return web.Response(status=404, text="NoSuchUpload")
        meta = {}
        meta_path = _os.path.join(up_dir, "meta.json")
        if _os.path.exists(meta_path):
            with open(meta_path, "r") as f:
                meta = _json.load(f)
        body_bytes = await request.read()
        part_nums = []
        if body_bytes.strip():
            try:
                root = _ET.fromstring(body_bytes)
                for elem in root.iter():
                    if elem.tag.endswith("PartNumber") and elem.text:
                        part_nums.append(int(elem.text.strip()))
            except Exception:
                part_nums = []
        if not part_nums:
            part_nums = sorted(
                int(fn.split(".")[0])
                for fn in _os.listdir(up_dir)
                if fn.endswith(".part")
            )
        chunks = []
        for num in part_nums:
            pfile = _os.path.join(up_dir, f"{num:08d}.part")
            if _os.path.exists(pfile):
                with open(pfile, "rb") as f:
                    chunks.append(f.read())
        assembled = b"".join(chunks)
        etag = hashlib.md5(assembled).hexdigest()
        request["_assembled_body"] = assembled
        request["_complete_multipart"] = True
        request["_override_content_type"] = meta.get("content_type", "application/octet-stream")
        put_resp = await handle_s3(request)
        _shutil.rmtree(up_dir, ignore_errors=True)
        if put_resp.status >= 400:
            return put_resp
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<CompleteMultipartUploadResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f"<Location>http://127.0.0.1:{PORT}/{_xml_escape(bucket)}/{_xml_escape(key)}</Location>"
            f"<Bucket>{_xml_escape(bucket)}</Bucket>"
            f"<Key>{_xml_escape(key)}</Key>"
            f'<ETag>"{etag}"</ETag>'
            "</CompleteMultipartUploadResult>"
        )
        return web.Response(status=200, text=xml, content_type="application/xml")

    # S3 AbortMultipartUpload (DELETE /{bucket}/{key}?uploadId=...)
    if request.method == "DELETE" and bucket and key and "uploadId" in query:
        upload_id = query["uploadId"]
        _shutil.rmtree(_os.path.join(_MULTIPART_DIR, upload_id), ignore_errors=True)
        return web.Response(status=204)

    resp = await handle_s3(request)
    if request.method in ("GET", "HEAD") and key and resp.status == 200:
        hdrs = dict(resp.headers)
        _ensure_s3_headers(hdrs)
        if request.method == "HEAD":
            return web.Response(status=200, headers=hdrs)
        body = resp.body or b""
        range_hdr = request.headers.get("Range")
        if range_hdr:
            rng = _parse_range_header(range_hdr, len(body))
            if rng is None:
                hdrs["Content-Range"] = f"bytes */{len(body)}"
                hdrs.pop("Content-Length", None)
                return web.Response(status=416, headers=hdrs)
            start, end = rng
            sliced = body[start:end + 1]
            hdrs["Content-Range"] = f"bytes {start}-{end}/{len(body)}"
            hdrs["Content-Length"] = str(len(sliced))
            return web.Response(status=206, body=sliced, headers=hdrs)
        return web.Response(status=200, body=body, headers=hdrs)

    return resp


async def on_startup(app: web.Application) -> None:
    app["http"] = aiohttp.ClientSession()


async def on_cleanup(app: web.Application) -> None:
    await app["http"].close()


def main() -> None:
    app = web.Application(client_max_size=2 * 1024 * 1024 * 1024)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    app.router.add_route("*", "/{tail:.*}", handle_s3_compat)
    print(f"S3-CyDrive bridge listening on 0.0.0.0:{PORT}")
    web.run_app(app, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()

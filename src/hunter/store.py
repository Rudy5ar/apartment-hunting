import json
import os
import sqlite3
from pathlib import Path


class Store:
    def __init__(self, path: str = "data/seen.db") -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            "create table if not exists seen (site text, id text, primary key (site, id))"
        )
        self.db.execute("create table if not exists ready (site text primary key)")
        self.db.commit()

    def seen(self, site: str, listing_id: str) -> bool:
        row = self.db.execute(
            "select 1 from seen where site = ? and id = ?", (site, listing_id)
        ).fetchone()
        return row is not None

    def mark(self, site: str, listing_id: str) -> None:
        self.db.execute(
            "insert or ignore into seen (site, id) values (?, ?)", (site, listing_id)
        )
        self.db.commit()

    def is_ready(self, site: str) -> bool:
        row = self.db.execute("select 1 from ready where site = ?", (site,)).fetchone()
        return row is not None

    def set_ready(self, site: str) -> None:
        self.db.execute("insert or ignore into ready (site) values (?)", (site,))
        self.db.commit()

    def flush(self) -> None:
        pass


class BlobStore:
    def __init__(self, pathname: str = "hunter-state.json") -> None:
        from vercel.blob import sync as blob

        self._blob = blob
        self._pathname = pathname
        self._dirty = False
        try:
            try:
                result = blob.get_blob(pathname, access="private", use_cache=False)
            except TypeError:
                meta = blob.head_blob(pathname)
                sep = "&" if "?" in meta.url else "?"
                result = blob.get_blob(f"{meta.url}{sep}cache=0", access="private")
            data = json.loads(result.body.decode("utf-8"))
        except blob.BlobNotFoundError:
            data = {}
        self._seen: dict[str, set[str]] = {
            site: set(ids) for site, ids in data.get("seen", {}).items()
        }
        self._ready: set[str] = set(data.get("ready", []))

    def seen(self, site: str, listing_id: str) -> bool:
        return listing_id in self._seen.get(site, ())

    def mark(self, site: str, listing_id: str) -> None:
        bucket = self._seen.setdefault(site, set())
        if listing_id not in bucket:
            bucket.add(listing_id)
            self._dirty = True

    def is_ready(self, site: str) -> bool:
        return site in self._ready

    def set_ready(self, site: str) -> None:
        if site not in self._ready:
            self._ready.add(site)
            self._dirty = True

    def flush(self) -> None:
        if not self._dirty:
            return
        payload = json.dumps(
            {
                "seen": {site: sorted(ids) for site, ids in self._seen.items()},
                "ready": sorted(self._ready),
            }
        ).encode("utf-8")
        self._blob.put_blob(
            self._pathname,
            payload,
            access="private",
            allow_overwrite=True,
            content_type="application/json",
            cache_control_max_age=0,
        )
        self._dirty = False


def make_store(blob_name: str = "hunter-state.json", local_path: str = "data/seen.db") -> Store | BlobStore:
    if os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("BLOB_STORE_ID"):
        return BlobStore(pathname=blob_name)
    return Store(path=local_path)

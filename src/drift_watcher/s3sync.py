"""Baja lotes nuevos de un bucket compatible con S3 al directorio landing."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Protocol


class ObjectClient(Protocol):
    def list_objects_v2(
        self, *, Bucket: str, Prefix: str, ContinuationToken: str = ""
    ) -> dict: ...

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None: ...


def _objects(client: ObjectClient, *, bucket: str, prefix: str) -> Iterator[dict]:
    request = {"Bucket": bucket, "Prefix": prefix}
    seen_tokens: set[str] = set()
    while True:
        response = client.list_objects_v2(**request)
        yield from response.get("Contents", [])
        if not response.get("IsTruncated", False):
            return
        token = response.get("NextContinuationToken")
        if not isinstance(token, str) or not token or token in seen_tokens:
            raise RuntimeError("S3 devolvio una pagina truncada sin continuacion valida")
        seen_tokens.add(token)
        request["ContinuationToken"] = token


def sync_landing(client: ObjectClient, *, bucket: str, prefix: str, landing: Path) -> list[Path]:
    landing.mkdir(parents=True, exist_ok=True)
    written = []
    for item in _objects(client, bucket=bucket, prefix=prefix):
        key = str(item.get("Key", ""))
        if ".." in key.split("/") or key.startswith("/"):
            continue
        name = Path(key).name
        if not name or not name.lower().endswith((".csv", ".parquet")):
            continue
        if "/" in name or name.startswith("."):
            continue
        target = landing / name
        if target.exists():
            continue
        client.download_file(bucket, key, str(target))
        written.append(target)
    return written


def client_from_env(env: dict[str, str]) -> ObjectClient | None:
    bucket = env.get("S3_BUCKET", "").strip()
    if not bucket:
        return None
    import boto3

    return boto3.client(
        "s3",
        endpoint_url=env.get("S3_ENDPOINT") or None,
        aws_access_key_id=env.get("S3_ACCESS_KEY", ""),
        aws_secret_access_key=env.get("S3_SECRET_KEY", ""),
        region_name=env.get("S3_REGION", "fsn1"),
    )

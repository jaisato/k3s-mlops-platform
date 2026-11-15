from pathlib import Path

import pytest

from drift_watcher.s3sync import sync_landing


class FakeS3:
    def __init__(self) -> None:
        self.downloaded: list[str] = []

    def list_objects_v2(self, *, Bucket: str, Prefix: str) -> dict:
        assert Bucket == "mlops-landing"
        assert Prefix == "landing/"
        return {
            "Contents": [
                {"Key": "landing/stable.csv"},
                {"Key": "landing/../secret.csv"},
                {"Key": "landing/notes.txt"},
            ]
        }

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        self.downloaded.append(Key)
        Path(Filename).write_text("tenure_months\n1\n", encoding="utf-8")


def test_sync_downloads_only_safe_batch_names(tmp_path: Path) -> None:
    client = FakeS3()
    landing = tmp_path / "landing"
    written = sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=landing)
    assert [path.name for path in written] == ["stable.csv"]
    assert client.downloaded == ["landing/stable.csv"]
    again = sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=landing)
    assert again == []


class PagedS3(FakeS3):
    def __init__(self, pages: dict) -> None:
        super().__init__()
        self.pages = pages
        self.tokens: list[str | None] = []

    def list_objects_v2(
        self, *, Bucket: str, Prefix: str, ContinuationToken: str | None = None
    ) -> dict:
        assert Bucket == "mlops-landing"
        assert Prefix == "landing/"
        self.tokens.append(ContinuationToken)
        return self.pages[ContinuationToken]


def test_sync_reaches_new_batches_after_a_full_page_of_existing_files(tmp_path: Path) -> None:
    landing = tmp_path / "landing"
    landing.mkdir()
    keys = [f"landing/{i:04d}.csv" for i in range(1000)]
    for key in keys:
        (landing / Path(key).name).write_text("already downloaded", encoding="utf-8")
    client = PagedS3(
        {
            None: {
                "Contents": [{"Key": key} for key in keys],
                "IsTruncated": True,
                "NextContinuationToken": "opaque-token/+==",
            },
            "opaque-token/+==": {
                "Contents": [{"Key": "landing/1000.parquet"}],
                "IsTruncated": False,
            },
        }
    )
    written = sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=landing)
    assert [path.name for path in written] == ["1000.parquet"]
    assert client.downloaded == ["landing/1000.parquet"]
    assert client.tokens == [None, "opaque-token/+=="]
    assert sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=landing) == []
    assert client.downloaded == ["landing/1000.parquet"]


def test_sync_continues_after_an_empty_page_and_filters_later_pages(tmp_path: Path) -> None:
    client = PagedS3(
        {
            None: {"IsTruncated": True, "NextContinuationToken": "next"},
            "next": {
                "Contents": [
                    {"Key": "landing/../secret.csv"},
                    {"Key": "/absolute.csv"},
                    {"Key": "landing/.hidden.csv"},
                    {"Key": "landing/notes.txt"},
                    {"Key": "landing/safe.csv"},
                ],
                "IsTruncated": False,
            },
        }
    )
    written = sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=tmp_path)
    assert [path.name for path in written] == ["safe.csv"]
    assert client.downloaded == ["landing/safe.csv"]


@pytest.mark.parametrize("token", [None, "", 123])
def test_sync_rejects_truncated_pages_without_a_valid_token(tmp_path: Path, token) -> None:
    client = PagedS3({None: {"IsTruncated": True, "NextContinuationToken": token}})
    with pytest.raises(RuntimeError, match="continuacion"):
        sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=tmp_path)
    assert client.tokens == [None]


def test_sync_rejects_token_cycles_without_looping(tmp_path: Path) -> None:
    client = PagedS3(
        {
            None: {"IsTruncated": True, "NextContinuationToken": "a"},
            "a": {"IsTruncated": True, "NextContinuationToken": "b"},
            "b": {"IsTruncated": True, "NextContinuationToken": "a"},
        }
    )
    with pytest.raises(RuntimeError, match="continuacion"):
        sync_landing(client, bucket="mlops-landing", prefix="landing/", landing=tmp_path)
    assert client.tokens == [None, "a", "b"]

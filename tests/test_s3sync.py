from pathlib import Path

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

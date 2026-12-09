import os
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import boto3
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from mypy_boto3_s3 import S3Client

from backend import ingestion


@pytest.fixture
def bronze() -> Iterator[tuple[S3Client, str]]:
    s3 = boto3.client(
        "s3",
        endpoint_url=os.getenv("DATAFAN_S3_ENDPOINT", "http://127.0.0.1:8333"),
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    bucket = f"datafan-test-{uuid4().hex}"
    s3.create_bucket(Bucket=bucket)
    try:
        yield s3, bucket
    finally:
        for item in s3.list_objects_v2(Bucket=bucket).get("Contents", []):
            s3.delete_object(Bucket=bucket, Key=item["Key"])
        s3.delete_bucket(Bucket=bucket)


def ingest(bucket: str, ldap: Path, rh: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "backend.ingestion", "--bucket", bucket, ldap, rh],
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )


def read_raw_snapshot(
    s3: S3Client, bucket: str, reference: str
) -> tuple[dict[str, str], bytes]:
    prefix = f"s3://{bucket}/"
    assert reference.startswith(prefix)
    obj = s3.get_object(Bucket=bucket, Key=reference.removeprefix(prefix))
    with obj["Body"] as body:
        return obj["Metadata"], body.read()


def test_ingestion_stores_both_complete_extracts_with_provenance(
    tmp_path: Path, bronze: tuple[S3Client, str]
) -> None:
    s3, bucket = bronze
    ldap, rh = tmp_path / "ldap.ldif", tmp_path / "rh.csv"
    ldap.write_bytes(b"dn: uid=test,dc=example\r\nuid: test\r\n\r\n")
    rh.write_bytes(b"id;nom\r\n123;Andr\xe9\r\n")

    start = datetime.now(UTC)
    result = ingest(bucket, ldap, rh)
    assert result.returncode == 0, result.stderr

    references = result.stdout.splitlines()
    assert len(set(references)) == len(references) == 2
    for source, path, reference in zip(
        ("ldap", "rh"), (ldap, rh), references, strict=True
    ):
        metadata, content = read_raw_snapshot(s3, bucket, reference)
        assert metadata["source"] == source
        ingested_at = datetime.fromisoformat(metadata["ingested-at"])
        assert ingested_at.tzinfo == UTC
        assert start <= ingested_at <= datetime.now(UTC)
        assert content == path.read_bytes()


def test_ingestion_reports_partial_failure_and_retains_written_raw_snapshot(
    tmp_path: Path, bronze: tuple[S3Client, str]
) -> None:
    s3, bucket = bronze
    ldap, rh = tmp_path / "ldap.ldif", tmp_path / "missing.csv"
    ldap.write_bytes(b"dn: uid=test,dc=example\n")

    result = ingest(bucket, ldap, rh)

    assert result.returncode == 1
    assert "partial ingestion" in result.stderr
    assert "rh" in result.stderr
    assert "1/2" in result.stderr
    (reference,) = result.stdout.splitlines()
    metadata, content = read_raw_snapshot(s3, bucket, reference)
    assert metadata["source"] == "ldap"
    assert content == ldap.read_bytes()


def test_reingestion_preserves_the_original_raw_snapshots(
    tmp_path: Path, bronze: tuple[S3Client, str]
) -> None:
    s3, bucket = bronze
    ldap, rh = tmp_path / "ldap.ldif", tmp_path / "rh.csv"
    ldap.write_bytes(b"first ldap")
    rh.write_bytes(b"first rh")
    original = ingest(bucket, ldap, rh)
    assert original.returncode == 0, original.stderr
    references = original.stdout.splitlines()
    snapshots = [read_raw_snapshot(s3, bucket, ref) for ref in references]

    ldap.write_bytes(b"new ldap")
    rh.write_bytes(b"new rh")
    replacement = ingest(bucket, ldap, rh)
    assert replacement.returncode == 0, replacement.stderr
    new_references = replacement.stdout.splitlines()

    assert len(set(references + new_references)) == 4
    assert [read_raw_snapshot(s3, bucket, ref) for ref in references] == snapshots
    assert [read_raw_snapshot(s3, bucket, ref)[1] for ref in new_references] == [
        b"new ldap",
        b"new rh",
    ]


def test_ingestion_reports_s3_rejection_without_confirming_a_raw_snapshot(
    tmp_path: Path, bronze: tuple[S3Client, str]
) -> None:
    _, bucket = bronze
    ldap, rh = tmp_path / "ldap.ldif", tmp_path / "rh.csv"
    ldap.write_bytes(b"ldap")
    rh.write_bytes(b"rh")

    result = ingest(f"{bucket}-missing", ldap, rh)

    assert result.returncode == 1
    assert (
        f"ingestion failed (0/2 confirmed) at bucket s3://{bucket}-missing"
        in result.stderr
    )
    assert "404" in result.stderr
    assert result.stdout == ""


def test_ingestion_rejects_an_existing_raw_snapshot_key(
    tmp_path: Path,
    bronze: tuple[S3Client, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    s3, bucket = bronze
    ldap, rh = tmp_path / "ldap.ldif", tmp_path / "rh.csv"
    ldap.write_bytes(b"first ldap")
    rh.write_bytes(b"first rh")

    # Repeat the run identity while exercising the same CLI and real S3 writes.
    class FixedClock:
        @staticmethod
        def now(tz: tzinfo | None = None) -> datetime:
            return datetime(2026, 1, 1, tzinfo=tz)

    run_id = uuid4()
    monkeypatch.setattr(ingestion, "datetime", FixedClock)
    monkeypatch.setattr(ingestion, "uuid4", lambda: run_id)
    monkeypatch.setattr(
        sys, "argv", ["ingestion", "--bucket", bucket, str(ldap), str(rh)]
    )
    assert ingestion.main() == 0
    ldap_reference, rh_reference = capsys.readouterr().out.splitlines()
    original_ldap = read_raw_snapshot(s3, bucket, ldap_reference)
    original_rh = read_raw_snapshot(s3, bucket, rh_reference)

    ldap.write_bytes(b"replacement ldap")
    rh.write_bytes(b"replacement rh")
    assert ingestion.main() == 1
    failure = capsys.readouterr()
    assert failure.out == ""
    assert "0/2 confirmed" in failure.err
    assert "PreconditionFailed" in failure.err
    assert ldap_reference in failure.err
    assert read_raw_snapshot(s3, bucket, ldap_reference) == original_ldap
    assert read_raw_snapshot(s3, bucket, rh_reference) == original_rh


def test_seaweedfs_conditional_put_allows_only_one_concurrent_writer(
    bronze: tuple[S3Client, str],
) -> None:
    s3, bucket = bronze
    key = "ldap/collision"
    start = Barrier(2, timeout=10)

    def create(content: bytes) -> int:
        start.wait()
        try:
            s3.put_object(Bucket=bucket, Key=key, Body=content, IfNoneMatch="*")
        except ClientError as error:
            return error.response["ResponseMetadata"]["HTTPStatusCode"]
        return 200

    contents = (b"first writer", b"second writer")
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(create, contents))

    assert sorted(statuses) in ([200, 409], [200, 412])
    with pytest.raises(ClientError) as error:
        s3.put_object(Bucket=bucket, Key=key, Body=b"overwrite", IfNoneMatch="*")
    assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] == 412
    with s3.get_object(Bucket=bucket, Key=key)["Body"] as body:
        assert body.read() == contents[statuses.index(200)]

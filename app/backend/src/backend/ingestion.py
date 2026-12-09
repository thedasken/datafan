import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Store LDAP and RH extracts in Bronze."
    )
    parser.add_argument("--bucket", required=True, help="Existing Bronze bucket")
    parser.add_argument("ldap", type=Path, help="LDAP extract")
    parser.add_argument("rh", type=Path, help="RH extract")
    args = parser.parse_args()

    ingested_at = datetime.now(UTC).isoformat()
    run_id = uuid4().hex
    stored = 0
    step = "S3 configuration"
    try:
        s3 = boto3.client(
            "s3",
            endpoint_url=os.getenv("DATAFAN_S3_ENDPOINT", "http://127.0.0.1:8333"),
            region_name="us-east-1",
            config=Config(s3={"addressing_style": "path"}),
        )
        step = f"bucket s3://{args.bucket}"
        s3.head_bucket(Bucket=args.bucket)
        for source, path in (("ldap", args.ldap), ("rh", args.rh)):
            key = f"{source}/{ingested_at}/{run_id}"
            reference = f"s3://{args.bucket}/{key}"
            step = f"{source} ({reference})"
            with path.open("rb") as extract:
                s3.put_object(
                    Bucket=args.bucket,
                    Key=key,
                    Body=extract,
                    Metadata={"source": source, "ingested-at": ingested_at},
                    IfNoneMatch="*",
                )
            stored += 1
            print(reference, flush=True)
    except (OSError, ValueError, BotoCoreError, ClientError) as error:
        status = "partial ingestion" if stored else "ingestion failed"
        print(f"{status} ({stored}/2 confirmed) at {step}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

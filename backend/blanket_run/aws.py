"""AWS Lambda entry points."""

import base64
import json
import logging
import os
from decimal import Decimal
from functools import lru_cache
from urllib.parse import unquote_plus

from .invitations import redeem
from .photos import LIMIT, AwsPhotos, process_photo
from .profiles import PHOTO_REQUEST_LIMIT
from .routes import dispatch
from .service import Problem, Service
from .storage import AwsStore

log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


@lru_cache
def application(worker=False):
    import boto3
    if worker:
        secret = b"worker-does-not-issue-codes"
    else:
        secret = boto3.client("secretsmanager").get_secret_value(
            SecretId=os.environ["OTP_SECRET_ARN"]
        )["SecretString"].encode()
    return Service(AwsStore(), AwsPhotos(os.environ["PHOTO_BUCKET"], classify=worker), secret)


def integer(value):
    if isinstance(value, Decimal) and value == int(value):
        return int(value)
    raise TypeError("Unexpected response value.")


def handler(event, context):
    request = event["requestContext"]
    http = request["http"]
    claims = request.get("authorizer", {}).get("jwt", {}).get("claims", {})
    subject = claims.get("sub") if claims.get("token_use") == "access" else None
    try:
        raw = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            raw = base64.b64decode(raw)
        maximum = PHOTO_REQUEST_LIMIT if event["rawPath"] == "/me/photo" and http["method"] == "PUT" else 65536
        if len(raw) > maximum:
            raise Problem(413, "Request is too large.")
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise Problem(400, "Expected an object.")
        service = application()
        if subject and http["method"] == "POST" and event["rawPath"] == "/me/shelter-invitation":
            data = service.write(lambda: redeem(service.store, subject, body))
        else:
            data = dispatch(service, subject, http["method"], event["rawPath"],
                            event.get("queryStringParameters") or {}, body)
        status = 200
    except (ValueError, UnicodeError):
        data, status = {"message": "Invalid request."}, 400
    except Problem as error:
        data, status = error.body, error.status
    except Exception:
        log.exception("Request failed id=%s", request.get("requestId"))
        data, status = {"message": "The service is temporarily unavailable."}, 503
    log.info("route=%s request=%s status=%s", request.get("routeKey"), request.get("requestId"), status)
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff"}, "body": json.dumps(data, default=integer)}


def image_worker(event, context):
    service = application(worker=True)
    for record in event["Records"]:
        metadata = record["s3"]["object"]
        key = unquote_plus(metadata["key"])
        prefix, listing_id, upload_id = key.split("/")
        if prefix != "uploads":
            continue
        version = metadata["versionId"]
        raw = service.photos.client.get_object(Bucket=service.photos.bucket, Key=key,
                                               VersionId=version)["Body"].read(LIMIT + 1)
        try:
            process_photo(service, listing_id, upload_id, raw, version)
        except Problem as error:
            if error.status != 400:
                raise

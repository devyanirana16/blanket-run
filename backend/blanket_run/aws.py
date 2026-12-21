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
from .profiles import PHOTO_REQUEST_LIMIT, enroll_volunteer
from .routes import dispatch
from .service import Problem, Service, require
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


@lru_cache
def cognito():
    import boto3
    return boto3.client("cognito-idp")


def verified_name(headers, subject):
    scheme, _, token = headers.get("authorization", "").partition(" ")
    require(scheme.lower() == "bearer" and token, 401, "Sign in first.")
    client = cognito()
    try:
        user = client.get_user(AccessToken=token)
    except (client.exceptions.NotAuthorizedException, client.exceptions.UserNotFoundException):
        raise Problem(401, "Sign in again to verify your account.") from None
    attributes = {attribute["Name"]: attribute["Value"] for attribute in user["UserAttributes"]}
    require(attributes.get("sub") == subject, 401, "Sign in first.")
    require(attributes.get("email_verified") == "true", 403, "Verify your email to join as a volunteer.")
    return attributes.get("name")


def handler(event, context):
    request = event["requestContext"]
    http = request["http"]
    if http["method"] == "OPTIONS":
        # API Gateway supplies the CORS headers from the HTTP API configuration.
        return {"statusCode": 204, "body": ""}
    claims = request.get("authorizer", {}).get("jwt", {}).get("claims", {})
    subject = claims.get("sub") if claims.get("token_use") == "access" else None
    volunteer_signup = os.environ.get("VOLUNTEER_SELF_SIGNUP") == "true"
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
        elif http["method"] == "POST" and event["rawPath"] == "/me/volunteer-enrollment":
            require(subject, 401, "Sign in first.")
            require(volunteer_signup, 403, "Volunteer signup requires lodge approval.", "VOLUNTEER_SIGNUP_DISABLED")
            require(not body, 400, "Volunteer enrollment does not accept profile fields.")
            name = verified_name(event.get("headers") or {}, subject)
            data = service.write(lambda: enroll_volunteer(service, subject, name))
        else:
            data = dispatch(service, subject, http["method"], event["rawPath"],
                            event.get("queryStringParameters") or {}, body)
        status = 200
    except (ValueError, UnicodeError):
        data, status = {"message": "Invalid request."}, 400
    except Problem as error:
        data, status = error.body, error.status
        if subject and volunteer_signup and status == 403 and http["method"] == "GET" and event["rawPath"] == "/me":
            data["volunteerSignup"] = True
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

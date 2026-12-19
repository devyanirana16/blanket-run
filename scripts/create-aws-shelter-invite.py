"""Issue a one-day, single-use invitation using operator AWS credentials."""

import argparse
import os
import secrets
import time

import boto3

from blanket_run.invitations import invitation_key

parser = argparse.ArgumentParser()
parser.add_argument("shelter")
args = parser.parse_args()
db = boto3.resource("dynamodb")
shelters = db.Table(os.environ["SHELTERS_TABLE"])
if not shelters.get_item(Key={"shelterId": args.shelter}).get("Item"):
    raise SystemExit("Unknown shelter.")
code = secrets.token_urlsafe(32)
db.Table(os.environ["USERS_TABLE"]).put_item(
    Item=dict(userId=invitation_key(code), shelterId=args.shelter,
              expires=int(time.time()) + 86400, _revision=1),
    ConditionExpression="attribute_not_exists(userId)")
print(code)

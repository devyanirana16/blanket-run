"""Store records with optimistic checks shared by SQLite and DynamoDB."""

import json
import os
import sqlite3
from contextlib import closing

KEYS = dict(Users="userId", Shelters="shelterId", CollectionPoints="collectionPointId",
            Listings="listingId", Orders="orderId")
INDEXES = {
    ("Listings", "createdByUserId"): "ByCreator",
    ("Listings", "collectionPointId"): "ByCollection",
    ("Orders", "shelterId"): "ByShelter",
    ("Orders", "collectionPointId"): "ByCollection",
}


class Conflict(Exception):
    """A record changed between the read and commit."""


class LocalStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS records (
                    kind TEXT, id TEXT, revision INTEGER, body TEXT,
                    PRIMARY KEY (kind, id)
                )
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def get(self, table, key):
        with closing(self.connect()) as db:
            row = db.execute(
                "SELECT revision, body FROM records WHERE kind=? AND id=?", (table, key)
            ).fetchone()
        return dict(json.loads(row[1]), _revision=row[0]) if row else None

    def matching(self, table, field, value):
        with closing(self.connect()) as db:
            rows = db.execute(
                "SELECT revision, body FROM records WHERE kind=? AND json_extract(body, ?) = ?",
                (table, "$." + field, value),
            ).fetchall()
        return [dict(json.loads(body), _revision=revision) for revision, body in rows]

    def commit(self, changes):
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                for table, record in changes:
                    key = record[KEYS[table]]
                    revision = record.get("_revision", 0)
                    body = json.dumps({k: v for k, v in record.items() if k != "_revision"})
                    if revision:
                        result = db.execute(
                            "UPDATE records SET body=?, revision=? WHERE kind=? AND id=? AND revision=?",
                            (body, revision + 1, table, key, revision),
                        )
                        if result.rowcount != 1:
                            raise Conflict
                    else:
                        db.execute("INSERT INTO records VALUES (?, ?, 1, ?)", (table, key, body))
                db.commit()
            except sqlite3.IntegrityError as exc:
                db.rollback()
                raise Conflict from exc
            except Exception:
                db.rollback()
                raise


class AwsStore:
    def __init__(self):
        import boto3
        from boto3.dynamodb.types import TypeSerializer

        self.tables = {name: boto3.resource("dynamodb").Table(os.environ[name.upper() + "_TABLE"])
                       for name in KEYS}
        self.client = boto3.client("dynamodb")
        self.serialize = TypeSerializer().serialize

    def get(self, table, key):
        return self.tables[table].get_item(Key={KEYS[table]: key}, ConsistentRead=True).get("Item")

    def matching(self, table, field, value):
        from boto3.dynamodb.conditions import Key

        arguments = dict(IndexName=INDEXES[table, field], KeyConditionExpression=Key(field).eq(value))
        records = []
        while True:
            page = self.tables[table].query(**arguments)
            records.extend(page["Items"])
            if "LastEvaluatedKey" not in page:
                return records
            arguments["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def commit(self, changes):
        from botocore.exceptions import ClientError

        writes = []
        for table, record in changes:
            revision = record.get("_revision", 0)
            item = dict(record, _revision=revision + 1)
            put = dict(TableName=self.tables[table].name,
                       Item={key: self.serialize(value) for key, value in item.items()})
            if revision:
                put.update(ConditionExpression="#revision = :revision",
                           ExpressionAttributeNames={"#revision": "_revision"},
                           ExpressionAttributeValues={":revision": self.serialize(revision)})
            else:
                put.update(ConditionExpression="attribute_not_exists(#id)",
                           ExpressionAttributeNames={"#id": KEYS[table]})
            writes.append({"Put": put})
        try:
            self.client.transact_write_items(TransactItems=writes)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in {"TransactionCanceledException", "TransactionConflictException"}:
                codes = {entry.get("Code") for entry in exc.response.get("CancellationReasons", [])}
                if not codes or codes <= {"None", "ConditionalCheckFailed", "TransactionConflict"}:
                    raise Conflict from exc
            raise

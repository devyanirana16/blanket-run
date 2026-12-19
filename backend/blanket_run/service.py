"""HTTP-independent rules for listings, reservations and handoffs."""

import hashlib
import hmac
import json
import random
import re
import secrets
import time
import uuid
from datetime import datetime, timezone

from .storage import Conflict

CATEGORIES = "BLANKET JACKET SWEATER CAP GLOVES SOCKS OTHER".split()
READY = "READY_FOR_PICKUP"
HANDOFF = "HANDOFF_IN_PROGRESS"
VOLUNTEER = "VOLUNTEER"
SHELTER = "SHELTER_COORDINATOR"


class Problem(Exception):
    def __init__(self, status, message, code="REQUEST_FAILED", **details):
        super().__init__(message)
        self.status = status
        self.body = dict(message=message, code=code, **details)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def require(condition, status, message, code="REQUEST_FAILED"):
    if not condition:
        raise Problem(status, message, code)


def label(body, field, max_length):
    value = body.get(field)
    require(isinstance(value, str) and 0 < len(value.strip()) <= max_length,
            400, f"Enter a valid {field}.")
    return value.strip()


def quantity(value):
    require(type(value) is int and 1 <= value <= 10000, 400, "Use a whole quantity from 1 to 10,000.")
    return value


class Service:
    def __init__(self, store, photos, secret, point_id="lodge-01"):
        self.store = store
        self.photos = photos
        self.secret = secret
        self.point_id = point_id

    def write(self, operation):
        for attempt in range(5):
            try:
                return operation()
            except Conflict:
                if attempt < 4:
                    time.sleep(random.uniform(.005, .025) * (attempt + 1))
        raise Problem(503, "The update is busy. Try again.", "RETRY")

    def profile(self, user_id):
        user = self.store.get("Users", user_id)
        require(user and user["role"] in (VOLUNTEER, SHELTER), 403, "Your account needs a lodge or shelter assignment.")
        return {k: v for k, v in user.items() if k != "_revision"}

    def listing(self, user, listing_id, owner=False):
        record = self.store.get("Listings", listing_id)
        if owner or user["role"] == VOLUNTEER:
            allowed = record and user["role"] == VOLUNTEER and record["createdByUserId"] == user["userId"]
        else:
            allowed = record and record["status"] == "PUBLISHED" and record["collectionPointId"] == self.point_id
        require(allowed, 404, "Listing not found.")
        return record

    def listing_view(self, record, user, detail=False):
        fields = ("listingId", "title", "category", "size", "listedQuantity", "availableQuantity",
                  "reservedQuantity", "fulfilledQuantity", "status", "createdAt")
        data = {field: record[field] for field in fields if field in record}
        photo = record.get("photo", {})
        if photo.get("status") == "READY":
            data["thumbnailUrl"] = self.photos.url(photo["thumbnailKey"])
            if detail:
                data["photoUrl"] = self.photos.url(photo["displayKey"])
        if user["role"] == VOLUNTEER:
            data["photoStatus"] = photo.get("status")
            data["suggestedCategory"] = photo.get("suggestedCategory")
            data["classificationPending"] = photo.get("classificationComplete") is False
        return data

    def listings(self, user, query):
        own = user["role"] == VOLUNTEER
        field = "createdByUserId" if own else "collectionPointId"
        rows = self.store.matching("Listings", field, user["userId"] if own else self.point_id)
        rows = [item for item in rows if (own or item["status"] == "PUBLISHED")
                and (not query.get("category") or item.get("category") == query["category"])
                and (not query.get("size") or query["size"].casefold() in item.get("size", "").casefold())]
        rows.sort(key=lambda row: (row["createdAt"], row["listingId"]), reverse=True)
        cursor = query.get("cursor")
        if cursor:
            rows = [row for row in rows if f'{row["createdAt"]}/{row["listingId"]}' < cursor]
        data = {"listings": [self.listing_view(row, user) for row in rows[:24]]}
        if len(rows) > 24:
            data["nextCursor"] = f'{rows[23]["createdAt"]}/{rows[23]["listingId"]}'
        return data

    def create_listing(self, user):
        require(user["role"] == VOLUNTEER, 403, "Only volunteers can create listings.")
        item = dict(listingId=str(uuid.uuid4()), createdByUserId=user["userId"],
                    collectionPointId=user["collectionPointId"], status="DRAFT", createdAt=now())
        self.store.commit([("Listings", item)])
        return self.listing_view(item, user)

    def edit_listing(self, user, key, body):
        record = self.listing(user, key, owner=True)
        require(record["status"] == "DRAFT", 409, "Published listings have fixed quantities.")
        require(set(body) <= {"title", "category", "size", "quantity", "publish"}, 400, "Unexpected listing fields.")
        for field, limit in (("title", 100), ("size", 50)):
            if field in body:
                record[field] = label(body, field, limit)
        if "category" in body:
            require(body["category"] in CATEGORIES, 400, "Choose a category.")
            record["category"] = body["category"]
        if "quantity" in body:
            record["listedQuantity"] = quantity(body["quantity"])
        if body.get("publish") is True:
            require(all(record.get(field) for field in ("title", "category", "size", "listedQuantity")),
                    400, "Enter a title, category, size, and quantity.")
            require(record.get("photo", {}).get("status") == "READY", 409, "Wait for a valid photo before publishing.")
            record.update(status="PUBLISHED", availableQuantity=record["listedQuantity"],
                          reservedQuantity=0, fulfilledQuantity=0, publishedAt=now())
        record["updatedAt"] = now()
        self.store.commit([("Listings", record)])
        return self.listing_view(record, user, detail=True)

    def order_view(self, order):
        fields = ("orderId", "orderReference", "shelterId", "shelterName", "collectionPointId", "pickup",
                  "status", "items", "placedByUserId", "handoffVolunteerId", "handoffStartedAt",
                  "collectedAt", "cancelledAt", "issue", "createdAt", "updatedAt")
        return {field: order[field] for field in fields if field in order}

    def order(self, user, order_id):
        record = self.store.get("Orders", order_id)
        membership = "shelterId" if user["role"] == SHELTER else "collectionPointId"
        require(record and record[membership] == user.get(membership), 404, "Order not found.")
        return record

    def orders(self, user):
        membership = "shelterId" if user["role"] == SHELTER else "collectionPointId"
        rows = self.store.matching("Orders", membership, user[membership])
        rows.sort(key=lambda row: (row["createdAt"], row["orderId"]), reverse=True)
        return {"orders": [self.order_view(row) for row in rows]}

    def checkout(self, user, body):
        require(user["role"] == SHELTER, 403, "Only shelter coordinators can reserve supplies.")
        order_id = label(body, "orderId", 36)
        require(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", order_id),
                400, "Invalid checkout ID.")
        lines = body.get("items")
        require(isinstance(lines, list) and 1 <= len(lines) <= 20, 400, "Select 1–20 different listings.")
        selection = {}
        for line in lines:
            require(isinstance(line, dict), 400, "Invalid cart line.")
            listing_id = label(line, "listingId", 100)
            require(listing_id not in selection, 400, "Combine quantities from the same listing.")
            selection[listing_id] = quantity(line.get("quantity"))
        fingerprint = hashlib.sha256(json.dumps(selection, sort_keys=True).encode()).hexdigest()
        existing = self.store.get("Orders", order_id)
        if existing:
            require(existing["shelterId"] == user["shelterId"]
                    and existing["placedByUserId"] == user["userId"]
                    and existing["fingerprint"] == fingerprint, 409, "This checkout ID is already in use.")
            return self.order_view(existing)

        changes, items, shortfalls = [], [], []
        for listing_id, amount in selection.items():
            listing = self.store.get("Listings", listing_id)
            valid = listing and listing["status"] == "PUBLISHED" and listing["collectionPointId"] == self.point_id
            available = listing["availableQuantity"] if valid else 0
            if available < amount:
                shortfalls.append({"listingId": listing_id, "availableQuantity": available})
                continue
            listing["availableQuantity"] -= amount
            listing["reservedQuantity"] += amount
            listing["updatedAt"] = now()
            items.append({**{f: listing[f] for f in ("listingId", "title", "category", "size")},
                          "quantity": amount})
            changes.append(("Listings", listing))
        if shortfalls:
            raise Problem(409, "Stock has changed. Review the highlighted items.", "STOCK_CHANGED", items=shortfalls)

        point = self.store.get("CollectionPoints", self.point_id)
        shelter = self.store.get("Shelters", user["shelterId"])
        require(point and shelter, 503, "The lodge and shelter must be configured before checkout.")
        stamp = now()
        order = dict(orderId=order_id, orderReference="BR-" + order_id[:8].upper(),
                     shelterId=user["shelterId"], shelterName=shelter["name"], placedByUserId=user["userId"],
                     collectionPointId=self.point_id, fingerprint=fingerprint, status=READY, items=items,
                     pickup={f: point[f] for f in ("name", "address", "pickupHours", "pickupInstructions")},
                     createdAt=stamp, updatedAt=stamp)
        self.store.commit([*changes, ("Orders", order)])
        return self.order_view(order)

    def move_reserved(self, order, target):
        changes = [("Orders", order)]
        for line in order["items"]:
            listing = self.store.get("Listings", line["listingId"])
            require(listing and listing["reservedQuantity"] >= line["quantity"], 409,
                    "The reservation needs to be reconciled at the lodge.")
            listing["reservedQuantity"] -= line["quantity"]
            listing[target] += line["quantity"]
            listing["updatedAt"] = now()
            changes.append(("Listings", listing))
        self.store.commit(changes)

    def digest(self, order_id, challenge_id, code):
        return hmac.new(self.secret, f"{order_id}:{challenge_id}:{code}".encode(), "sha256").hexdigest()

    def order_action(self, user, key, action, body):
        needed = SHELTER if action in ("cancel", "pickup-code", "issue") else VOLUNTEER
        require(user["role"] == needed, 403, "This action is unavailable for your role.")
        order = self.order(user, key)
        state = order["status"]
        stamp = now()
        order["updatedAt"] = stamp
        assigned = order.get("handoffVolunteerId") == user["userId"]
        if action == "cancel":
            if state == "CANCELLED":
                return self.order_view(order)
            require(state == READY, 409, "This order can only be cancelled before handoff.")
            order.update(status="CANCELLED", cancelledAt=stamp, cancelledByUserId=user["userId"])
            self.move_reserved(order, "availableQuantity")
        elif action == "handoff":
            if state == HANDOFF and assigned:
                return self.order_view(order)
            require(state == READY, 409, "Another volunteer may have claimed this order. Refresh the pickup queue.")
            order.update(status=HANDOFF, handoffVolunteerId=user["userId"], handoffStartedAt=stamp)
            self.store.commit([("Orders", order)])
        elif action == "issue":
            require(state == HANDOFF, 409, "Report issues once handoff has started.")
            if not order.get("issue"):
                order["issue"] = dict(reason=label(body, "reason", 500), reportedAt=stamp,
                                      reportedByUserId=user["userId"])
                self.store.commit([("Orders", order)])
        elif action == "pickup-code":
            require(state == HANDOFF and not order.get("issue"), 409, "The order is unavailable for verification.")
            return self.issue_code(order, user)
        elif action == "verify-pickup":
            require(assigned, 403, "Only the assigned volunteer can verify this handoff.")
            if state == "COLLECTED":
                return self.order_view(order)
            require(state == HANDOFF and not order.get("issue"), 409, "The order is unavailable for verification.")
            self.verify_code(order, body.get("code"))
        else:
            raise Problem(404, "Action not found.")
        return self.order_view(order)

    def issue_code(self, order, user):
        instant = int(time.time())
        issued = [value for value in order.get("codeIssuances", []) if value > instant - 900]
        require(len(issued) < 3, 429, "Too many codes issued. Wait before requesting a new code.")
        previous = order.get("pickupVerification")
        code = f"{secrets.randbelow(1_000_000):06d}"
        while previous and hmac.compare_digest(
            self.digest(order["orderId"], previous["challengeId"], code), previous["codeVerifier"]
        ):
            code = f"{secrets.randbelow(1_000_000):06d}"
        challenge_id = uuid.uuid4().hex
        order["codeIssuances"] = [*issued, instant]
        order["pickupVerification"] = dict(challengeId=challenge_id, issuedToUserId=user["userId"],
                                           issuedAt=instant, expiresAt=instant + 300, failedAttempts=0,
                                           codeVerifier=self.digest(order["orderId"], challenge_id, code))
        self.store.commit([("Orders", order)])
        return {"code": code, "expiresAt": instant + 300}

    def verify_code(self, order, code):
        require(isinstance(code, str) and re.fullmatch(r"[0-9]{6}", code), 400, "Enter the six-digit code.")
        otp = order.get("pickupVerification")
        require(otp and otp["expiresAt"] > int(time.time()) and not otp.get("usedAt"), 409,
                "Ask the shelter for a fresh pickup code.", "CODE_EXPIRED")
        require(otp["failedAttempts"] < 5, 429, "Too many attempts. Ask for a fresh code.")
        if not hmac.compare_digest(self.digest(order["orderId"], otp["challengeId"], code), otp["codeVerifier"]):
            otp["failedAttempts"] += 1
            self.store.commit([("Orders", order)])
            raise Problem(400, "That pickup code did not match.", "CODE_INVALID")
        otp["usedAt"] = now()
        order.update(status="COLLECTED", collectedAt=otp["usedAt"])
        self.move_reserved(order, "fulfilledQuantity")

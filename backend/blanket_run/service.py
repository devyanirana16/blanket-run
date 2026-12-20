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
OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
RETURN_PENDING = "RETURN_PENDING"
VERIFY_STATES = (HANDOFF, OUT_FOR_DELIVERY)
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
            data["missingQuantity"] = record.get("missingQuantity", 0)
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

    def order_view(self, order, user):
        fields = ("orderId", "orderReference", "shelterId", "shelterName", "collectionPointId", "pickup",
                  "status", "items", "placedByUserId", "handoffVolunteerId", "handoffStartedAt",
                  "deliveryStartedAt", "originalItems", "deliveryChange",
                  "collectedAt", "cancelledAt", "issue", "createdAt", "updatedAt")
        result = {field: order[field] for field in fields if field in order}
        if user["role"] == VOLUNTEER and order.get("returnDisputes"):
            result["returnDisputes"] = order["returnDisputes"]
        change = order.get("deliveryChange")
        if change:
            receipt = change.get("receipt", {})
            count = receipt.get("countCheck", {})
            mismatch = not change.get("returnedAt") and count.get("result") == "MISMATCH"
            checking = user["role"] == VOLUNTEER and order.get("handoffVolunteerId") != user["userId"]
            public_change = {field: change[field] for field in ("changeId", "requestedAt", "returnedAt") if field in change}
            can_report = checking and mismatch and count["volunteerId"] == user["userId"]
            public_change.update(receiptId=receipt.get("receiptId"), countMismatch=mismatch,
                                 disputeReported=bool(change.get("disputeReportedAt")), canReportDispute=can_report)
            if can_report:
                public_change["submittedCounts"] = count["counts"]
            if checking:
                result.pop("originalItems", None)
                if order["status"] == RETURN_PENDING:
                    result["items"] = []
                    public_change["itemsToCount"] = [
                        {field: line[field] for field in ("listingId", "title", "category", "size")}
                        for line in change["returns"]
                    ]
            else:
                public_change["returns"] = change["returns"]
            result["deliveryChange"] = public_change
        return result

    def order(self, user, order_id):
        record = self.store.get("Orders", order_id)
        membership = "shelterId" if user["role"] == SHELTER else "collectionPointId"
        require(record and record[membership] == user.get(membership), 404, "Order not found.")
        return record

    def orders(self, user):
        membership = "shelterId" if user["role"] == SHELTER else "collectionPointId"
        rows = self.store.matching("Orders", membership, user[membership])
        rows.sort(key=lambda row: (row["createdAt"], row["orderId"]), reverse=True)
        return {"orders": [self.order_view(row, user) for row in rows]}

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
            return self.order_view(existing, user)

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
        return self.order_view(order, user)

    def move_reserved(self, order, target, lines=None, received=None):
        changes = [("Orders", order)]
        for line in order["items"] if lines is None else lines:
            listing = self.store.get("Listings", line["listingId"])
            require(listing and listing["reservedQuantity"] >= line["quantity"], 409,
                    "The reservation needs to be reconciled at the lodge.")
            listing["reservedQuantity"] -= line["quantity"]
            credited = line["quantity"] if received is None else received[line["listingId"]]
            listing[target] += credited
            if credited < line["quantity"]:
                listing["missingQuantity"] = listing.get("missingQuantity", 0) + line["quantity"] - credited
            listing["updatedAt"] = now()
            changes.append(("Listings", listing))
        self.store.commit(changes)

    def change_delivery(self, order, user, body):
        change_id = label(body, "changeId", 36)
        counts = body.get("keep")
        require(isinstance(counts, dict) and 1 <= len(counts) <= 20
                and all(type(value) is int and value >= 0 for value in counts.values()),
                400, "Enter a whole quantity to keep for each item.")
        previous = order.get("deliveryChange", {})
        if previous.get("changeId") == change_id:
            require(previous["keep"] == counts, 409, "This change ID is already in use.")
            return
        require(order["status"] == OUT_FOR_DELIVERY and not order.get("issue")
                and previous.get("changeId") == body.get("previousChangeId"),
                409, "This delivery changed. Refresh the order before requesting another change.")
        current = {line["listingId"]: line for line in order["items"]}
        require(current.keys() == counts.keys(), 400, "Enter a quantity for each item in this delivery.")
        returns = []
        for listing_id, line in current.items():
            keep = counts[listing_id]
            require(keep <= line["quantity"], 400, "A delivery change can only reduce quantities.")
            if keep < line["quantity"]:
                returns.append(dict(line, quantity=line["quantity"] - keep))
        require(returns, 400, "Reduce at least one quantity to request a change.")
        order.setdefault("originalItems", order["items"])
        order.update(status=RETURN_PENDING, deliveryChange=dict(
            changeId=change_id, keep=counts, returns=returns,
            requestedAt=order["updatedAt"], requestedByUserId=user["userId"],
        ))
        if order.get("pickupVerification"):
            order["pickupVerification"]["revokedAt"] = order["updatedAt"]
        self.store.commit([("Orders", order)])

    def current_return(self, order, body):
        change_id = label(body, "changeId", 36)
        change = order.get("deliveryChange")
        require(change and change["changeId"] == change_id, 409, "This return request changed. Refresh the order.")
        return change

    def mark_return_arrived(self, order, user, body):
        require(order.get("handoffVolunteerId") == user["userId"], 403,
                "Only the assigned volunteer can mark the supplies as brought back.")
        change = self.current_return(order, body)
        receipt_id = label(body, "receiptId", 36)
        previous = change.get("receipt", {})
        if previous.get("receiptId") == receipt_id:
            return
        require(order["status"] == RETURN_PENDING and previous.get("receiptId") == body.get("previousReceiptId")
                and (not previous or previous.get("countCheck", {}).get("result") == "MISMATCH"),
                409, "This return is already waiting for a count or has been completed.")
        change["receipt"] = dict(receiptId=receipt_id, arrivedAt=order["updatedAt"])
        self.store.commit([("Orders", order)])

    def confirm_return(self, order, user, body):
        require(order.get("handoffVolunteerId") != user["userId"], 403,
                "A different lodge volunteer must count the return.")
        change, receipt = self.current_receipt(order, body)
        counts = body.get("counts")
        expected = {line["listingId"]: line["quantity"] for line in change["returns"]}
        require(isinstance(counts, dict) and counts.keys() == expected.keys()
                and all(type(value) is int and 0 <= value <= 10000 for value in counts.values()),
                400, "Enter a whole count for each listed item.")
        previous = receipt.get("countCheck")
        if previous and previous["volunteerId"] == user["userId"] and previous["counts"] == counts:
            return
        require(order["status"] == RETURN_PENDING, 409, "This order has no pending return.")
        require(not previous, 409, "The delivery volunteer must make this return ready for a recount.")
        matched = counts == expected
        receipt["countCheck"] = dict(volunteerId=user["userId"], counts=counts, countedAt=order["updatedAt"],
                                     result="MATCH" if matched else "MISMATCH")
        if not matched:
            self.store.commit([("Orders", order)])
            return
        self.finish_return(order, change)

    def current_receipt(self, order, body):
        change = self.current_return(order, body)
        receipt_id = label(body, "receiptId", 36)
        receipt = change.get("receipt")
        require(receipt and receipt["receiptId"] == receipt_id, 409, "This recount changed. Refresh the order.")
        return change, receipt

    def report_return_dispute(self, order, user, body):
        change, receipt = self.current_receipt(order, body)
        check = receipt.get("countCheck", {})
        require(check.get("volunteerId") == user["userId"] and order.get("handoffVolunteerId") != user["userId"],
                403, "Only the lodge volunteer who counted this return can report its discrepancy.")
        if change.get("disputeReportedAt"):
            return
        require(order["status"] == RETURN_PENDING and check.get("result") == "MISMATCH",
                409, "This return has no pending discrepancy.")
        note = label(body, "note", 500)
        received, lines = {}, []
        for line in change["returns"]:
            listing_id = line["listingId"]
            expected, counted = line["quantity"], check["counts"][listing_id]
            received[listing_id] = min(expected, counted)
            lines.append(dict(line, receivedQuantity=received[listing_id],
                              missingQuantity=max(0, expected - counted), excessQuantity=max(0, counted - expected)))
        driver_id = order["handoffVolunteerId"]
        driver = self.store.get("Users", driver_id) or {}
        stamp = order["updatedAt"]
        order.setdefault("returnDisputes", []).append(dict(
            changeId=change["changeId"], receiptId=receipt["receiptId"], status="OPEN", lines=lines,
            reportedAt=stamp, note=note, reportedByUserId=user["userId"], reportedByName=user["displayName"],
            deliveryVolunteerId=driver_id, deliveryVolunteerName=driver.get("displayName") or driver_id,
        ))
        change["disputeReportedAt"] = stamp
        self.finish_return(order, change, received)

    def finish_return(self, order, change, received=None):
        remaining = [dict(line, quantity=change["keep"][line["listingId"]])
                     for line in order["items"] if change["keep"][line["listingId"]]]
        change.update(returnedAt=order["updatedAt"], returnedByUserId=order["handoffVolunteerId"])
        order.update(items=remaining, status=OUT_FOR_DELIVERY if remaining else "CANCELLED")
        if not remaining:
            order.update(cancelledAt=order["updatedAt"], cancelledByUserId=change["requestedByUserId"])
        self.move_reserved(order, "availableQuantity", change["returns"], received)

    def digest(self, order_id, challenge_id, code):
        return hmac.new(self.secret, f"{order_id}:{challenge_id}:{code}".encode(), "sha256").hexdigest()

    def order_action(self, user, key, action, body):
        needed = SHELTER if action in ("cancel", "pickup-code", "issue", "change-delivery") else VOLUNTEER
        require(user["role"] == needed, 403, "This action is unavailable for your role.")
        order = self.order(user, key)
        state = order["status"]
        stamp = now()
        order["updatedAt"] = stamp
        assigned = order.get("handoffVolunteerId") == user["userId"]
        if action == "cancel":
            if state == "CANCELLED":
                return self.order_view(order, user)
            require(state == READY, 409, "This order can only be cancelled before handoff.")
            order.update(status="CANCELLED", cancelledAt=stamp, cancelledByUserId=user["userId"])
            self.move_reserved(order, "availableQuantity")
        elif action in ("handoff", "start-delivery"):
            next_state = HANDOFF if action == "handoff" else OUT_FOR_DELIVERY
            if state == next_state and assigned:
                return self.order_view(order, user)
            require(state == READY, 409, "Another volunteer may have claimed this order. Refresh the pickup queue.")
            order.update(status=next_state, handoffVolunteerId=user["userId"], handoffStartedAt=stamp)
            if next_state == OUT_FOR_DELIVERY:
                order["deliveryStartedAt"] = stamp
            self.store.commit([("Orders", order)])
        elif action == "change-delivery":
            self.change_delivery(order, user, body)
        elif action == "return-arrived":
            self.mark_return_arrived(order, user, body)
        elif action == "confirm-return":
            self.confirm_return(order, user, body)
        elif action == "report-return-dispute":
            self.report_return_dispute(order, user, body)
        elif action == "issue":
            require(state in VERIFY_STATES, 409, "Report issues once handoff or delivery has started.")
            if not order.get("issue"):
                order["issue"] = dict(reason=label(body, "reason", 500), reportedAt=stamp,
                                      reportedByUserId=user["userId"])
                self.store.commit([("Orders", order)])
        elif action == "pickup-code":
            require(state in VERIFY_STATES and not order.get("issue"), 409, "The order is unavailable for verification.")
            return self.issue_code(order, user)
        elif action == "verify-pickup":
            require(assigned, 403, "Only the assigned volunteer can verify this handoff.")
            if state == "COLLECTED":
                return self.order_view(order, user)
            require(state in VERIFY_STATES and not order.get("issue"), 409, "The order is unavailable for verification.")
            self.verify_code(order, body.get("code"))
        else:
            raise Problem(404, "Action not found.")
        return self.order_view(order, user)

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
        require(otp and otp["expiresAt"] > int(time.time()) and not (otp.get("usedAt") or otp.get("revokedAt")), 409,
                "Ask the shelter for a fresh pickup code.", "CODE_EXPIRED")
        require(otp["failedAttempts"] < 5, 429, "Too many attempts. Ask for a fresh code.")
        if not hmac.compare_digest(self.digest(order["orderId"], otp["challengeId"], code), otp["codeVerifier"]):
            otp["failedAttempts"] += 1
            self.store.commit([("Orders", order)])
            raise Problem(400, "That pickup code did not match.", "CODE_INVALID")
        otp["usedAt"] = now()
        order.update(status="COLLECTED", collectedAt=otp["usedAt"])
        self.move_reserved(order, "fulfilledQuantity")

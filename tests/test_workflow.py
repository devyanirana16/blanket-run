import concurrent.futures
import io
import tempfile
import unittest
import uuid
from pathlib import Path

from PIL import Image

from blanket_run.demo import seed
from blanket_run.photos import LocalPhotos, begin_upload, process_photo
from blanket_run.routes import dispatch
from blanket_run.service import HANDOFF, Problem, Service
from blanket_run.storage import LocalStore


class Workflow(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        home = Path(self.folder.name)
        self.store = LocalStore(home / "store.sqlite")
        self.service = Service(self.store, LocalPhotos(home), b"local test secret")
        seed(self.store)

    def request(self, user, method, path, body=None):
        return dispatch(self.service, user, method, path, {}, body or {})

    def payload(self, *items):
        return dict(orderId=str(uuid.uuid4()), items=[
            dict(listingId=listing, quantity=amount) for listing, amount in items
        ])

    def order(self, *items):
        return self.request("priya", "POST", "/orders", self.payload(*items))

    def attempt(self, request):
        try:
            return request()
        except Problem as error:
            return error

    def test_concurrent_checkout_and_idempotency(self):
        choices = [(name, self.payload(("gloves", 4))) for name in ("priya", "ravi")]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda pair: self.attempt(
                lambda: self.request(pair[0], "POST", "/orders", pair[1])), choices))
        winners = [(user, body, result) for (user, body), result in zip(choices, results) if isinstance(result, dict)]
        self.assertEqual(len(winners), 1)
        user, payload, result = winners[0]
        self.assertEqual(self.request(user, "POST", "/orders", payload), result)
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 1)
        failure = next(result for result in results if isinstance(result, Problem))
        self.assertEqual(failure.body["code"], "STOCK_CHANGED")
        self.assertEqual(failure.body["items"][0]["availableQuantity"], 1)
        self.assertIsNone(self.store.get("Orders", next(p["orderId"] for u, p in choices if u != user)))

    def test_checked_lines_reserve_atomically(self):
        payload = self.payload(("gloves", 4), ("sweater", 1))
        result = self.attempt(lambda: self.request("priya", "POST", "/orders", payload))
        self.assertEqual(result.status, 409)
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 5)
        self.assertIsNone(self.store.get("Orders", payload["orderId"]))

    def test_cancel_releases_stock_once(self):
        order = self.order(("gloves", 4), ("blankets", 2))
        path = f"/orders/{order['orderId']}/cancel"
        for _ in range(2):
            self.assertEqual(self.request("priya", "POST", path)["status"], "CANCELLED")
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 5)
        self.assertEqual(self.store.get("Listings", "blankets")["reservedQuantity"], 0)

    def test_handoff_claim_race(self):
        order = self.order(("gloves", 4))
        path = f"/orders/{order['orderId']}"
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda volunteer: self.attempt(
                lambda: self.request(volunteer, "POST", path + "/handoff")), ("asha", "meera")))
        self.assertEqual(sum(isinstance(result, dict) for result in results), 1)
        self.assertEqual(self.store.get("Orders", order["orderId"])["status"], HANDOFF)

    def test_wrong_replaced_and_valid_code(self):
        order = self.order(("gloves", 4), ("blankets", 2))
        path = f"/orders/{order['orderId']}"
        self.request("asha", "POST", path + "/handoff")
        old = self.request("priya", "POST", path + "/pickup-code")["code"]
        code = self.request("priya", "POST", path + "/pickup-code")["code"]
        self.assertNotEqual(code, old)
        with self.assertRaises(Problem) as error:
            self.request("asha", "POST", path + "/verify-pickup", {"code": old})
        self.assertEqual(error.exception.body["code"], "CODE_INVALID")
        for _ in range(2):
            self.assertEqual(self.request("asha", "POST", path + "/verify-pickup", {"code": code})["status"], "COLLECTED")
        self.assertNotIn("pickupVerification", self.request("priya", "GET", path))
        listing = self.store.get("Listings", "gloves")
        self.assertEqual((listing["availableQuantity"], listing["reservedQuantity"], listing["fulfilledQuantity"]), (1, 0, 4))

    def test_expired_and_unassigned_code(self):
        order = self.order(("gloves", 4))
        path = f"/orders/{order['orderId']}"
        self.request("asha", "POST", path + "/handoff")
        code = self.request("priya", "POST", path + "/pickup-code")["code"]
        with self.assertRaises(Problem) as error:
            self.request("meera", "POST", path + "/verify-pickup", {"code": code})
        self.assertEqual(error.exception.status, 403)
        record = self.store.get("Orders", order["orderId"])
        record["pickupVerification"]["expiresAt"] = 0
        self.store.commit([("Orders", record)])
        with self.assertRaises(Problem) as error:
            self.request("asha", "POST", path + "/verify-pickup", {"code": code})
        self.assertEqual(error.exception.body["code"], "CODE_EXPIRED")
        self.assertEqual(self.store.get("Listings", "gloves")["reservedQuantity"], 4)

    def test_cross_shelter_and_issue(self):
        order = self.order(("gloves", 4))
        path = f"/orders/{order['orderId']}"
        self.request("asha", "POST", path + "/handoff")
        for method, route in (("GET", path), ("POST", path + "/pickup-code"), ("POST", path + "/cancel")):
            with self.assertRaises(Problem) as error:
                self.request("ravi", method, route)
            self.assertEqual(error.exception.status, 404)
        code = self.request("priya", "POST", path + "/pickup-code")["code"]
        self.assertNotIn("pickupVerification", self.request("asha", "GET", path))
        self.request("priya", "POST", path + "/issue", {"reason": "One pair missing"})
        with self.assertRaises(Problem):
            self.request("asha", "POST", path + "/verify-pickup", {"code": code})
        self.assertEqual(self.store.get("Listings", "gloves")["reservedQuantity"], 4)

    def delivery(self, *items):
        order = self.order(*items)
        path = f"/orders/{order['orderId']}"
        started = self.request("asha", "POST", path + "/start-delivery")
        self.assertEqual(started["status"], "OUT_FOR_DELIVERY")
        return path

    def bring_back(self, path, change_id, previous=None):
        receipt_id = str(uuid.uuid4())
        self.request("asha", "POST", path + "/return-arrived",
                     {"changeId": change_id, "receiptId": receipt_id, "previousReceiptId": previous})
        return receipt_id

    def test_mid_route_reduction_releases_only_returned_stock(self):
        path = self.delivery(("blankets", 4), ("gloves", 3))
        code = self.request("priya", "POST", path + "/pickup-code")["code"]
        change_id = str(uuid.uuid4())
        body = {"changeId": change_id, "keep": {"blankets": 2, "gloves": 3}}
        for caller, route, status in (("ravi", "/change-delivery", 404), ("asha", "/change-delivery", 403)):
            reply = self.attempt(lambda: self.request(caller, "POST", path + route, body))
            self.assertEqual(reply.status, status)
        increased = dict(body, keep={"blankets": 5, "gloves": 3})
        self.assertEqual(self.attempt(lambda: self.request("priya", "POST", path + "/change-delivery", increased)).status, 400)
        pending = self.request("priya", "POST", path + "/change-delivery", body)
        self.assertEqual(pending["status"], "RETURN_PENDING")
        self.assertEqual(pending["deliveryChange"]["returns"][0]["quantity"], 2)
        self.assertEqual(self.store.get("Listings", "blankets")["availableQuantity"], 2)
        receipt_id = self.bring_back(path, change_id)
        count = {"changeId": change_id, "receiptId": receipt_id, "counts": {"blankets": 2}}
        for caller, action, payload, status in (
            ("priya", "pickup-code", {}, 409),
            ("asha", "verify-pickup", {"code": code}, 409),
            ("asha", "confirm-return", count, 403),
            ("meera", "confirm-return", dict(count, receiptId=str(uuid.uuid4())), 409),
        ):
            reply = self.attempt(lambda: self.request(caller, "POST", path + "/" + action, payload))
            self.assertEqual(reply.status, status)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            confirmations = list(executor.map(lambda _: self.request(
                "meera", "POST", path + "/confirm-return", count), range(2)))
        self.assertTrue(all(order["status"] == "OUT_FOR_DELIVERY" for order in confirmations))
        self.assertEqual([item["quantity"] for item in confirmations[0]["items"]], [2, 3])
        blanket = self.store.get("Listings", "blankets")
        self.assertEqual((blanket["availableQuantity"], blanket["reservedQuantity"]), (4, 2))
        old = self.attempt(lambda: self.request("asha", "POST", path + "/verify-pickup", {"code": code}))
        self.assertEqual(old.body["code"], "CODE_EXPIRED")
        renewed = self.request("priya", "POST", path + "/pickup-code")["code"]
        self.assertNotEqual(renewed, code)
        completed = self.request("asha", "POST", path + "/verify-pickup", {"code": renewed})
        self.assertEqual(completed["status"], "COLLECTED")
        self.assertEqual([item["quantity"] for item in completed["originalItems"]], [4, 3])
        for key, counts in (("blankets", (4, 0, 2)), ("gloves", (2, 0, 3))):
            listing = self.store.get("Listings", key)
            self.assertEqual(tuple(listing[field + "Quantity"] for field in ("available", "reserved", "fulfilled")), counts)

    def test_mid_route_cancellation_waits_for_full_return(self):
        path = self.delivery(("gloves", 5))
        self.assertEqual(self.attempt(lambda: self.request("priya", "POST", path + "/cancel")).status, 409)
        change_id = str(uuid.uuid4())
        payload = {"changeId": change_id, "keep": {"gloves": 0}}
        self.request("priya", "POST", path + "/change-delivery", payload)
        waiting = self.payload(("gloves", 5))
        self.assertEqual(self.attempt(lambda: self.request("ravi", "POST", "/orders", waiting)).body["code"], "STOCK_CHANGED")
        receipt_id = self.bring_back(path, change_id)
        count = {"changeId": change_id, "receiptId": receipt_id, "counts": {"gloves": 5}}
        returned = self.request("meera", "POST", path + "/confirm-return", count)
        self.assertEqual(returned["status"], "CANCELLED")
        self.assertEqual(self.request("priya", "POST", path + "/change-delivery", payload)["status"], "CANCELLED")
        self.assertEqual(self.request("ravi", "POST", "/orders", waiting)["status"], "READY_FOR_PICKUP")
        self.request("meera", "POST", path + "/confirm-return", count)
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 0)

    def test_return_count_is_blind_and_mismatch_requires_recount(self):
        path = self.delivery(("blankets", 4), ("gloves", 3))
        change_id = str(uuid.uuid4())
        self.request("priya", "POST", path + "/change-delivery",
                     {"changeId": change_id, "keep": {"blankets": 1, "gloves": 2}})
        expected = {"blankets": 3, "gloves": 1}
        count = {"changeId": change_id, "receiptId": str(uuid.uuid4()), "counts": expected}
        self.assertEqual(self.attempt(lambda: self.request("meera", "POST", path + "/confirm-return", count)).status, 409)
        receipt_id = self.bring_back(path, change_id)
        count["receiptId"] = receipt_id
        for view in (self.request("meera", "GET", path), self.request("meera", "GET", "/orders")["orders"][0]):
            self.assertEqual(view["items"], [])
            self.assertNotIn("originalItems", view)
            change = view["deliveryChange"]
            self.assertNotIn("keep", change)
            self.assertNotIn("returns", change)
            self.assertEqual([line["listingId"] for line in change["itemsToCount"]], ["blankets", "gloves"])
            self.assertTrue(all("quantity" not in line for line in change["itemsToCount"]))
        wrong = dict(count, counts={"blankets": 2, "gloves": 2})
        mismatch = self.request("meera", "POST", path + "/confirm-return", wrong)
        self.assertTrue(mismatch["deliveryChange"]["countMismatch"])
        self.assertNotIn("returns", mismatch["deliveryChange"])
        self.assertEqual(mismatch["status"], "RETURN_PENDING")
        self.assertEqual(self.store.get("Listings", "blankets")["availableQuantity"], 2)
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 2)
        self.assertEqual(self.attempt(lambda: self.request("meera", "POST", path + "/confirm-return", count)).status, 409)
        fresh = self.bring_back(path, change_id, previous=receipt_id)
        self.assertEqual(self.attempt(lambda: self.request("meera", "POST", path + "/confirm-return", count)).status, 409)
        verified = self.request("meera", "POST", path + "/confirm-return", dict(count, receiptId=fresh))
        self.assertEqual(verified["status"], "OUT_FOR_DELIVERY")
        self.assertEqual(self.store.get("Listings", "blankets")["availableQuantity"], 5)
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 3)

    def test_mid_route_change_and_delivery_confirmation_cannot_both_win(self):
        path = self.delivery(("blankets", 4))
        code = self.request("priya", "POST", path + "/pickup-code")["code"]
        actions = [
            ("priya", "/change-delivery", {"changeId": str(uuid.uuid4()), "keep": {"blankets": 2}}),
            ("asha", "/verify-pickup", {"code": code}),
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda args: self.attempt(
                lambda: self.request(args[0], "POST", path + args[1], args[2])), actions))
        winners = [result for result in results if isinstance(result, dict)]
        self.assertEqual(len(winners), 1)
        self.assertEqual(next(result.status for result in results if isinstance(result, Problem)), 409)
        listing = self.store.get("Listings", "blankets")
        self.assertEqual(listing["availableQuantity"], 2)
        self.assertEqual(listing["reservedQuantity"], 4 if winners[0]["status"] == "RETURN_PENDING" else 0)

    def test_disputed_return_restocks_only_received_items_and_keeps_a_record(self):
        path = self.delivery(("blankets", 4), ("gloves", 3))
        change_id = str(uuid.uuid4())
        self.request("priya", "POST", path + "/change-delivery",
                     {"changeId": change_id, "keep": {"blankets": 1, "gloves": 2}})
        receipt_id = self.bring_back(path, change_id)
        report = {"changeId": change_id, "receiptId": receipt_id, "note": "Counted the bundle again at the lodge."}
        action = path + "/report-return-dispute"
        self.assertEqual(self.attempt(lambda: self.request("meera", "POST", action, report)).status, 403)
        count = {"changeId": change_id, "receiptId": receipt_id, "counts": {"blankets": 2, "gloves": 2}}
        result = self.request("meera", "POST", path + "/confirm-return", count)
        self.assertEqual(result["deliveryChange"]["submittedCounts"], count["counts"])
        self.assertNotIn("returns", result["deliveryChange"])
        for caller in ("asha", "priya"):
            self.assertEqual(self.attempt(lambda: self.request(caller, "POST", action, report)).status, 403)
        self.assertEqual(self.attempt(lambda: self.request("meera", "POST", action, dict(report, receiptId="old"))).status, 409)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: self.request("meera", "POST", action, report), range(2)))
        for resolved in results:
            self.assertEqual(resolved["status"], "OUT_FOR_DELIVERY")
            self.assertEqual([item["quantity"] for item in resolved["items"]], [1, 2])
            dispute, = resolved["returnDisputes"]
            self.assertEqual((dispute["deliveryVolunteerId"], dispute["reportedByUserId"]), ("asha", "meera"))
            self.assertEqual(dispute["deliveryVolunteerName"], "Asha")
            self.assertEqual(dispute["status"], "OPEN")
            blanket, gloves = dispute["lines"]
            self.assertEqual((blanket["receivedQuantity"], blanket["missingQuantity"]), (2, 1))
            self.assertEqual((gloves["receivedQuantity"], gloves["excessQuantity"]), (1, 1))
        shelter_order = self.request("priya", "GET", path)
        self.assertTrue(shelter_order["deliveryChange"]["disputeReported"])
        self.assertNotIn("returnDisputes", shelter_order)
        blanket = self.store.get("Listings", "blankets")
        self.assertEqual((blanket["availableQuantity"], blanket["reservedQuantity"], blanket["missingQuantity"]), (4, 1, 1))
        self.assertEqual(self.store.get("Listings", "gloves")["availableQuantity"], 3)
        reserved_again = self.request("ravi", "POST", "/orders", self.payload(("blankets", 4)))
        self.assertEqual(reserved_again["status"], "READY_FOR_PICKUP")
        code = self.request("priya", "POST", path + "/pickup-code")["code"]
        collected = self.request("asha", "POST", path + "/verify-pickup", {"code": code})
        self.assertEqual(collected["status"], "COLLECTED")
        self.assertEqual(len(collected["returnDisputes"]), 1)
        blanket = self.store.get("Listings", "blankets")
        self.assertEqual((blanket["reservedQuantity"], blanket["fulfilledQuantity"], blanket["missingQuantity"]), (4, 1, 1))

    def test_disputed_full_return_can_close_with_no_stock_received(self):
        path = self.delivery(("gloves", 5))
        change_id = str(uuid.uuid4())
        self.request("priya", "POST", path + "/change-delivery", {"changeId": change_id, "keep": {"gloves": 0}})
        receipt_id = self.bring_back(path, change_id)
        self.request("meera", "POST", path + "/confirm-return",
                     {"changeId": change_id, "receiptId": receipt_id, "counts": {"gloves": 0}})
        result = self.request("meera", "POST", path + "/report-return-dispute",
                              {"changeId": change_id, "receiptId": receipt_id, "note": "No gloves returned."})
        self.assertEqual(result["status"], "CANCELLED")
        gloves = self.store.get("Listings", "gloves")
        self.assertEqual((gloves["availableQuantity"], gloves["reservedQuantity"], gloves["missingQuantity"]), (0, 0, 5))

    def test_photo_retry_rejects_invalid_and_ignores_stale(self):
        user = self.service.profile("asha")
        created = self.request("asha", "POST", "/listings")
        listing_id = created["listingId"]
        invalid = begin_upload(self.service, user, listing_id)["uploadId"]
        with self.assertRaises(Problem):
            process_photo(self.service, listing_id, invalid, b"not a photo")
        self.assertEqual(self.store.get("Listings", listing_id)["photo"]["status"], "FAILED")
        previous = begin_upload(self.service, user, listing_id)["uploadId"]
        latest = begin_upload(self.service, user, listing_id)["uploadId"]
        photo = io.BytesIO()
        Image.new("RGB", (200, 300), "purple").save(photo, "PNG")
        process_photo(self.service, listing_id, previous, photo.getvalue())
        process_photo(self.service, listing_id, latest, photo.getvalue())
        listing = self.request("asha", "PATCH", f"/listings/{listing_id}",
                               {"title": "<b>Wool gloves</b>", "category": "GLOVES", "size": "Adult", "quantity": 5, "publish": True})
        self.assertIn(latest, listing["thumbnailUrl"])
        self.assertEqual(listing["title"], "<b>Wool gloves</b>")
        with Image.open(Path(self.folder.name) / listing["thumbnailUrl"].removeprefix("/api/media/")) as thumb:
            self.assertEqual(thumb.size, (320, 240))

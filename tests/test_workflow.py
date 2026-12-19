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

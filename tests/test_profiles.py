import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from blanket_run.demo import seed
from blanket_run.local_auth import LocalAuth
from blanket_run.photos import LocalPhotos
from blanket_run.routes import dispatch
from blanket_run.service import Problem, Service
from blanket_run.storage import LocalStore


class Profiles(unittest.TestCase):
    def setUp(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.store = LocalStore(Path(data.name) / "app.sqlite3")
        seed(self.store, include_fixture_profiles=False)
        self.auth = LocalAuth(self.store)
        self.service = Service(self.store, LocalPhotos(data.name), b"test secret")
        self.account = {"displayName": "Sam", "email": "sam@example.test", "password": "a test password"}

    def user(self, **details):
        return self.auth.user(self.auth.register(dict(self.account, **details))["token"])

    def request(self, user_id, method, path, body=None):
        return dispatch(self.service, user_id, method, path, {}, body or {})

    def test_selected_role_requires_shelter_assignment(self):
        with self.assertRaises(Problem):
            self.user(role="SHELTER_COORDINATOR")
        invitation = self.auth.invite("seva")
        user = self.user(role="SHELTER_COORDINATOR", shelterInvite=invitation)
        self.assertEqual(self.request(user, "GET", "/me")["shelterName"], "Seva Night Shelter")
        with self.assertRaises(Problem):
            self.request(user, "PATCH", "/me", {"shelterId": "umeed", "role": "VOLUNTEER"})
        self.assertEqual(self.request(user, "GET", "/me")["shelterId"], "seva")

    def test_privately_stored_details_and_photo(self):
        user = self.user(role="VOLUNTEER")
        other = self.user(role="VOLUNTEER", email="other@example.test")
        self.request(user, "PATCH", "/me", {"displayName": "Sam M.", "age": 24, "gender": "Man", "address": "Delhi"})
        image = io.BytesIO()
        Image.new("RGB", (400, 240), "navy").save(image, "PNG")
        self.request(user, "PUT", "/me/photo", {"photo": base64.b64encode(image.getvalue()).decode()})
        profile = self.request(user, "GET", "/me")
        self.assertEqual((profile["displayName"], profile["age"], profile["gender"], profile["address"]),
                         ("Sam M.", 24, "Man", "Delhi"))
        picture = base64.b64decode(profile["profilePhoto"].split(",")[1])
        with Image.open(io.BytesIO(picture)) as normalized:
            self.assertEqual((normalized.format, normalized.size), ("JPEG", (256, 256)))
        self.assertNotIn("profilePhoto", self.request(other, "GET", "/me"))
        self.assertNotIn("address", self.request(other, "GET", "/me"))
        self.request(user, "DELETE", "/me/photo")
        self.assertNotIn("profilePhoto", self.request(user, "GET", "/me"))

    def test_invalid_photo_and_profile_values(self):
        user = self.user(role="VOLUNTEER")
        for method, path, fields in (
            ("PUT", "/me/photo", {"photo": "not an image"}),
            ("PATCH", "/me", {"age": -1}),
            ("PATCH", "/me", {"gender": ["Man"]}),
        ):
            with self.assertRaises(Problem) as invalid:
                self.request(user, method, path, fields)
            self.assertEqual(invalid.exception.status, 400)

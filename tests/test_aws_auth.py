import json
import tempfile
import time
import unittest
from unittest.mock import patch

from blanket_run.aws import handler
from blanket_run.demo import seed
from blanket_run.invitations import invitation_key
from blanket_run.service import Service
from blanket_run.storage import LocalStore


class AwsAuth(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = LocalStore(folder.name + "/test.db")
        seed(self.store)
        app = patch("blanket_run.aws.application", return_value=Service(self.store, None, b"test"))
        app.start()
        self.addCleanup(app.stop)
        self.store.commit([("Users", dict(userId=invitation_key(code), shelterId="seva",
                                         expires=int(time.time()) + offset))
                           for code, offset in [("good", 600), ("old", -600)]])

    def request(self, sub, path="/me", body=None, use="access"):
        claims = dict(sub=sub, token_use=use, role="VOLUNTEER")
        context = dict(http=dict(method="POST" if body else "GET"), authorizer=dict(jwt=dict(claims=claims)))
        return handler(dict(requestContext=context, rawPath=path, body=json.dumps(body or {})), None)

    def test_protected(self):
        self.assertEqual(self.request(None)["statusCode"], 401)
        self.assertEqual(self.request("asha", use="id")["statusCode"], 401)
        self.assertEqual(self.request("unknown")["statusCode"], 403)
        self.assertEqual(self.request("asha")["statusCode"], 200)

    def test_invitation(self):
        def claim(sub, code, **extra):
            return self.request(sub, "/me/shelter-invitation",
                                dict(displayName="Test", shelterInvite=code, **extra))["statusCode"]
        self.assertEqual(claim(None, "good"), 401)
        self.assertEqual(claim("new", "good", role="VOLUNTEER", shelterId="umeed"), 400)
        self.assertEqual(claim("asha", "good"), 409)
        self.assertEqual(claim("new", "old"), 400)
        self.assertEqual(claim("new", "guess"), 400)
        self.assertEqual(claim("new", "good"), 200)
        self.assertEqual(claim("second", "good"), 400)
        profile = json.loads(self.request("new")["body"])
        self.assertEqual((profile["userId"], profile["shelterId"], profile["role"]),
                         ("new", "seva", "SHELTER_COORDINATOR"))
        self.assertEqual(self.request("new", "/listings", {"role": "VOLUNTEER"})["statusCode"], 403)

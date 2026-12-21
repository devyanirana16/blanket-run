import json
import os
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
        settings = patch.dict(os.environ, VOLUNTEER_SELF_SIGNUP="false")
        settings.start()
        self.addCleanup(settings.stop)
        self.store.commit([("Users", dict(userId=invitation_key(code), shelterId="seva",
                                         expires=int(time.time()) + offset))
                           for code, offset in [("good", 600), ("old", -600)]])

    def request(self, sub, path="/me", body=None, use="access", method=None):
        claims = dict(sub=sub, token_use=use, role="VOLUNTEER")
        context = dict(http=dict(method=method or ("POST" if body else "GET")),
                       authorizer=dict(jwt=dict(claims=claims)))
        return handler(dict(requestContext=context, rawPath=path, body=json.dumps(body or {}),
                            headers={"authorization": "Bearer test-access-token"}), None)

    def test_protected(self):
        self.assertEqual(self.request(None)["statusCode"], 401)
        self.assertEqual(self.request("asha", use="id")["statusCode"], 401)
        self.assertEqual(self.request("unknown")["statusCode"], 403)
        self.assertEqual(self.request("asha")["statusCode"], 200)

    @patch.dict(os.environ, VOLUNTEER_SELF_SIGNUP="true")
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

    def enroll(self, subject="new", **kwargs):
        return self.request(subject, "/me/volunteer-enrollment", method="POST", **kwargs)

    @patch("blanket_run.aws.cognito")
    def test_verified_volunteer_can_enroll_once(self, cognito):
        client = cognito.return_value
        attributes = dict(sub="new", email_verified="true", name="Winter Volunteer")
        client.get_user.return_value = {"UserAttributes": [dict(Name=k, Value=v) for k, v in attributes.items()]}
        self.assertEqual(self.enroll()["statusCode"], 403)
        self.assertNotIn("volunteerSignup", json.loads(self.request("new")["body"]))
        client.get_user.assert_not_called()

        with patch.dict(os.environ, VOLUNTEER_SELF_SIGNUP="true"):
            self.assertTrue(json.loads(self.request("new")["body"])["volunteerSignup"])
            self.assertEqual(self.enroll(None)["statusCode"], 401)
            self.assertEqual(self.enroll(use="id")["statusCode"], 401)
            self.assertEqual(self.enroll(body={"role": "SHELTER_COORDINATOR"})["statusCode"], 400)
            client.get_user.assert_not_called()
            for name, invalid in [("email_verified", "false"), ("sub", "someone-else")]:
                with self.subTest(name=name):
                    user_attributes = dict(attributes, **{name: invalid})
                    client.get_user.return_value = {
                        "UserAttributes": [dict(Name=k, Value=v) for k, v in user_attributes.items()]}
                    self.assertEqual(self.enroll()["statusCode"], 403 if name == "email_verified" else 401)
                    self.assertIsNone(self.store.get("Users", "new"))
            client.get_user.return_value = {
                "UserAttributes": [dict(Name=k, Value=v) for k, v in attributes.items()]}

            self.assertEqual(self.enroll()["statusCode"], 200)
            self.assertEqual(self.enroll()["statusCode"], 200)
            client.get_user.assert_called_with(AccessToken="test-access-token")
            self.assertEqual(self.store.get("Users", "new")["_revision"], 1)
            profile = json.loads(self.request("new")["body"])
            self.assertEqual((profile["role"], profile["displayName"], profile["collectionPointId"]),
                             ("VOLUNTEER", "Winter Volunteer", "lodge-01"))

    @patch.dict(os.environ, VOLUNTEER_SELF_SIGNUP="true")
    @patch("blanket_run.aws.verified_name", return_value="Winter")
    def test_volunteer_enrollment_cannot_replace_a_concurrent_shelter_assignment(self, verified_name):
        commit = self.store.commit
        coordinator = dict(userId="new", role="SHELTER_COORDINATOR", shelterId="seva", displayName="Shelter Staff")

        def insert_coordinator_first(changes):
            commit([("Users", coordinator)])
            commit(changes)

        with patch.object(self.store, "commit", side_effect=insert_coordinator_first):
            self.assertEqual(self.enroll()["statusCode"], 409)
        self.assertEqual(self.enroll()["statusCode"], 409)
        self.assertEqual(self.store.get("Users", "new"), dict(coordinator, _revision=1))

import tempfile
import unittest
from pathlib import Path

from blanket_run.demo import seed
from blanket_run.local_auth import LocalAuth
from blanket_run.service import Problem, SHELTER, VOLUNTEER
from blanket_run.storage import LocalStore


class LocalAccounts(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = LocalStore(Path(directory.name) / "accounts.sqlite3")
        seed(self.store)
        self.auth = LocalAuth(self.store)
        self.details = {"displayName": "Sam", "email": "sam@example.test", "password": "a safe test password"}

    def test_register_sign_in_and_sign_out(self):
        signup = self.auth.register(self.details)["token"]
        user = self.store.get("Users", self.auth.user(signup))
        self.assertEqual(user["role"], VOLUNTEER)
        self.assertIsNone(self.auth.user("demo:asha"))
        with self.assertRaises(Problem) as wrong:
            self.auth.sign_in(dict(self.details, password="incorrect"))
        self.assertEqual(wrong.exception.status, 401)
        session = self.auth.sign_in(dict(self.details, email="SAM@example.test"))["token"]
        self.assertEqual(self.auth.user(session), user["userId"])
        self.auth.sign_out(session)
        self.assertIsNone(self.auth.user(session))

    def test_shelter_invite_is_single_use(self):
        invite = self.auth.invite("seva")
        session = self.auth.register(dict(self.details, shelterInvite=invite))["token"]
        user = self.store.get("Users", self.auth.user(session))
        self.assertEqual((user["role"], user["shelterId"]), (SHELTER, "seva"))
        with self.assertRaises(Problem):
            self.auth.register(dict(self.details, email="other@example.test", shelterInvite=invite))

    def test_duplicate_account_leaves_invitation_usable(self):
        self.auth.register(self.details)
        invite = self.auth.invite("seva")
        with self.assertRaises(Problem) as duplicate:
            self.auth.register(dict(self.details, shelterInvite=invite))
        self.assertEqual(duplicate.exception.status, 409)
        self.auth.register(dict(self.details, email="new@example.test", shelterInvite=invite))

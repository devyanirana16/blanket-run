import unittest
from unittest.mock import patch

from blanket_run import aws


class ApiPreflightTests(unittest.TestCase):
    def test_preflight_succeeds_without_initializing_application(self):
        event = {"requestContext": {"http": {"method": "OPTIONS"}}, "rawPath": "/me"}
        with patch.object(aws, "application") as application:
            self.assertEqual(aws.handler(event, None), {"statusCode": 204, "body": ""})
            application.assert_not_called()

    def test_profile_still_requires_authentication(self):
        event = {"requestContext": {"http": {"method": "GET"}}, "rawPath": "/me"}
        with patch.object(aws, "application"):
            self.assertEqual(aws.handler(event, None)["statusCode"], 401)

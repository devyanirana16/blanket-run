"""Offline smoke test of a production build with simulated Cognito and Gateway."""
import base64
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

dist = Path("frontend/dist-auth-test")
calls = []
requests = []
assigned = False
volunteer = False
enrollments = 0


def token(kind):
    subject = "volunteer-sub" if volunteer else "test-sub"
    claims = dict(sub=subject, username=subject, token_use=kind,
                  iat=int(time.time()), exp=int(time.time()) + 3600)
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"e30.{payload}.signature"


def respond(route):
    global assigned, enrollments
    req = route.request
    url = urlsplit(req.url)
    if url.hostname == "lodge.example.test":
        return route.fulfill(path=dist / (url.path.strip("/") or "index.html"))
    if url.hostname == "api.example.test":
        assert req.headers["authorization"] == "Bearer " + requests[-1]
        if url.path == "/me/shelter-invitation":
            assert not volunteer
            assert req.post_data_json == dict(displayName="Winter", shelterInvite="example")
            assigned = True
        if url.path == "/me/volunteer-enrollment":
            assert volunteer and req.method == "POST" and req.post_data is None
            assert calls[-1] == "RespondToAuthChallenge" and "ConfirmSignUp" in calls
            assigned = True
            enrollments += 1
        if not assigned:
            return route.fulfill(status=403, json={"message": "Unassigned", "volunteerSignup": True})
        if url.path == "/me" and calls.count("InitiateAuth") == 1 and "retry" not in calls:
            calls.append("retry")
            return route.fulfill(status=401, json={})
        profile = (dict(userId="volunteer-sub", displayName="Mira", role="VOLUNTEER", collectionPointId="lodge-01")
                   if volunteer else dict(userId="test-sub", displayName="Winter", role="SHELTER_COORDINATOR",
                                          shelterId="seva"))
        return route.fulfill(json=dict(profile, items=[], listings=[]))
    assert url.hostname == "cognito-idp.us-east-1.amazonaws.com"
    action = req.headers["x-amz-target"].split(".")[-1]
    calls.append(action)
    data = {}
    if action == "SignUp":
        assert {a["Name"] for a in req.post_data_json["UserAttributes"]} == {"email", "name"}
        data = dict(UserConfirmed=False, UserSub="test-sub")
    elif action == "InitiateAuth" and req.post_data_json["AuthFlow"] == "USER_SRP_AUTH":
        data = dict(ChallengeName="PASSWORD_VERIFIER", Session="sample",
                    ChallengeParameters=dict(USER_ID_FOR_SRP="test-sub", USERNAME="test-sub",
                                             SALT="abcd", SRP_B="123456", SECRET_BLOCK="YQ=="))
    elif action in ("RespondToAuthChallenge", "InitiateAuth", "GetTokensFromRefreshToken"):
        requests.append(token("access"))
        data = dict(AuthenticationResult=dict(AccessToken=requests[-1], IdToken=token("id"),
                                              RefreshToken="sample", ExpiresIn=3600))
    elif action in ("ForgotPassword", "ResendConfirmationCode"):
        data = dict(CodeDeliveryDetails=dict(DeliveryMedium="EMAIL", Destination="w***"))
    route.fulfill(json=data)


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", args=["--enable-unsafe-swiftshader"])
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.route("**/*", respond)
    page.on("pageerror", lambda e: print(e))
    page.goto("https://lodge.example.test/")

    def click(name):
        page.get_by_role("button", name=name, exact=True).last.click()

    def fill(label, text):
        page.get_by_label(label, exact=True).fill(text)

    try:
        click("Create account")
        fill("Name", "Winter")
        fill("Email", "winter@example.test")
        fill("Password", "ExamplePassword1!")
        fill("Confirm password", "ExamplePassword1!")
        page.get_by_label("Account role").select_option("SHELTER_COORDINATOR")
        fill("Shelter invitation code", "example")
        click("Create an account")
        click("Resend code")
        fill("Email code", "123456")
        click("Verify email")
        click("Redeem invitation")
        page.get_by_role("button", name="Inventory").wait_for()
        assert len(requests) == 2
        page.reload()
        page.get_by_role("button", name="Inventory").wait_for()
        click("Sign out")
        click("Forgot password?")
        fill("Email", "winter@example.test")
        click("Send reset code")
        fill("Email code", "123456")
        fill("New password", "AnotherPassword1!")
        fill("Confirm password", "AnotherPassword1!")
        click("Reset password")
        fill("Password", "AnotherPassword1!")
        click("Sign in")
        page.get_by_role("button", name="Inventory").wait_for()
        assert "ConfirmForgotPassword" in calls and "ConfirmSignUp" in calls
        click("Sign out")
        page.get_by_role("dialog", name="Sign in").wait_for()
        page.reload()
        page.get_by_role("button", name="Create account", exact=True).wait_for()

        volunteer, assigned = True, False
        calls.clear()
        click("Create account")
        fill("Name", "Mira")
        fill("Email", "mira@example.test")
        fill("Password", "ExamplePassword1!")
        fill("Confirm password", "ExamplePassword1!")
        page.get_by_label("Account role").select_option("VOLUNTEER")
        click("Create an account")
        fill("Email code", "123456")
        click("Verify email")
        page.get_by_role("button", name="My donations").wait_for()
        assert enrollments == 1
        assert page.get_by_role("dialog", name="Lodge assignment").count() == 0
        page.reload()
        page.get_by_role("button", name="My donations").wait_for()
        assert enrollments == 1
    except Exception:
        print(page.locator("body").inner_text()[-500:])
        raise
    finally:
        print(calls)
        browser.close()

"""Run the local UI smoke test against a fresh demo database."""

import argparse
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:5174")
parser.add_argument("--chrome", default="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
parser.add_argument("--shelter-invite", required=True)
args = parser.parse_args()


def make_account(browser, name, invite=""):
    email = f"{uuid.uuid4().hex}@example.test"
    password = "A local test password"
    page = browser.new_context().new_page()
    page.goto(args.url)
    page.get_by_role("button", name="Create account", exact=True).click()
    form = page.get_by_role("dialog", name="Create an account")
    form.get_by_label("Name", exact=True).fill(name)
    form.get_by_label("Email", exact=True).fill(email)
    form.get_by_label("Password", exact=True).fill(password)
    form.get_by_label("Confirm password", exact=True).fill(password + " mismatch")
    form.get_by_label("Account role").select_option("SHELTER_COORDINATOR" if invite else "VOLUNTEER")
    if invite:
        form.get_by_label("Shelter invitation code").fill(invite)
    form.get_by_role("button", name="Create an account", exact=True).click()
    expect(form.get_by_role("alert")).to_have_text("Passwords do not match.")
    form.get_by_label("Confirm password", exact=True).fill(password)
    form.get_by_role("button", name="Create an account", exact=True).click()
    page.get_by_role("button", name="Sign out").click()
    form = page.get_by_role("dialog", name="Sign in")
    form.get_by_label("Email", exact=True).fill(email)
    form.get_by_label("Password", exact=True).fill(password)
    form.get_by_role("button", name="Sign in", exact=True).click()
    return page


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=args.chrome, headless=True)
    shelter = make_account(browser, "Priya", args.shelter_invite)
    inventory = shelter.get_by_role("heading", name="Winter supplies")
    expect(inventory).to_be_visible()
    expect(shelter.get_by_role("heading", name="Blue wool gloves")).to_be_visible()
    for title in ("Blue wool gloves", "Cream fleece blankets"):
        shelter.locator("article").filter(has_text=title).get_by_role("button", name="Add to cart").click()
    shelter.get_by_role("button", name="Cart · 2").click()
    shelter.get_by_role("checkbox", name="Include Cream fleece blankets").uncheck()
    shelter.get_by_role("spinbutton", name="Quantity").first.fill("4")
    shelter.get_by_role("button", name="Reserve 1 selected item").click()
    expect(shelter.locator(".order-detail").get_by_text("Ready for pickup")).to_be_visible()
    reference = shelter.locator(".order-detail h2").inner_text()

    volunteer = make_account(browser, "Asha")
    volunteer.get_by_role("button", name="Pickup orders").click()
    volunteer.get_by_role("button", name=reference, exact=False).click()
    volunteer.get_by_role("button", name="Start handoff").click()
    shelter.get_by_role("button", name="Get pickup code").click()
    code = shelter.locator(".pickup-code strong").inner_text()
    volunteer.get_by_role("textbox", name="Pickup code").fill(code)
    volunteer.get_by_role("button", name="Verify pickup").click()
    expect(volunteer.locator(".order-detail").get_by_text("Collected")).to_be_visible()
    expect(shelter.locator(".order-detail").get_by_text("Collected")).to_be_visible()

    shelter.get_by_role("button", name="Cart · 1").click()
    expect(shelter.get_by_role("heading", name="Cream fleece blankets")).to_be_visible()
    shelter.get_by_role("checkbox", name="Include Cream fleece blankets").check()
    shelter.get_by_role("button", name="Reserve 1 selected item").click()
    shelter.get_by_role("button", name="Cancel order").click()
    expect(shelter.get_by_role("dialog", name="Cancel this order?")).to_be_visible()
    shelter.get_by_role("button", name="No, keep order").click()
    shelter.get_by_role("button", name="Cancel order").click()
    shelter.get_by_role("button", name="Yes, cancel order").click()
    expect(shelter.locator(".order-detail").get_by_text("Cancelled")).to_be_visible()

    volunteer.get_by_role("button", name="My donations").click()
    volunteer.get_by_role("button", name="Add donation").click()
    volunteer.locator("input[type=file]").nth(1).set_input_files(
        Path("frontend/public/images/gloves.jpg").resolve()
    )
    volunteer.get_by_role("button", name="Use photo").click()
    volunteer.get_by_role("textbox", name="Title").fill("Browser smoke photo")
    volunteer.get_by_label("Category").select_option("GLOVES")
    size = volunteer.get_by_role("combobox", name="Size")
    expect(size.get_by_role("option")).to_have_text(["Choose a size", "XS", "S", "M", "L", "XL", "One Size"])
    size.select_option("M")
    volunteer.get_by_role("spinbutton", name="Number of pairs").fill("3")
    volunteer.get_by_role("button", name="Publish listing").click()
    expect(volunteer.get_by_role("heading", name="Browser smoke photo")).to_be_visible()
    shelter.get_by_role("button", name="Inventory").click()
    expect(shelter.get_by_role("heading", name="Browser smoke photo")).to_be_visible()
    browser.close()
    print("Browser smoke passed: checkbox checkout, pickup code, cancellation, image upload and publish.")

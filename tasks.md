# Blanket Run implementation checklist

Use [requirements.md](requirements.md) for scope and acceptance criteria and [design.md](design.md) for the architecture, API contracts, and data model. Dates and times are IST.

| Milestone | Target | Exit criterion |
|---|---|---|
| Foundation and first reservation | Thu, Dec 17 | Through the deployed app, a volunteer publishes a listing with a sample photo and a shelter reserves it. |
| Checkout and verified pickup | Fri, Dec 18 | Two shelters compete for stock, one reservation succeeds, and the assigned volunteer completes it with the shelter’s pickup code. |
| Real photos and winter UI | Sat, Dec 19 | A volunteer publishes a listing using a phone photo. Both dashboards work on a phone and the agreed UI interactions are in place. |
| Verification and submission | Sun, Dec 20 | The deployed demo passes the acceptance checks. Aim to submit by 8:00 p.m. as a buffer. |

## 1. Foundation and first reservation

- [ ] **T01 · Scaffold and deploy the app.** Set up React, the Python Lambda handlers, and the AWS SAM template. Provision Cognito, the API authorizer, the five DynamoDB tables and required indexes, the private S3 bucket, and backend permissions. Deploy a minimal frontend through Amplify Hosting and confirm it reaches the API. Keep the OTP signing secret in Secrets Manager and add structured logs that omit sensitive values. **Done when** the app and API deploy from documented configuration. (`AWS-01`, `SEC-01`, `SEC-02`, `SEC-04`)
- [ ] **T02 · Set up sign-in and role routing.** Add Cognito email verification and sign-in, `GET /me`, and the two dashboards. Seed the lodge, two shelters, one coordinator per shelter, and two volunteers at the lodge. Derive roles and memberships from the stored profile. **Done when** the four demo accounts land in the right views and protected routes enforce role and membership checks. **Depends on T01.** (`AUTH-01`, `AUTH-02`, `AUTH-03`, `AUTH-04`, `AUTH-05`)
- [ ] **T03 · Build the listing and inventory slice.** Add volunteer-owned draft creation, editing, publishing, and **My Donations**. Validate listing details and initialize stock counters at publication. Render published listings with category and size filters, pagination, and availability. Derive pair labels from the category. Use a validated sample photo to exercise this slice until real uploads are integrated. **Done when** a volunteer can publish five pairs of gloves and a shelter can see them in inventory. **Depends on T02.** (`LIST-01`, `LIST-02`, `LIST-03`, `LIST-08`, `INV-01`, `SEC-03`)
- [ ] **T04 · Write and connect the reservation transaction.** Implement `POST /orders` with server-side validation, receipt snapshots, conditional stock updates, and one order record per checkout ID. Recover an existing order after an uncertain response and distinguish stock conflicts from retryable service failures. Connect a minimal shelter cart and order confirmation. **Done when** a shelter can reserve one listing in the deployed app and stock and order records agree. **Depends on T03.** (`CART-03`, `CART-04`, `CART-05`, `CART-06`, `INV-01`, `INV-02`, `PICK-07`)

## 2. Checkout, cancellation, and verified pickup

- [ ] **T05 · Finish checkbox checkout and order views.** Scope the browser cart to the coordinator and shelter. Add quantity edits, removal, checkboxes, and out-of-stock states. Send only checked lines. Preserve the cart on conflict and leave unchecked lines after success. Add the shelter’s order history and the lodge’s pickup queue. **Done when** a shelter can check one line, leave another in its cart, and see the reservation and pickup details. **Depends on T04.** (`CART-01`, `CART-02`, `CART-03`, `CART-04`, `CART-05`, `AUTH-03`, `AUTH-04`, `AC-02`)
- [ ] **T06 · Implement cancellation and handoff assignment.** Cancel a ready order and release stock in one transaction. Claim a ready order for exactly one eligible volunteer. Handle repeated requests and a cancellation racing with a claim. **Done when** a double cancellation restores stock once and a second volunteer cannot take over a claimed order. **Depends on T04.** (`PICK-01`, `PICK-05`, `INV-01`, `AC-04`, `AC-06`)
- [ ] **T07 · Issue and verify pickup codes.** Implement the shelter-only issuance endpoint, digest storage, expiry, attempt limits, and code replacement using the limits in the design. Restrict verification to the assigned volunteer. Verify and consume the code, complete the order, and update fulfillment counters together. Add the shelter’s code panel and the volunteer’s verification form. **Done when** an invalid or expired code leaves stock reserved and a valid code completes the handoff once. **Depends on T05 and T06.** (`PICK-02`, `PICK-03`, `PICK-04`, `SEC-02`, `AC-05`, `AC-07`)
- [ ] **T08 · Handle a pickup issue.** Add **Report an issue** for the owning shelter during handoff and show the report to both roles. Block fulfillment while the issue is open and keep the items reserved. **Done when** a reported issue blocks a later verification request even if the code is valid. **Depends on T07.** (`PICK-06`, `AC-08`)
- [ ] **Handle changes after departure.** Claim a delivery, accept reduced quantities from the owning shelter, and hold returned stock until a second volunteer submits a matching blind count at the lodge. Verify partial returns, full cancellation, a mismatched count, and the race between a change request and a delivery confirmation. (`PICK-08`–`PICK-10`, `AC-10`)
- [ ] **Resolve a mismatched return.** Let the receiving volunteer restock verified units, mark shortages missing, and record an open dispute naming the delivery volunteer. Verify that the stock update and dispute are atomic and safe to retry. (`PICK-11`, `AC-11`)

## 3. Real photos and winter UI

T09 can run alongside checkout and pickup work once listing drafts exist. The landing page can run alongside both after the app is scaffolded.

- [ ] **T09 · Add camera, gallery, and thumbnail processing.** Add the phone camera and gallery controls, preview, retake, and upload states. Authorize each direct S3 upload for the current draft. Validate JPEG or PNG content and size, correct orientation, and generate the display image and 320 × 240 thumbnail. Guard against duplicate processing events and stale results after replacement. **Done when** a phone capture and retake publish the latest thumbnail and a renamed non-image is rejected. **Depends on T03.** (`LIST-04`, `LIST-05`, `LIST-06`, `SEC-04`, `AC-01`, `AC-09`)
- [ ] **T10 · Add editable category suggestions.** Connect Rekognition label detection and map usable labels to app categories. Allow the volunteer to confirm or change a suggestion. Keep manual selection available while the model runs or if it fails. Ignore suggestions from a replaced photo. **Done when** both a useful suggestion and a failed classification allow publication. **Depends on T09.** (`LIST-07`)
- [ ] **T11 · Build the cartoon winter landing page.** Implement the lodge, lantern, rocking chairs, snowfall, and role entry points using the accepted mockup as reference. Provide a static treatment for reduced motion and confirm the sign-in buttons work on mobile and with a keyboard. **Depends on T02.** (`UX-01`, `UX-05`)
- [ ] **T12 · Finish inventory, loader, and cancellation UI.** Add the scrollable cream-and-pine grid and CSS card lift on hover. Keep listing information and actions visible on touch and keyboard. Show clothes dropping into a small box while reserving, close the box on confirmation, and use the sleigh when checking an interrupted reservation. Put the sad Santa-hat reindeer in the **Cancel this order?** confirmation, with **No, keep order** and **Yes, cancel order**. Add loading, empty, and error states across both dashboards. **Done when** both cancel choices behave correctly and reduced-motion mode keeps all controls usable. **Depends on T05, T06, and T09.** (`UX-02`, `UX-03`, `UX-04`, `UX-05`, `AC-06`)

If time gets tight, keep mobile photo upload, manual category selection, selected-item checkout, cancellation, and OTP pickup working end to end. Use the accepted cartoon lodge art as a still if building the full animated scene would put the demo at risk.

## 4. Acceptance and submission

- [ ] **T13 · Run the deployed acceptance suite.** Save actual outcomes for the nine checks below. Use separate signed-in sessions and issue competing requests concurrently. Recheck the persisted order and quantities after refresh. **Depends on T05–T09 and T12.**
- [ ] **T14 · Prepare the demo and README.** Document setup, AWS services, team contributions, tools, and known limitations. Reset demo stock and verify all four demo accounts. In the recording, show the phone photo, checkbox cart, competing reservations, and verified pickup. Keep the YouTube demo under three minutes. **Depends on T13.**
- [ ] **T15 · Submit.** Check the public repo and YouTube links in a signed-out browser. Submit the repo, short write-up, and public or unlisted demo through the official form. Save the confirmation. **Depends on T14.**

| Check | Expected result |
|---|---|
| AC-01 | The latest phone photo appears in inventory with five pairs available. |
| AC-02 | The checked item is reserved and the unchecked item stays in the cart. |
| AC-03 | Competing reservations cannot oversell stock. An identical retry creates no duplicate. A conflicting line in a multi-line checkout leaves all quantities unchanged. |
| AC-04 | Exactly one volunteer claims the same handoff. |
| AC-05 | Wrong, expired, and replaced codes cannot collect an order. A valid code fulfills stock exactly once. |
| AC-06 | **No** keeps the reservation. **Yes** releases stock before handoff. A cancel-versus-claim race produces one outcome. |
| AC-07 | Another shelter cannot access the order or issue its code. Volunteer responses omit private verification data. |
| AC-08 | An open issue blocks completion and stock remains reserved. |
| AC-09 | A renamed non-image is rejected, and listing-title markup displays as plain text. |
| AC-10 | A second volunteer verifies the physical return without seeing expected quantities. A mismatch leaves stock reserved. A match releases only the returned quantities. |
| AC-11 | A receiving volunteer restocks the items in hand and files a dispute for any missing or excess items. |

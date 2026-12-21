# Blanket Run requirements

**Status:** Draft for review  
**Scope:** Winter Hacks MVP, December 17–20, 2026, IST

## 1. Product goal

Blanket Run helps shelters reserve donated winter clothing and collect it from one central donation lodge. Volunteers list clothing already at the lodge. Shelter coordinators choose which items to reserve from their cart. The volunteer on duty hands over the order after the shelter checks the package and shares a one-time pickup code.

The MVP should demonstrate one complete flow on AWS, from taking a listing photo on a phone to completing a verified pickup, including what happens when two shelters compete for the same stock.

## 2. Users and permissions

| ID | Requirement |
|---|---|
| AUTH-01 | Provide one sign-in flow using Cognito. Support email and password with email verification at signup. Route signed-in users to the dashboard for their assigned role. |
| AUTH-02 | Support two app roles, Volunteer and Shelter Coordinator. Assign each volunteer to a collection point and each shelter coordinator to a shelter. Users cannot choose or change these assignments through the app. |
| AUTH-03 | Shelter coordinators can browse published inventory, use a cart, and access orders for their own shelter. Multiple coordinators from the same shelter share that shelter’s order history. Record who placed each order. |
| AUTH-04 | Volunteers can manage their own listings and see pickup orders at their assigned collection point. The on-duty volunteer can handle an order containing listings created by other volunteers. |
| AUTH-05 | Prepare one volunteer and two coordinators from different shelters for the demo. Use a second volunteer at the same lodge to test competing handoff claims. |
| AUTH-06 | When demo volunteer self-service is enabled, a user can choose Volunteer, verify their email, and join the default lodge without manual approval. Shelter coordinator enrollment requires a valid invitation. |

## 3. Listings and mobile photo capture

| ID | Requirement |
|---|---|
| LIST-01 | A volunteer can create a draft and publish a listing for an item or a batch of the same type and size that is physically at the lodge. The volunteer checks the items and counts the stock before publishing. |
| LIST-02 | Require a title, confirmed category, size, positive whole-number quantity, and one valid photo to publish. The title identifies the item, such as **Blue wool gloves**, and the category groups it for browsing and quantity labels. |
| LIST-03 | Support blankets, jackets, sweaters, caps, gloves, socks, and an **Other** category for additional winter items. Count gloves and socks in pairs and other categories individually. Derive the quantity label from the category. Omit unit and condition fields from the listing form and order items. |
| LIST-04 | Offer **Take photo** on supported phones and **Choose from gallery**. Give the volunteer a preview and let them accept, retake, or replace the photo. Closing the camera or retrying an upload preserves the draft inputs. |
| LIST-05 | Validate the image before publishing. The prototype accepts JPEG and PNG up to 5 MB. Show readable errors for unsupported, oversized, corrupted, or interrupted uploads. A stale processing result from a replaced photo must not attach to the draft. |
| LIST-06 | Generate a 320 × 240 inventory thumbnail that preserves the photo’s proportions and corrects orientation. Keep a larger validated photo available in the item detail view. |
| LIST-07 | Offer an editable category suggestion when image classification is available. The volunteer confirms the category before publishing. Manual category selection is always available and is the demo fallback. |
| LIST-08 | Show published listings with a photo, title, size, category, and available quantity. Shelters can filter by size and category. A published listing with zero stock shows **Out of stock**. Drafts are visible to their volunteer owner. |

## 4. Cart, checkout, and stock

| ID | Requirement |
|---|---|
| CART-01 | A shelter coordinator can add listings to a browser-side cart, edit quantities, remove lines, and choose which lines to include using checkboxes. Adding an item to the cart does not reserve it. |
| CART-02 | Show current availability on each cart line. A zero-stock line stays visible with an **Out of stock** label and a disabled checkbox. If the requested quantity exceeds stock, show how many remain and require the user to lower the quantity or leave the item unchecked. |
| CART-03 | Reserve all checked lines in one order when the shelter confirms checkout. Validate that at least one line is selected, all quantities are positive whole numbers, and all selected listings are published at the order’s collection point. |
| CART-04 | Reserve the selected quantities and create the order together only if enough stock exists for every selected line. If any selected item runs short, reserve nothing, preserve the cart, highlight the affected line, and let the shelter adjust or uncheck it before trying again. |
| CART-05 | After success, remove the reserved lines from the cart and leave unchecked lines as they were. Display the order reference, items and quantities, lodge address, and pickup hours. The order is immediately **Ready for pickup**. |
| CART-06 | Retrying the same checkout after an uncertain response returns the same order and never reserves stock twice. A revised selection after a confirmed stock conflict is a new checkout attempt. |
| INV-01 | For a published listing, available + reserved + fulfilled + missing equals the quantity listed. Checkout moves units to reserved and verified handoff moves them to fulfilled. Cancellation before handoff or a verified return releases stock to available. A disputed return moves a verified shortage to missing, where it is unavailable for new reservations. No counter may become negative. |
| INV-02 | When two shelters compete for insufficient stock, commit only reservations the available quantity can satisfy. A failed checkout must create neither an order nor an inventory change. |

## 5. Pickup, cancellation, and issues

| Order status | Meaning |
|---|---|
| `READY_FOR_PICKUP` | Checkout succeeded and the items are reserved. |
| `HANDOFF_IN_PROGRESS` | A volunteer at the lodge has claimed the order. |
| `OUT_FOR_DELIVERY` | The assigned volunteer has confirmed taking the reserved items from the lodge. |
| `RETURN_PENDING` | The shelter reduced its requested quantities while the order was out. The affected delivery is on hold and the stock is still reserved. |
| `COLLECTED` | The assigned volunteer verified the shelter’s pickup code and the items were marked fulfilled. |
| `CANCELLED` | The shelter cancelled before handoff or the volunteer confirmed that every item was returned to the lodge. |

| ID | Requirement |
|---|---|
| PICK-01 | The lodge queue shows ready orders and their references, shelter names, items, and quantities. The on-duty volunteer finds the order by reference and chooses **Start handoff**. Only one volunteer can claim it. |
| PICK-02 | After handoff starts, an authenticated coordinator from the owning shelter can request the order-specific pickup code in **My Orders**. Show the code when issued. The shelter checks the package before sharing it with the volunteer. |
| PICK-03 | Only the volunteer who claimed the order can submit its pickup code. The code is short-lived, single-use, subject to attempt limits, and invalidated when replaced. A wrong, expired, or superseded code leaves stock reserved and the handoff incomplete. |
| PICK-04 | On successful verification, consuming the code, completing the order, and marking the quantities fulfilled happen together. Repeating the completion must not move stock again. Both roles see **Collected** and the order stays in history. |
| PICK-05 | A shelter can cancel its own order while it is **Ready for pickup**. Cancellation and stock release happen together. If cancellation and **Start handoff** race, only one transition succeeds. |
| PICK-06 | During handoff, the shelter can **Report an issue** if items are missing or the package was not received. Record the issue on the order, surface it to both parties, block OTP completion while it is open, and keep the stock reserved. The donation drive organizer handles physical review outside the prototype. |
| PICK-07 | Store each order line’s listing ID, quantity, title, category, and size at checkout. The receipt preserves what was reserved even if the listing’s display details later change. Record who placed the order, who claimed handoff, and the relevant event timestamps. |
| PICK-08 | A lodge volunteer may claim a ready order by confirming departure with the bundle. Only one volunteer can claim it, whether another volunteer starts pickup or delivery. |
| PICK-09 | While the order is out for delivery, its shelter can reduce any quantity. Reducing every line to zero requests cancellation. The assigned volunteer brings the removed items back to the lodge. A different volunteer receives the item names and sizes and enters their own count for each line. The count screen and its API responses omit expected quantities. |
| PICK-10 | A matching count releases the returned quantities exactly once. After a mismatch, the assigned volunteer can prepare a recount, or the receiving volunteer can restock the verified units and file a dispute. A partial return allows the remaining items to be delivered with a fresh code. Returning the whole order or settling its return through a dispute cancels the delivery if no items remain. Additional supplies require a new reservation. |
| PICK-11 | A return dispute records the order, receiving volunteer, assigned delivery volunteer, restocked and discrepant quantities per listing, and notes. Restocking and dispute creation commit together. Excess items are flagged and require separate intake before they can become available. |

## 6. Interface and interaction

| ID | Requirement |
|---|---|
| UX-01 | The landing page uses the agreed cartoon 3D winter lodge style, with snowflakes, warm lantern light, rocking chairs, and clear entry points for donors and shelters. |
| UX-02 | The inventory is light and smoothly scrollable. Listing cards lift or tilt on hover and the photo appears raised. Title, size, stock, and cart actions are visible without hover. Phone and keyboard users can perform the same actions, and reduced-motion mode uses a static treatment. |
| UX-03 | While a new reservation is pending, show winter clothes dropping into a small box on the reserve button. Show stock conflicts and successful orders as soon as the server responds. On the new order, let the box close once. Keep the sleigh for checking an interrupted reservation and use still illustrations with reduced motion. |
| UX-04 | Clicking **Cancel order** opens a yes/no confirmation popup with the sad reindeer in a Santa hat. **No, keep order** closes it and keeps the reservation. **Yes, cancel order** submits cancellation. |
| UX-05 | Show meaningful loading, empty, success, and error states for the inventory, upload, checkout, and pickup flows. Show order status consistently across the two dashboards. |

## 7. Security and platform constraints

| ID | Requirement |
|---|---|
| SEC-01 | Browsers use the API. Backend permissions control database access. The API checks the signed-in identity, role, and record ownership or lodge membership on each protected action. |
| SEC-02 | Use explicit API response fields. Keep the pickup code verifier and private verification fields server-side, and return the actual code only to the authorized shelter coordinator at issuance. Keep passwords and sign-in OTPs in the authentication service. |
| SEC-03 | Use fixed DynamoDB expressions with bound values. Use parameterized statements if PartiQL is used. Validate request types, quantities, IDs, and allowed fields on the server. Render user-entered text as plain text. |
| SEC-04 | Keep image storage private and scope upload authorization to the volunteer’s draft and the current upload. Validate photo size and content before making an image available. |
| AWS-01 | The agreed stack is React, Cognito, API Gateway, Lambda, DynamoDB, and S3. The five application records are Users, Shelters, CollectionPoints, Listings, and Orders. Orders hold line items and pickup verification state. The browser cart becomes an order at checkout. |

## 8. Acceptance tests and demo

| ID | Scenario | Pass condition |
|---|---|---|
| AC-01 | A volunteer uses their phone camera, retakes the photo, and publishes five pairs of gloves. | The shelter sees the latest thumbnail, correct item details, and **5 pairs available**. |
| AC-02 | Shelter A checks four pairs of gloves and leaves another item unchecked. | One order holds four pairs, the unchecked item stays in the cart, and one pair remains available. |
| AC-03 | Shelters A and B concurrently try to reserve four of the same five pairs. | One succeeds, the other sees the updated availability, and the failed attempt creates no order or hold. Retrying the successful checkout creates no duplicate. |
| AC-04 | Two volunteers at the lodge both try to start the same handoff. | Exactly one claims it. The other cannot verify the pickup code. |
| AC-05 | The assigned volunteer submits a wrong or expired code, then a valid code issued to the shelter. | The wrong or expired code leaves the order incomplete. The valid code marks it **Collected** and moves four pairs to fulfilled. One pair remains available. Reuse has no effect. |
| AC-06 | The shelter opens the cancellation popup and chooses **No**, then reopens it and chooses **Yes** before handoff. | The first action keeps the reservation. The second cancels it and restores the stock exactly once. |
| AC-07 | Shelter B opens Shelter A’s order or tries to request its code. | The API denies both actions. Volunteer order responses expose neither the code nor its verifier. |
| AC-08 | The shelter reports a problem during handoff. | Both parties can see the issue. OTP completion is blocked and the units remain reserved. |
| AC-10 | The shelter reduces or cancels an order after departure. | The assigned volunteer sees the return list and marks it brought back. A second volunteer counts each item without seeing the expected quantities. A mismatch keeps the stock reserved. A match releases only the returned quantities and allows fulfillment of the remaining delivery. |
| AC-11 | A lodge volunteer counts two of three blankets and files a dispute. | The two blankets are available, one is marked missing, and the dispute identifies both volunteers. Retrying the report cannot credit stock again. |
| AC-09 | A volunteer uploads a renamed non-image and enters markup in a listing title. | The file is rejected, and the title is displayed as plain text. |

The working demo should show the deployed AWS flow from photo to reservation to verified pickup. Show the competing-stock case and which unchecked item stayed in the cart. Submission includes a public repository, a short write-up, and a YouTube demo under three minutes. [Winter Hacks rules](https://www.wemakedevs.org/aws/winter/rules)

## 9. Scope boundaries and review notes

- One donation lodge, one pickup location per order, and automatic reservations. No delivery routing, third app role, or manual reservation approval.
- One photo per listing. Automatic item counting, condition grading, and a full dispute-resolution workflow are outside the MVP.
- The pickup code is issued in the shelter dashboard. Email verification at signup is a separate Cognito flow.
- Exact pickup code expiry and attempt limits, infrastructure and API details, and implementation sequencing belong in the design and tasks documents after this requirements review.

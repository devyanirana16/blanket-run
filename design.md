# Blanket Run technical design

**Status:** Draft for review  
**Requirements:** [requirements.md](requirements.md)

## 1. Architecture

Blanket Run uses one collection point and two roles. A React app serves the public landing page, the volunteer dashboard, and the shelter dashboard. Amazon Cognito handles email verification and sign-in. An API Gateway HTTP API forwards authenticated requests to Python Lambda functions. DynamoDB stores the application records, and a private S3 bucket holds donation images.

```mermaid
flowchart LR
    UI["React app"] --> Auth["Cognito"]
    UI --> API["API Gateway"]
    API --> Lambda["API Lambda"]
    Lambda --> DB["DynamoDB"]
    Lambda --> S3["Private S3"]
    UI -->|"Signed upload and image URLs"| S3
    S3 -->|"Incoming image event"| Worker["Image Lambda"]
    Worker --> DB
    Worker --> S3
```

Deploy the React static build through Amplify Hosting and define the API, Cognito, tables, bucket, and Lambda configuration in an AWS SAM template. Use one AWS Region and a single demo environment. Store the pickup signing secret in Secrets Manager and give only the backend role permission to read it. CloudWatch logs include route, request ID, order ID where applicable, and outcome. Omit tokens, pickup codes, and signed URLs from logs. Document environment variables, deployment, and sample account setup in the repo README.

## 2. Authentication and authorization

Use one Cognito user pool with an email sign-up and verification flow. Use Amplify Auth with SRP in the winter account form. The browser sends the Cognito access token to the API. Configure a JWT authorizer with the pool issuer and app client audience, and verify that the token presented to protected routes is an access token. Load the application profile using the verified token’s `sub`. A verified Cognito account without an assigned profile sees an account setup message.

When `VolunteerSelfSignup` is enabled for the demo, the signup form calls `POST /me/volunteer-enrollment` after email verification and sign-in. The route verifies the current Cognito subject and email, uses the Cognito name, and conditionally creates one profile at the default lodge. An existing profile retains its role and assignment. Shelter coordinators redeem an invitation separately.

| Action | API authorization |
|---|---|
| Read published inventory | Shelter coordinators with an assigned shelter. |
| Read or manage a draft | The volunteer who owns it, at their assigned collection point. |
| Create, read, cancel, or report an issue on a shelter order | A coordinator belonging to the shelter that owns the order. Derive the shelter from their profile. |
| View the lodge pickup queue or claim an order | A volunteer assigned to the order’s collection point. |
| Request the pickup code | A coordinator for the owning shelter, after a volunteer claims the order. |
| Verify the pickup code | The volunteer assigned to that handoff. |

The API gets ownership and role from stored records and returns explicit response fields. Order reads omit `pickupVerification`. Only the successful code issuance response returns the digits. Use fixed DynamoDB expressions with bound values. Choose any filter or attribute name from a server-defined set. Validate request fields and types before writing, and render listing titles and issue text as plain text.

## 3. DynamoDB data model

| Table | Primary key | Stored data and access patterns |
|---|---|---|
| `Users` | `userId` | Cognito `sub`, display name, role, shelter or collection-point ID, timestamps. Read by authenticated user ID. |
| `Shelters` | `shelterId` | Shelter name, address, timestamps. Read by ID for the dashboard and order views. |
| `CollectionPoints` | `collectionPointId` | Lodge name, address, pickup hours, pickup instructions, timestamps. Seed one lodge. |
| `Listings` | `listingId` | Creator ID, collection-point ID, draft or published status, title, category, size, stock counters, photo metadata, timestamps. Index by creator for **My Donations** and by collection point for inventory. Query the lodge inventory with pagination and apply category and size filters server-side. |
| `Orders` | `orderId` | Shelter ID, placing user ID, collection-point ID, status, item snapshots, pickup details, assigned volunteer, optional issue, verification state, timestamps. Index by shelter ID and creation time for **My Orders**, and by collection-point ID with status and creation time for the lodge queue. |

Each order line stores `listingId`, `quantity`, `title`, `category`, and `size`. Derive pairs or individual items from the saved category. Copy the lodge’s pickup address, hours, and instructions into the order at checkout so the confirmation has the details shown when it was placed. Use the same order ID for retries and as the source of a short display reference. Reference lookup in the lodge queue uses the lodge’s own orders. If a short reference overlaps, show matching orders with shelter name and time so the volunteer can choose the right one.

Index-backed views may lag briefly after a write. A successful write returns the updated order so the initiating screen can update immediately. An order detail or retry check uses a strongly consistent base-table read. Queue and inventory views refresh from the API. The write conditions decide whether stock or the order state is current. [DynamoDB read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html)

## 4. API contracts

Use JSON bodies and return field errors for invalid input, a stock or state conflict for an action that can no longer complete, and a retryable error for transient service failures. An order outside the caller’s scope returns **404**. An action outside the caller’s role returns **403**. Check authorization again on every mutation.

| Method and route | Contract |
|---|---|
| `POST /me/shelter-invitation` | AWS only. Redeem a single-use invitation for an unassigned subject. |
| `GET /me` | Return profile, role, and the assigned shelter or lodge information. |
| `POST /listings` | Create an empty draft owned by the signed-in volunteer. Return its ID. |
| `GET /listings` | Return published inventory with optional category and size filters and a page token. A volunteer view returns that volunteer’s listings and drafts. |
| `GET /listings/{id}` | Return listing details and approved photo URLs or the volunteer’s current draft and upload status. |
| `POST /listings/{id}/photo-upload` | Allocate a new upload attempt for the owner’s draft. Return the upload ID and signed S3 form fields. |
| `PATCH /listings/{id}` | Save editable details. Optionally publish after validating the photo and required fields. Publishing initializes stock counters. |
| `POST /orders` | Accept a client-generated `orderId` and selected `items: [{listingId, quantity}]`. Return the reserved order or a stock conflict with current availability for affected lines. |
| `GET /orders` and `GET /orders/{id}` | Return shelter history or the lodge pickup queue and order details, scoped to the caller. |
| `POST /orders/{id}/cancel` | Cancel a ready reservation and release its stock. Return the cancelled order. |
| `POST /orders/{id}/handoff` | Claim a ready order for the signed-in lodge volunteer. Return the assigned handoff. |
| `POST /orders/{id}/pickup-code` | Issue or replace the code for the owning shelter. Return `code` and `expiresAt` with caching disabled. |
| `POST /orders/{id}/verify-pickup` | Accept a six-digit string from the assigned volunteer. Return the collected order on success. |
| `POST /orders/{id}/issue` | Record a shelter-reported issue during handoff. Return the order with its issue and current status. |
| `POST /orders/{id}/start-delivery` | Claim a ready order and record the assigned volunteer’s departure with the bundle. |
| `POST /orders/{id}/change-delivery` | The owning shelter submits the quantities to keep for each order line, a change ID, and the preceding change ID when applicable. Pause delivery, invalidate the current code, and record which quantities must come back. |
| `POST /orders/{id}/return-arrived` | The assigned volunteer marks the bundle brought back to the lodge and opens an independent count for the return. After a discrepancy, this action opens a new count. |
| `POST /orders/{id}/confirm-return` | A different volunteer at the same lodge submits a count for every return line using the return and receipt IDs. The server compares each line to the expected quantity. A match releases stock and resumes the smaller delivery or cancels the order. |
| `POST /orders/{id}/report-return-dispute` | The volunteer who submitted the mismatched count records notes and confirms the physical quantities. The server uses that saved count to credit units belonging to the order, marks shortages missing, and records excess for separate intake. |

## 5. Photo capture and processing

1. React offers two inputs. **Take photo** uses `capture="environment"` on supported phones, and **Choose from gallery** uses an ordinary file picker. Show a local preview, preserve draft fields on dismissal, and upload after **Use photo**.
2. The API verifies draft ownership, creates a fresh upload ID and object key, and returns a short-lived presigned S3 POST. The form policy limits object size to **5 MB** and scopes the key to the attempt. The bucket accepts browser uploads from the app origin. [Boto3 presigned POST](https://docs.aws.amazon.com/boto3/latest/reference/services/s3/client/generate_presigned_post.html)
3. The image Lambda handles S3 events from the incoming prefix. Use bucket versioning and pin the first processed object version for the current upload. Read that version explicitly. Duplicate events can safely write the same derived files. Updates to the listing require that the attempt and version are still current. Write the derived files outside the incoming prefix. [S3 event notifications](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html)
4. Decode and validate JPEG or PNG contents and pixel dimensions. Correct EXIF orientation and re-encode the display image and a **320 × 240** thumbnail with padding as needed. Uploads transition through **Uploading**, **Processing**, **Ready**, or **Failed**. The React draft refreshes image status while the volunteer edits. An interrupted or failed upload can be replaced with a fresh attempt.
5. Try Amazon Rekognition label detection for category suggestions. Map only supported labels with sufficient confidence to the app’s categories. Mark the photo ready independently. If a suggestion arrives after the volunteer has chosen a category, show it as an option and preserve the volunteer’s selection. Serve ready images through short-lived signed reads. [Amazon Rekognition labels](https://docs.aws.amazon.com/rekognition/latest/dg/labels.html)

## 6. Checkout and inventory transactions

Keep the cart in local browser storage scoped to the signed-in coordinator and shelter. On opening the cart, refresh current quantities. In checkout, send only checked lines. Allow up to **20 distinct listings per order** for the prototype. Reject duplicate listing IDs in an API request. Multiple adds of the same listing combine into one line in the UI.

For a checkout attempt, persist its ID and submitted selection until the outcome is known. Validate the selection, read the listings, and create their receipt snapshots server-side. Use a DynamoDB transaction for the following writes:

- Update each listing only when it is published, belongs to the order’s lodge, and has sufficient available stock. Decrease available and increase reserved by the same quantity.
- Create the order as `READY_FOR_PICKUP` only if its ID is unused. Store a fingerprint of the sorted listing IDs and quantities and record the placing user and shelter.

Check an existing order against the caller, shelter, and submitted fingerprint before returning it for a retry. A matching retry returns the existing order. A mismatched request gets an ID conflict. After a transaction conflict, check whether the matching order already exists. Retry transient conflicts briefly, then return a retryable result. If stock is insufficient, use current base-table reads to identify affected lines and preserve the UI cart. The next edited selection gets a new ID. [DynamoDB TransactWriteItems](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_TransactWriteItems.html)

### Order state and stock changes

```mermaid
stateDiagram-v2
    [*] --> ReadyForPickup: Checkout commits
    ReadyForPickup --> HandoffInProgress: Volunteer claims
    ReadyForPickup --> OutForDelivery: Volunteer confirms departure
    ReadyForPickup --> Cancelled: Shelter cancels
    HandoffInProgress --> Collected: Pickup code verified
    OutForDelivery --> Collected: Pickup code verified
    OutForDelivery --> ReturnPending: Shelter reduces quantities
    ReturnPending --> OutForDelivery: Surplus returned
    ReturnPending --> Cancelled: Entire bundle returned
    ReturnPending --> OutForDelivery: Dispute filed; some supplies still due
    ReturnPending --> Cancelled: Dispute filed; no supplies still due
```

| Action | Conditions and stock writes |
|---|---|
| Claim handoff | Set the volunteer and start time in a conditional order update requiring `READY_FOR_PICKUP` and no prior assignee. A second volunteer sees the existing assignment. |
| Cancel | In one transaction, require `READY_FOR_PICKUP` and the owning shelter, mark `CANCELLED`, and move each reserved quantity back to available. A repeat returns the cancelled state. |
| Collect | In one transaction, require `HANDOFF_IN_PROGRESS` or `OUT_FOR_DELIVERY`, the assigned volunteer, the current valid challenge, and no open issue. Mark `COLLECTED`, consume the challenge, and move each remaining reserved quantity to fulfilled. A repeat returns the collected state without another stock movement. |
| Change delivery | Check the owning shelter, the current order revision and change ID, and the quantities against the active lines. Store the original receipt and pending return lines on the order. Revoke any current code. A competing verification and a change cannot both commit. |
| Verify return count | Require a different volunteer at the same lodge and the current counting attempt. The count view omits expected amounts, original quantities, and quantities the shelter wants to keep. A mismatch records the checker and count while holding stock. A match commits the verified receipt, revised order, and inventory movements together. Repeating a matching request cannot move inventory again. |
| Resolve return with dispute | Use the receiving volunteer’s saved count and the current receipt. Per listing, credit up to the expected return amount and move any shortage to `missingQuantity`. Save an open dispute with both volunteers, notes, and the received, missing, and excess quantities on the order. Commit the revised order, dispute, and stock counters in one transaction. Ordinary inventory exposes only available units for reservation. |
| Report an issue | Write the reason, reporting user, and timestamp on the in-progress order. Keep the same order status and reserve quantities. The fulfilment transaction requires the issue to be absent or resolved, so issue reporting and code verification cannot both win. The donation drive organizer handles the physical review outside the app. |

## 7. Pickup code

The shelter coordinator requests the code from their signed-in dashboard after checking the package. Use a server-generated six-digit code. Store `challengeId`, a keyed HMAC verifier derived from the order ID, challenge ID and code, `issuedToUserId`, `issuedAt`, `expiresAt`, `failedAttempts`, and `usedAt` once consumed. Keep issuance throttling timestamps on the order. Compare verification digests in constant time.

The proposed MVP limits are **5 minutes per code**, **5 failed attempts per code**, and **3 issuances per order per 15-minute window**. The backend uses conditional writes for issuance and failed-attempt counts. Reissuing changes the challenge ID and invalidates the previous code. The volunteer checks the current order after an expired, invalid, or replaced challenge. The final collection transaction rechecks the same challenge, expiry, attempt count, assignment, and order state so stale requests cannot complete pickup. Code expiry affects verification and leaves the reservation in place.

## 8. Frontend behavior

| Screen | Implementation |
|---|---|
| Public landing and sign-in | Use the cartoon lodge reference with warm lantern light, rocking chairs, and snowfall. Keep the main actions accessible in HTML. |
| Volunteer listing editor | Camera and gallery buttons, preview, upload state, editable category, size, and quantity. Show processing and upload errors beside the photo field. |
| Shelter inventory | Cream and pine palette, responsive cards, lazy thumbnails, and CSS perspective for hover elevation. Show all item details and actions on touch and keyboard. |
| Shelter cart | Per-line checkboxes and stock warnings. Animate a folded blanket and knit cap falling into a small carton inside the reserve button. A retry of an interrupted reservation shows the checking sleigh. Render the result immediately, with a single packing animation beside the new order’s pickup status. |
| Shelter orders and lodge pickup | Show the same order reference and quantities on both sides. Include pickup details, a shelter-only code panel, and the assigned volunteer’s verification form. |
| Cancellation confirmation | Open an accessible yes/no dialog with the sad reindeer in a Santa hat. Default focus to **No, keep order**. Support a static illustration and loader in reduced-motion mode. |

## 9. Verification and demo

| Requirements | Verify on the deployed prototype |
|---|---|
| AC-01, AC-09 | Test camera and gallery on a phone, replace a photo while processing, reject a renamed non-image, and render title markup as text. |
| AC-02, AC-03 | Reserve a checked line, preserve unchecked lines, submit simultaneous checkouts, and retry a successful checkout with its original ID. Also test a multi-line stock conflict where none of the selected lines should reserve. |
| AC-04, AC-05, AC-08 | Have two volunteers claim one order. Verify wrong, expired, replaced, and used codes. Confirm successful collection exactly once, and verify that an open issue blocks it. |
| AC-06, AC-07 | Test both dialog choices, cancellation racing with a handoff claim, and direct API access to an order owned by a different shelter. |

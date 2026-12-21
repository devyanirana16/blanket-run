# Blanket Run

Reserve winter donations online and hand them over at a single donation lodge.

## Try Blanket Run

Choose **Volunteer** when creating an account and verify your email to get started. [Open the live demo](https://blanket-run-rdsi5d.amplify.app/).

### Shelter Coordinator access for judges

Judges can request private access to a preassigned demo coordinator account from Team Caffeine Overflow. Use it to browse inventory, reserve items, and track shelter orders without waiting for an invitation.

Shelter Coordinator accounts are invitation-only. Email verification confirms who controls the email address, and the invitation assigns that account to a specific shelter. Coordinators can view and manage orders for their assigned shelter.

#### Demo Account 
Email : aditiphagna@gmail.com
password : Aditi@25101976

## Tech Stack

| Technology | How Blanket Run uses it |
| --- | --- |
| React, JavaScript, HTML, and CSS | Build the volunteer and shelter dashboards, donation forms, cart, and delivery and return flows. |
| Three.js, WebGL, and GLSL | Render the interactive winter lodge, procedural terrain and trees, snowfall, and lighting effects. |
| Vite, Node.js, and npm | Run the frontend locally, manage dependencies, and build the static site for Amplify Hosting. |
| AWS Amplify JavaScript library | Integrate the website's account forms with Cognito and manage authenticated browser sessions. |
| Python and Boto3 | Implement the inventory, reservation, delivery, and return rules and connect the backend to AWS services. |
| Pillow | Validate uploaded photos, correct their orientation, and generate listing images, thumbnails, and profile photos. |
| SQLite | Run and verify the app locally with a lightweight database. |
| Python `unittest` and Playwright | Test account permissions and inventory workflows, and exercise the browser sign-up flow with simulated AWS responses. |
| AWS SAM CLI, AWS CLI, and Docker | Build Lambda dependencies for Linux, deploy the backend, and manage the AWS demo environment. |

## AWS Services

| AWS service | Where it fits | Why we used it |
| --- | --- | --- |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/FrontEndWebMobile/Amplify.png" width="28" alt=""> **AWS Amplify Hosting** | Public React site | Hosts the static frontend and provides a stable HTTPS URL across deployments. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/SecurityIdentityCompliance/Cognito.png" width="28" alt=""> **Amazon Cognito** | Sign-up, email verification, and sign-in | Manages credentials and issues access tokens. The backend uses the signed-in identity to look up the user's lodge or shelter assignment. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/NetworkingContentDelivery/APIGateway.png" width="28" alt=""> **Amazon API Gateway** | HTTP API | Validates Cognito JWTs on protected routes and forwards requests to Lambda. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/Compute/Lambda.png" width="28" alt=""> **AWS Lambda** | API handlers and photo worker | Runs reservation, pickup, delivery, and return logic. A separate function processes new photo uploads. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/Database/DynamoDB.png" width="28" alt=""> **Amazon DynamoDB** | Inventory, orders, profiles, shelters, and collection points | Conditional writes and transactions prevent double reservations and competing pickup claims and keep order and stock changes together. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/Storage/SimpleStorageService.png" width="28" alt=""> **Amazon S3** | Private storage for donated-item photos | Short-lived presigned requests let the browser upload and display photos while the bucket stays private. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/ArtificialIntelligence/Rekognition.png" width="28" alt=""> **Amazon Rekognition** | Optional photo-based category suggestions | Suggests a category from image labels. The volunteer confirms the category before publishing. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/SecurityIdentityCompliance/SecretsManager.png" width="28" alt=""> **AWS Secrets Manager** | Pickup verification secret | Keeps the secret used by the API to generate and verify pickup codes outside the repository. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/SecurityIdentityCompliance/IdentityandAccessManagement.png" width="28" alt=""> **AWS IAM** | Lambda execution roles | Gives the API and photo worker the AWS permissions they need for their respective tasks. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/ManagementGovernance/CloudWatch.png" width="28" alt=""> **Amazon CloudWatch** | Lambda logs | Captures request IDs, routes, and outcomes to help diagnose backend failures. |
| <img src="https://raw.githubusercontent.com/awslabs/aws-icons-for-plantuml/v23.1/dist/ManagementGovernance/CloudFormation.png" width="28" alt=""> **AWS CloudFormation** | Infrastructure deployment | Deploys the backend resources defined in the AWS SAM template as one stack and previews updates through change sets. |

Service icons from [AWS Icons for PlantUML](https://github.com/awslabs/aws-icons-for-plantuml/tree/v23.1), based on the [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/) and available under [CC BY-ND 2.0](https://creativecommons.org/licenses/by-nd/2.0/).

## Run on a laptop

Use Node.js 20.19+ or 22.12+ and Python 3.11 or 3.12. Run from the project folder:

```sh
./scripts/run-local.sh
```

Open **http://127.0.0.1:5173** and choose **Create account**. The local preview uses SQLite-backed email-and-password accounts. Choose **Volunteer** to register at the demo lodge. Choose **Shelter Coordinator** and enter a private, single-use invitation for the assigned shelter. Create an invitation from the project folder:

```sh
PYTHONPATH=backend .blanket-run/venv/bin/python scripts/create-shelter-invite.py seva
```

Use `umeed` for the second shelter. Enter the invitation in **Shelter invitation code** during account creation. Use different emails and separate browser sessions for each role. Open **Profile** to update the account name, photo, age, gender, or address. The page shows the assigned shelter for shelter coordinators or the collection point for volunteers.

1. Sign in as a shelter coordinator, add Blue wool gloves, and reserve four pairs.
2. Sign in as a volunteer in a separate session. Open **Pickup orders**, find the order reference, and select **Start handoff**.
3. Return to the shelter account and select **Get pickup code** after checking the package.
4. Enter the code as the volunteer. Both accounts see **Collected**, and one pair of gloves remains available.

To demo a mid-route change, reserve four blankets and confirm departure through **Start delivery**. The shelter opens **Change delivery** and enters one as the quantity to keep. The assigned volunteer brings the surplus back and chooses **Mark items brought back**. A second volunteer opens the same order, chooses **Count return**, and enters a physical count without seeing the expected quantity. If they receive only two, choose **Report return discrepancy**, enter a note, and file the dispute. Two blankets become available, one is recorded as missing, and the dispute names both volunteers. The shelter can get a fresh pickup code for the blanket still due.

Local accounts do not send email. The AWS sign-up flow uses Cognito email verification. The local preview includes sample listing photos, real upload validation and thumbnail generation, and manual category selection.

To test against isolated data, run the local API with `--data <directory>`. The default local database is under `.blanket-run/`.

## Deploy to AWS

The local API and Lambda use the same listing, reservation, and pickup rules. Production uses Cognito, API Gateway, Lambda, DynamoDB, private S3 and an optional Rekognition suggestion. Local credential accounts are separate from Cognito accounts. When the AWS API URL is configured, the winter account forms use Amplify Auth with Cognito SRP. Amplify persists tokens across reloads in the same tab and refreshes access tokens before protected requests. Users of the previous redirect flow must sign in again.

1. Use an AWS CLI profile with access to the intended AWS account. Install AWS SAM CLI and configure an Amplify Hosting app. Use the Amplify HTTPS origin as `FrontendOrigin`.
2. Update the existing SAM stack in its original region with its existing parameters. Review the change set for resource replacements before applying it. Deploy the Lambda update before the frontend. Use a Linux container build for Lambda dependencies if building from macOS.

```sh
sam build --use-container --template-file infrastructure/template.yaml
sam deploy --guided --confirm-changeset
```

3. Map `VITE_API_URL`, `VITE_COGNITO_ISSUER` and `VITE_COGNITO_CLIENT_ID` to `ApiUrl`, `CognitoIssuer` and `CognitoClientId`. Remove `VITE_COGNITO_HOST`. Use the existing public client with SRP and refresh enabled. Never put credentials or a client secret in Vite variables. Deploy the React build using `amplify.yml`. For a deployment without a linked repository, build with the same environment locally and upload the contents of `frontend/dist` to the Amplify app.
4. Only for a fresh demo environment, create or confirm four Cognito test users. Export their Cognito subject IDs as `COGNITO_SUB_ASHA`, `COGNITO_SUB_MEERA`, `COGNITO_SUB_PRIYA`, and `COGNITO_SUB_RAVI`. Export `USERS_TABLE`, `SHELTERS_TABLE`, `COLLECTIONPOINTS_TABLE`, `LISTINGS_TABLE`, and `ORDERS_TABLE` from stack outputs. Run `PYTHONPATH=backend python3 scripts/seed-aws.py` with boto3 installed and the AWS profile configured. Publish sample stock through the volunteer dashboard.
5. Repeat the local scenario with real Cognito accounts. Test the phone camera, S3 uploads, category fallback, and concurrent checkout against AWS before recording.

### Production account assignment

Existing profiles continue to use the Cognito `sub` as the Users key. For a demo with sample data, set the SAM stack parameter `VolunteerSelfSignup` to `true`. A user who chooses **Volunteer** and verifies their email is assigned to the default lodge. A verified user who returns to sign in before enrollment is complete can select **Join as a volunteer** on the assignment screen. Lambda reads the verified identity from Cognito and creates the Users row with a conditional write. Repeated enrollment preserves the existing profile. Deploy the updated backend before promoting the updated frontend to the existing Amplify production environment.

The setting defaults to `false` because an enrolled volunteer can view and claim lodge pickups. With self-service disabled, a lodge administrator independently verifies applicants and creates their Users record using the confirmed Cognito subject as `userId`, their `displayName`, the role `VOLUNTEER`, the existing `collectionPointId`, and numeric `_revision` set to 1. Use `attribute_not_exists(userId)` for the conditional put.

To issue a coordinator invitation, set the operator AWS profile and region, export `USERS_TABLE` and `SHELTERS_TABLE` from the current stack, and run the following with boto3 installed.

```sh
PYTHONPATH=backend python3 scripts/create-aws-shelter-invite.py seva
```

Share the code privately. It expires in 24 hours. After email verification, choose **Redeem invitation**. If interrupted, sign in again and reenter the name and code. The protected Lambda route consumes the hashed invitation and creates the profile in one transaction. SQLite invitations remain separate.

### Offline production browser test

With Chrome and Python Playwright installed, build with test values and run the intercepted browser flow. This checks Amplify and the UI without contacting AWS. Rebuild with the real stack outputs before publishing.

```sh
VITE_API_URL=https://api.example.test VITE_COGNITO_ISSUER=https://cognito-idp.us-east-1.amazonaws.com/us-east-1_Test123 VITE_COGNITO_CLIENT_ID=publictest npm --prefix frontend run build -- --outDir dist-auth-test
.blanket-run/venv/bin/python tests/browser_cognito.py
```

## Checks and specs

```sh
PYTHONPATH=backend .blanket-run/venv/bin/python -m unittest discover -s tests -v
npm --prefix frontend run build
```

[Requirements](requirements.md) · [Design](design.md) · [Tasks](tasks.md)

The draft scope uses one lodge, in-person pickup, and issue reporting without a dispute-resolution dashboard. Image assets were generated for the project. List any tools used in the submitted write-up.

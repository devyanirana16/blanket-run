"""Image uploads and thumbnails for the laptop preview and AWS."""

import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .service import Problem, require

LIMIT = 5 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 25_000_000
LABELS = {"blanket": "BLANKET", "jacket": "JACKET", "sweater": "SWEATER",
          "beanie": "CAP", "cap": "CAP", "glove": "GLOVES", "sock": "SOCKS"}


def render(raw):
    require(0 < len(raw) <= LIMIT, 400, "Use a JPEG or PNG under 5 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as uploaded:
            require(uploaded.format in ("JPEG", "PNG"), 400, "Use a JPEG or PNG photo.")
            require(uploaded.width * uploaded.height <= Image.MAX_IMAGE_PIXELS, 400, "This image has too many pixels.")
            image = ImageOps.exif_transpose(uploaded).convert("RGB")
            image.thumbnail((1400, 1400))
            display = io.BytesIO()
            image.save(display, "JPEG", quality=85)
            thumbnail = io.BytesIO()
            ImageOps.pad(image, (320, 240), color="#f2efe6").save(thumbnail, "JPEG", quality=85)
            return display.getvalue(), thumbnail.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise Problem(400, "This file could not be read as a JPEG or PNG photo.") from exc


def begin_upload(service, user, listing_id):
    listing = service.listing(user, listing_id, owner=True)
    require(listing["status"] == "DRAFT", 409, "Open a draft to upload a photo.")
    upload_id = uuid.uuid4().hex
    key = f"uploads/{listing_id}/{upload_id}"
    listing["photo"] = dict(uploadId=upload_id, status="UPLOADING", uploadKey=key)
    service.store.commit([("Listings", listing)])
    return dict(uploadId=upload_id, **service.photos.upload_form(key, listing_id, upload_id))


def process_photo(service, listing_id, upload_id, raw, version="local"):
    def claim():
        listing = service.store.get("Listings", listing_id)
        photo = listing.get("photo", {}) if listing else {}
        if photo.get("uploadId") != upload_id or photo.get("status") in ("READY", "FAILED"):
            return False
        if photo.get("version") not in (None, version):
            return False
        if "version" not in photo:
            photo.update(version=version, status="PROCESSING")
            service.store.commit([("Listings", listing)])
        return True

    if not service.write(claim):
        return
    error = None
    prefix = f"images/{listing_id}/{upload_id}"
    display_key, thumbnail_key = f"{prefix}-display.jpg", f"{prefix}-thumb.jpg"
    try:
        display, thumbnail = render(raw)
        service.photos.save(display_key, display)
        service.photos.save(thumbnail_key, thumbnail)
    except Problem as exc:
        error = exc

    def finish():
        listing = service.store.get("Listings", listing_id)
        photo = listing.get("photo", {}) if listing else {}
        if (photo.get("uploadId"), photo.get("version"), photo.get("status")) != (upload_id, version, "PROCESSING"):
            return False
        if error:
            photo["status"] = "FAILED"
        else:
            photo.update(status="READY", displayKey=display_key, thumbnailKey=thumbnail_key, classificationComplete=False)
        service.store.commit([("Listings", listing)])
        return True

    if not service.write(finish):
        return
    if error:
        raise error
    suggestion = service.photos.suggest(display)
    def finish_classification():
        listing = service.store.get("Listings", listing_id)
        photo = listing.get("photo", {}) if listing else {}
        if photo.get("uploadId") == upload_id and photo.get("status") == "READY":
            photo["classificationComplete"] = True
            if suggestion:
                photo["suggestedCategory"] = suggestion
            service.store.commit([("Listings", listing)])

    service.write(finish_classification)


class LocalPhotos:
    def __init__(self, root):
        self.root = Path(root)

    def url(self, key):
        if key.startswith("sample/"):
            return "/images/" + key.split("/")[1]
        return "/api/media/" + key

    def upload_form(self, key, listing_id, upload_id):
        return {"method": "PUT", "url": f"/api/listings/{listing_id}/photo-upload/{upload_id}"}

    def save(self, key, data):
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        temp.write_bytes(data)
        temp.replace(path)

    def suggest(self, display):
        return None


class AwsPhotos:
    def __init__(self, bucket, classify=False):
        import boto3
        from botocore.config import Config
        self.client = boto3.client("s3", config=Config(signature_version="s3v4"))
        self.bucket = bucket
        self.rekognition = boto3.client("rekognition") if classify else None

    def url(self, key):
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=900
        )

    def upload_form(self, key, listing_id, upload_id):
        form = self.client.generate_presigned_post(
            self.bucket, key, Conditions=[["content-length-range", 1, LIMIT]], ExpiresIn=300
        )
        return dict(method="POST", **form)

    def save(self, key, data):
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="image/jpeg")

    def suggest(self, display):
        if self.rekognition is None:
            return None
        from botocore.exceptions import BotoCoreError, ClientError
        try:
            result = self.rekognition.detect_labels(Image={"Bytes": display}, MaxLabels=15, MinConfidence=75)
        except (BotoCoreError, ClientError):
            return None
        for label in result["Labels"]:
            category = LABELS.get(label["Name"].lower())
            if category:
                return category
        return None

"""Editable private profile fields and a normalized profile picture."""

import base64
import binascii
import io

from PIL import Image, ImageOps, UnidentifiedImageError

from .service import Problem, VOLUNTEER, label, now, require

PHOTO_LIMIT = 2 * 1024 * 1024
PHOTO_REQUEST_LIMIT = 4 * ((PHOTO_LIMIT + 2) // 3) + 64
FIELDS = {"displayName", "age", "gender", "address"}
GENDERS = {"Woman", "Man", "Non-binary", "Self-described", "Prefer not to say"}


def enroll_volunteer(service, user_id, name):
    existing = service.store.get("Users", user_id)
    if existing:
        require(existing.get("role") == VOLUNTEER, 409, "Your account already has an assignment.")
        return {"assigned": True}
    display_name = label({"displayName": name}, "displayName", 80)
    require(service.store.get("CollectionPoints", service.point_id), 503, "The lodge is unavailable.")
    record = dict(userId=user_id, role=VOLUNTEER, collectionPointId=service.point_id, displayName=display_name)
    service.store.commit([("Users", record)])
    return {"assigned": True}


def view(service, user):
    fields = ("userId", "role", "shelterId", "collectionPointId", "displayName",
              "age", "gender", "address", "profilePhoto")
    data = {field: user[field] for field in fields if field in user}
    if user.get("shelterId"):
        shelter = service.store.get("Shelters", user["shelterId"])
        if shelter:
            data.update(organization=shelter["name"], shelterName=shelter["name"])
    elif user.get("collectionPointId"):
        point = service.store.get("CollectionPoints", user["collectionPointId"])
        if point:
            data["organization"] = point["name"]
    return data


def edit(service, user_id, body):
    require(set(body) <= FIELDS, 400, "Profile updates cannot change the account role or shelter assignment.")
    record = service.store.get("Users", user_id)
    if "displayName" in body:
        record["displayName"] = label(body, "displayName", 80)
    if "age" in body:
        age = body["age"]
        require(age is None or (type(age) is int and 1 <= age <= 120), 400, "Enter a whole age from 1 to 120.")
        if age is None:
            record.pop("age", None)
        else:
            record["age"] = age
    if "gender" in body:
        gender = body["gender"]
        require(isinstance(gender, str) and (not gender or gender in GENDERS), 400, "Choose a gender from the list.")
        if gender:
            record["gender"] = gender
        else:
            record.pop("gender", None)
    if "address" in body:
        address = body["address"]
        require(isinstance(address, str) and len(address.strip()) <= 300, 400, "Keep the address to 300 characters.")
        if address.strip():
            record["address"] = address.strip()
        else:
            record.pop("address", None)
    record["updatedAt"] = now()
    service.store.commit([("Users", record)])
    return view(service, record)


def normalized_photo(body):
    encoded = body.get("photo")
    require(isinstance(encoded, str) and 0 < len(encoded) <= PHOTO_REQUEST_LIMIT, 400,
            "Choose a JPEG or PNG profile picture up to 2 MB.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        require(0 < len(raw) <= PHOTO_LIMIT, 400, "Choose a profile picture up to 2 MB.")
        with Image.open(io.BytesIO(raw)) as image:
            require(image.format in {"JPEG", "PNG"}, 400, "Choose a JPEG or PNG profile picture.")
            require(image.width * image.height <= 25_000_000, 400, "This image has too many pixels.")
            cropped = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (256, 256))
            result = io.BytesIO()
            cropped.save(result, "JPEG", quality=80, optimize=True)
            return "data:image/jpeg;base64," + base64.b64encode(result.getvalue()).decode("ascii")
    except (binascii.Error, ValueError, UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise Problem(400, "This file could not be read as a JPEG or PNG profile picture.") from error


def change_photo(service, user_id, photo):
    record = service.store.get("Users", user_id)
    if photo:
        record["profilePhoto"] = photo
    else:
        record.pop("profilePhoto", None)
    record["updatedAt"] = now()
    service.store.commit([("Users", record)])
    return view(service, record)

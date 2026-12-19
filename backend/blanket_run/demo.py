"""Local demo users and stock."""

import os

from .service import SHELTER, VOLUNTEER, now
from .storage import KEYS

POINT = dict(collectionPointId="lodge-01", name="Winter Donation Lodge",
             address="Community Centre, 18 Pine Lane", pickupHours="10 a.m.–4 p.m. IST",
             pickupInstructions="Bring your order reference to the front porch.")
SHELTERS = [dict(shelterId="seva", name="Seva Night Shelter"),
            dict(shelterId="umeed", name="Umeed Community Shelter")]
USERS = [
    dict(userId="asha", displayName="Asha", role=VOLUNTEER, collectionPointId="lodge-01"),
    dict(userId="meera", displayName="Meera", role=VOLUNTEER, collectionPointId="lodge-01"),
    dict(userId="priya", displayName="Priya", role=SHELTER, shelterId="seva"),
    dict(userId="ravi", displayName="Ravi", role=SHELTER, shelterId="umeed"),
]


def seed(store, fixtures=True, include_fixture_profiles=True):
    users = USERS if fixtures else [
        dict(user, userId=os.environ[f"COGNITO_SUB_{user['userId'].upper()}"]) for user in USERS
    ]
    records = [("CollectionPoints", POINT), *[("Shelters", shelter) for shelter in SHELTERS]]
    if not fixtures or include_fixture_profiles:
        records.extend(("Users", user) for user in users)
    if fixtures:
        for name, category, size, stock, slug in [
            ("Blue wool gloves", "GLOVES", "Adult M", 5, "gloves"),
            ("Cream fleece blankets", "BLANKET", "One size", 6, "blankets"),
            ("Cranberry knit sweater", "SWEATER", "Adult L", 0, "sweater"),
        ]:
            records.append(("Listings", dict(
                listingId=slug, title=name, category=category, size=size, listedQuantity=stock,
                availableQuantity=stock, reservedQuantity=0, fulfilledQuantity=0, status="PUBLISHED",
                collectionPointId=POINT["collectionPointId"], createdByUserId=users[0]["userId"],
                photo=dict(status="READY", displayKey=f"sample/{slug}.jpg", thumbnailKey=f"sample/{slug}.jpg"),
                createdAt=now(),
            )))
    for table, record in records:
        if not store.get(table, record[KEYS[table]]):
            store.commit([(table, record)])

"""AWS coordinator enrollment. Only an administrator can issue invitations."""

import hashlib
import time

from .service import SHELTER, label, require


def invitation_key(code):
    return "invite#" + hashlib.sha256(code.encode()).hexdigest()


def redeem(store, subject, body):
    require(set(body) == {"displayName", "shelterInvite"}, 400, "Expected name and invitation only.")
    name = label(body, "displayName", 80)
    key = invitation_key(label(body, "shelterInvite", 128))
    require(not store.get("Users", subject), 409, "Your account already has an assignment.")
    invite = store.get("Users", key)
    require(invite and not invite.get("used") and invite["expires"] > int(time.time())
            and store.get("Shelters", invite["shelterId"]), 400, "The shelter invitation is invalid or expired.")
    profile = dict(userId=subject, role=SHELTER, shelterId=invite["shelterId"], displayName=name)
    # Both revision checks must succeed in the same DynamoDB transaction.
    store.commit([("Users", dict(invite, used=True)), ("Users", profile)])
    return {"assigned": True}

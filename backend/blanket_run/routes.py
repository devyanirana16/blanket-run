"""Route dispatch shared by the two HTTP entry points."""

from . import profiles
from .photos import begin_upload
from .service import Problem, require


def dispatch(service, user_id, method, path, query, body):
    if path == "/health" and method == "GET":
        return {"status": "ok"}
    require(user_id, 401, "Sign in first.")
    user = service.profile(user_id)
    parts = path.strip("/").split("/")
    if path == "/me":
        if method == "GET":
            return profiles.view(service, user)
        if method == "PATCH":
            return service.write(lambda: profiles.edit(service, user_id, body))
    if path == "/me/photo":
        if method == "PUT":
            photo = profiles.normalized_photo(body)
            return service.write(lambda: profiles.change_photo(service, user_id, photo))
        if method == "DELETE":
            return service.write(lambda: profiles.change_photo(service, user_id, None))
    if parts[0] == "listings":
        if len(parts) == 1:
            if method == "GET":
                return service.listings(user, query)
            if method == "POST":
                return service.write(lambda: service.create_listing(user))
        if len(parts) == 2:
            if method == "GET":
                return service.listing_view(service.listing(user, parts[1]), user, detail=True)
            if method == "PATCH":
                return service.write(lambda: service.edit_listing(user, parts[1], body))
        if len(parts) == 3 and parts[2] == "photo-upload" and method == "POST":
            return service.write(lambda: begin_upload(service, user, parts[1]))
    if parts[0] == "orders":
        if len(parts) == 1:
            if method == "GET":
                return service.orders(user)
            if method == "POST":
                return service.write(lambda: service.checkout(user, body))
        if len(parts) == 2 and method == "GET":
            return service.order_view(service.order(user, parts[1]), user)
        if len(parts) == 3 and method == "POST":
            return service.write(lambda: service.order_action(user, parts[1], parts[2], body))
    raise Problem(404, "Route not found.")

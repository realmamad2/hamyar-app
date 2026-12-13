"""Router registry for the Hamyar FastAPI backend."""
from . import root, auth, me, helpers, requests, messages, reviews, invitations, notifications, suggestions, licenses, admin

ALL_ROUTERS = (
    root.router,
    auth.router,
    me.router,
    helpers.router,
    requests.router,
    messages.router,
    reviews.router,
    invitations.router,
    notifications.router,
    suggestions.router,
    licenses.router,
    admin.router,
)

__all__ = ["ALL_ROUTERS"]

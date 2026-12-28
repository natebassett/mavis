"""Notices when a file is somewhere that is copied to the internet."""

from __future__ import annotations

import os
from pathlib import Path

_SERVICES = (
    "OneDrive",
    "Dropbox",
    "Google Drive",
    "My Drive",
    "iCloudDrive",
    "iCloud Drive",
    "Nextcloud",
    "ownCloud",
    "pCloud Drive",
    "Box",
    "Box Sync",
)
# Windows says where OneDrive really is, even if its folder has another name.
_ONEDRIVE_VARIABLES = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")


def syncing_service(path: Path) -> str | None:
    """Return the service that probably copies this path to the internet, or None.

    It goes by folder names, so it can miss a service. It is a warning, not a guarantee.
    """
    # A link counts at both ends: the file it leads to, and whatever is saved beside the link.
    places = (path.absolute(), path.resolve())
    synced = [Path(folder) for name in _ONEDRIVE_VARIABLES if (folder := os.environ.get(name))]
    if any(place.is_relative_to(folder) for place in places for folder in synced):
        return "OneDrive"
    for part in (part for place in places for part in place.parts):
        for service in _SERVICES:
            # Work accounts add the company, as in "OneDrive - Contoso".
            if part.casefold() == service.casefold() or part.startswith(f"{service} "):
                return service
    return None

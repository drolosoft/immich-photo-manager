"""Folders: where the original files live on disk.

Mixin of `ImmichClient` (see `immich_client.py`).
"""


class FoldersApi:
    """Folders: where the original files live on disk."""

    async def list_folders(self) -> list[str]:
        """Distinct original folder paths of the user's own timeline assets."""
        return await self._request("GET", "/view/folder/unique-paths")

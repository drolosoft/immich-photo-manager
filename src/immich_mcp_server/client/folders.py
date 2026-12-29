"""Folders: where the original files live on disk.

Mixin of `ImmichClient` (see `immich_client.py`).
"""


class FoldersApi:
    """Folders: where the original files live on disk."""

    async def list_folders(self) -> list[str]:
        """Distinct original folder paths of the user's own timeline assets."""
        return await self._request("GET", "/view/folder/unique-paths")

    async def get_folder_assets(self, folder: str) -> list[dict]:
        """The user's own timeline assets directly in `folder`, not in its subfolders."""
        assets = await self._request("GET", "/view/folder", params={"path": folder})
        # Before 3.4 Immich matches the path as a loose LIKE pattern: `_` and `%` are
        # wildcards and any folder ending in the same path matches too.
        directory = folder.rstrip("/")
        return [asset for asset in assets if asset["originalPath"].rpartition("/")[0] == directory]

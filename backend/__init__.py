"""Backend package — keep lightweight to avoid circular imports.

Do not import submodules here; import routers from
`backend.routers` where needed (e.g. in `backend.main`).
"""

__all__ = []
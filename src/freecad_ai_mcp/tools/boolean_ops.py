"""Part boolean tools."""
from __future__ import annotations

from .common import call


def register(mcp, bridge) -> None:
    @mcp.tool()
    def freecad_boolean(
        operation: str,
        base: str | None = None,
        tool: str | None = None,
        objects: list[str] | None = None,
        name: str | None = None,
        label: str | None = None,
        refine: bool = True,
        dry_run: bool = False,
        document: str | None = None,
    ) -> dict:
        """Run a Part boolean: cut, fuse or common.

        cut/common use base + tool. fuse can use either base + tool or a list of
        two or more objects (which creates a Part::MultiFuse).
        """
        return call(
            bridge,
            "boolean.operate",
            operation=operation,
            base=base,
            tool=tool,
            objects=objects,
            name=name,
            label=label,
            refine=refine,
            dry_run=dry_run,
            document=document,
        )

"""Expose projection through the Groundworkers MCP server."""

from dataclasses import asdict
from typing import Any

from groundworkers.base import GroundworkersMCPServer
from groundworkers.plugins import GroundworkersError
from omop_semantics.projection import BindingError, BindingIssueCode, ShapeBinding

from .service import ProjectionService

_BINDING_FIELDS = {
    "name",
    "roles",
    "context",
    "optional_roles",
    "optional_context",
    "code_groups",
}


def _binding_error_message(
    error: BindingError, binding: ShapeBinding, service: ProjectionService
) -> str:
    details = []
    for issue in error.issues:
        key = issue.name
        if issue.code == BindingIssueCode.ambiguous_code:
            declared = service.get_shape(binding.shape).code_groups
            matches = [
                group for group in declared if key in binding.codes.get(group, ())
            ]
            key = f"{key!r} in {', '.join(sorted(matches))}"
        details.append(f"{issue.code.value}: {key}")
    return f"Invalid shape binding ({'; '.join(details)})."


def register_tools(server: GroundworkersMCPServer, service: ProjectionService) -> None:
    @server.tool("semantic_project", effect_class="read")
    def semantic_project(
        binding: ShapeBinding, record: dict[str, Any]
    ) -> dict[str, Any]:
        """Apply a shape binding to one mapped source record and return OMOP row fragments and links."""
        try:
            return service.project(binding, record).to_dict()
        except BindingError as exc:
            raise GroundworkersError(
                "INVALID_INPUT", _binding_error_message(exc, binding, service)
            ) from None

    @server.tool("semantic_list_shapes", effect_class="read")
    def semantic_list_shapes() -> dict[str, Any]:
        """List effective projection shapes and the roles, context and code groups they need."""
        return {
            "shapes": [
                shape.model_dump(mode="json", include=_BINDING_FIELDS)
                for shape in service.shapes()
            ]
        }

    @server.tool("semantic_check_binding", effect_class="read")
    def semantic_check_binding(binding: ShapeBinding) -> dict[str, Any]:
        """Check the wiring and fixed concepts of a shape binding without projecting a record."""
        issues = service.check_binding(binding)
        return {"valid": not issues, "issues": [asdict(issue) for issue in issues]}

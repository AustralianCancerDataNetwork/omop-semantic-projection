# OMOP Semantic Projection

OMOP Semantic Projection adds read-only tools to Groundworkers. Give it a record whose concepts
have already been mapped and a binding that connects source keys to a shape. It returns OMOP CDM
row fragments, links, and validation results. Your loader assigns IDs and inserts the rows.

## Tools

| Tool | Use |
| --- | --- |
| `semantic_list_shapes` | List effective shapes and the roles, context and code groups each binding needs. |
| `semantic_check_binding` | Check a binding and its fixed concepts without projecting a record. |
| `semantic_project` | Apply one binding to one record and return the projection result. |

The `semantic_*` prefix is a deliberate exception to the Groundworkers plugin-name convention.
It preserves the existing `semantic_project` name.

## Quick start

Install `omop-semantic-projection` in the environment that runs Groundworkers and restart the
server. For a DuckDB CDM, install Groundworkers with its `duckdb` extra. The packaged shapes are
available with the existing Groundworkers configuration.

Call `semantic_project` with these arguments to project a numeric measurement.

```json
{
  "binding": {
    "shape": "numeric_measurement",
    "roles": {"concept": "spirometry/test", "value": "spirometry/result"}
  },
  "record": {"spirometry/test": 3024653, "spirometry/result": "2.25"}
}
```

For a site catalogue, set `site_catalogues` in `[tools.omop_semantic_projection]`. Put named
maps under `[tools.omop_semantic_projection.external_maps]` as inline tables or paths to JSON
objects. Relative paths are resolved from the stack TOML's directory. See the configuration and
diagnosis example in the [usage guide](docs/usage.md).

## Contract owners

| Package | Contract |
| --- | --- |
| `omop-semantics` | Shape catalogues, `ShapeBinding`, `ProjectionResult`, registry, and projection rules. |
| `groundworkers` | Plugin hosting, MCP errors, and routed vocabulary reads. |
| `omop-semantic-projection` | The MCP tools, site catalogue and map configuration, and vocabulary oracle adapter. |

Python integrations can also import `ProjectionVocabularyOracle` and `build_projection_oracle`
from `omop_semantic_projection`. The builder audits the supplied registry before returning an
oracle for an omop-semantics `ShapeRuntime`.

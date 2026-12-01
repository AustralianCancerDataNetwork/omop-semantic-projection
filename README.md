# OMOP Semantic Projection

OMOP Semantic Projection lets projection check concepts against the vocabulary
configured in Groundworkers. Projection uses these read-only lookups to confirm
that a concept exists, is standard, belongs to the expected domain, sits under
the expected hierarchy anchor, or is an allowed answer to a question.

## Tools

Groundworkers discovers the installed package as a plugin. It registers no
server tools. Python callers can use the vocabulary checks directly.

## Configuration

The plugin uses the vocabulary connection already configured in Groundworkers.
It needs no separate settings or credentials.

## Setup

Groundworkers builds an oracle at server startup without running a registry
audit. To audit the registry when setting up projection, call
`build_projection_oracle` with the configured Groundworkers `VocabService` and
`GraphService` and pass the oracle to the shape runtime.

```python
from omop_semantic_projection import build_projection_oracle
from omop_semantics.projection import ShapeRuntime

oracle = build_projection_oracle(vocab, graph)
runtime = ShapeRuntime.from_yaml_paths(shape_paths, oracle=oracle)
```

The builder audits named concepts and hierarchy anchors in the default registry
in one query. If you pass a custom registry to the shape runtime, pass the same
registry to the builder with `registry=...`.

The audit summarizes the counts of missing, inactive, and non-standard
concepts at WARNING if it finds any and at INFO if all counts are zero. An INFO
line names each affected concept and its registry reference. An ancestry anchor
needs to exist and be active. It can be a classification concept. Audit
findings and failed audit queries allow projection setup to continue.
Projection still checks fixed concepts when it first uses each shape or binding.

### Vocabulary query failures

A query failure during an ancestry, standardness, domain, reverse relationship,
or domain concept lookup raises `GroundworkersError` and stops projection.
Only the answer-list lookup defers the check and lets projection continue.

## Package layout

| Module | Responsibility |
| --- | --- |
| `service.py` | Implements the vocabulary oracle using Groundworkers services. |
| `registry_audit.py` | Checks registry concepts and hierarchy anchors. |
| `plugin.py` | Connects the oracle to the Groundworkers plugin host. |

## Versioning and releases

Versions are derived from Git tags. The minimum supported versions must be the
Groundworkers release that provides the concept facts lookup and the
omop-semantics release that provides the projection vocabulary protocol with
answer-list checks.

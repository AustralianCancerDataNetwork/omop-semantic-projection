# Project records with Groundworkers

## Configure site catalogues and maps

Install the plugin alongside Groundworkers. The plugin uses the host's configured vocabulary
connection and performs a registry audit at startup. Audit warnings appear in the server log.

The plugin reads vocabulary tables through the host's CDM engine, which Groundworkers gives only
to trusted plugins. List the plugin in `trusted_plugins`; otherwise the host does not load it
and reports `needs trusted_plugins (cdm_engine)` in its plugin issues.

```toml
[tools.groundworkers]
trusted_plugins = ["omop_semantic_projection"]
```

Add any site catalogues in the order you want them loaded. The packaged omop-semantics catalogue
loads first. When two layers define the same shape, the later definition replaces the whole
earlier shape. Restart Groundworkers after editing a catalogue or map.

This stack TOML fragment loads network and site catalogues and configures two named maps.

```toml
[tools.omop_semantic_projection]
site_catalogues = ["catalogues/network.yaml", "catalogues/site.yaml"]

[tools.omop_semantic_projection.external_maps]
diagnosis-status = "maps/diagnosis-status.json"
severity-score = { mild = 1, severe = 3 }
```

Each name matches an `external_map` reference in a shape. The file
`maps/diagnosis-status.json` contains a JSON object such as the one below. Keep source codes as
strings. Use integer concept IDs for concept maps and finite numbers for numeric maps.

```json
{"principal": 32902, "secondary": 32908}
```

Absolute paths and paths starting with `~` are supported. Relative catalogue and map paths start
at the directory containing the stack TOML. If a file or shape cannot be loaded, Groundworkers
keeps serving its other tools. Use `groundworkers --describe` with the server's configuration to
check whether the plugin started, then consult the server log for the file and the error.

## Send a record

1. Call `semantic_list_shapes` with `{}`. Each entry lists the shape name, its roles and context,
   which of those are optional, and the expected code groups.
2. Create a binding. Map a role or context name to a key in your record. A concept position can
   also take `{"fixed": {"concept": "value_set.unit.label"}}`. Under `codes`, supply the
   source-code strings for each code group. Call `semantic_check_binding` with your `binding`
   to check this wiring and any available vocabulary checks for fixed concepts.
3. Call `semantic_project` with the binding and one record. Date values use `YYYY-MM-DD`.

This call uses `cancer_diagnosis_with_tumour_size` from the omop-semantics worked example
catalogue. To follow the example, include that catalogue in `site_catalogues` and configure
its `diagnosis-status` map as shown above.

```json
{
  "binding": {
    "shape": "cancer_diagnosis_with_tumour_size",
    "roles": {"diagnosis": "dx_concept", "size_test": "size_concept", "size": "tumour_size"},
    "context": {"visit_date": "visit_date", "visit": "visit_id", "status": "dx_status", "size_unit": "size_unit"}
  },
  "record": {
    "dx_concept": 4112853,
    "visit_date": "2026-03-04",
    "visit_id": 1207,
    "dx_status": "principal",
    "size_concept": 3018102,
    "tumour_size": 2.4,
    "size_unit": 8582
  }
}
```

## Read the result

`semantic_project` returns the omop-semantics `ProjectionResult` as JSON. The example returns a
condition, a measurement that describes it, and a link whose target is the local `diagnosis`
row. The result records the supplying layer in `shape_source` and stores the SHA-256 digest of
each consulted map in `maps`.

| Status | Meaning |
| --- | --- |
| `ok` | All required output was produced. Read any issues for optional fields or rows. |
| `partial` | Required input or output is missing. |
| `suppressed` | The shape's rules skipped all rows. |
| `invalid` | A record value, policy, or check failed. |

Read `constraint_checks` for vocabulary results. When a runtime has no vocabulary oracle,
checks that need one are marked `deferred`. A binding error returns `INVALID_INPUT` with issue
codes and binding keys. For more detail, call `semantic_check_binding`. Typed Python clients
can import `ShapeBinding` and `ProjectionResult` from `omop_semantics.projection`.

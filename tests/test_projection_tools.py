"""Exercise projection and binding checks through the registered handlers."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from groundworkers.base import GroundworkersMCPServer
from groundworkers.plugins import PluginContext
from oa_configurator import load_stack_config
from omop_semantics.projection import ShapeBinding, ShapeLoadError, ShapeRuntime

from omop_semantic_projection.config import ProjectionConfig
from omop_semantic_projection.plugin import plugin

EXAMPLE_CATALOGUE = Path(__file__).parent / "fixtures" / "projection_shapes.yaml"
DIAGNOSIS_MAP = {"principal": 32902, "secondary": 32908}
DIAGNOSIS_BINDING = ShapeBinding(
    shape="cancer_diagnosis_with_tumour_size",
    roles={
        "diagnosis": "dx_concept",
        "size_test": "size_concept",
        "size": "tumour_size",
    },
    context={
        "visit_date": "visit_date",
        "visit": "visit_id",
        "status": "dx_status",
        "size_unit": "size_unit",
    },
)
DIAGNOSIS_RECORD = {
    "dx_concept": 4112853,
    "visit_date": "2026-03-04",
    "visit_id": 1207,
    "dx_status": "principal",
    "size_concept": 3018102,
    "tumour_size": 2.4,
    "size_unit": 8582,
}


def _server(config: ProjectionConfig) -> GroundworkersMCPServer:
    context = Mock(spec=PluginContext, cdm_engine=None, cdm_session_factory=None)
    server = GroundworkersMCPServer("projection_test")
    plugin.register(server, plugin.build(context, config))
    return server


@pytest.fixture
def example_server():
    return _server(
        ProjectionConfig(
            site_catalogues=[EXAMPLE_CATALOGUE],
            external_maps={
                "diagnosis-status": DIAGNOSIS_MAP,
                "unused-scores": {"M": 1.5},
            },
        )
    )


def test_example_diagnosis_returns_the_original_result(example_server) -> None:
    expected = (
        ShapeRuntime.from_yaml_paths(
            [EXAMPLE_CATALOGUE], external_maps={"diagnosis-status": DIAGNOSIS_MAP}
        )
        .project(DIAGNOSIS_BINDING, DIAGNOSIS_RECORD)
        .to_dict()
    )
    result = example_server.call(
        "semantic_project", DIAGNOSIS_BINDING, DIAGNOSIS_RECORD
    )
    assert result == expected
    assert result["status"] == "ok"
    assert [row["row_id"] for row in result["rows"]] == ["diagnosis", "tumour_size"]
    assert result["links"][0]["fields"]["measurement_event_id"] == {"row": "diagnosis"}
    assert result["maps"] == {
        "diagnosis-status": "cc144e10948e8f6bc935aaf9666d94d58e749cb3d3a79a135c9b6be3ff9511ce"
    }
    assert example_server.call("semantic_check_binding", DIAGNOSIS_BINDING) == {
        "valid": True,
        "issues": [],
    }


def test_example_body_weight_converts_to_kilograms(example_server) -> None:
    binding = ShapeBinding(
        shape="body_weight",
        roles={"concept": "test", "value": "weight"},
        context={"unit": "unit", "visit_date": "date", "visit": "visit"},
    )
    result = example_server.call(
        "semantic_project",
        binding,
        {
            "test": 3025315,
            "weight": 160,
            "unit": 8739,
            "date": "2026-03-04",
            "visit": 1207,
        },
    )
    assert result["status"] == "ok"
    fields = result["rows"][0]["fields"]
    assert fields["unit_concept_id"] == 9529
    assert fields["value_as_number"] == pytest.approx(72.5747792)
    assert result["maps"] == {}


def test_missing_binding_context_and_missing_record_context(example_server) -> None:
    no_visit = {
        key: value for key, value in DIAGNOSIS_BINDING.context.items() if key != "visit"
    }
    binding = DIAGNOSIS_BINDING.model_copy(update={"context": no_visit})
    check = example_server.call("semantic_check_binding", binding)
    assert check == {
        "valid": False,
        "issues": [{"code": "unbound_context", "name": "visit", "check": None}],
    }
    error = example_server.call("semantic_project", binding, DIAGNOSIS_RECORD)
    assert error["code"] == "INVALID_INPUT"
    assert "unbound_context: visit" in error["message"]

    record = {
        key: value for key, value in DIAGNOSIS_RECORD.items() if key != "visit_id"
    }
    result = example_server.call("semantic_project", DIAGNOSIS_BINDING, record)
    assert result["status"] == "partial"
    assert any(issue["code"] == "missing_input" for issue in result["issues"])


def test_binding_error_names_keys_and_conflicting_declared_groups(
    example_server,
) -> None:
    binding = ShapeBinding(
        shape="criteria_gate_condition",
        roles={"concept": "diagnosis", "answer": "answer", "dx_role": "extra"},
        codes={"yes": ["overlap"], "no": ["overlap"], "undeclared": ["overlap"]},
    )
    result = example_server.call(
        "semantic_project", binding, {"answer": "unused record"}
    )
    assert result["error"] is True
    assert result["code"] == "INVALID_INPUT"
    assert "unknown_role: dx_role" in result["message"]
    assert "unknown_code_group: undeclared" in result["message"]
    assert "ambiguous_code: 'overlap' in no, yes" in result["message"]
    assert "unused record" not in result["message"]


def test_ordered_catalogues_list_and_project_the_effective_binding(tmp_path) -> None:
    layers = []
    for version, role in enumerate(("earlier_concept", "site_concept"), start=2):
        path = tmp_path / f"layer-{version}.yaml"
        path.write_text(
            f"""\
shapes:
  - name: numeric_measurement
    version: "{version}"
    roles: [{role}, value]
    rows:
      - id: measurement
        profile: measurement_numeric
        concept: {{role: {role}}}
        value: {{kind: numeric, source: {{role: value}}}}
""",
            encoding="utf-8",
        )
        layers.append(path)

    stack_path = tmp_path / "stack.toml"
    stack_path.write_text(
        """\
[tools.omop_semantic_projection]
site_catalogues = ["layer-2.yaml", "layer-3.yaml"]
""",
        encoding="utf-8",
    )
    server = _server(ProjectionConfig.validate_candidate(load_stack_config(stack_path)))
    shapes = server.call("semantic_list_shapes")["shapes"]
    (entry,) = (shape for shape in shapes if shape["name"] == "numeric_measurement")
    assert entry == {
        "name": "numeric_measurement",
        "roles": ["site_concept", "value"],
        "context": [],
        "optional_roles": [],
        "optional_context": [],
        "code_groups": [],
    }
    result = server.call(
        "semantic_project",
        ShapeBinding(
            shape="numeric_measurement",
            roles={"site_concept": "test", "value": "result"},
        ),
        {"test": 3024653, "result": 2.25},
    )
    assert result["shape_version"] == "3"
    assert result["shape_source"] == str(layers[-1])


def test_file_and_inline_map_digests_track_content(tmp_path, example_server) -> None:
    map_path = tmp_path / "status.json"
    map_path.write_text('{"secondary": 32908, "principal": 32902}', encoding="utf-8")
    config_path = tmp_path / "stack.toml"
    config_path.write_text(
        f"""\
[tools.omop_semantic_projection]
site_catalogues = ["{EXAMPLE_CATALOGUE.as_posix()}"]
[tools.omop_semantic_projection.external_maps]
diagnosis-status = "status.json"
""",
        encoding="utf-8",
    )
    config = ProjectionConfig.validate_candidate(load_stack_config(config_path))
    file_server = _server(config)

    inline = example_server.call(
        "semantic_project", DIAGNOSIS_BINDING, DIAGNOSIS_RECORD
    )
    assert (
        file_server.call("semantic_project", DIAGNOSIS_BINDING, DIAGNOSIS_RECORD)
        == inline
    )

    map_path.write_text('{"secondary": 32908, "principal": 32908}', encoding="utf-8")
    assert (
        file_server.call("semantic_project", DIAGNOSIS_BINDING, DIAGNOSIS_RECORD)
        == inline
    )
    changed = _server(config).call(
        "semantic_project", DIAGNOSIS_BINDING, DIAGNOSIS_RECORD
    )
    assert changed["maps"] != inline["maps"]
    assert changed["rows"][0]["fields"]["condition_status_concept_id"] == 32908


def test_missing_required_map_reports_shape_and_file() -> None:
    with pytest.raises(ShapeLoadError) as error:
        _server(ProjectionConfig(site_catalogues=[EXAMPLE_CATALOGUE]))
    assert str(EXAMPLE_CATALOGUE) in str(error.value)
    assert "shapes.cancer_diagnosis_with_tumour_size" in str(error.value)
    assert "unknown external map 'diagnosis-status'" in str(error.value)


@pytest.mark.parametrize(
    "contents", [None, "{", "[]", '{"M": "1.5"}', '{"M": true}', '{"M": NaN}']
)
def test_bad_map_file_reports_name_and_path(tmp_path, contents) -> None:
    path = tmp_path / "bad-map.json"
    if contents is not None:
        path.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError) as error:
        _server(ProjectionConfig(external_maps={"status": path}))
    assert "external map 'status'" in str(error.value)
    assert str(path) in str(error.value)

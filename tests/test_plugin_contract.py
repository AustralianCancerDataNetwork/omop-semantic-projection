"""Check how the installed package integrates with Groundworkers."""

from importlib.metadata import entry_points
from unittest.mock import MagicMock, Mock

from groundworkers.base import GroundworkersMCPServer
from groundworkers.plugins import PluginContext
from oa_configurator import StackConfig
from omop_semantics.projection import ShapeBinding

from omop_semantic_projection.plugin import plugin

DISTRIBUTION = "omop-semantic-projection"


def test_entry_point_is_registered_and_loads_the_singleton() -> None:
    points = [
        ep
        for ep in entry_points(group="groundworkers.plugins")
        if ep.dist is not None and ep.dist.name == DISTRIBUTION
    ]
    assert len(points) == 1
    assert points[0].name == plugin.name
    assert points[0].load() is plugin


def test_plugin_satisfies_the_required_contract() -> None:
    assert plugin.name == plugin.config_cls.tool_name == "omop_semantic_projection"
    config = plugin.config_cls.validate_candidate(StackConfig())
    assert config.catalogue_paths() == ()
    assert config.load_external_maps() == {}


def test_build_without_database_registers_tools_and_defers_checks(caplog) -> None:
    context = Mock(spec=PluginContext, cdm_engine=None, cdm_session_factory=None)
    service = plugin.build(context, plugin.config_cls())
    server = GroundworkersMCPServer("projection_test")
    with server.plugin_registration(plugin.name):
        plugin.register(server, service)

    assert server.list_tools() == [
        "semantic_check_binding",
        "semantic_list_shapes",
        "semantic_project",
    ]
    for tool in server.describe_tools().values():
        assert tool["toolsets"] == [f"plugin:{plugin.name}"]
        assert tool["annotations"]["readOnlyHint"] is True

    binding = ShapeBinding(
        shape="numeric_measurement", roles={"concept": "test", "value": "result"}
    )
    result = server.call(
        "semantic_project", binding, {"test": 3024653, "result": "2.25"}
    )
    assert result["status"] == "ok"
    assert result["rows"][0]["fields"] == {
        "measurement_concept_id": 3024653,
        "value_as_number": 2.25,
    }
    assert {check["status"] for check in result["constraint_checks"]} == {"deferred"}
    assert "Vocabulary registry audit" not in caplog.text


def test_build_audits_registry_once_using_host_sessions(caplog) -> None:
    session = MagicMock()
    session.__enter__.return_value.execute.return_value.all.return_value = []
    context = Mock(
        spec=PluginContext,
        cdm_engine=Mock(),
        cdm_vocab_engine=Mock(),
        cdm_session_factory=Mock(return_value=session),
    )

    service = plugin.build(context, plugin.config_cls())
    server = GroundworkersMCPServer("projection_test")
    plugin.register(server, service)
    assert server.call("semantic_list_shapes")["shapes"]
    context.cdm_session_factory.assert_called_once_with()
    assert caplog.text.count("Vocabulary registry audit:") == 1

"""Check how the installed package integrates with Groundworkers."""

from importlib.metadata import entry_points
from unittest.mock import MagicMock, Mock

from groundworkers.plugins import PluginContext

from omop_semantic_projection import ProjectionVocabularyOracle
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
    assert isinstance(plugin.name, str) and plugin.name
    assert plugin.config_cls is None
    assert callable(plugin.build)
    assert callable(plugin.register)


def test_build_requires_a_configured_vocabulary_connection() -> None:
    context = Mock(spec=PluginContext, cdm_engine=None)
    assert plugin.build(context, None) is None


def test_build_uses_host_sessions_and_registers_no_tools() -> None:
    session = MagicMock()
    session.__enter__.return_value.execute.return_value.all.return_value = []
    context = Mock(
        spec=PluginContext,
        cdm_engine=Mock(),
        cdm_session_factory=Mock(return_value=session),
    )

    oracle = plugin.build(context, None)
    assert isinstance(oracle, ProjectionVocabularyOracle)
    context.cdm_session_factory.assert_not_called()

    server = Mock()
    plugin.register(server, oracle)
    assert server.mock_calls == []
    context.cdm_session_factory.assert_not_called()

    assert not oracle.is_standard(1)
    context.cdm_session_factory.assert_called_once_with()

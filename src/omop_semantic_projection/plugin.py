"""Build the projection service and register its Groundworkers tools."""

from typing import ClassVar

from groundworkers.adapters.cdm import CDMAdapter
from groundworkers.adapters.omop_graph import OmopGraphAdapter
from groundworkers.base import GroundworkersMCPServer
from groundworkers.plugins import GroundworkersPlugin, PluginContext
from groundworkers.services.graph import GraphService
from groundworkers.services.vocab import VocabService
from oa_configurator import PackageConfigBase
from omop_semantics.projection import ShapeRuntime

from .config import ProjectionConfig
from .service import (
    ProjectionService,
    ProjectionVocabularyOracle,
    build_projection_oracle,
)
from .tools import register_tools


def _build_oracle(context: PluginContext) -> ProjectionVocabularyOracle | None:
    engine = context.cdm_engine
    sessions = context.cdm_session_factory
    if engine is None or sessions is None:
        return None

    cdm = CDMAdapter(
        engine, vocab_engine=context.cdm_vocab_engine, session_factory=sessions
    )
    return build_projection_oracle(
        VocabService(cdm), GraphService(OmopGraphAdapter(sessions))
    )


class OmopSemanticProjectionPlugin:
    """Groundworkers plugin for read-only semantic projection."""

    name = ProjectionConfig.tool_name
    config_cls: ClassVar[type[PackageConfigBase] | None] = ProjectionConfig

    def build(
        self, context: PluginContext, config: PackageConfigBase | None
    ) -> ProjectionService:
        if not isinstance(config, ProjectionConfig):
            raise TypeError("Expected validated semantic projection configuration.")
        return ProjectionService(
            ShapeRuntime.from_yaml_paths(
                config.catalogue_paths(),
                external_maps=config.load_external_maps(),
                oracle=_build_oracle(context),
            )
        )

    def register(self, server: GroundworkersMCPServer, state: object) -> None:
        if not isinstance(state, ProjectionService):
            raise TypeError("Expected an initialized projection service.")
        register_tools(server, state)


plugin: GroundworkersPlugin = OmopSemanticProjectionPlugin()

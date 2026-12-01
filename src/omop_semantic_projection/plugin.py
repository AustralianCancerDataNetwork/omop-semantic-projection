"""Compose the projection oracle from the host's configured vocabulary."""

from groundworkers.adapters.cdm import CDMAdapter
from groundworkers.adapters.omop_graph import OmopGraphAdapter
from groundworkers.plugins import PluginContext
from groundworkers.services.graph import GraphService
from groundworkers.services.vocab import VocabService

from .service import ProjectionVocabularyOracle


class OmopSemanticProjectionPlugin:
    """Groundworkers plugin for read-only projection vocabulary checks."""

    name = "omop_semantic_projection"
    config_cls = None

    def build(
        self, context: PluginContext, config: object
    ) -> ProjectionVocabularyOracle | None:
        """Create an oracle using the host's vocabulary-routed sessions."""
        engine = context.cdm_engine
        sessions = context.cdm_session_factory
        if engine is None or sessions is None:
            return None

        cdm = CDMAdapter(
            engine, vocab_engine=context.cdm_vocab_engine, session_factory=sessions
        )
        vocab = VocabService(cdm)
        graph = GraphService(OmopGraphAdapter(sessions))
        return ProjectionVocabularyOracle(vocab, graph)

    def register(self, server: object, state: object) -> None:
        """Register no tools."""


plugin = OmopSemanticProjectionPlugin()

"""Delegate projection to omop-semantics and vocabulary reads to Groundworkers."""

from collections.abc import Mapping
from typing import Any

from groundworkers.base.errors import GroundworkersError
from groundworkers.services.graph import GraphService
from groundworkers.services.vocab import VocabService
from omop_semantics.projection import (
    BindingIssue,
    CheckStatus,
    ClosedAnswerList,
    OmopShape,
    ProjectionResult,
    ShapeBinding,
    ShapeRuntime,
    VocabularyOracle,
)
from omop_semantics.runtime.default_valuesets import runtime
from omop_semantics.runtime.value_sets import RuntimeValueSets

from .registry_audit import warn_registry_findings


class ProjectionService:
    """Serve requests from one compiled shape runtime."""

    def __init__(self, shape_runtime: ShapeRuntime) -> None:
        self._runtime = shape_runtime

    def shapes(self) -> tuple[OmopShape, ...]:
        return tuple(self.get_shape(name) for name in self._runtime.names())

    def get_shape(self, name: str) -> OmopShape:
        return self._runtime.get(name)

    def check_binding(self, binding: ShapeBinding) -> tuple[BindingIssue, ...]:
        return self._runtime.check_binding(binding)

    def project(
        self, binding: ShapeBinding, record: Mapping[str, Any]
    ) -> ProjectionResult:
        return self._runtime.project(binding, record)


class ProjectionVocabularyOracle(VocabularyOracle):
    """Serve projection from the configured Groundworkers vocabulary role."""

    def __init__(self, vocab: VocabService, graph: GraphService) -> None:
        self._vocab = vocab
        self._graph = graph

    def is_descendant(self, concept_id: int, ancestor_id: int) -> bool:
        return self._graph.has_ancestor(concept_id, ancestor_id)

    def is_standard(self, concept_id: int) -> bool:
        concept = self._vocab.concept_facts((concept_id,)).get(concept_id)
        return concept is not None and concept.is_active and concept.is_standard

    def domain_of(self, concept_id: int) -> str | None:
        concept = self._vocab.concept_facts((concept_id,)).get(concept_id)
        return concept.domain_id if concept is not None and concept.is_active else None

    def reverse_relationship_concept_id(self, concept_id: int) -> int | None:
        return self._vocab.reverse_relationship_concept_id(concept_id)

    def domain_concept_id(self, domain_id: str) -> int | None:
        return self._vocab.domain_concept_id(domain_id)

    def closed_answer_concept_ids(self, question_concept_id: int) -> ClosedAnswerList:
        try:
            return self._vocab.answer_concept_ids(question_concept_id) or None
        except GroundworkersError:
            return CheckStatus.deferred


def build_projection_oracle(
    vocab: VocabService,
    graph: GraphService,
    *,
    registry: RuntimeValueSets = runtime,
) -> ProjectionVocabularyOracle:
    """Audit registry references and create the oracle for one projection runtime."""
    warn_registry_findings(vocab, registry)
    return ProjectionVocabularyOracle(vocab, graph)

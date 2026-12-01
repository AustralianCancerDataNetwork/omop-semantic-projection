"""Audit the vocabulary concepts named in projection registry value sets."""

import logging
from collections import Counter, defaultdict
from collections.abc import Iterator
from itertools import chain

from groundworkers.base.errors import GroundworkersError
from groundworkers.services.vocab import VocabService
from omop_semantics.runtime.value_sets import RuntimeValueSet, RuntimeValueSets

logger = logging.getLogger(__name__)


def _registry_references(
    registry: RuntimeValueSets,
) -> Iterator[tuple[int, str, bool]]:
    for name in dir(registry):
        value_set = getattr(registry, name)
        if not isinstance(value_set, RuntimeValueSet):
            continue
        for unit_name, unit in value_set.members.items():
            prefix = f"{name}.{unit_name}"
            for label, concept_id in unit.exact_mapper().items():
                yield concept_id, f"{prefix}.{label}", True
            for group in unit.groups.values():
                anchors = chain(
                    group.parent_mapper().items(),
                    group.excluded_parent_mapper().items(),
                )
                for label, concept_id in anchors:
                    yield concept_id, f"{prefix}.{label}", False


def warn_registry_findings(vocab: VocabService, registry: RuntimeValueSets) -> None:
    """Report missing, inactive, and non-standard registry references at startup."""
    references: dict[int, set[str]] = defaultdict(set)
    exact_references: dict[int, set[str]] = defaultdict(set)
    for concept_id, reference, require_standard in _registry_references(registry):
        if concept_id > 0:
            references[concept_id].add(reference)
            if require_standard:
                exact_references[concept_id].add(reference)
    try:
        concepts = vocab.concept_facts(references.keys())
    except GroundworkersError as exc:
        logger.warning(
            "Vocabulary registry audit unavailable (%s): %s", exc.code, exc.message
        )
        return
    counts: Counter[str] = Counter()
    for concept_id, labels in sorted(references.items()):
        fact = concepts.get(concept_id)
        if fact is None:
            reason = "missing"
        elif not fact.is_active:
            reason = "inactive"
        elif concept_id in exact_references and not fact.is_standard:
            reason = "non-standard"
            labels = exact_references[concept_id]
        else:
            continue
        counts[reason] += 1
        logger.info(
            "Vocabulary registry audit: concept %s is %s. References: %s",
            concept_id,
            reason,
            ", ".join(sorted(labels)),
        )
    logger.log(
        logging.WARNING if counts else logging.INFO,
        "Vocabulary registry audit: %d missing, %d inactive, %d non-standard",
        counts["missing"],
        counts["inactive"],
        counts["non-standard"],
    )

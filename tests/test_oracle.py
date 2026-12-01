import logging
from types import SimpleNamespace

from groundworkers.base.errors import GroundworkersError
from groundworkers.services.vocab import VocabularyConceptFacts
from omop_semantics.projection import CheckStatus
from omop_semantics.runtime.default_valuesets import runtime
from omop_semantics.runtime.value_sets import RuntimeValueSets

from omop_semantic_projection import ProjectionVocabularyOracle, build_projection_oracle


def _fail(*_args):
    raise GroundworkersError("QUERY_ERROR", "fixture query unavailable")


def test_oracle_distinguishes_unknown_inactive_and_nonstandard():
    facts = {
        1: VocabularyConceptFacts("Observation", True, True),
        2: VocabularyConceptFacts("Observation", True, False),
        3: VocabularyConceptFacts("Condition", False, True),
    }
    vocab = SimpleNamespace(concept_facts=lambda _ids: facts)
    oracle = ProjectionVocabularyOracle(vocab, SimpleNamespace())
    assert oracle.is_standard(1)
    assert oracle.domain_of(1) == "Observation"
    assert not oracle.is_standard(2)
    assert oracle.domain_of(2) == "Observation"
    for concept_id in (3, 100):
        assert not oracle.is_standard(concept_id)
        assert oracle.domain_of(concept_id) is None


def test_answer_lookup_distinguishes_absence_from_failure():
    vocab = SimpleNamespace(answer_concept_ids=lambda _question: frozenset({2, 4}))
    oracle = ProjectionVocabularyOracle(vocab, SimpleNamespace())
    assert oracle.closed_answer_concept_ids(1) == frozenset({2, 4})
    vocab.answer_concept_ids = lambda _question: frozenset()
    assert oracle.closed_answer_concept_ids(1) is None
    vocab.answer_concept_ids = _fail
    assert oracle.closed_answer_concept_ids(1) == CheckStatus.deferred


def test_startup_reports_bad_registry_ids_without_blocking(caplog):
    caplog.set_level(logging.INFO)
    registry = RuntimeValueSets({"observations": runtime["observations"]})
    answers = runtime.observations.yes_no_answers
    facts = {
        answers.no: VocabularyConceptFacts("Meas Value", False, True),
        runtime.observations.demography_concepts.country_of_birth: (
            VocabularyConceptFacts("Observation", True, False)
        ),
    }
    vocab = SimpleNamespace(concept_facts=lambda _ids: facts)
    assert build_projection_oracle(vocab, SimpleNamespace(), registry=registry)
    warnings = [
        record.message for record in caplog.records if record.levelno == logging.WARNING
    ]
    assert warnings == [
        "Vocabulary registry audit: 6 missing, 1 inactive, 1 non-standard"
    ]
    findings = [
        record.message for record in caplog.records if record.levelno == logging.INFO
    ]
    assert len(findings) == 8
    assert (
        f"Vocabulary registry audit: concept {answers.yes} is missing. "
        "References: observations.yes_no_answers.yes"
    ) in findings


def test_audit_logs_clean_summary_at_info(caplog):
    caplog.set_level(logging.INFO)
    registry = RuntimeValueSets({"observations": runtime["observations"]})

    def concept_facts(ids):
        return {
            concept_id: VocabularyConceptFacts("Observation", True, True)
            for concept_id in ids
        }

    vocab = SimpleNamespace(concept_facts=concept_facts)
    build_projection_oracle(vocab, SimpleNamespace(), registry=registry)
    assert [(record.levelno, record.message) for record in caplog.records] == [
        (
            logging.INFO,
            "Vocabulary registry audit: 0 missing, 0 inactive, 0 non-standard",
        )
    ]


def test_startup_reports_lookup_failure_without_blocking(caplog):
    vocab = SimpleNamespace(concept_facts=_fail)
    registry = RuntimeValueSets({"observations": runtime["observations"]})
    assert build_projection_oracle(vocab, SimpleNamespace(), registry=registry)
    assert "audit unavailable" in caplog.text


def test_startup_batches_registry_ids_and_accepts_nonstandard_anchors(caplog):
    caplog.set_level(logging.INFO)
    batches = []
    anchor = runtime.condition_modifiers.condition_modifier_values.laterality

    def concept_facts(ids):
        batches.append(ids)
        return {anchor: VocabularyConceptFacts("Meas Value", True, False)}

    vocab = SimpleNamespace(concept_facts=concept_facts)
    registry = RuntimeValueSets(
        {
            "condition_modifiers": runtime["condition_modifiers"],
            "observations": runtime["observations"],
        }
    )
    build_projection_oracle(vocab, SimpleNamespace(), registry=registry)
    assert len(batches) == 1
    assert anchor in batches[0]
    assert runtime.observations.yes_no_answers.yes in batches[0]
    assert "condition_modifiers.condition_modifier_values.laterality" not in caplog.text

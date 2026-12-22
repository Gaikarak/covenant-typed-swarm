import json
import pytest
from pydantic import ValidationError

from swarm.models import *
from swarm.orchestrator import HandoffError, run_swarm
from swarm.llm_adapter import SchemaFailure, typed_call

TASK = Task(task_id="t1", goal="Add rate limiting to the API", max_review_rounds=3)


def researcher(t):
    return ResearchBrief(
        parent_hash=t.digest(),
        claims=(
            Claim(
                claim_id="C1",
                statement="Token bucket suits bursty traffic",
                source="doc:rl-1",
                confidence=0.9,
            ),
            Claim(claim_id="C2", statement="Store counters in Redis", source="doc:rl-2", confidence=0.7),
        ),
    )


def make_coder(cites=("C1",)):
    def coder(brief, verdict):
        coder.n = getattr(coder, "n", 0) + 1
        return CodePatch(
            parent_hash=brief.digest(),
            revision=coder.n,
            files=(FileChange(path="rl.py", content="# bucket", justified_by=cites),),
            tests_added=coder.n - 1,
        )

    return coder


def reviewer_after(n_reject):
    state = {"i": 0}

    def reviewer(patch, brief):
        state["i"] += 1
        if state["i"] <= n_reject:
            return ReviewVerdict(
                parent_hash=patch.digest(),
                approved=False,
                issues=(Issue(severity=Severity.major, path="rl.py", message="add tests"),),
            )
        return ReviewVerdict(parent_hash=patch.digest(), approved=True)

    return reviewer


def test_happy_path_with_review_loop_and_trail():
    out = run_swarm(TASK, researcher, make_coder(), reviewer_after(1))
    assert out.status == "approved" and out.rounds == 2 and len(out.trail) == 1 + 1 + 2 * 2


def test_budget_exhaustion_is_terminal_not_infinite():
    out = run_swarm(TASK, researcher, make_coder(), reviewer_after(99))
    assert out.status == "exhausted" and out.rounds == 3


def test_raw_text_between_agents_is_rejected():
    with pytest.raises(HandoffError, match="raw text"):
        run_swarm(
            TASK, lambda t: "Here are my findings: rate limiting is good", make_coder(), reviewer_after(0)
        )


def test_drift_wrong_parent_hash_detected():
    stale = lambda t: ResearchBrief(
        parent_hash="deadbeefdeadbeef",
        claims=(Claim(claim_id="C1", statement="x y z", source="s:1", confidence=0.5),),
    )
    with pytest.raises(HandoffError, match="drift"):
        run_swarm(TASK, stale, make_coder(), reviewer_after(0))


def test_hallucinated_grounding_detected():
    with pytest.raises(HandoffError, match="not in the brief"):
        run_swarm(TASK, researcher, make_coder(cites=("C9",)), reviewer_after(0))


def test_dict_output_is_validated_not_trusted():
    bad = lambda t: {
        "kind": "research_brief",
        "parent_hash": t.digest(),
        "claims": [{"claim_id": "oops", "statement": "abc", "source": "s:1", "confidence": 2}],
    }
    with pytest.raises(HandoffError, match="validation"):
        run_swarm(TASK, bad, make_coder(), reviewer_after(0))


def test_models_are_frozen_strict_and_self_consistent():
    c = Claim(claim_id="C1", statement="abc", source="s:1", confidence=0.5)
    with pytest.raises(ValidationError):
        c.confidence = 1.0
    with pytest.raises(ValidationError):
        Claim(claim_id="C1", statement="abc", source="s:1", confidence="0.5")  # strict: no coercion
    with pytest.raises(ValidationError):
        ReviewVerdict(
            parent_hash="x",
            approved=True,
            issues=(Issue(severity=Severity.blocker, path="a", message="bad!"),),
        )
    with pytest.raises(ValidationError):
        ReviewVerdict(parent_hash="x", approved=False)


def test_llm_adapter_repairs_then_fails_loud():
    good = json.dumps({"claim_id": "C1", "statement": "abc", "source": "s:1", "confidence": 0.5})
    calls = iter(["sure! here you go", '{"claim_id":"C1"}', "```json\n" + good + "\n```"])
    assert typed_call(lambda p: next(calls), "x", Claim).claim_id == "C1"
    with pytest.raises(SchemaFailure):
        typed_call(lambda p: "never json", "x", Claim, max_repairs=2)

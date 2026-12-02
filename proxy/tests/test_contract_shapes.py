"""Contract-shape tests: the proxy must accept every ChatResponse WF-1 can legitimately emit."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from mock import get_mock_response
from models import ChatRequest, ChatResponse, ErrorCode

RID = str(uuid4())
SID = str(uuid4())


def _base(**over):
    body = {
        "version_contract": "1.3",
        "request_id": RID,
        "session_id": SID,
        "status": "completed",
        "intent": "data",
        "answer": "x",
        "key_numbers": [],
        "table": {"columns": [], "rows": []},
        "chart": None,
        "sql": None,
        "data_period": None,
        "source": [],
        "citations": [],
        "grounded": None,
        "warnings": [],
        "error": None,
        "execution": None,
    }
    body.update(over)
    return body


def test_mock_matches_appendix_b1_shape():
    m = get_mock_response(uuid4(), uuid4()).model_dump(mode="json")
    assert m["source"] == ["analytics.v_sales"]
    assert m["table"]["columns"] == [{"key": "revenue", "label": "Revenue", "type": "number"}]
    assert m["execution"] == {"duration_ms": 1200, "row_count": 1, "truncated": False}
    assert m["data_period"] == {"start": "2026-04-01", "end_exclusive": "2026-07-01"}


def test_data_completed_with_table_and_source_list():
    r = ChatResponse(
        **_base(
            source=["analytics.v_sales", "analytics.v_agents"],
            table={
                "columns": [
                    {"key": "city", "label": "city", "type": "string"},
                    {"key": "revenue", "label": "revenue", "type": "number"},
                ],
                "rows": [{"city": "Cairo", "revenue": 10}],
            },
            chart={"type": "bar", "title": "t", "x_key": "city", "y_key": "revenue"},
        )
    )
    assert r.source == ["analytics.v_sales", "analytics.v_agents"]


@pytest.mark.parametrize(
    "intent,code",
    [
        ("out_of_scope", "OUT_OF_SCOPE"),
        ("unsafe", "UNSAFE_REQUEST"),
    ],
)
def test_blocked_by_classifier(intent, code):
    r = ChatResponse(**_base(status="blocked", intent=intent, error={"code": code, "message": "m"}))
    assert r.error.code == ErrorCode(code)


@pytest.mark.parametrize(
    "status,code",
    [
        ("blocked", "SQL_GUARD_REJECTED"),
        ("failed", "DATABASE_ERROR"),
        ("failed", "LLM_ERROR"),
    ],
)
def test_data_failures(status, code):
    r = ChatResponse(**_base(status=status, error={"code": code, "message": "m"}))
    assert r.status == status


def test_definition_grounded_with_citations():
    r = ChatResponse(
        **_base(
            intent="definition",
            grounded=True,
            citations=[{"document_id": str(uuid4()), "filename": "a.pdf", "page": 2}],
        )
    )
    assert r.grounded is True


def test_legacy_string_shapes_are_rejected():
    with pytest.raises(ValidationError):
        ChatResponse(**_base(source="analytics.v_sales"))
    with pytest.raises(ValidationError):
        ChatResponse(**_base(table={"columns": ["a"], "rows": []}))
    with pytest.raises(ValidationError):
        ChatResponse(**_base(intent="unknown"))


def test_blank_question_is_rejected():
    with pytest.raises(ValidationError):
        ChatRequest(request_id=RID, session_id=SID, question="   ")

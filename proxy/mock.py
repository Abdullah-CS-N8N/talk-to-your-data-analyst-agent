"""Mock B.1 response generator when MOCK=true (matches Appendix B.1 of API Contracts v1.4.2)."""

from uuid import UUID

from models import ChatResponse, ColumnDef, TableData


def get_mock_response(request_id: UUID, session_id: UUID) -> ChatResponse:
    """Return the Appendix B.1 mock ChatResponse, echoing client request_id and session_id."""
    return ChatResponse(
        version_contract="1.3",
        request_id=request_id,
        session_id=session_id,
        status="completed",
        intent="data",
        answer="MOCK: total revenue in Q2 2026 was 1,000,000 EGP.",
        key_numbers=[{"label": "Revenue", "value": 1000000, "unit": "EGP"}],
        table=TableData(
            columns=[ColumnDef(key="revenue", label="Revenue", type="number")],
            rows=[{"revenue": 1000000}],
        ),
        chart=None,
        sql=(
            "SELECT SUM(sale_price) AS revenue FROM analytics.v_sales "
            "WHERE status='completed' AND sale_date >= '2026-04-01' "
            "AND sale_date < '2026-07-01' LIMIT 1000"
        ),
        data_period={"start": "2026-04-01", "end_exclusive": "2026-07-01"},
        source=["analytics.v_sales"],
        citations=[],
        grounded=None,
        warnings=[],
        error=None,
        execution={"duration_ms": 1200, "row_count": 1, "truncated": False},
    )

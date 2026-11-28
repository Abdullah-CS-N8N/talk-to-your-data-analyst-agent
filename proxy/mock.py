"""Mock B.1 response generator when MOCK=true."""

from uuid import UUID

from models import ChatResponse, TableData


def get_mock_response(request_id: UUID, session_id: UUID) -> ChatResponse:
    """Return Appendix B.1 mock ChatResponse, echoing client request_id and session_id."""
    return ChatResponse(
        version_contract="1.3",
        request_id=request_id,
        session_id=session_id,
        status="completed",
        intent="data",
        answer="Total revenue for the last 7 days was 142,500 EGP across 312 orders.",
        key_numbers=[
            {"label": "Total Revenue", "value": "142,500", "unit": "EGP"},
            {"label": "Orders", "value": "312", "unit": "orders"},
        ],
        table=TableData(
            columns=["date", "revenue_egp", "orders"],
            rows=[
                {"date": "2026-11-20", "revenue_egp": 20500, "orders": 45},
                {"date": "2026-11-21", "revenue_egp": 19800, "orders": 42},
                {"date": "2026-11-22", "revenue_egp": 21200, "orders": 48},
            ],
        ),
        chart={
            "type": "line",
            "x_key": "date",
            "y_key": "revenue_egp",
        },
        data_period={
            "start": "2026-11-20",
            "end_exclusive": "2026-11-27",
        },
        source="mart.daily_revenue",
        sql="SELECT date, revenue_egp, orders FROM mart.daily_revenue WHERE date >= '2026-11-20' AND date < '2026-11-27' ORDER BY date;",
        grounded=None,
        citations=[],
        warnings=[],
        execution={"duration_ms": 120, "row_count": 3},
        error=None,
    )

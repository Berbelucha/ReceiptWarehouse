"""
Receipts module for handling receipt-related API endpoints.
"""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query

from src.helpers import DateRange, Period, period_bounds
from src.models import Receipt, ReceiptItem, Store
from src.receipt_service import ReceiptService, get_receipt_service

# Create API router for receipts
router = APIRouter(prefix="/mcp", tags=["mcp"])


def get_date_range(
    period: Period = Query(Period.month),
    date_from: datetime | None = Query(None, alias="from"),
    date_to: datetime | None = Query(None, alias="to"),
) -> DateRange:
    midnight = lambda d: datetime.combine(d, time.min, tzinfo=UTC)

    anchor = midnight(date_from or date_to or datetime.now(UTC).date())
    defaults = period_bounds(period, anchor)
    start = midnight(date_from) if date_from else defaults.start
    end = midnight(date_to + timedelta(days=1)) if date_to else defaults.end

    if start >= end:
        raise HTTPException(422, "`from` must not be later than `to`")
    return DateRange(start, end)


@router.get("/", response_model=Decimal, operation_id="expenses_total")
async def get_expenses_total(
    receipt_service: ReceiptService = Depends(get_receipt_service),
    store_name: str | None = Query(None),
    date_range: DateRange = Depends(get_date_range),
):
    """
    Get a sum of expenses with optional filtering.

    Query Parameters:
    - store_name: Filter by store name
    - from: Filter by date (inclusive)
    - to: Filter by date (inclusive)
    - period: "month" or "year"
    """
    try:
        data = await receipt_service.get_receipts(store_name, date_range)
        result = 0
        for receipt in data:
            result = result + (receipt.total or Decimal(0))

        return result

    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error retrieving receipts: {e!s}")

@router.get("/receipts", response_model=list[Receipt], operation_id="receipts")
async def receipts(
    receipt_service: ReceiptService = Depends(get_receipt_service),
    store_name: str | None = Query(None),
    date_range: DateRange = Depends(get_date_range),
):
    """
    Get a list of receipts with optional filtering.

    Query Parameters:
    - store_name: Filter by store name
    - from: Filter by date (inclusive)
    - to: Filter by date (inclusive)
    - period: "month" or "year"
    """
    try:
        data = await receipt_service.get_receipts(store_name, date_range)
        return data

    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error retrieving receipts: {e!s}")

@router.get("/stores", response_model=list[Store], operation_id="stores")
async def stores(
    receipt_service: ReceiptService = Depends(get_receipt_service),
    store_name: str | None = Query(None),
):
    """
    Get a list of stores

    Query Parameters:
    - store_name: Filter by store name
    """
    try:
        return await receipt_service.get_stores(store_name)

    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error retrieving stores: {e!s}")


@router.get("/items", response_model=list[ReceiptItem], operation_id="items")
async def items(
    receipt_service: ReceiptService = Depends(get_receipt_service),
    name: str | None = Query(None),
    tag: str | None = Query(None),
    receipt_ids: list[int] | None = None,
):
    """
    Get a list of items

    Query Parameters:
    - name: Filter by item name
    - tag: Filter by item tags
    - receipt_ids: Filter by receipt
    """
    try:
        return await receipt_service.get_items(name, tag, receipt_ids)

    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Error retrieving items: {e!s}")

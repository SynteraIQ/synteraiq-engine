"""
Settings Router

Handles application settings and configuration endpoints.
"""

from typing import Dict, Any, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from api_gateway.dependencies.auth import get_current_user, CurrentUser
from core_platform.db.async_session import get_async_session
from core_platform.services.finance.budget.currency_service import CurrencyService
from api_gateway.dependencies.service_handler import ServiceHandler

router = APIRouter(
    prefix="/settings",
    tags=["Settings"],
    responses={404: {"description": "Not found"}},
)


@router.get("/currency", summary="Get currency configuration")
async def get_currency_settings(
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get currency configuration for the current account.
    
    Returns:
        Currency settings including default currency, supported currencies,
        and exchange rates.
    """
    handler = ServiceHandler(session, current_user)
    
    # Initialize currency service
    currency_service = CurrencyService(session)
    
    # Get default currency for account
    default_currency = await currency_service.get_account_currency(current_user.account_id)
    
    # Get full configuration
    full_config = currency_service.get_full_currency_config(default_currency["code"])
    
    # Get supported currencies
    supported_currencies = currency_service.get_supported_currencies()
    
    # Get exchange rates
    exchange_rates = await currency_service.get_exchange_rates(default_currency["code"])
    
    response = {
        "default_currency": full_config,
        "supported_currencies": supported_currencies,
        "exchange_rates": exchange_rates
    }
    
    return handler.success_response(
        message="Currency settings retrieved successfully",
        data=response
    )


@router.get("/fiscal-year", summary="Get fiscal year configuration")
async def get_fiscal_year_settings(
    include_list: bool = Query(True, description="Include list of fiscal years"),
    current_user: CurrentUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session)
) -> Dict[str, Any]:
    """
    Get fiscal year configuration for the current account.
    
    Returns:
        Fiscal year settings including current fiscal year,
        configuration, and list of available fiscal years.
    """
    handler = ServiceHandler(session, current_user)
    
    from core_platform.services.finance.budget.fiscal_year_service import FiscalYearService
    
    # Initialize fiscal year service
    fy_service = FiscalYearService(session)
    
    # Get current fiscal year
    current_fy = await fy_service.get_current_fiscal_year(current_user.account_id)
    
    # Get fiscal year details
    fy_details = await fy_service.get_fiscal_year_details(
        current_user.account_id,
        current_fy
    )
    
    response = {
        "current_fiscal_year": current_fy,
        "fiscal_year_details": fy_details
    }
    
    if include_list:
        # Get list of fiscal years
        fiscal_years = await fy_service.list_fiscal_years(
            current_user.account_id,
            count=5,
            include_future=True
        )
        response["fiscal_years"] = fiscal_years
    
    return handler.success_response(
        message="Fiscal year settings retrieved successfully",
        data=response
    )
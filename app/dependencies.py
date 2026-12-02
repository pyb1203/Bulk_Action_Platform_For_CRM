from uuid import UUID

from fastapi import HTTPException, status

from app.core.database import db_crud
from app.models.account import Account


async def verify_active_account(account_id: UUID) -> Account:
    """Ensure the referenced account exists and is active.

    Supports both direct invocation (`await verify_active_account(account_id)`)
    and FastAPI `Depends(verify_active_account)` when `account_id` is a query/path param.
    """
    account = await db_crud.get_one(Account, Account.id == account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")
    if not account.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account is inactive.")
    return account

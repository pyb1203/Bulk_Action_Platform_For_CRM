from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.core.database import db_crud
from app.models.account import Account
from app.schemas.account import AccountCreate, AccountResponse

router = APIRouter(prefix="/accounts", tags=["Accounts"])


@router.post("/create", response_model=AccountResponse, status_code=status.HTTP_201_CREATED)
async def create_account(account_in: AccountCreate) -> Account:
    """Create a CRM account required for associating bulk actions."""
    if account_in.email is not None:
        existing = await db_crud.get_one(Account, Account.email == str(account_in.email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

    account = Account(
        name=account_in.name,
        email=str(account_in.email) if account_in.email is not None else None,
        rate_limit_per_min=account_in.rate_limit_per_min,
    )
    try:
        return await db_crud.create(account)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

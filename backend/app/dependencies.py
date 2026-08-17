from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

# Typed dependency aliases — use these in route signatures instead of
# repeating the full Depends() expression everywhere.
DBSession = Annotated[AsyncSession, Depends(get_db)]

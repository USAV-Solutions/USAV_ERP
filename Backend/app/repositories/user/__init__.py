"""
User repository for database operations.
"""
from typing import Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserRole
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository for User operations."""
    
    def __init__(self, session: AsyncSession):
        super().__init__(User, session)
    
    async def get_by_username(self, username: str) -> Optional[User]:
        """Get user by username."""
        stmt = select(User).where(User.username == username)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_by_email(self, email: str) -> Optional[User]:
        """Get user by email (case-insensitive)."""
        clean = (email or "").strip().lower()
        if not clean:
            return None
        stmt = select(User).where(func.lower(User.email) == clean)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_username_or_email(self, identifier: str) -> Optional[User]:
        """Resolve a user by email or username."""
        clean = (identifier or "").strip()
        if not clean:
            return None
        if "@" in clean:
            user = await self.get_by_email(clean)
            if user is not None:
                return user
            return await self.get_by_username(clean)
        user = await self.get_by_username(clean)
        if user is not None:
            return user
        return await self.get_by_email(clean)
    
    async def get_by_seatalk_id(self, seatalk_id: str) -> Optional[User]:
        """Get user by SeaTalk employee code."""
        stmt = select(User).where(User.seatalk_id == seatalk_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_active_users(
        self,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[User]:
        """Get all active users."""
        stmt = (
            select(User)
            .where(User.is_active == True)
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def get_by_role(
        self,
        role: UserRole,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[User]:
        """Get users by role."""
        stmt = (
            select(User)
            .where(User.role == role)
            .where(User.is_active == True)
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
    
    async def username_exists(self, username: str) -> bool:
        """Check if username is already taken."""
        user = await self.get_by_username(username)
        return user is not None
    
    async def email_exists(self, email: str) -> bool:
        """Check if email is already registered."""
        if not email:
            return False
        user = await self.get_by_email(email)
        return user is not None


__all__ = ["UserRepository"]

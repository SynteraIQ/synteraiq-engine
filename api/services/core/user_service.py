from datetime import datetime
from typing import List, Optional

from sqlalchemy import and_
from sqlalchemy.orm import Session

from api.entities.core.user import User, UserRole


class UserService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        return self.db.query(User).filter(User.email == email).first()

    def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID"""
        return self.db.query(User).filter(User.id == user_id).first()

    def get_user_roles(self, user_id: str) -> List[UserRole]:
        """Get user roles"""
        return self.db.query(UserRole).filter(UserRole.user_id == user_id).all()

    def update_last_login(self, user_id: str) -> bool:
        """Update user's last login timestamp"""
        try:
            user = self.get_user_by_id(user_id)
            if user:
                user.last_login_at = datetime.utcnow()
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            return False

    def get_users_by_account(self, account_id: str) -> List[User]:
        """
        Get all users for an account
        """
        try:
            return self.db.query(User).filter(User.account_id == account_id).all()
        except Exception as e:
            print(f"Get users by account error: {str(e)}")
            return []

    def get_users_by_organization(self, organization_id: str) -> List[User]:
        """
        Get all users for an organization
        """
        try:
            return (
                self.db.query(User)
                .filter(User.organization_id == organization_id)
                .all()
            )
        except Exception as e:
            print(f"Get users by organization error: {str(e)}")
            return []

    def create_user(self, user_data: dict) -> Optional[User]:
        """
        Create a new user
        """
        try:
            user = User(**user_data)
            self.db.add(user)
            self.db.commit()
            self.db.refresh(user)
            return user
        except Exception as e:
            print(f"Create user error: {str(e)}")
            self.db.rollback()
            return None

    def update_user(self, user_id: str, update_data: dict) -> bool:
        """
        Update user information
        """
        try:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user:
                for key, value in update_data.items():
                    if hasattr(user, key):
                        setattr(user, key, value)
                user.updated_at = datetime.utcnow()
                self.db.commit()
                return True
            return False
        except Exception as e:
            print(f"Update user error: {str(e)}")
            self.db.rollback()
            return False

    def deactivate_user(self, user_id: str) -> bool:
        """
        Deactivate a user
        """
        try:
            user = self.db.query(User).filter(User.id == user_id).first()
            if user:
                user.is_active = False
                user.updated_at = datetime.utcnow()
                self.db.commit()
                return True
            return False
        except Exception as e:
            print(f"Deactivate user error: {str(e)}")
            self.db.rollback()
            return False

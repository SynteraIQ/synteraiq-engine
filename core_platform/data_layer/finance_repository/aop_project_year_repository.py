"""
AOP Project Year Repository

Data access layer for AOP Project Year entities.
"""

from typing import List, Optional, Dict, Any
from uuid import UUID

from sqlalchemy import select, and_, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from core_platform.entities.finance import AOPProjectYear


class AOPProjectYearRepository:
    """Repository for AOP Project Year data operations"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, year: AOPProjectYear) -> AOPProjectYear:
        """
        Save a year record.
        
        Args:
            year: AOPProjectYear entity to save
            
        Returns:
            Created AOPProjectYear with ID
        """
        self.session.add(year)
        await self.session.commit()
        await self.session.refresh(year)
        return year
    
    async def bulk_create(self, years: List[AOPProjectYear]) -> List[AOPProjectYear]:
        """
        Insert multiple year records at once.
        
        Args:
            years: List of AOPProjectYear entities to insert
            
        Returns:
            List of created AOPProjectYear entities
        """
        if not years:
            return []
        
        # Add all years to session
        for year in years:
            self.session.add(year)
        
        # Commit all at once
        await self.session.commit()
        
        # Refresh all years to get generated fields
        for year in years:
            await self.session.refresh(year)
        
        return years
    
    async def find_by_id(self, year_id: UUID) -> Optional[AOPProjectYear]:
        """
        Fetch year record by ID.
        
        Args:
            year_id: Year record UUID
            
        Returns:
            AOPProjectYear if found, None otherwise
        """
        stmt = select(AOPProjectYear).where(
            and_(
                AOPProjectYear.id == year_id,
                AOPProjectYear.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def find_by_project_and_year(
        self,
        project_id: UUID,
        fiscal_year: int
    ) -> Optional[AOPProjectYear]:
        """
        Fetch a single year row for a project.
        
        Args:
            project_id: Project UUID
            fiscal_year: Fiscal year (e.g., 2025)
            
        Returns:
            AOPProjectYear if found, None otherwise
        """
        stmt = select(AOPProjectYear).where(
            and_(
                AOPProjectYear.project_id == project_id,
                AOPProjectYear.fiscal_year == fiscal_year,
                AOPProjectYear.deleted_at.is_(None)
            )
        )
        
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def list_by_project(
        self,
        project_id: UUID
    ) -> List[AOPProjectYear]:
        """
        All year allocations for a project.
        
        Args:
            project_id: Project UUID
            
        Returns:
            List of AOPProjectYear entities ordered by fiscal year
        """
        stmt = select(AOPProjectYear).where(
            and_(
                AOPProjectYear.project_id == project_id,
                AOPProjectYear.deleted_at.is_(None)
            )
        ).order_by(AOPProjectYear.fiscal_year)
        
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
    
    async def update(
        self,
        year_id: UUID,
        data: Dict[str, Any]
    ) -> Optional[AOPProjectYear]:
        """
        Update year data.
        
        Args:
            year_id: Year record UUID
            data: Dictionary of fields to update
            
        Returns:
            Updated AOPProjectYear if found, None otherwise
        """
        # Remove None values and system fields
        update_data = {
            k: v for k, v in data.items() 
            if v is not None and k not in ['id', 'created_at', 'updated_at', 'deleted_at', 'project_id']
        }
        
        if not update_data:
            return await self.find_by_id(year_id)
        
        stmt = (
            update(AOPProjectYear)
            .where(
                and_(
                    AOPProjectYear.id == year_id,
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
            .values(**update_data)
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        if result.rowcount > 0:
            return await self.find_by_id(year_id)
        return None
    
    async def bulk_upsert(
        self,
        project_id: UUID,
        year_data: List[Dict[str, Any]]
    ) -> List[AOPProjectYear]:
        """
        Bulk upsert multiple years for a project.
        
        This will insert new records or update existing ones based on
        project_id and fiscal_year combination.
        
        Args:
            project_id: Project UUID
            year_data: List of year data dictionaries
            
        Returns:
            List of upserted AOPProjectYear entities
        """
        if not year_data:
            return []
        
        # Prepare data with project_id
        from uuid import uuid4
        from datetime import datetime, timezone
        
        values = []
        for data in year_data:
            record = {
                'id': data.get('id') or uuid4(),
                'project_id': project_id,
                'fiscal_year': data['fiscal_year'],
                'currency': data.get('currency', 'USD'),
                'exchange_rate': data.get('exchange_rate', 1.0),
                'amount_in_currency': data.get('amount_in_currency'),
                'amount_in_base': data.get('amount_in_base'),
                'planned': data.get('planned', 0),
                'actuals_till_date': data.get('actuals_till_date', 0),
                'estimate': data.get('estimate', 0),
                'likely': data.get('likely', 0),
                'approved': data.get('approved', 0),
                'created_at': datetime.now(timezone.utc),
                'updated_at': datetime.now(timezone.utc)
            }
            values.append(record)
        
        # Use PostgreSQL's INSERT ... ON CONFLICT
        stmt = insert(AOPProjectYear).values(values)
        
        # On conflict, update all fields except id, project_id, fiscal_year
        update_dict = {
            'currency': stmt.excluded.currency,
            'exchange_rate': stmt.excluded.exchange_rate,
            'amount_in_currency': stmt.excluded.amount_in_currency,
            'amount_in_base': stmt.excluded.amount_in_base,
            'planned': stmt.excluded.planned,
            'actuals_till_date': stmt.excluded.actuals_till_date,
            'estimate': stmt.excluded.estimate,
            'likely': stmt.excluded.likely,
            'approved': stmt.excluded.approved,
            'updated_at': stmt.excluded.updated_at
        }
        
        stmt = stmt.on_conflict_do_update(
            constraint='uq_project_year',
            set_=update_dict
        )
        
        await self.session.execute(stmt)
        await self.session.commit()
        
        # Return updated list
        return await self.list_by_project(project_id)
    
    async def delete_by_project(self, project_id: UUID) -> int:
        """
        Delete all year records for a project.
        
        Args:
            project_id: Project UUID
            
        Returns:
            Number of records deleted
        """
        from datetime import datetime, timezone
        
        stmt = (
            update(AOPProjectYear)
            .where(
                and_(
                    AOPProjectYear.project_id == project_id,
                    AOPProjectYear.deleted_at.is_(None)
                )
            )
            .values(deleted_at=datetime.now(timezone.utc))
        )
        
        result = await self.session.execute(stmt)
        await self.session.commit()
        
        return result.rowcount
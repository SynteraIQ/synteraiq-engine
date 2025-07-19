from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from uuid import UUID
import uuid
from datetime import datetime, timedelta

from apps.api.models.user_group import UserGroup, UserGroupMember, GroupType, ApprovalLevel
from apps.api.models.approval_workflow import (
    ApprovalWorkflow, ApprovalWorkflowStep, ApprovalRequest, ApprovalDecision
)
from apps.api.models.user import User
from apps.api.schemas.user_group import (
    UserGroupCreate, UserGroupUpdate, UserGroupResponse,
    UserGroupMemberCreate, UserGroupMemberUpdate, UserGroupMemberResponse,
    ApprovalWorkflowCreate, ApprovalWorkflowUpdate, ApprovalWorkflowResponse,
    ApprovalWorkflowStepCreate, ApprovalWorkflowStepUpdate, ApprovalWorkflowStepResponse,
    ApprovalRequestCreate, ApprovalRequestUpdate, ApprovalRequestResponse,
    ApprovalDecisionCreate, ApprovalDecisionResponse
)


class UserGroupService:
    """Service class for user group and approval workflow management"""
    
    def __init__(self, db: Session):
        self.db = db
    
    # UserGroup CRUD Operations
    def create_user_group(self, group_data: UserGroupCreate, created_by: Optional[UUID] = None) -> UserGroup:
        """Create a new user group"""
        # Check if group with same slug already exists in the organization
        existing_group = self.db.query(UserGroup).filter(
            and_(
                UserGroup.account_id == group_data.account_id,
                UserGroup.organization_id == group_data.organization_id,
                UserGroup.slug == group_data.slug
            )
        ).first()
        
        if existing_group:
            raise ValueError(f"Group with slug '{group_data.slug}' already exists in this organization")
        
        # Validate parent group if specified
        if group_data.parent_group_id:
            parent_group = self.get_user_group_by_id(
                group_data.parent_group_id, 
                group_data.account_id, 
                group_data.organization_id
            )
            if not parent_group:
                raise ValueError("Parent group not found")
        
        # Create new group
        db_group = UserGroup(
            id=uuid.uuid4(),
            account_id=group_data.account_id,
            organization_id=group_data.organization_id,
            name=group_data.name,
            slug=group_data.slug,
            description=group_data.description,
            group_type=group_data.group_type,
            parent_group_id=group_data.parent_group_id,
            requires_approval=group_data.requires_approval,
            approval_workflow_id=group_data.approval_workflow_id,
            is_active=group_data.is_active,
            max_members=group_data.max_members,
            created_by=created_by
        )
        
        self.db.add(db_group)
        self.db.commit()
        self.db.refresh(db_group)
        
        return db_group
    
    def get_user_group_by_id(self, group_id: UUID, account_id: UUID, organization_id: UUID) -> Optional[UserGroup]:
        """Get user group by ID within account and organization scope"""
        return self.db.query(UserGroup).filter(
            and_(
                UserGroup.id == group_id,
                UserGroup.account_id == account_id,
                UserGroup.organization_id == organization_id
            )
        ).first()
    
    def get_user_group_by_slug(self, slug: str, account_id: UUID, organization_id: UUID) -> Optional[UserGroup]:
        """Get user group by slug within account and organization scope"""
        return self.db.query(UserGroup).filter(
            and_(
                UserGroup.slug == slug,
                UserGroup.account_id == account_id,
                UserGroup.organization_id == organization_id
            )
        ).first()
    
    def get_user_groups(
        self, 
        account_id: UUID,
        organization_id: UUID,
        group_type: Optional[GroupType] = None,
        is_active: Optional[bool] = None,
        skip: int = 0, 
        limit: int = 100
    ) -> List[UserGroup]:
        """Get user groups with optional filtering and pagination"""
        query = self.db.query(UserGroup).filter(
            and_(
                UserGroup.account_id == account_id,
                UserGroup.organization_id == organization_id
            )
        )
        
        # Apply filters
        if group_type:
            query = query.filter(UserGroup.group_type == group_type)
        
        if is_active is not None:
            query = query.filter(UserGroup.is_active == is_active)
        
        # Apply pagination
        query = query.offset(skip).limit(limit)
        
        return query.all()
    
    def update_user_group(
        self, 
        group_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        group_data: UserGroupUpdate,
        updated_by: Optional[UUID] = None
    ) -> Optional[UserGroup]:
        """Update an existing user group"""
        db_group = self.get_user_group_by_id(group_id, account_id, organization_id)
        
        if not db_group:
            return None
        
        # Check for unique constraints if updating slug
        if group_data.slug and group_data.slug != db_group.slug:
            existing_slug = self.db.query(UserGroup).filter(
                and_(
                    UserGroup.slug == group_data.slug,
                    UserGroup.account_id == account_id,
                    UserGroup.organization_id == organization_id,
                    UserGroup.id != group_id
                )
            ).first()
            if existing_slug:
                raise ValueError(f"Group with slug '{group_data.slug}' already exists in this organization")
        
        # Update fields
        update_data = group_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_group, field, value)
        
        # Update timestamp
        db_group.updated_at = datetime.utcnow()
        
        self.db.commit()
        self.db.refresh(db_group)
        
        return db_group
    
    def delete_user_group(self, group_id: UUID, account_id: UUID, organization_id: UUID) -> bool:
        """Delete a user group"""
        db_group = self.get_user_group_by_id(group_id, account_id, organization_id)
        
        if not db_group:
            return False
        
        self.db.delete(db_group)
        self.db.commit()
        
        return True
    
    # UserGroup Member Management
    def add_group_member(
        self, 
        member_data: UserGroupMemberCreate,
        created_by: Optional[UUID] = None
    ) -> UserGroupMember:
        """Add a member to a user group"""
        # Validate group exists and is active
        group = self.get_user_group_by_id(
            member_data.group_id, 
            member_data.account_id, 
            member_data.organization_id
        )
        if not group or not group.is_active:
            raise ValueError("Group not found or not active")
        
        # Check if user exists and belongs to the organization
        user = self.db.query(User).filter(
            and_(
                User.id == member_data.user_id,
                User.account_id == member_data.account_id,
                User.organization_id == member_data.organization_id
            )
        ).first()
        
        if not user:
            raise ValueError("User not found or does not belong to the organization")
        
        # Check group member limit
        if group.max_members:
            current_members = self.db.query(UserGroupMember).filter(
                and_(
                    UserGroupMember.group_id == member_data.group_id,
                    UserGroupMember.is_active == True
                )
            ).count()
            
            if current_members >= group.max_members:
                raise ValueError(f"Group has reached maximum number of members ({group.max_members})")
        
        # Check if member already exists
        existing_member = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.account_id == member_data.account_id,
                UserGroupMember.organization_id == member_data.organization_id,
                UserGroupMember.group_id == member_data.group_id,
                UserGroupMember.user_id == member_data.user_id
            )
        ).first()
        
        if existing_member:
            if existing_member.is_active:
                raise ValueError("User is already an active member of this group")
            else:
                # Reactivate existing member
                existing_member.is_active = True
                existing_member.role = member_data.role
                existing_member.can_approve = member_data.can_approve
                existing_member.approval_level = member_data.approval_level
                self.db.commit()
                self.db.refresh(existing_member)
                return existing_member
        
        # Create new group member
        db_member = UserGroupMember(
            id=uuid.uuid4(),
            account_id=member_data.account_id,
            organization_id=member_data.organization_id,
            group_id=member_data.group_id,
            user_id=member_data.user_id,
            role=member_data.role,
            can_approve=member_data.can_approve,
            approval_level=member_data.approval_level,
            is_active=member_data.is_active,
            created_by=created_by
        )
        
        self.db.add(db_member)
        self.db.commit()
        self.db.refresh(db_member)
        
        return db_member
    
    def get_group_members(
        self, 
        account_id: UUID, 
        organization_id: UUID, 
        group_id: UUID,
        is_active: Optional[bool] = None
    ) -> List[UserGroupMember]:
        """Get all members of a group"""
        query = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.account_id == account_id,
                UserGroupMember.organization_id == organization_id,
                UserGroupMember.group_id == group_id
            )
        )
        
        if is_active is not None:
            query = query.filter(UserGroupMember.is_active == is_active)
        
        return query.all()
    
    def update_group_member(
        self,
        member_id: UUID,
        account_id: UUID,
        organization_id: UUID,
        member_data: UserGroupMemberUpdate
    ) -> Optional[UserGroupMember]:
        """Update group member permissions"""
        db_member = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.id == member_id,
                UserGroupMember.account_id == account_id,
                UserGroupMember.organization_id == organization_id
            )
        ).first()
        
        if not db_member:
            return None
        
        # Update fields
        update_data = member_data.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_member, field, value)
        
        self.db.commit()
        self.db.refresh(db_member)
        
        return db_member
    
    def remove_group_member(self, member_id: UUID, account_id: UUID, organization_id: UUID) -> bool:
        """Remove a member from a group (soft delete)"""
        db_member = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.id == member_id,
                UserGroupMember.account_id == account_id,
                UserGroupMember.organization_id == organization_id
            )
        ).first()
        
        if not db_member:
            return False
        
        db_member.is_active = False
        self.db.commit()
        
        return True
    
    # Approval Workflow Management
    def create_approval_workflow(
        self, 
        workflow_data: ApprovalWorkflowCreate,
        created_by: Optional[UUID] = None
    ) -> ApprovalWorkflow:
        """Create a new approval workflow"""
        # Create workflow
        db_workflow = ApprovalWorkflow(
            id=uuid.uuid4(),
            account_id=workflow_data.account_id,
            organization_id=workflow_data.organization_id,
            name=workflow_data.name,
            description=workflow_data.description,
            is_active=workflow_data.is_active,
            requires_all_approvals=workflow_data.requires_all_approvals,
            auto_approve_on_timeout=workflow_data.auto_approve_on_timeout,
            timeout_hours=workflow_data.timeout_hours,
            created_by=created_by
        )
        
        self.db.add(db_workflow)
        self.db.commit()
        self.db.refresh(db_workflow)
        
        return db_workflow
    
    def add_workflow_step(
        self, 
        step_data: ApprovalWorkflowStepCreate
    ) -> ApprovalWorkflowStep:
        """Add a step to an approval workflow"""
        # Validate workflow exists
        workflow = self.db.query(ApprovalWorkflow).filter(
            and_(
                ApprovalWorkflow.id == step_data.workflow_id,
                ApprovalWorkflow.is_active == True
            )
        ).first()
        
        if not workflow:
            raise ValueError("Workflow not found or not active")
        
        # Check if step number already exists
        existing_step = self.db.query(ApprovalWorkflowStep).filter(
            and_(
                ApprovalWorkflowStep.workflow_id == step_data.workflow_id,
                ApprovalWorkflowStep.step_number == step_data.step_number
            )
        ).first()
        
        if existing_step:
            raise ValueError(f"Step number {step_data.step_number} already exists in this workflow")
        
        # Create workflow step
        db_step = ApprovalWorkflowStep(
            id=uuid.uuid4(),
            workflow_id=step_data.workflow_id,
            step_number=step_data.step_number,
            name=step_data.name,
            description=step_data.description,
            approval_level=step_data.approval_level,
            required_approvers=step_data.required_approvers,
            timeout_hours=step_data.timeout_hours,
            approver_group_id=step_data.approver_group_id,
            approver_role=step_data.approver_role,
            is_required=step_data.is_required,
            can_escalate=step_data.can_escalate
        )
        
        self.db.add(db_step)
        self.db.commit()
        self.db.refresh(db_step)
        
        return db_step
    
    # Approval Request Management
    def create_approval_request(
        self, 
        request_data: ApprovalRequestCreate
    ) -> ApprovalRequest:
        """Create a new approval request"""
        # Validate workflow exists and is active
        workflow = self.db.query(ApprovalWorkflow).filter(
            and_(
                ApprovalWorkflow.id == request_data.workflow_id,
                ApprovalWorkflow.is_active == True
            )
        ).first()
        
        if not workflow:
            raise ValueError("Workflow not found or not active")
        
        # Calculate expiration time
        expires_at = datetime.utcnow() + timedelta(hours=workflow.timeout_hours)
        
        # Create approval request
        db_request = ApprovalRequest(
            id=uuid.uuid4(),
            account_id=request_data.account_id,
            organization_id=request_data.organization_id,
            title=request_data.title,
            description=request_data.description,
            request_type=request_data.request_type,
            workflow_id=request_data.workflow_id,
            requester_group_id=request_data.requester_group_id,
            requester_id=request_data.requester_id,
            current_step=1,
            status="pending",
            expires_at=expires_at
        )
        
        self.db.add(db_request)
        self.db.commit()
        self.db.refresh(db_request)
        
        return db_request
    
    def approve_request(
        self, 
        request_id: UUID,
        approver_id: UUID,
        decision: str = "approved",
        comments: Optional[str] = None
    ) -> Optional[ApprovalDecision]:
        """Approve or reject an approval request"""
        # Get the request
        request = self.db.query(ApprovalRequest).filter(ApprovalRequest.id == request_id).first()
        if not request:
            return None
        
        # Get current workflow step
        current_step = self.db.query(ApprovalWorkflowStep).filter(
            and_(
                ApprovalWorkflowStep.workflow_id == request.workflow_id,
                ApprovalWorkflowStep.step_number == request.current_step
            )
        ).first()
        
        if not current_step:
            return None
        
        # Validate approver permissions
        approver_member = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.user_id == approver_id,
                UserGroupMember.can_approve == True,
                UserGroupMember.is_active == True
            )
        ).first()
        
        if not approver_member:
            raise ValueError("User does not have approval permissions")
        
        # Create approval decision
        db_decision = ApprovalDecision(
            id=uuid.uuid4(),
            request_id=request_id,
            step_number=request.current_step,
            approval_level=current_step.approval_level,
            approver_id=approver_id,
            approver_group_id=approver_member.group_id,
            decision=decision,
            comments=comments
        )
        
        self.db.add(db_decision)
        
        # Update request status based on decision
        if decision == "rejected":
            request.status = "rejected"
            request.completed_at = datetime.utcnow()
        elif decision == "approved":
            # Check if this was the final step
            next_step = self.db.query(ApprovalWorkflowStep).filter(
                and_(
                    ApprovalWorkflowStep.workflow_id == request.workflow_id,
                    ApprovalWorkflowStep.step_number == request.current_step + 1
                )
            ).first()
            
            if not next_step:
                # This was the final step
                request.status = "approved"
                request.completed_at = datetime.utcnow()
            else:
                # Move to next step
                request.current_step += 1
        
        self.db.commit()
        self.db.refresh(db_decision)
        
        return db_decision
    
    # Statistics and Analytics
    def get_group_stats(self, account_id: UUID, organization_id: UUID, group_id: UUID) -> Dict[str, Any]:
        """Get group statistics"""
        group = self.get_user_group_by_id(group_id, account_id, organization_id)
        
        if not group:
            return {}
        
        # Count members
        total_members = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.group_id == group_id
            )
        ).count()
        
        active_members = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.group_id == group_id,
                UserGroupMember.is_active == True
            )
        ).count()
        
        # Count approvers
        approvers = self.db.query(UserGroupMember).filter(
            and_(
                UserGroupMember.group_id == group_id,
                UserGroupMember.can_approve == True,
                UserGroupMember.is_active == True
            )
        ).count()
        
        # Count child groups
        child_groups = self.db.query(UserGroup).filter(
            and_(
                UserGroup.parent_group_id == group_id,
                UserGroup.is_active == True
            )
        ).count()
        
        return {
            "group_id": group_id,
            "total_members": total_members,
            "active_members": active_members,
            "inactive_members": total_members - active_members,
            "approvers": approvers,
            "child_groups": child_groups,
            "max_members": group.max_members,
            "member_limit_reached": group.max_members and active_members >= group.max_members
        }
    
    def get_user_groups_by_user(self, user_id: UUID, account_id: UUID, organization_id: UUID) -> List[UserGroup]:
        """Get all groups that a user belongs to"""
        return self.db.query(UserGroup).join(UserGroupMember).filter(
            and_(
                UserGroupMember.user_id == user_id,
                UserGroupMember.is_active == True,
                UserGroup.account_id == account_id,
                UserGroup.organization_id == organization_id,
                UserGroup.is_active == True
            )
        ).all()
    
    def search_user_groups(self, account_id: UUID, organization_id: UUID, search_term: str, limit: int = 50) -> List[UserGroup]:
        """Search user groups by name or slug"""
        search_filter = or_(
            UserGroup.name.ilike(f"%{search_term}%"),
            UserGroup.slug.ilike(f"%{search_term}%")
        )
        
        return self.db.query(UserGroup).filter(
            and_(
                UserGroup.account_id == account_id,
                UserGroup.organization_id == organization_id,
                search_filter
            )
        ).limit(limit).all() 
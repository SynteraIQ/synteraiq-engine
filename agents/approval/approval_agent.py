"""
Approval Agent - Manages approval workflows and routing

This agent handles approval routing, escalations, and SLA monitoring.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum
import json

from agents.core.base_agent import BaseAgent, AgentRequest, AgentResponse

logger = logging.getLogger(__name__)


class ApprovalStatus(Enum):
    """Approval status"""
    PENDING = "pending"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    WITHDRAWN = "withdrawn"
    ON_HOLD = "on_hold"


class ApproverLevel(Enum):
    """Approver levels"""
    MANAGER = "manager"
    DIRECTOR = "director"
    VP = "vp"
    EXECUTIVE = "executive"
    BOARD = "board"


class NotificationType(Enum):
    """Notification types"""
    NEW_APPROVAL = "new_approval"
    REMINDER = "reminder"
    ESCALATION = "escalation"
    DECISION = "decision"
    SLA_WARNING = "sla_warning"
    SLA_BREACH = "sla_breach"


@dataclass
class ApprovalRequest:
    """Approval request details"""
    request_id: str
    proposal_id: str
    requester: str
    amount: Decimal
    priority: str  # "low", "normal", "high", "critical"
    submission_date: datetime
    required_by: Optional[datetime] = None
    current_approver: Optional[str] = None
    approval_chain: List[str] = field(default_factory=list)
    status: ApprovalStatus = ApprovalStatus.PENDING
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ApprovalDecision:
    """Approval decision record"""
    decision_id: str
    request_id: str
    approver: str
    decision: ApprovalStatus
    comments: Optional[str] = None
    conditions: List[str] = field(default_factory=list)
    decision_date: datetime = field(default_factory=datetime.utcnow)
    time_to_decision: Optional[timedelta] = None


@dataclass
class ApprovalRoute:
    """Approval routing configuration"""
    route_id: str
    name: str
    conditions: Dict[str, Any]  # Conditions for this route
    approvers: List[Dict[str, Any]]  # List of approvers with levels
    escalation_path: List[str]
    sla_hours: int
    auto_approve_threshold: Optional[Decimal] = None
    require_all: bool = False  # Require all approvers vs any


@dataclass
class SLAStatus:
    """SLA tracking status"""
    request_id: str
    sla_hours: int
    elapsed_hours: float
    remaining_hours: float
    percentage_used: float
    is_breached: bool
    warning_sent: bool = False
    escalation_triggered: bool = False


@dataclass
class Notification:
    """Notification details"""
    notification_id: str
    type: NotificationType
    recipient: str
    subject: str
    message: str
    priority: str
    sent_at: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)


class ApprovalAgent(BaseAgent):
    """
    Approval agent for managing approval workflows
    
    Capabilities:
    - Approval routing based on rules
    - Threshold checking
    - Escalation management
    - SLA monitoring
    - Notification generation
    - Delegation handling
    """
    
    def __init__(self):
        super().__init__(agent_type="approval")
        
        # Load approval configurations
        self._routes = self._load_approval_routes()
        self._thresholds = self._load_approval_thresholds()
        self._sla_config = self._load_sla_config()
        
        # Active requests tracking
        self._active_requests: Dict[str, ApprovalRequest] = {}
        self._decisions: List[ApprovalDecision] = []
        self._notifications: List[Notification] = []
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        """Process approval requests"""
        task_type = request.task_type
        
        if task_type == "route_approval":
            return await self._handle_routing(request)
        elif task_type == "process_decision":
            return await self._handle_decision(request)
        elif task_type == "check_sla":
            return await self._handle_sla_check(request)
        elif task_type == "escalate":
            return await self._handle_escalation(request)
        elif task_type == "generate_notifications":
            return await self._handle_notification_generation(request)
        elif task_type == "get_status":
            return await self._handle_status_query(request)
        else:
            return AgentResponse(
                result=None,
                error=f"Unknown task type: {task_type}",
                metadata={"supported_tasks": [
                    "route_approval", "process_decision", "check_sla",
                    "escalate", "generate_notifications", "get_status"
                ]}
            )
    
    async def route_approval(self, proposal: Dict[str, Any]) -> ApprovalRoute:
        """
        Determine approval routing for a proposal
        
        Args:
            proposal: Proposal data
            
        Returns:
            ApprovalRoute with routing details
        """
        amount = Decimal(str(proposal.get("budget", 0)))
        category = proposal.get("category", "general")
        priority = proposal.get("priority", "normal")
        
        # Find matching route based on conditions
        selected_route = None
        
        for route in self._routes:
            conditions = route.conditions
            
            # Check amount range
            if "min_amount" in conditions and amount < Decimal(str(conditions["min_amount"])):
                continue
            if "max_amount" in conditions and amount > Decimal(str(conditions["max_amount"])):
                continue
            
            # Check category
            if "categories" in conditions and category not in conditions["categories"]:
                continue
            
            # Check priority
            if "priorities" in conditions and priority not in conditions["priorities"]:
                continue
            
            # Route matches
            selected_route = route
            break
        
        # If no specific route matches, use default
        if not selected_route:
            selected_route = self._get_default_route(amount)
        
        # Adjust SLA based on priority
        if priority == "critical":
            selected_route.sla_hours = max(4, selected_route.sla_hours // 4)
        elif priority == "high":
            selected_route.sla_hours = max(8, selected_route.sla_hours // 2)
        
        return selected_route
    
    async def process_decision(self, request_id: str, approver: str, 
                             decision: str, comments: Optional[str] = None,
                             conditions: List[str] = None) -> ApprovalDecision:
        """
        Process an approval decision
        
        Args:
            request_id: Approval request ID
            approver: Approver making the decision
            decision: Decision made (approved/rejected/etc.)
            comments: Optional comments
            conditions: Optional conditions for approval
            
        Returns:
            ApprovalDecision record
        """
        # Get the approval request
        approval_request = self._active_requests.get(request_id)
        if not approval_request:
            raise ValueError(f"Approval request {request_id} not found")
        
        # Calculate time to decision
        time_to_decision = datetime.utcnow() - approval_request.submission_date
        
        # Create decision record
        decision_record = ApprovalDecision(
            decision_id=self._generate_decision_id(),
            request_id=request_id,
            approver=approver,
            decision=ApprovalStatus(decision),
            comments=comments,
            conditions=conditions or [],
            time_to_decision=time_to_decision
        )
        
        # Update request status
        approval_request.status = ApprovalStatus(decision)
        
        # Store decision
        self._decisions.append(decision_record)
        
        # Handle next steps based on decision
        if decision == ApprovalStatus.APPROVED.value:
            # Check if more approvals needed
            next_approver = await self._get_next_approver(approval_request)
            if next_approver:
                approval_request.current_approver = next_approver
                approval_request.status = ApprovalStatus.IN_REVIEW
                await self._send_notification(
                    NotificationType.NEW_APPROVAL,
                    next_approver,
                    f"New approval request: {request_id}"
                )
            else:
                # All approvals complete
                approval_request.status = ApprovalStatus.APPROVED
                await self._send_notification(
                    NotificationType.DECISION,
                    approval_request.requester,
                    f"Proposal {approval_request.proposal_id} approved"
                )
        
        elif decision == ApprovalStatus.REJECTED.value:
            # Notify requester of rejection
            await self._send_notification(
                NotificationType.DECISION,
                approval_request.requester,
                f"Proposal {approval_request.proposal_id} rejected"
            )
        
        return decision_record
    
    async def check_sla(self, request_id: str) -> SLAStatus:
        """
        Check SLA status for an approval request
        
        Args:
            request_id: Approval request ID
            
        Returns:
            SLAStatus with current SLA metrics
        """
        approval_request = self._active_requests.get(request_id)
        if not approval_request:
            raise ValueError(f"Approval request {request_id} not found")
        
        # Get SLA hours for this request
        route = await self.route_approval({"budget": approval_request.amount})
        sla_hours = route.sla_hours
        
        # Calculate elapsed time
        elapsed = datetime.utcnow() - approval_request.submission_date
        elapsed_hours = elapsed.total_seconds() / 3600
        
        # Calculate remaining time
        remaining_hours = max(0, sla_hours - elapsed_hours)
        percentage_used = min(100, (elapsed_hours / sla_hours * 100)) if sla_hours > 0 else 100
        
        # Check if breached
        is_breached = elapsed_hours > sla_hours
        
        sla_status = SLAStatus(
            request_id=request_id,
            sla_hours=sla_hours,
            elapsed_hours=elapsed_hours,
            remaining_hours=remaining_hours,
            percentage_used=percentage_used,
            is_breached=is_breached
        )
        
        # Send warnings if needed
        if percentage_used >= 80 and not sla_status.warning_sent:
            await self._send_notification(
                NotificationType.SLA_WARNING,
                approval_request.current_approver,
                f"SLA warning: Request {request_id} at {percentage_used:.0f}% of SLA"
            )
            sla_status.warning_sent = True
        
        if is_breached and not sla_status.escalation_triggered:
            await self.escalate(request_id, "SLA breach")
            sla_status.escalation_triggered = True
        
        return sla_status
    
    async def escalate(self, request_id: str, reason: str) -> str:
        """
        Escalate an approval request
        
        Args:
            request_id: Approval request ID
            reason: Reason for escalation
            
        Returns:
            New approver after escalation
        """
        approval_request = self._active_requests.get(request_id)
        if not approval_request:
            raise ValueError(f"Approval request {request_id} not found")
        
        # Get escalation path
        route = await self.route_approval({"budget": approval_request.amount})
        escalation_path = route.escalation_path
        
        # Find next escalation level
        current_index = 0
        if approval_request.current_approver in escalation_path:
            current_index = escalation_path.index(approval_request.current_approver)
        
        if current_index < len(escalation_path) - 1:
            new_approver = escalation_path[current_index + 1]
        else:
            # Already at highest level
            new_approver = escalation_path[-1]
        
        # Update request
        approval_request.current_approver = new_approver
        approval_request.status = ApprovalStatus.ESCALATED
        
        # Send escalation notification
        await self._send_notification(
            NotificationType.ESCALATION,
            new_approver,
            f"ESCALATED: Approval request {request_id} - {reason}"
        )
        
        return new_approver
    
    async def generate_notifications(self, request_id: str) -> List[Notification]:
        """
        Generate notifications for an approval request
        
        Args:
            request_id: Approval request ID
            
        Returns:
            List of notifications generated
        """
        approval_request = self._active_requests.get(request_id)
        if not approval_request:
            return []
        
        notifications = []
        
        # Check SLA status
        sla_status = await self.check_sla(request_id)
        
        # Generate appropriate notifications based on status
        if approval_request.status == ApprovalStatus.PENDING:
            # Send initial notification
            notification = await self._send_notification(
                NotificationType.NEW_APPROVAL,
                approval_request.current_approver,
                f"New approval request: {request_id}",
                priority="high" if approval_request.priority == "critical" else "normal"
            )
            notifications.append(notification)
        
        elif sla_status.percentage_used >= 50 and not sla_status.warning_sent:
            # Send reminder
            notification = await self._send_notification(
                NotificationType.REMINDER,
                approval_request.current_approver,
                f"Reminder: Approval request {request_id} pending",
                priority="high"
            )
            notifications.append(notification)
        
        elif sla_status.is_breached:
            # Send breach notification
            notification = await self._send_notification(
                NotificationType.SLA_BREACH,
                approval_request.current_approver,
                f"SLA BREACHED: Approval request {request_id}",
                priority="critical"
            )
            notifications.append(notification)
        
        return notifications
    
    # Private helper methods
    
    async def _handle_routing(self, request: AgentRequest) -> AgentResponse:
        """Handle approval routing request"""
        try:
            proposal = request.parameters.get("proposal", {})
            route = await self.route_approval(proposal)
            
            # Create approval request
            approval_request = ApprovalRequest(
                request_id=self._generate_request_id(),
                proposal_id=proposal.get("id", ""),
                requester=proposal.get("requester", ""),
                amount=Decimal(str(proposal.get("budget", 0))),
                priority=proposal.get("priority", "normal"),
                submission_date=datetime.utcnow(),
                approval_chain=[a["approver"] for a in route.approvers],
                current_approver=route.approvers[0]["approver"] if route.approvers else None
            )
            
            # Store request
            self._active_requests[approval_request.request_id] = approval_request
            
            return AgentResponse(
                result={
                    "request_id": approval_request.request_id,
                    "route": route.__dict__,
                    "current_approver": approval_request.current_approver,
                    "sla_hours": route.sla_hours
                },
                confidence=0.95,
                metadata={"route_id": route.route_id}
            )
        except Exception as e:
            logger.error(f"Approval routing failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_decision(self, request: AgentRequest) -> AgentResponse:
        """Handle approval decision request"""
        try:
            request_id = request.parameters.get("request_id")
            approver = request.parameters.get("approver")
            decision = request.parameters.get("decision")
            comments = request.parameters.get("comments")
            conditions = request.parameters.get("conditions", [])
            
            decision_record = await self.process_decision(
                request_id, approver, decision, comments, conditions
            )
            
            # Convert timedelta for serialization
            result = decision_record.__dict__.copy()
            if result["time_to_decision"]:
                result["time_to_decision"] = str(result["time_to_decision"])
            result["decision_date"] = result["decision_date"].isoformat()
            
            return AgentResponse(
                result=result,
                confidence=1.0,
                metadata={"decision_id": decision_record.decision_id}
            )
        except Exception as e:
            logger.error(f"Decision processing failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_sla_check(self, request: AgentRequest) -> AgentResponse:
        """Handle SLA check request"""
        try:
            request_id = request.parameters.get("request_id")
            sla_status = await self.check_sla(request_id)
            
            return AgentResponse(
                result=sla_status.__dict__,
                confidence=1.0,
                metadata={"sla_breached": sla_status.is_breached}
            )
        except Exception as e:
            logger.error(f"SLA check failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_escalation(self, request: AgentRequest) -> AgentResponse:
        """Handle escalation request"""
        try:
            request_id = request.parameters.get("request_id")
            reason = request.parameters.get("reason", "Manual escalation")
            
            new_approver = await self.escalate(request_id, reason)
            
            return AgentResponse(
                result={"new_approver": new_approver, "reason": reason},
                confidence=1.0,
                metadata={"escalated": True}
            )
        except Exception as e:
            logger.error(f"Escalation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_notification_generation(self, request: AgentRequest) -> AgentResponse:
        """Handle notification generation request"""
        try:
            request_id = request.parameters.get("request_id")
            notifications = await self.generate_notifications(request_id)
            
            # Convert to dict for serialization
            result = []
            for notification in notifications:
                notif_dict = notification.__dict__.copy()
                notif_dict["type"] = notif_dict["type"].value
                notif_dict["sent_at"] = notif_dict["sent_at"].isoformat()
                result.append(notif_dict)
            
            return AgentResponse(
                result=result,
                confidence=1.0,
                metadata={"notifications_sent": len(notifications)}
            )
        except Exception as e:
            logger.error(f"Notification generation failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _handle_status_query(self, request: AgentRequest) -> AgentResponse:
        """Handle status query request"""
        try:
            request_id = request.parameters.get("request_id")
            approval_request = self._active_requests.get(request_id)
            
            if not approval_request:
                return AgentResponse(
                    result=None,
                    error=f"Request {request_id} not found"
                )
            
            # Get related decisions
            decisions = [d for d in self._decisions if d.request_id == request_id]
            
            # Convert to dict
            result = {
                "request": approval_request.__dict__.copy(),
                "decisions": [d.__dict__ for d in decisions],
                "current_status": approval_request.status.value
            }
            
            # Convert datetime and Decimal
            result["request"]["submission_date"] = result["request"]["submission_date"].isoformat()
            result["request"]["amount"] = str(result["request"]["amount"])
            result["request"]["status"] = result["request"]["status"].value
            
            return AgentResponse(
                result=result,
                confidence=1.0,
                metadata={"request_id": request_id}
            )
        except Exception as e:
            logger.error(f"Status query failed: {e}")
            return AgentResponse(result=None, error=str(e))
    
    async def _get_next_approver(self, approval_request: ApprovalRequest) -> Optional[str]:
        """Get next approver in chain"""
        if not approval_request.approval_chain:
            return None
        
        current_index = -1
        if approval_request.current_approver in approval_request.approval_chain:
            current_index = approval_request.approval_chain.index(approval_request.current_approver)
        
        if current_index < len(approval_request.approval_chain) - 1:
            return approval_request.approval_chain[current_index + 1]
        
        return None
    
    async def _send_notification(self, type: NotificationType, recipient: str, 
                                message: str, priority: str = "normal") -> Notification:
        """Send a notification"""
        notification = Notification(
            notification_id=self._generate_notification_id(),
            type=type,
            recipient=recipient,
            subject=f"[{type.value.upper()}] Approval Required",
            message=message,
            priority=priority
        )
        
        # Store notification
        self._notifications.append(notification)
        
        # In production, would actually send via email/SMS/push
        logger.info(f"Notification sent to {recipient}: {message}")
        
        return notification
    
    def _get_default_route(self, amount: Decimal) -> ApprovalRoute:
        """Get default approval route based on amount"""
        if amount <= Decimal("10000"):
            approvers = [{"approver": "manager", "level": ApproverLevel.MANAGER.value}]
            sla_hours = 24
        elif amount <= Decimal("50000"):
            approvers = [
                {"approver": "manager", "level": ApproverLevel.MANAGER.value},
                {"approver": "director", "level": ApproverLevel.DIRECTOR.value}
            ]
            sla_hours = 48
        elif amount <= Decimal("100000"):
            approvers = [
                {"approver": "director", "level": ApproverLevel.DIRECTOR.value},
                {"approver": "vp", "level": ApproverLevel.VP.value}
            ]
            sla_hours = 72
        else:
            approvers = [
                {"approver": "vp", "level": ApproverLevel.VP.value},
                {"approver": "executive", "level": ApproverLevel.EXECUTIVE.value}
            ]
            sla_hours = 96
        
        return ApprovalRoute(
            route_id="default",
            name="Default Route",
            conditions={"min_amount": 0, "max_amount": float("inf")},
            approvers=approvers,
            escalation_path=["manager", "director", "vp", "executive"],
            sla_hours=sla_hours
        )
    
    def _generate_request_id(self) -> str:
        """Generate unique request ID"""
        import uuid
        return f"APR-{uuid.uuid4().hex[:8].upper()}"
    
    def _generate_decision_id(self) -> str:
        """Generate unique decision ID"""
        import uuid
        return f"DEC-{uuid.uuid4().hex[:8].upper()}"
    
    def _generate_notification_id(self) -> str:
        """Generate unique notification ID"""
        import uuid
        return f"NOT-{uuid.uuid4().hex[:8].upper()}"
    
    def _load_approval_routes(self) -> List[ApprovalRoute]:
        """Load approval route configurations"""
        return [
            ApprovalRoute(
                route_id="route_1",
                name="Standard IT",
                conditions={
                    "min_amount": 0,
                    "max_amount": 50000,
                    "categories": ["it_infrastructure", "software_implementation"]
                },
                approvers=[
                    {"approver": "it_manager", "level": ApproverLevel.MANAGER.value},
                    {"approver": "finance_manager", "level": ApproverLevel.MANAGER.value}
                ],
                escalation_path=["it_manager", "it_director", "cto"],
                sla_hours=48
            ),
            ApprovalRoute(
                route_id="route_2",
                name="High Value",
                conditions={
                    "min_amount": 100000,
                    "max_amount": float("inf")
                },
                approvers=[
                    {"approver": "finance_director", "level": ApproverLevel.DIRECTOR.value},
                    {"approver": "cfo", "level": ApproverLevel.EXECUTIVE.value}
                ],
                escalation_path=["finance_director", "cfo", "ceo"],
                sla_hours=72,
                require_all=True
            ),
            ApprovalRoute(
                route_id="route_3",
                name="Fast Track",
                conditions={
                    "max_amount": 10000,
                    "priorities": ["low", "normal"]
                },
                approvers=[
                    {"approver": "department_manager", "level": ApproverLevel.MANAGER.value}
                ],
                escalation_path=["department_manager", "department_director"],
                sla_hours=24,
                auto_approve_threshold=Decimal("5000")
            )
        ]
    
    def _load_approval_thresholds(self) -> Dict[str, Decimal]:
        """Load approval threshold configurations"""
        return {
            "auto_approve": Decimal("5000"),
            "manager": Decimal("25000"),
            "director": Decimal("100000"),
            "vp": Decimal("500000"),
            "executive": Decimal("1000000"),
            "board": Decimal("5000000")
        }
    
    def _load_sla_config(self) -> Dict[str, Any]:
        """Load SLA configurations"""
        return {
            "default_hours": 48,
            "priority_multipliers": {
                "low": 2.0,
                "normal": 1.0,
                "high": 0.5,
                "critical": 0.25
            },
            "warning_threshold": 0.8,  # 80% of SLA
            "escalation_threshold": 1.0  # 100% of SLA
        }
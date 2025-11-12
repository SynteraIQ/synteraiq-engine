# Cross-Utilization Same Department - Flowcharts

## 1. High-Level Flow

```mermaid
graph TB
    Start([User Creates Proposal]) --> CheckBudget{Sufficient<br/>Department<br/>Budget?}

    CheckBudget -->|Yes| RegularFlow[Regular Approval Flow]
    CheckBudget -->|No| CreateCrossUtil[Create Cross-Util Request]

    CreateCrossUtil --> HODAllocate[HOD Selects Budget Sources]
    HODAllocate --> GeneratePreview[Generate Workflow Preview]

    GeneratePreview --> ShowPreview[Display Preview to User]
    ShowPreview --> ReviewDecision{User<br/>Decision}

    ReviewDecision -->|Adjust| HODAllocate
    ReviewDecision -->|Cancel| CancelRequest[Cancel Request]
    ReviewDecision -->|Confirm| ExecuteWorkflow[Execute Workflow]

    ExecuteWorkflow --> ValidateStep[Validate Request]
    ValidateStep --> DonorApprovals[Donor HOD Approvals]

    DonorApprovals --> AllApproved{All Donor<br/>HODs<br/>Approved?}
    AllApproved -->|No| HandleRejection[Release Reserved Budget]
    HandleRejection --> End1([End - Rejected])

    AllApproved -->|Yes| CheckSPG{SPG<br/>Required?}
    CheckSPG -->|Yes| SPGApproval[SPG Approves]
    CheckSPG -->|No| TransferBudget[Execute Budget Transfer]

    SPGApproval --> SPGDecision{SPG<br/>Approved?}
    SPGDecision -->|No| HandleRejection
    SPGDecision -->|Yes| TransferBudget

    TransferBudget --> UpdateStatus[Update Status: Completed]
    UpdateStatus --> ContinueProposal[Continue Proposal Approval]
    ContinueProposal --> End2([End - Success])

    CancelRequest --> End3([End - Cancelled])
    RegularFlow --> End4([Regular Flow])

    style Start fill:#e1f5e1
    style End1 fill:#ffe1e1
    style End2 fill:#e1f5e1
    style End3 fill:#fff4e1
    style End4 fill:#e1f5e1
    style GeneratePreview fill:#e1e5ff
    style ShowPreview fill:#e1e5ff
```

## 2. Dynamic Workflow Generation Flow

```mermaid
graph TB
    Input([HOD Allocates Budget]) --> ParseAlloc[Parse Allocations]

    ParseAlloc --> ExtractDonors[Extract Unique Donor Departments]
    ExtractDonors --> CountDonors{Number of<br/>Donor Depts}

    CountDonors -->|1| Single[Single Donor HOD]
    CountDonors -->|2+| Multiple[Multiple Donor HODs]

    Single --> ResolveHOD1[Resolve Donor HOD]
    Multiple --> ResolveHOD2[Resolve All Donor HODs]

    ResolveHOD1 --> CreateStep1[Create 1 Approval Step]
    ResolveHOD2 --> CreateStepN[Create N Approval Steps<br/>Parallel Execution]

    CreateStep1 --> CalcAmount[Calculate Total Amount]
    CreateStepN --> CalcAmount

    CalcAmount --> CheckThreshold{Amount ><br/>Dept Available<br/>Budget?}

    CheckThreshold -->|Yes| NeedSPG[SPG Approval Required]
    CheckThreshold -->|No| NoSPG[No SPG Needed]

    NeedSPG --> ResolveSPG[Resolve SPG Approver]
    ResolveSPG --> CreateSPGStep[Create SPG Step]
    CreateSPGStep --> CreateTransfer[Create Transfer Step]

    NoSPG --> CreateTransfer
    CreateTransfer --> CreateUpdate[Create Status Update Step]
    CreateUpdate --> GeneratePreview[Generate Preview Response]

    GeneratePreview --> CalcTimeline[Calculate Timeline]
    CalcTimeline --> IdentifyCritical[Identify Critical Path]
    IdentifyCritical --> GenWarnings[Generate Warnings]
    GenWarnings --> Output([Return Preview])

    style Input fill:#e1f5e1
    style Output fill:#e1f5e1
    style GeneratePreview fill:#e1e5ff
    style GenWarnings fill:#fff4e1
```

## 3. Approval Orchestration Flow

```mermaid
sequenceDiagram
    participant User as Requesting HOD
    participant System as System
    participant DonorHOD1 as Donor HOD (IT)
    participant DonorHOD2 as Donor HOD (Finance)
    participant SPG as SPG Approver
    participant Budget as Budget System

    User->>System: Allocate Budget Sources<br/>(IT: ₹12L, Finance: ₹8L)
    System->>System: Generate Workflow Preview
    System-->>User: Show Preview:<br/>2 Donor HODs (parallel)<br/>+ SPG (sequential)

    User->>System: Confirm & Execute
    System->>System: Start Workflow
    System->>System: Step 1: Validate

    par Parallel Donor HOD Approvals
        System->>DonorHOD1: Request Approval (₹12L)
        System->>DonorHOD2: Request Approval (₹8L)
    end

    Note over DonorHOD1,DonorHOD2: Both can approve simultaneously

    DonorHOD1->>System: Approve ₹12L
    DonorHOD2->>System: Approve ₹8L

    System->>System: All Donor HODs Approved
    System->>System: Check SPG Condition
    System->>SPG: Request Strategic Approval

    SPG->>System: Approve
    System->>Budget: Execute Transfer (₹20L)
    Budget-->>System: Transfer Complete
    System->>System: Update Status: Completed
    System-->>User: Cross-Util Complete
```

## 4. Preview Generation Detail Flow

```mermaid
flowchart TD
    Start([Allocations Saved]) --> GetRequest[Get Cross-Util Request]
    GetRequest --> GetAllocs[Get All Allocations]

    GetAllocs --> GroupByDept[Group by Donor Department]
    GroupByDept --> LoopDept{For Each<br/>Donor Dept}

    LoopDept -->|More| QueryRole[Query Business Role Assignment]
    QueryRole --> FindHOD{HOD<br/>Found?}

    FindHOD -->|Yes| AddApprover[Add to Approvers List]
    FindHOD -->|No| FallbackGM[Fallback to GM]
    FallbackGM --> AddWarning[Add Warning:<br/>No HOD Assigned]
    AddWarning --> AddApprover

    AddApprover --> LoopDept

    LoopDept -->|Done| CalcTotal[Calculate Total Amount]
    CalcTotal --> GetDeptBudget[Get Department Budget]
    GetDeptBudget --> CompareAmount{Total ><br/>Available?}

    CompareAmount -->|Yes| QuerySPG[Query SPG Business Role]
    QuerySPG --> SPGFound{SPG<br/>Found?}

    SPGFound -->|Yes| AddSPGStep[Add SPG to Steps]
    SPGFound -->|No| AddCriticalWarning[Add Critical Warning]
    AddCriticalWarning --> AddSPGStep

    AddSPGStep --> BuildSteps[Build Complete Step List]
    CompareAmount -->|No| BuildSteps

    BuildSteps --> AssignNumbers[Assign Step Numbers]
    AssignNumbers --> SetDependencies[Set Step Dependencies]
    SetDependencies --> CalcDurations[Calculate Durations]

    CalcDurations --> ParallelSteps[Identify Parallel Steps]
    ParallelSteps --> CriticalPath[Calculate Critical Path]
    CriticalPath --> Timeline[Estimate Timeline]

    Timeline --> GenRecommendations[Generate Recommendations]
    GenRecommendations --> FormatResponse[Format for UI Display]
    FormatResponse --> End([Return Preview])

    style Start fill:#e1f5e1
    style End fill:#e1f5e1
    style AddWarning fill:#fff4e1
    style AddCriticalWarning fill:#ffe1e1
    style FormatResponse fill:#e1e5ff
```

## 5. Temporal Workflow Execution Flow

```mermaid
stateDiagram-v2
    [*] --> WorkflowStarted: Execute Workflow

    WorkflowStarted --> ValidateRequest: Start
    ValidateRequest --> ValidationSuccess: Valid
    ValidateRequest --> ValidationFailed: Invalid

    ValidationFailed --> [*]: End Workflow

    ValidationSuccess --> DonorHODApprovals: Next

    state DonorHODApprovals {
        [*] --> WaitingDonor1
        [*] --> WaitingDonor2

        WaitingDonor1 --> Donor1Approved: Approve
        WaitingDonor1 --> Donor1Rejected: Reject

        WaitingDonor2 --> Donor2Approved: Approve
        WaitingDonor2 --> Donor2Rejected: Reject

        Donor1Approved --> AllDonorsCheck
        Donor2Approved --> AllDonorsCheck

        Donor1Rejected --> [*]: Any Rejection
        Donor2Rejected --> [*]: Any Rejection

        AllDonorsCheck --> [*]: All Approved
    }

    DonorHODApprovals --> DonorRejected: Rejection
    DonorHODApprovals --> AllDonorsApproved: All Approved

    DonorRejected --> ReleaseBudget: Rollback
    ReleaseBudget --> [*]: End Workflow

    AllDonorsApproved --> CheckSPGCondition: Next

    CheckSPGCondition --> SPGRequired: Condition Met
    CheckSPGCondition --> TransferBudget: Condition Not Met

    SPGRequired --> WaitingSPG
    WaitingSPG --> SPGApproved: Approve
    WaitingSPG --> SPGRejected: Reject

    SPGRejected --> ReleaseBudget
    SPGApproved --> TransferBudget

    TransferBudget --> TransferSuccess: Success
    TransferBudget --> TransferFailed: Failure

    TransferFailed --> [*]: Error
    TransferSuccess --> UpdateStatus
    UpdateStatus --> [*]: Completed

    note right of DonorHODApprovals
        Parallel execution:
        Both HODs can approve
        simultaneously
    end note

    note right of CheckSPGCondition
        Conditional step:
        Only if amount > threshold
    end note
```

## 6. Budget State Transitions

```mermaid
stateDiagram-v2
    [*] --> Available: Initial State

    Available --> Reserved: HOD Allocates
    note right of Reserved
        Budget locked,
        pending donor approval
    end note

    Reserved --> Available: Donor Rejects
    note left of Available
        Budget released
        back to donor
    end note

    Reserved --> Reserved: Donor Approves
    note right of Reserved
        Still reserved,
        awaiting final approval
    end note

    Reserved --> Available: SPG Rejects
    note left of Available
        Budget released
        on senior rejection
    end note

    Reserved --> Transferred: Workflow Completes
    note right of Transferred
        Budget moved to
        requesting department
    end note

    Transferred --> [*]: Final State
```

## 7. Error Handling Flow

```mermaid
graph TB
    Start([Workflow Execution]) --> TryValidate[Try: Validate Request]
    TryValidate --> ValidateOK{Success?}

    ValidateOK -->|No| LogError1[Log Error]
    LogError1 --> NotifyAdmin1[Notify Admin]
    NotifyAdmin1 --> End1([End - Validation Failed])

    ValidateOK -->|Yes| TryDonorApproval[Try: Donor HOD Approval]
    TryDonorApproval --> DonorTimeout{Timeout?}

    DonorTimeout -->|Yes| Escalate[Escalate to GM]
    Escalate --> WaitGM[Wait for GM]
    WaitGM --> GMDecision{GM<br/>Decision}

    GMDecision -->|Approve| Continue1[Continue Workflow]
    GMDecision -->|Reject| RollbackDonor[Rollback: Release Budget]

    DonorTimeout -->|No| DonorDecision{Approved?}
    DonorDecision -->|Yes| Continue1
    DonorDecision -->|No| RollbackDonor

    RollbackDonor --> NotifyUser1[Notify User: Rejected]
    NotifyUser1 --> End2([End - Donor Rejected])

    Continue1 --> TrySPG[Try: SPG Approval]
    TrySPG --> SPGTimeout{Timeout?}

    SPGTimeout -->|Yes| EscalateCFO[Escalate to CFO]
    EscalateCFO --> WaitCFO[Wait for CFO]
    WaitCFO --> CFODecision{CFO<br/>Decision}

    CFODecision -->|Approve| Continue2[Continue Workflow]
    CFODecision -->|Reject| RollbackSPG[Rollback: Release Budget]

    SPGTimeout -->|No| SPGDecision{Approved?}
    SPGDecision -->|Yes| Continue2
    SPGDecision -->|No| RollbackSPG

    RollbackSPG --> NotifyUser2[Notify User: SPG Rejected]
    NotifyUser2 --> End3([End - SPG Rejected])

    Continue2 --> TryTransfer[Try: Transfer Budget]
    TryTransfer --> TransferOK{Success?}

    TransferOK -->|No| RetryTransfer[Retry Transfer]
    RetryTransfer --> RetryCount{Retry < 3?}

    RetryCount -->|Yes| TryTransfer
    RetryCount -->|No| LogError2[Log Critical Error]
    LogError2 --> NotifyAdmin2[Alert Admin]
    NotifyAdmin2 --> ManualIntervention[Require Manual Fix]
    ManualIntervention --> End4([End - Transfer Failed])

    TransferOK -->|Yes| UpdateStatus[Update Status]
    UpdateStatus --> NotifySuccess[Notify User: Success]
    NotifySuccess --> End5([End - Success])

    style End1 fill:#ffe1e1
    style End2 fill:#ffe1e1
    style End3 fill:#ffe1e1
    style End4 fill:#ffe1e1
    style End5 fill:#e1f5e1
    style LogError1 fill:#fff4e1
    style LogError2 fill:#fff4e1
    style ManualIntervention fill:#ffe1e1
```

## 8. User Decision Flow (Preview)

```mermaid
flowchart TD
    Start([Preview Generated]) --> Display[Display to User]
    Display --> UserReview{User Reviews}

    UserReview --> CheckWarnings{Warnings<br/>Present?}

    CheckWarnings -->|Yes| ShowWarnings[Show SPG Warning:<br/>"Will require SPG approval"]
    ShowWarnings --> UnderstandWarning{User<br/>Understands?}

    UnderstandWarning -->|No| ShowHelp[Show Help Text]
    ShowHelp --> UnderstandWarning

    UnderstandWarning -->|Yes| CheckTimeline{Review<br/>Timeline}
    CheckWarnings -->|No| CheckTimeline

    CheckTimeline --> TimelineOK{Acceptable?}

    TimelineOK -->|No| ConsiderOptions[Consider Options]
    ConsiderOptions --> Option1[Option 1: Reduce Amount]
    ConsiderOptions --> Option2[Option 2: Change Sources]
    ConsiderOptions --> Option3[Option 3: Accept Timeline]

    Option1 --> ModifyAlloc[Modify Allocations]
    Option2 --> ModifyAlloc
    ModifyAlloc --> RegenPreview[Regenerate Preview]
    RegenPreview --> Display

    Option3 --> ConfirmExec[Confirm Execution]
    TimelineOK -->|Yes| ConfirmExec

    ConfirmExec --> StartWorkflow[Start Workflow]
    StartWorkflow --> End([Workflow Running])

    UserReview --> CancelOption[Cancel Option]
    CancelOption --> ConfirmCancel{Sure to<br/>Cancel?}
    ConfirmCancel -->|Yes| DeleteAlloc[Delete Allocations]
    DeleteAlloc --> EndCancel([Cancelled])
    ConfirmCancel -->|No| Display

    style Start fill:#e1f5e1
    style End fill:#e1f5e1
    style EndCancel fill:#fff4e1
    style ShowWarnings fill:#fff4e1
    style StartWorkflow fill:#e1e5ff
```

## 9. Approver Resolution Flow

```mermaid
flowchart TD
    Start([Need Approver]) --> CheckType{Approver<br/>Type}

    CheckType -->|Donor HOD| GetDept[Get Donor Department]
    CheckType -->|SPG| GetWorkspace[Get Workspace]
    CheckType -->|Requesting HOD| GetReqDept[Get Requesting Department]

    GetDept --> QueryDonorRole[Query Business Role:<br/>HOD for Department]
    GetReqDept --> QueryReqRole[Query Business Role:<br/>HOD for Department]
    GetWorkspace --> QuerySPGRole[Query Business Role:<br/>SPG for Workspace]

    QueryDonorRole --> DonorAssigned{User<br/>Assigned?}
    QueryReqRole --> ReqAssigned{User<br/>Assigned?}
    QuerySPGRole --> SPGAssigned{User<br/>Assigned?}

    DonorAssigned -->|Yes| ReturnDonorHOD[Return HOD User]
    DonorAssigned -->|No| FallbackDonorGM[Fallback: GM Role]
    FallbackDonorGM --> GMAssigned{GM<br/>Assigned?}

    GMAssigned -->|Yes| ReturnGM[Return GM User]
    GMAssigned -->|No| ErrorNoDonorApprover[Error: No Approver]
    ErrorNoDonorApprover --> AlertAdmin1[Alert Admin]
    AlertAdmin1 --> EndError1([Error])

    ReturnGM --> AddWarning1[Add Warning:<br/>Using GM Fallback]
    AddWarning1 --> End1([Return User])

    ReqAssigned -->|Yes| ReturnReqHOD[Return Requesting HOD]
    ReqAssigned -->|No| ErrorNoReqApprover[Error: No HOD]
    ErrorNoReqApprover --> AlertAdmin2[Alert Admin]
    AlertAdmin2 --> EndError2([Error])

    SPGAssigned -->|Yes| ReturnSPG[Return SPG User]
    SPGAssigned -->|No| FallbackCFO[Fallback: CFO Role]
    FallbackCFO --> CFOAssigned{CFO<br/>Assigned?}

    CFOAssigned -->|Yes| ReturnCFO[Return CFO User]
    CFOAssigned -->|No| ErrorNoSPG[Error: No Strategic Approver]
    ErrorNoSPG --> AlertAdmin3[Alert Admin]
    AlertAdmin3 --> EndError3([Error])

    ReturnCFO --> AddWarning2[Add Warning:<br/>Using CFO Fallback]
    AddWarning2 --> End2([Return User])

    ReturnDonorHOD --> End1
    ReturnReqHOD --> End1
    ReturnSPG --> End2

    style EndError1 fill:#ffe1e1
    style EndError2 fill:#ffe1e1
    style EndError3 fill:#ffe1e1
    style End1 fill:#e1f5e1
    style End2 fill:#e1f5e1
    style AddWarning1 fill:#fff4e1
    style AddWarning2 fill:#fff4e1
```

## Summary

These flowcharts provide visual representations of:

1. **High-Level Flow** - End-to-end process from proposal to completion
2. **Dynamic Workflow Generation** - How steps are generated based on allocations
3. **Approval Orchestration** - Sequence of approvals with parallel execution
4. **Preview Generation Detail** - Step-by-step preview creation
5. **Temporal Workflow Execution** - State machine for workflow execution
6. **Budget State Transitions** - How budget states change through the process
7. **Error Handling** - Comprehensive error and rollback scenarios
8. **User Decision Flow** - User interaction with preview
9. **Approver Resolution** - Logic for finding the right approvers

These complement the design document and provide clear visual guidance for implementation.

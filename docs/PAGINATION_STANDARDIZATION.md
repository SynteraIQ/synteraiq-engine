# Pagination Standardization Migration

## Standard Format

All API list endpoints should follow this format:

**Backend Response:**
```json
{
  "success": true,
  "data": [...],
  "message": "Found N items",
  "meta": {
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total": 100,
      "total_pages": 5,
      "has_next": true,
      "has_prev": false
    },
    "filters_applied": {...}
  }
}
```

**Frontend Usage:**
```typescript
import { parseListResponse, PaginatedListResponse } from '@/src/shared/utils/api-response-parser';

const result = await response.json();
return parseListResponse<YourType>(result, page, page_size);
```

## Status: 24 / 111 Hooks Migrated (21.6%)

### ✅ Hooks Already Using Standard Format (24)

#### CapEx (6)
- ✅ `useFetchCapexProposals.ts` - Proposals list
- ✅ `useFetchProjects.ts` - AOP Projects list
- ✅ `useFetchAOPUploadHistory.ts` - AOP upload history
- ✅ `useFetchApprovalMatrices.ts` - Approval matrices
- ✅ `useApprovalsApi.ts` - Approvals list
- ✅ `useMutateUploadAopProject.ts` - Uses parseItemResponse

#### Shared Features (18)
- ✅ `playbooks/useFetchPlaybooks.ts` - Playbooks list
- ✅ `playbooks/useMutateSeedPlaybooks.ts` - Uses parseItemResponse
- ✅ `playbooks/useMutateDeletePlaybook.ts` - Uses parseItemResponse
- ✅ `playbooks/useMutateCreatePlaybook.ts` - Uses parseItemResponse
- ✅ `auth/useFetchRoles.tsx` - Roles list
- ✅ `auth/useMutateCreateRole.tsx` - Uses parseItemResponse
- ✅ `auth/useMutateUpdateRole.tsx` - Uses parseItemResponse
- ✅ `auth/useDeleteDepartment.tsx` - Uses parseItemResponse
- ✅ `auth/useMutateUpdateDepartment.tsx` - Uses parseItemResponse
- ✅ `auth/useMutateCreateDepartment.tsx` - Uses parseItemResponse
- ✅ `users/use-fetch-users.ts` - Users list
- ✅ `users/use-fetch-user.ts` - Single user
- ✅ `users/use-mutate-update-user.ts` - Uses parseItemResponse
- ✅ `users/useMutateInviteUser.tsx` - Uses parseItemResponse
- ✅ `departments/useFetchDepartments.ts` - Departments list
- ✅ `compliance/useMutateDeleteRole.ts` - Uses parseItemResponse
- ✅ `compliance/use-mutate-update-workspace.ts` - Uses parseItemResponse
- ✅ `compliance/use-mutate-create-workspace.ts` - Uses parseItemResponse

### ❌ Hooks Needing Migration (~87)

#### High Priority - Core Functionality

**Workflows (3)** 🔴 CRITICAL
- ❌ `shared/workflow/api/useFetchWorkflowRuns.ts`
  - Backend: `/workflows/runs`
  - Returns: `{runs: [...], total, page, page_size}`
  - Should return: `{data: [...], meta: {pagination: {...}}}`
- ❌ `shared/workflow/api/useFetchWorkflows.ts`
  - Backend: `/workflows/definitions`
- ❌ `shared/workflow/api/useFetchWorkflowStatus.ts`
  - Backend: `/workflows/{id}/status`

**Workflow Builder (2)** 🔴 CRITICAL
- ❌ `shared/workflow-builder/api/use-workflow-api.ts`
- ❌ `shared/workflow-builder/api/use-fetch-workflow-running-status.ts`

**Knowledge Base (5)** 🟡 IMPORTANT
- ❌ `shared/knowledge/api/knowledge-api.ts`
- ❌ `shared/knowledge/api/chat-session-api.ts`
- ❌ `shared/knowledge/api/useUpdateDocument.ts`
- ❌ `shared/knowledge/api/useMutateAskQuestion.ts`
- ❌ `shared/knowledge/api/useFetchKnowledgeDocument.ts`

**Audit Trail (3)** 🟡 IMPORTANT
- ❌ `shared/audit/api/use-fetch-audit-stats.ts`
- ❌ `shared/audit/api/use-fetch-entity-history.ts`
- ❌ `shared/audit/api/use-fetch-audit-activity.ts`

#### Medium Priority - Supporting Features

**Auth & Permissions (15)**
- ❌ `shared/auth/api/auth-api.ts`
- ❌ `shared/auth/api/useFetchUserRoles.ts`
- ❌ `shared/auth/api/useFetchAccountMembers.ts`
- ❌ `shared/auth/api/useFetchWorkspaceMembers.ts`
- ❌ `shared/auth/api/useFetchDepartmentMembers.ts`
- ❌ `shared/auth/api/use-fetch-permissions.ts`
- ❌ `shared/auth/api/useMutateAssignUserRole.ts`
- ❌ `shared/auth/api/useMutateRemoveUserRole.ts`
- ❌ `shared/auth/api/useMutateAssignAccountMember.ts`
- ❌ `shared/auth/api/useMutateRemoveAccountMember.ts`
- ❌ `shared/auth/api/useMutateAssignWorkspaceMember.ts`
- ❌ `shared/auth/api/useMutateRemoveWorkspaceMember.ts`
- ❌ `shared/auth/api/useMutateAssignDepartmentMember.ts`
- ❌ `shared/auth/api/useMutateRemoveDepartmentMember.ts`
- ❌ `shared/auth/api/useMutatesSignup.ts`

**Business Roles (5)**
- ❌ `shared/business-roles/api/useFetchBusinessRoles.ts`
- ❌ `shared/business-roles/api/useFetchRoleMaps.ts`
- ❌ `shared/business-roles/api/useFetchRoleMapsForUser.ts`
- ❌ `shared/business-roles/api/useCreateBusinessRole.ts`
- ❌ `shared/business-roles/api/useUpdateBusinessRole.ts`

**Permissions (1)**
- ❌ `shared/permissions/api/use-fetch-permission-catalog.ts`

**Budget (5)**
- ❌ `shared/budget/api/use-fetch-budget-insights.ts`
- ❌ `shared/budget/api/use-fetch-budget-departments.ts`
- ❌ `shared/budget/api/use-fetch-budget-movements.ts`
- ❌ `shared/budget/api/use-fetch-budget-allocations.ts`
- ❌ `shared/budget/api/use-fetch-budget-overview.ts`

**Workspace (2)**
- ❌ `shared/workspace/api/use-fetch-iq-modules.ts`
- ❌ `shared/compliance/api/use-mutate-delete-workspace.ts`

#### Lower Priority - Feature Specific

**CapEx Cross-Utilization (6)**
- ❌ `capex/finance/cross-utilization/api/useAllocateFromProjects.ts`
- ❌ `capex/finance/cross-utilization/api/useAllocateBudgets.ts`
- ❌ `capex/finance/cross-utilization/api/useTransferBudget.ts`
- ❌ `capex/finance/cross-utilization/api/useCreateCrossUtilRequest.ts`
- ❌ `capex/finance/cross-utilization/api/useFetchCrossUtilRequest.ts`
- ❌ `capex/finance/cross-utilization/api/useFetchCrossUtilRequests.ts`

**CapEx Proposals (11)**
- ❌ `capex/proposals/api/chat-api.ts`
- ❌ `capex/proposals/api/useMutateCreateAndSubmitProposal.ts`
- ❌ `capex/proposals/api/useCapexMetrics.ts`
- ❌ `capex/proposals/api/useLatestProposalSession.ts`
- ❌ `capex/proposals/api/useCapexUpload.ts`
- ❌ `capex/proposals/api/useFetchProjectsWithBudget.ts`
- ❌ `capex/proposals/api/useCheckBudget.ts`
- ❌ `capex/proposals/api/useCapexSimilar.ts`
- ❌ `capex/proposals/api/useMutateUpdateProposal.ts`
- ❌ `capex/proposals/api/useCapexHistory.ts`
- ❌ `capex/proposals/api/useMutateDeleteProposal.ts`

**CapEx Other (7)**
- ❌ `capex/api/useFetchCapexWorkflow.ts`
- ❌ `capex/api/useStepApprovalAction.ts`
- ❌ `capex/finance/aop/api/useFetchAOPProjectDetail.ts`
- ❌ `capex/projects/api/useFetchAOPProjectMetadata.ts`
- ❌ `capex/approval-matrix/api/useCreateApprovalMatrix.ts`
- ❌ `capex/approval-matrix/api/useUpdateApprovalMatrix.ts`

**Chat (2)**
- ❌ `shared/chat/api/useFetchChatHistory.ts`
- ❌ `shared/chat/api/useMutateChatMessage.ts`

**Compliance (4)**
- ❌ `shared/compliance/api/useComplianceModules.ts`
- ❌ `shared/compliance/api/usePolicies.ts`
- ❌ `shared/compliance/api/useComplianceUsers.ts`
- ❌ `shared/compliance/api/useRoles.ts`

**Account (1)**
- ❌ `shared/account/api/use-mutate-create-account.ts`

## Migration Phases

### Phase 1: Critical Workflows (Week 1)
- [ ] Migrate workflow API hooks (3)
- [ ] Update workflow backend endpoints
- [ ] Update workflow-builder hooks (2)
- [ ] Test workflow execution end-to-end

### Phase 2: Core Features (Week 2)
- [ ] Migrate knowledge base hooks (5)
- [ ] Update knowledge backend endpoints
- [ ] Migrate audit trail hooks (3)
- [ ] Update audit backend endpoints

### Phase 3: Auth & Permissions (Week 3)
- [ ] Migrate auth hooks (15)
- [ ] Migrate business roles hooks (5)
- [ ] Migrate permissions hooks (1)
- [ ] Update backend auth endpoints

### Phase 4: Budget & Workspace (Week 4)
- [ ] Migrate budget hooks (5)
- [ ] Migrate workspace hooks (2)
- [ ] Update backend budget/workspace endpoints

### Phase 5: CapEx Features (Week 5-6)
- [ ] Migrate cross-utilization hooks (6)
- [ ] Migrate remaining proposal hooks (11)
- [ ] Migrate other CapEx hooks (7)
- [ ] Update backend CapEx endpoints

### Phase 6: Misc Features (Week 7)
- [ ] Migrate chat hooks (2)
- [ ] Migrate compliance hooks (4)
- [ ] Migrate account hooks (1)
- [ ] Final cleanup and documentation

## Backend Endpoints to Update

### Priority 1: Workflows
- `/workflows/runs` - Change from `{runs: [...]}` to `{data: [...]}`
- `/workflows/definitions` - Standardize response
- `/workflows/{id}/status` - Standardize response

### Priority 2: Knowledge
- Knowledge base list endpoints
- Document search endpoints
- Chat session endpoints

### Priority 3: Audit
- `/audit/stats`
- `/audit/entity-history`
- `/audit/activity`

### Priority 4+: See phase plan above

## Testing Checklist

For each migrated endpoint:
- [ ] Backend returns `{success, data, meta: {pagination}}`
- [ ] Frontend uses `parseListResponse` or `parseItemResponse`
- [ ] Pagination controls work correctly
- [ ] Filtering works correctly
- [ ] Sorting works correctly
- [ ] Error handling works correctly
- [ ] Loading states work correctly
- [ ] Empty states work correctly

## Notes

- The standard format is already documented in `api-response-parser.ts`
- The `build_paginated_response` helper exists in backend `pagination_helper.py`
- All new endpoints MUST use the standard format
- Legacy endpoints should be migrated during feature work

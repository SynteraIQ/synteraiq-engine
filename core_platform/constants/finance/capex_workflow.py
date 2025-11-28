"""
CapEx Workflow Constants

Constants for CapEx workflow definition creation.
"""

# ============================================================================
# STEP IDs
# ============================================================================

STEP_ID_TRIGGER = "trigger_submit"
STEP_ID_CROSS_UTIL_APPROVAL_CHAIN = "cross_util_approval_chain"
STEP_ID_PATTERN_APPROVAL_CHAIN_LEVEL = "approval_chain_level_{level_num}"
STEP_ID_PATTERN_APPROVAL_LEVEL = "approval_level_{level_num}"


# ============================================================================
# STEP NAMES
# ============================================================================

STEP_NAME_TRIGGER = "Proposal Submitted"
STEP_NAME_CROSS_UTIL_CHAIN_TEMPLATE = "Cross-Util Budget Assembly ({cross_util_type})"


# ============================================================================
# ENTITY TYPES
# ============================================================================

ENTITY_TYPE_CAPEX_PROPOSAL = "CapExProposal"  # Entity class name
ENTITY_TYPE_CAPEX_PROPOSAL_LOWER = "capex_proposal"  # Used in workflow definition dict


# ============================================================================
# EXECUTION TYPES
# ============================================================================

EXECUTION_TYPE_SEQUENTIAL = "sequential"


# ============================================================================
# STRATEGIES
# ============================================================================

STRATEGY_APPROVAL_MATRIX = "approval_matrix"


# ============================================================================
# PHASES
# ============================================================================

PHASE_BUDGET_ASSEMBLY = "budget_assembly"


# ============================================================================
# WORKFLOW TYPES
# ============================================================================

WORKFLOW_TYPE_CAPEX_APPROVAL = "capex_approval"


# ============================================================================
# WORKFLOW NAMING
# ============================================================================

WORKFLOW_NAME_PREFIX = "WF"
WORKFLOW_NAME_SEPARATOR = "_"
DEFAULT_MATRIX_NAME = "Unknown_Matrix"


# ============================================================================
# DEFAULT VALUES
# ============================================================================

DEFAULT_LEVEL = 1
DEFAULT_SEQUENCE_START = 1
DEFAULT_SUBMITTER_NAME = None  # Use None instead of "System"
DEFAULT_UNKNOWN_USER = None  # Use None instead of "Unknown User"


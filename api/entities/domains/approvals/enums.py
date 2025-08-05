import enum


class ApprovalLevel(enum.Enum):
    """Approval level enumeration"""

    MANAGER = "manager"
    DIRECTOR = "director"
    VP = "vp"
    CFO = "cfo"
    BOARD = "board"
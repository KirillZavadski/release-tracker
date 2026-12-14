from enum import Enum

class Status_variable(str, Enum):
    DRAFT = "Draft"
    TESTING = "Testing"
    DEPLOYED = "Deployed"
    DEPRECATED = "Deprecated"

class BugStatus(str, Enum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    IN_TESTING = "IN_TESTING"
    FIXED = "FIXED"
    CLOSED = "CLOSED"
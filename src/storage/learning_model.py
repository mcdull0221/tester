"""Learning record data model."""
from dataclasses import dataclass


@dataclass
class LearningRecord:
    """Learning record from execution feedback."""
    id: int = 0
    exec_id: str = ""
    update_type: str = ""      # pokb | knowledge | assertion
    update_detail: str = ""    # JSON: specific update content
    created_at: str = ""

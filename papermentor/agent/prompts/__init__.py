from .section1_overview import build_overview_prompt
from .section2_prereqs import build_prereq_prompt
from .section3_walkthrough import build_walkthrough_prompt
from .section4_proof import build_proof_prompt
from .section5_glossary import build_glossary_prompt
from .section6_7_synthesis import build_synthesis_prompt
from .structure_detection import build_structure_prompt
from .system import PAPERMENTOR_SYSTEM_PROMPT

__all__ = [
    "PAPERMENTOR_SYSTEM_PROMPT",
    "build_overview_prompt",
    "build_prereq_prompt",
    "build_walkthrough_prompt",
    "build_proof_prompt",
    "build_glossary_prompt",
    "build_synthesis_prompt",
    "build_structure_prompt",
]

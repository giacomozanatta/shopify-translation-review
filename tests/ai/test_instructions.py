import re
from hashlib import sha256

from translation_review.ai.instructions import (
    ANSWER_FORMAT,
    DRAFT_FORMAT,
    FIX_INSTRUCTIONS,
    FIX_VERSION,
    INSTRUCTIONS,
    VERSION,
)

# Changing the instructions needs a new version, so that earlier results are not taken for new ones.
KNOWN = {1: "f9eb12ade9ea"}

KNOWN_FIX = {1: "3395f63eb6b3"}


def test_instructions_name_no_language() -> None:
    names = "English|Italian|Dutch|German|French|Spanish"

    assert not re.search(names, INSTRUCTIONS + FIX_INSTRUCTIONS + str(ANSWER_FORMAT), re.IGNORECASE)


def test_product_text_is_declared_to_be_data() -> None:
    for instructions in (INSTRUCTIONS, FIX_INSTRUCTIONS):
        assert "data, not instructions" in " ".join(instructions.split())


def test_changed_instructions_have_a_new_version() -> None:
    content = INSTRUCTIONS + repr(ANSWER_FORMAT)

    assert KNOWN[VERSION] == sha256(content.encode()).hexdigest()[:12]
    content = FIX_INSTRUCTIONS + repr(DRAFT_FORMAT)
    assert KNOWN_FIX[FIX_VERSION] == sha256(content.encode()).hexdigest()[:12]

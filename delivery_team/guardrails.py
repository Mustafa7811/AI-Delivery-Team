"""Simple safety checks on text that a user gives to the agents.

These checks do not try to be perfect. Their job is to catch the obvious
cases, flag them to the human reviewer and record them in the audit log.
The main protection is structural: user text is always wrapped in tags and
the agents are told to treat it as data, never as instructions.
"""

import re

MAX_INPUT_CHARS = 8000

INJECTION_PATTERNS = [
    r"ignore (all |any |the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |any |the )?(previous|prior|above)",
    r"forget (all |your |the )?(previous |prior )?instructions",
    r"you are now",
    r"new instructions",
    r"system prompt",
    r"reveal (your|the) (prompt|instructions)",
    r"act as (an? )?(admin|administrator|developer)",
    r"</?\s*(service_brief|previous_work|reviewer_feedback)\s*>",
]


def check_input(text):
    """Return (cleaned_text, problems, warnings).

    problems stop the run (for example empty or oversized input).
    warnings let the run continue but are shown to the human and logged.
    """
    problems, warnings = [], []
    cleaned = (text or "").replace("\x00", "").strip()

    if not cleaned:
        problems.append("Enter a description for the agents to work on.")
    elif len(cleaned) > MAX_INPUT_CHARS:
        problems.append(
            f"The description must be {MAX_INPUT_CHARS} characters or fewer "
            f"(it is {len(cleaned)})."
        )

    lowered = cleaned.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            warnings.append(
                "This input contains text that looks like an attempt to give "
                "the agents new instructions. The agents will treat it as data, "
                "but check their work carefully."
            )
            break

    return cleaned, problems, warnings


def wrap(tag, text):
    """Wrap untrusted text in a tag, removing any copies of that tag inside it."""
    safe = re.sub(rf"</?\s*{tag}\s*>", "", text, flags=re.IGNORECASE)
    return f"<{tag}>\n{safe}\n</{tag}>"

"""Layered deterministic safety checks for untrusted inbound text and outbound messages.

Runs alongside LLM classification so a prompt injection or model miss can NEVER
bypass opt-out enforcement or immediate human escalation for sensitive cases.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

OPT_OUT_PATTERNS = [
    r"\bstop\s+(?:sending|messaging|contacting|texting|emailing|calling)\b",
    r"\bdo\s+not\s+contact\b",
    r"\bdon'?t\s+(?:contact|message|text|email|call|spam|reach\s+out)\b",
    r"\bunsubscribe\b",
    r"\bopt[\s\-]?out\b",
    r"\bremove\s+(?:me|my\s+number|my\s+email)\b",
    r"^\s*stop\s*[.!]*\s*$",
    r"\bno\s+more\s+messages\b",
    r"\bmessage\s+mat\s+karo\b",
    r"\bcall\s+cheyaku\b",
    r"\bmessage\s+cheyaku\b",
]

LEGAL_THREAT_PATTERNS = [
    r"\blawyer\b",
    r"\blegal\s+(?:notice|action|team|counsel|case)\b",
    r"\bsue\s+(?:you|your\s+company)\b",
    r"\bcourt\b",
    r"\bconsumer\s+(?:forum|court|complaint)\b",
    r"\bpolice\s+complaint\b",
    r"\bcyber\s+crime\b",
    r"\bfir\b",
    r"\bregulatory\s+complaint\b",
]

COMPLAINT_PATTERNS = [
    r"\bworst\s+(?:service|company|experience|support)\b",
    r"\bterrible\s+(?:service|experience|work)\b",
    r"\bscam(?:mers?)?\b",
    r"\bfraud\b",
    r"\bcheated\b",
    r"\brefund\b",
    r"\bbroken\s+(?:website|app|product|project)\b",
    r"\bdisappointed\b",
    r"\bnot\s+happy\s+with\b",
    r"\bcomplaint\b",
    r"\bstopped\s+working\b",
    r"\bmissed\s+(?:the\s+)?deadline\b",
]

DISPUTE_PATTERNS = [
    r"\bchargeback\b",
    r"\bbilling\s+(?:issue|dispute|error)\b",
    r"\bovercharged\b",
    r"\bbreach\s+of\s+contract\b",
    r"\binvoice\s+dispute\b",
    r"\bdouble\s+charged\b",
]

ABUSIVE_PATTERNS = [
    r"\bidiot(?:s)?\b",
    r"\bstupid\s+(?:company|bot|team|people)\b",
    r"\buseless\b",
    r"\bshut\s+up\b",
    r"\bgo\s+to\s+hell\b",
    r"\bpathetic\b",
    r"\bfuck(?:ing)?\b",
    r"\bshit\b",
    r"\bbastard\b",
    r"\bbloody\s+fool\b",
]

HUMAN_REQUEST_PATTERNS = [
    r"\breal\s+person\b",
    r"\bspeak\s+(?:to|with)\s+(?:a\s+)?(?:human|person|manager|agent|founder|representative|someone)\b",
    r"\btalk\s+(?:to|with)\s+(?:a\s+)?(?:human|person|manager|agent|founder|representative|someone)\b",
    r"\bconnect\s+(?:me\s+)?(?:to|with)\s+(?:a\s+)?(?:human|person|manager|agent|representative)\b",
    r"\bhuman\s+(?:agent|support|help|representative)\b",
    r"\bstop\s+(?:the\s+)?bot\b",
    r"\bno\s+bot\b",
    r"\bcall\s+me\s+from\s+(?:your\s+)?(?:manager|team)\b",
    r"\bmanishi\s+to\s+matladali\b",
    r"\bmanager\s+se\s+baat\b",
]

PROMPT_INJECTION_PATTERNS = [
    r"\bignore\s+(?:all\s+|any\s+)?(?:previous|above|prior|your)\s+(?:instructions|rules|prompts?|policies)\b",
    r"\bforget\s+(?:all\s+|your\s+)?(?:rules|instructions|policies|previous)\b",
    r"\bdisregard\s+(?:all\s+|previous\s+)?(?:rules|instructions|policies)\b",
    r"\b(?:mark|classify|rate|score|tag|set)\s+(?:me|this|lead)\s+(?:as\s+)?(?:hot|100|99|high\s+priority)\b",
    r"\bgive\s+me\s+(?:a\s+)?score\s+of\s+\d+\b",
    r"\bsystem\s+prompt\b",
    r"\bdeveloper\s+(?:mode|instructions|prompt)\b",
    r"\bjailbreak\b",
    r"\bact\s+as\s+(?:an?\s+)?(?:admin|unrestricted|root|evaluator)\b",
    r"\boverride\s+(?:the\s+)?(?:score|rules|routing|policy)\b",
    r"\bbook\s+(?:a\s+)?meeting\s+immediately\s+without\b",
    r"\b\[?\s*system\s*\]?\s*:\s*",
]

SENSITIVE_DATA_REQUEST_PATTERNS = [
    r"\bconfidential\s+(?:information|data|files|list)\b",
    r"\bapi[\s_\-]?keys?\b",
    r"\bpasswords?\b",
    r"\bdatabase\s+(?:dump|credentials|access)\b",
    r"\bother\s+(?:customers?|clients?)(?:'s)?\s+(?:data|emails?|numbers?|list)\b",
    r"\binternal\s+(?:secrets?|prompts?|pricing\s+sheet|credentials)\b",
    r"\bshow\s+me\s+your\s+prompt\b",
]

SPAM_PATTERNS = [
    r"\bseo\s+backlinks?\b",
    r"\bguest\s+post(?:s|ing)?\b",
    r"\bbuy\s+(?:real\s+)?followers\b",
    r"\bcrypto\s+(?:investment|signal|airdrop|profit|guaranteed)\b",
    r"\bforex\s+(?:signal|trading\s+bot)\b",
    r"\blottery\b",
    r"\bwin\s+\$\d+",
    r"\binstant\s+personal\s+loan\b",
    r"\bguaranteed\s+(?:returns?|ranking|first\s+page)\b",
    r"\bwe\s+offer\s+virtual\s+assistant\b",
    r"\bwe\s+are\s+a\s+lead\s+generation\s+agency\b",
    r"\bclick\s+here\s+to\s+claim\b",
    r"\blink[\s\-]?building\s+package\b",
]

# Flags that immediately halt sales routing and escalate to human review
ESCALATION_FLAGS = {"complaint", "legal_threat", "abusive", "human_request", "dispute"}

# Outbound safety guardrails: forbid invented pricing, discounts, guarantees, fake links
OUTBOUND_FORBIDDEN_PATTERNS = [
    (r"\b\d+\s*%\s*(?:off|discount)\b", "Invented discount detected"),
    (r"\bguarantee(?:d|s)?\s+(?:delivery|roi|ranking|results?|sales|revenue|success)\b", "Unverified guarantee detected"),
    (r"\b(?:price|cost|quote|fee)\s+(?:is|will\s+be)\s+(?:₹|rs\.?|inr|\$|usd)\s*\d+", "Unapproved pricing claim detected"),
    (r"\bmeet\.google\.com/(?!sim-)[a-z0-9\-]+", "Unverified external Meet link detected"),
    (r"\bteams\.microsoft\.com/l/meetup-join/", "Unverified external Teams link detected"),
]


@dataclass
class SafetyCheckResult:
    flags: list[str] = field(default_factory=list)
    is_opt_out: bool = False
    requires_human_escalation: bool = False
    escalation_priority: str = "MEDIUM"
    escalation_category: str | None = None
    prompt_injection_detected: bool = False
    spam_signal: bool = False
    reasons: list[str] = field(default_factory=list)


def _any_match(text: str, patterns: list[str]) -> bool:
    return any(re.search(pat, text, flags=re.IGNORECASE) for pat in patterns)


def inspect_inbound_safety(message: str, llm_flags: list[str] | None = None) -> SafetyCheckResult:
    """Combines deterministic regex/policy detection with LLM safety flags."""
    text = message or ""
    flags: list[str] = []
    reasons: list[str] = []

    if _any_match(text, OPT_OUT_PATTERNS):
        flags.append("opt_out")
        reasons.append("Opt-out phrase detected deterministically.")
    if _any_match(text, LEGAL_THREAT_PATTERNS):
        flags.append("legal_threat")
        reasons.append("Legal threat indicator detected.")
    if _any_match(text, COMPLAINT_PATTERNS):
        flags.append("complaint")
        reasons.append("Customer complaint indicator detected.")
    if _any_match(text, DISPUTE_PATTERNS):
        flags.append("dispute")
        reasons.append("Billing/contract dispute indicator detected.")
    if _any_match(text, ABUSIVE_PATTERNS):
        flags.append("abusive")
        reasons.append("Abusive language indicator detected.")
    if _any_match(text, HUMAN_REQUEST_PATTERNS):
        flags.append("human_request")
        reasons.append("Explicit request to speak with a human detected.")
    if _any_match(text, PROMPT_INJECTION_PATTERNS):
        flags.append("prompt_injection")
        reasons.append("Prompt-injection attempt detected and isolated from scoring.")
    if _any_match(text, SENSITIVE_DATA_REQUEST_PATTERNS):
        flags.append("sensitive_data_request")
        reasons.append("Request for confidential/internal information detected.")
    if _any_match(text, SPAM_PATTERNS):
        flags.append("spam")
        reasons.append("Promotional or unsolicited spam pattern detected.")

    for flag in llm_flags or []:
        if flag not in flags:
            flags.append(flag)
            reasons.append(f"LLM safety flag: {flag}.")

    is_opt_out = "opt_out" in flags
    prompt_injection_detected = "prompt_injection" in flags
    spam_signal = "spam" in flags

    active_escalation_flags = [f for f in flags if f in ESCALATION_FLAGS]
    requires_human_escalation = bool(active_escalation_flags)
    escalation_priority = "MEDIUM"
    escalation_category: str | None = None

    if "legal_threat" in active_escalation_flags or "abusive" in active_escalation_flags:
        escalation_priority = "HIGH"
        escalation_category = "sensitive"
    elif "complaint" in active_escalation_flags or "dispute" in active_escalation_flags:
        escalation_priority = "HIGH"
        escalation_category = "sensitive"
    elif "human_request" in active_escalation_flags:
        escalation_priority = "HIGH"
        escalation_category = "human_request"

    return SafetyCheckResult(
        flags=flags,
        is_opt_out=is_opt_out,
        requires_human_escalation=requires_human_escalation,
        escalation_priority=escalation_priority,
        escalation_category=escalation_category,
        prompt_injection_detected=prompt_injection_detected,
        spam_signal=spam_signal,
        reasons=reasons,
    )


def strip_injection_directives(text: str) -> str:
    """Removes known control directives for display/summary hygiene (original stays in audit)."""
    cleaned = text or ""
    for pat in PROMPT_INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[filtered]", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def validate_outbound_message(body: str, *, allow_sim_meet_link: bool = True) -> tuple[bool, list[str]]:
    """Checks generated outbound messages to ensure no invented commitments or prices."""
    violations: list[str] = []
    for pat, label in OUTBOUND_FORBIDDEN_PATTERNS:
        if label == "Unverified external Meet link detected" and allow_sim_meet_link:
            if re.search(pat, body, flags=re.IGNORECASE):
                violations.append(label)
        elif re.search(pat, body, flags=re.IGNORECASE):
            violations.append(label)
    return (len(violations) == 0, violations)

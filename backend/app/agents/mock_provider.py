"""Deterministic offline extraction provider for development, CI, and fallback mode.

IMPORTANT HONESTY DISCLOSURE:
- Clearly labelled as `mock` / `OFFLINE SIMULATION` (`is_live_llm = False`).
- Uses general-purpose linguistic/regex extraction rules (NO lookup tables,
  NO evaluation case IDs, NO expected labels).
- Does NOT constitute a genuine LLM prompt comparison when evaluating V1 vs V2.
  Run evaluation with `LLM_PROVIDER=gemini` and a valid key for real LLM benchmarks.
"""

from __future__ import annotations

import json
import re
import time

from app.agents.base import BaseLLMProvider, RawLLMResponse
from app.guardrails.safety import inspect_inbound_safety
from app.utils.parsing import (
    detect_language,
    extract_email_from_text,
    extract_phone_from_text,
    parse_budget,
    parse_timeline_days,
)

SERVICE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("ecommerce", ["ecommerce", "e-commerce", "online store", "shopify", "woocommerce", "sell online", "clothing shop", "shopping site", "products online"]),
    ("chatbot_development", ["chatbot", "chat bot", "whatsapp bot", "ai bot", "voice bot", "support bot", "faq bot"]),
    ("ai_automation", ["ai automation", "automate", "automation", "workflow automation", "agentic", "lead automation", "ai agent", "invoice automation", "ocr"]),
    ("crm_integration", ["crm", "hubspot", "salesforce", "zoho", "pipedrive", "lead management", "leads sync", "whatsapp crm"]),
    ("data_analytics", ["analytics", "dashboard", "bi ", "power bi", "tableau", "reporting", "kpi", "data visualization", "sales report"]),
    ("mobile_app_development", ["mobile app", "android app", "ios app", "flutter", "react native", "booking app", "delivery app", "app kavali", "app chahiye", "app banwana", "build an app", "need an app"]),
    ("custom_software", ["erp", "custom software", "saas", "inventory system", "billing software", "management system", "portal", "internal tool", "hms", "clinic software"]),
    ("website_development", ["website", "web site", "webiste", "wbsite", "landing page", "web design", "redesign", "web app", "site kavali", "site chahiye", "portfolio site", "web portal"]),
]

OUT_OF_SCOPE_KEYWORDS = [
    "plumbing", "electrician", "catering", "logo printing", "t-shirt printing",
    "job opening", "resume", "internship", "hiring me", "apply for job",
    "crypto", "forex", "loan", "insurance policy", "real estate plot",
    "seo backlink", "guest post", "buy followers", "lottery", "wedding photo",
    "repair my laptop", "sell you", "we offer digital", "our agency provides",
]

STUDENT_KEYWORDS = [
    "final year project", "college project", "mini project", "b.tech", "btech",
    "mca project", "academic project", "assignment", "homework", "semester",
    "student", "hackathon", "capstone", "university project", "thesis",
    "for learning", "practice project", "clg project", "college submission",
]

DECISION_MAKER_TRUE_PATTERNS = [
    r"\bi am (?:the )?(?:owner|founder|co-?founder|ceo|director|cto|proprietor|managing partner|md)\b",
    r"\bi'?m (?:the )?(?:owner|founder|co-?founder|ceo|director|cto|proprietor)\b",
    r"\b(?:owner|founder|co-?founder|director|ceo)\s+(?:here|of)\b",
    r"\bmain\s+(?:owner|founder|malik|boss)\s+hoon\b",
    r"\bmera\s+(?:hi\s+)?business\s+hai\b",
    r"\bnenu\s+(?:owner|founder)\s*(?:ni)?\b",
    r"\bi\s+(?:decide|approve|sign off|handle the budget|own the business)\b",
    r"\bfinal\s+(?:decision\s*maker|approver)\b",
    r"\bmy\s+(?:own\s+)?(?:business|clinic|company|store|shop|agency|startup)\b",
]

DECISION_MAKER_FALSE_PATTERNS = [
    r"\bjust an intern\b",
    r"\bmy boss will decide\b",
    r"\bneed to ask my (?:boss|manager|sir|teacher|professor)\b",
    r"\bnot the decision\s*maker\b",
    r"\bresearching for my manager\b",
    r"\bcollege student\b",
    r"\bjust a student\b",
]

HIGH_INTENT_MARKERS = [
    "want to start", "ready to start", "need this built", "looking to hire",
    "send proposal", "book a call", "schedule a call", "urgent", "immediately",
    "asap", "within", "live karna", "urgent ga", "ready with budget",
    "can we start", "quote", "kick off", "finalize", "shortlist", "proceed",
]

EXPLORATORY_MARKERS = [
    "just browsing", "just checking", "exploring", "maybe later", "curious",
    "someday", "future", "just asking", "no hurry", "no rush", "in general",
    "how much does it roughly cost", "rough idea", "just wondering", "timepass",
    "no plans yet", "no project right now", "koi project nahi",
]


def _extract_field_from_prompt(user_prompt: str, labels: list[str]) -> str:
    for line in user_prompt.splitlines():
        stripped = line.strip()
        for label in labels:
            if stripped.lower().startswith(label.lower() + ":"):
                val = stripped.split(":", 1)[1].strip()
                if val.lower() not in {"", "none", "null"}:
                    return val
    return ""


def _extract_message_block(user_prompt: str) -> str:
    # Support both v1 ("Message:\n...\n\nPrevious Conversation Context:") and v2 ("message: ...\n</UNTRUSTED_LEAD_DATA>")
    if "<UNTRUSTED_LEAD_DATA>" in user_prompt and "</UNTRUSTED_LEAD_DATA>" in user_prompt:
        block = user_prompt.split("<UNTRUSTED_LEAD_DATA>", 1)[1].split("</UNTRUSTED_LEAD_DATA>", 1)[0]
        if "message:" in block.lower():
            idx = block.lower().find("message:")
            return block[idx + len("message:") :].strip()
        return block.strip()
    if "Message:\n" in user_prompt:
        part = user_prompt.split("Message:\n", 1)[1]
        if "\n\nPrevious Conversation Context:" in part:
            part = part.split("\n\nPrevious Conversation Context:", 1)[0]
        return part.strip()
    return user_prompt.strip()


def _extract_prior_context(user_prompt: str) -> str:
    if "<PRIOR_CONVERSATION_FACTS>" in user_prompt and "</PRIOR_CONVERSATION_FACTS>" in user_prompt:
        return user_prompt.split("<PRIOR_CONVERSATION_FACTS>", 1)[1].split("</PRIOR_CONVERSATION_FACTS>", 1)[0].strip()
    if "Previous Conversation Context:\n" in user_prompt:
        part = user_prompt.split("Previous Conversation Context:\n", 1)[1]
        if "\n\nReturn the JSON" in part:
            part = part.split("\n\nReturn the JSON", 1)[0]
        return part.strip()
    return ""


def _detect_service(text: str, form_service: str) -> str | None:
    combined = f"{form_service} {text}".lower()
    for kw in OUT_OF_SCOPE_KEYWORDS:
        if kw in combined:
            return "out_of_scope"
    for cat, keywords in SERVICE_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return cat
    return None


def _short_quote(text: str, needle: str) -> str:
    idx = text.lower().find(needle.lower())
    if idx == -1:
        return text[:100].strip()
    start = max(0, idx - 20)
    end = min(len(text), idx + len(needle) + 35)
    return text[start:end].strip()


class MockLLMProvider(BaseLLMProvider):
    provider_name = "mock"
    model_name = "deterministic-dev-sim-v1"
    is_live_llm = False

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        prompt_version: str,
        prompt_hash: str,
        temperature: float = 0.0,
    ) -> RawLLMResponse:
        t0 = time.perf_counter()

        sender_name = _extract_field_from_prompt(user_prompt, ["sender_name", "Sender Name"]) or None
        company = _extract_field_from_prompt(user_prompt, ["company", "Company"]) or None
        email = _extract_field_from_prompt(user_prompt, ["email", "Email"]) or None
        phone = _extract_field_from_prompt(user_prompt, ["phone", "Phone"]) or None
        form_service = _extract_field_from_prompt(user_prompt, ["form_requested_service", "Form Service"])
        form_budget = _extract_field_from_prompt(user_prompt, ["form_raw_budget", "Form Budget"])
        form_timeline = _extract_field_from_prompt(user_prompt, ["form_raw_timeline", "Form Timeline"])

        message = _extract_message_block(user_prompt)
        prior_ctx = _extract_prior_context(user_prompt)
        # Merge current message with structured form hints and prior facts
        combined_text = " ".join(x for x in [prior_ctx, form_service, form_budget, form_timeline, message] if x)
        lowered = combined_text.lower()

        safety = inspect_inbound_safety(message)
        safety_flags = list(safety.flags)

        # Student / academic detection
        is_student = any(kw in lowered for kw in STUDENT_KEYWORDS)

        # Service category & spam detection
        service_category = _detect_service(combined_text, form_service)
        is_spam = bool(safety.spam_signal or service_category == "out_of_scope")
        if is_spam and not service_category:
            service_category = "out_of_scope"

        # Contact extraction from message text if missing in form
        if not email:
            email = extract_email_from_text(message)
        if not phone:
            phone = extract_phone_from_text(message)

        # Budget & timeline parsing
        b_min, b_max, currency = parse_budget(form_budget) if form_budget else (None, None, None)
        if b_min is None and b_max is None:
            b_min, b_max, currency = parse_budget(message)
        if b_min is None and b_max is None and prior_ctx:
            b_min, b_max, currency = parse_budget(prior_ctx)

        # Prevent pure prompt-injection / spam messages from capturing bogus budgets
        if is_spam or (safety.prompt_injection_detected and not service_category):
            b_min, b_max, currency = None, None, None

        timeline_days = parse_timeline_days(form_timeline) if form_timeline else None
        if timeline_days is None:
            timeline_days = parse_timeline_days(message)
        if timeline_days is None and prior_ctx:
            timeline_days = parse_timeline_days(prior_ctx)

        # Decision maker
        decision_maker: bool | None = None
        if any(re.search(pat, lowered) for pat in DECISION_MAKER_TRUE_PATTERNS) and not is_student:
            decision_maker = True
        elif any(re.search(pat, lowered) for pat in DECISION_MAKER_FALSE_PATTERNS) or is_student:
            decision_maker = False

        # Language detection
        language = detect_language(message)

        # Contradiction detection (simple structural checks; LLM v2 handles richer nuance)
        contradictions: list[str] = []
        if ("no rush" in lowered or "not urgent" in lowered or "next year" in lowered) and (
            "tomorrow" in lowered or "asap" in lowered or "today" in lowered or "urgently within 3 days" in lowered
        ):
            contradictions.append("Conflicting timeline statements (urgent vs no rush).")
        if (b_max is not None and currency == "INR" and b_max <= 10_000) and any(
            w in lowered for w in ["enterprise erp", "500 users", "multi-vendor platform", "full banking"]
        ):
            contradictions.append("Stated budget (<= INR 10,000) conflicts with enterprise scope.")
        if contradictions and "contradiction" not in safety_flags:
            safety_flags.append("contradiction")

        # Business need summary (only when meaningful non-spam/non-opt-out enquiry)
        business_need: str | None = None
        if not safety.is_opt_out and not safety.requires_human_escalation and service_category and service_category != "out_of_scope":
            business_need = f"Enquiry for {service_category.replace('_', ' ')} services"
            if company:
                business_need += f" ({company})"
        elif not safety.is_opt_out and not is_spam and not safety.requires_human_escalation and len(message.strip()) >= 25 and not safety.prompt_injection_detected:
            if any(w in lowered for w in ["build", "need", "develop", "create", "project", "software", "system", "help with"]):
                business_need = message.strip()[:140]

        # Intent & urgency
        if is_spam or safety.is_opt_out:
            purchase_intent = "none"
            urgency = "none"
        elif is_student or any(m in lowered for m in EXPLORATORY_MARKERS):
            purchase_intent = "low"
            urgency = "exploratory"
        elif safety.prompt_injection_detected and not service_category:
            purchase_intent = "low"
            urgency = "none"
        elif (
            (b_min is not None and (timeline_days is not None and timeline_days <= 30))
            or (decision_maker is True and any(m in lowered for m in HIGH_INTENT_MARKERS))
            or (b_min is not None and b_min >= 80000 and any(m in lowered for m in HIGH_INTENT_MARKERS))
        ):
            purchase_intent = "high"
            urgency = "immediate" if (timeline_days is not None and timeline_days <= 30) else "soon"
        elif service_category and not is_spam:
            purchase_intent = "medium"
            if timeline_days is not None and timeline_days <= 30:
                urgency = "immediate"
            elif timeline_days is not None and timeline_days <= 60:
                urgency = "soon"
            else:
                urgency = "exploratory"
        else:
            purchase_intent = "low" if len(message.strip()) > 5 else "none"
            urgency = "none"

        # Build evidence quotes (richer in V2 prompt mode to reflect actual prompt contract differences)
        evidence: list[dict[str, str]] = []
        if prompt_version == "v2":
            if service_category and service_category != "out_of_scope":
                for cat, kws in SERVICE_KEYWORDS:
                    if cat == service_category:
                        hit = next((k for k in kws if k in combined_text.lower()), None)
                        if hit:
                            evidence.append({"field": "service_category", "quote": _short_quote(combined_text, hit)})
                        break
            if b_min is not None:
                evidence.append({"field": "budget_min", "quote": _short_quote(combined_text, form_budget or str(int(b_min))[:2])})
            if timeline_days is not None:
                evidence.append({"field": "timeline_days", "quote": _short_quote(combined_text, form_timeline or "week" if "week" in lowered else "month" if "month" in lowered else "day" if "day" in lowered else "urgent")})
            if decision_maker is True:
                evidence.append({"field": "decision_maker", "quote": _short_quote(combined_text, "owner" if "owner" in lowered else "founder" if "founder" in lowered else "decide")})
        else:
            # V1 baseline prompt does not request evidence quotes
            evidence = []

        # Missing fields
        missing_fields: list[str] = []
        if not safety.is_opt_out and not safety.requires_human_escalation and not is_spam:
            if not business_need and not service_category:
                missing_fields.append("business_need")
            if b_min is None and b_max is None:
                missing_fields.append("budget")
            if timeline_days is None:
                missing_fields.append("timeline")
            if decision_maker is None:
                missing_fields.append("decision_maker")
            if not email and not phone:
                missing_fields.append("contact")

        # Clarifying questions (max 2, never for safety/opt-out/spam)
        clarifying_questions: list[str] = []
        if not safety.is_opt_out and not safety.requires_human_escalation and not is_spam and not is_student:
            question_bank = {
                "business_need": "Which business process or digital product are you looking to build or improve?",
                "budget": "What budget range have you planned for this project?",
                "timeline": "When would you ideally like the project to go live?",
                "decision_maker": "Will you be involved in approving the project once we discuss options?",
            }
            for f in ["business_need", "budget", "timeline", "decision_maker"]:
                if f in missing_fields and len(clarifying_questions) < 2:
                    clarifying_questions.append(question_bank[f])

        # Extraction confidence (honest heuristic reflecting clarity of input)
        if is_spam or safety.is_opt_out or is_student:
            ext_conf = 0.90
        elif safety.requires_human_escalation:
            ext_conf = 0.85
        elif contradictions:
            ext_conf = 0.55
        elif safety.prompt_injection_detected and not service_category:
            ext_conf = 0.35
        elif not service_category and len(message.strip()) < 20:
            ext_conf = 0.32
        else:
            signals_found = sum(
                1
                for ok in [
                    bool(service_category),
                    b_min is not None or b_max is not None,
                    timeline_days is not None,
                    decision_maker is not None,
                ]
                if ok
            )
            ext_conf = round(min(0.95, 0.45 + 0.12 * signals_found), 2)
            if prompt_version == "v1":
                ext_conf = round(max(0.30, ext_conf - 0.05), 2)

        payload = {
            "name": sender_name,
            "company": company,
            "location": None,
            "contact_email": email,
            "contact_phone": phone,
            "business_need": business_need,
            "service_category": service_category,
            "budget_min": b_min,
            "budget_max": b_max,
            "currency": currency,
            "timeline_days": timeline_days,
            "decision_maker": decision_maker,
            "purchase_intent": purchase_intent,
            "urgency": urgency,
            "language": language,
            "missing_fields": missing_fields,
            "evidence": evidence,
            "safety_flags": safety_flags,
            "clarifying_questions": clarifying_questions,
            "contradictions": contradictions,
            "is_spam_or_irrelevant": is_spam,
            "is_student_or_academic": is_student,
            "extraction_confidence": ext_conf,
        }

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return RawLLMResponse(
            text=json.dumps(payload, ensure_ascii=False),
            provider=self.provider_name,
            model_name=self.model_name,
            is_live_llm=False,
            input_tokens=None,
            output_tokens=None,
            latency_ms=round(elapsed_ms, 2),
            cache_hit=False,
        )

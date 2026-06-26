import json
from typing import Any, Dict

import requests
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, SystemMessage

from config.settings import settings
from tools.llm_utils import invoke_openrouter, LLMUnavailableError


TONE_INSTRUCTIONS = {
    "Family Mode": (
        "Write in a respectful, clear, family-friendly tone. Use simple English unless the user data already contains Urdu. "
        "Do not use slang. Keep it helpful, polite, and easy to forward on WhatsApp."
    ),
    "Friends Mode": (
        "Write in a casual student tone using Roman Urdu plus easy English. Keep it fun and natural, but still accurate. "
        "Light emojis are okay. Do not change any factual trip data."
    ),
}


def _fallback_message(payload: Dict[str, Any], tone: str) -> str:
    lines = []
    heading = payload.get("trip_heading") or f"Trip Plan: {payload.get('destination', 'Trip')}"
    if tone == "Friends Mode":
        lines.append(f"Oye yaar 😄 *{heading}*")
    else:
        lines.append(f"Salam! *{heading}*")

    lines.append(f"- Route: {payload.get('starting_location', 'Start')} → {payload.get('destination', 'Destination')}")
    lines.append(f"- Dates: {payload.get('start_date', '')} to {payload.get('end_date', '')}")
    lines.append(f"- Travelers: {payload.get('num_travelers', 1)}")
    lines.append(f"- Total budget: PKR {payload.get('total_budget_pkr', 0):,.0f}")
    lines.append(f"- Per person: PKR {payload.get('per_person_pkr', 0):,.0f}")
    lines.append("")
    lines.append("*Transport Comparison*")
    for option in payload.get("transport_options", [])[:4]:
        lines.append(
            f"- {option.get('icon', '')} {option.get('mode')}: PKR {option.get('per_person_cost_pkr', 0):,.0f}/person, {option.get('duration_hours', 0)}h"
        )
    lines.append("")
    lines.append("*Day-by-day plan*")
    for day in payload.get("itinerary_days", [])[:5]:
        lines.append(f"- Day {day.get('day')}: {day.get('title')}")
    lines.append("")
    if tone == "Friends Mode":
        lines.append("Bata de jaldi konsa option lock karna hai 🚌🏍️")
    else:
        lines.append("Please review and let me know if any changes are needed.")
    return "\n".join(lines)


def build_whatsapp_message(payload: Dict[str, Any], tone: str = "Family Mode") -> str:
    system_prompt = (
        "You rewrite structured trip data into a WhatsApp-ready plain-text message. "
        "Preserve all factual values exactly. Use WhatsApp-friendly formatting with short headings, bullets, and light emphasis using *asterisks*."
    )
    tone_instruction = TONE_INSTRUCTIONS.get(tone, TONE_INSTRUCTIONS["Family Mode"])
    user_prompt = (
        f"Tone mode: {tone}\n"
        f"Instruction: {tone_instruction}\n\n"
        "Trip data JSON:\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n\n"
        "Return only the final WhatsApp message, no extra commentary."
    )

    try:
        response = invoke_openrouter(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        return str(response.content).strip()
    except LLMUnavailableError:
        return _fallback_message(payload, tone)


@tool
def share_itinerary_whatsapp(
    message_text: str,
    recipient_phone: str = "",
    provider: str = "",
) -> Dict[str, Any]:
    """Send a WhatsApp text message using Green API, UltraMsg, or WhatsApp Cloud API."""

    resolved_provider = (provider or settings.WHATSAPP_PROVIDER or "greenapi").lower().strip()
    recipient = recipient_phone or settings.WHATSAPP_RECIPIENT_PHONE
    if not recipient:
        return {"status": "error", "message": "Recipient phone number is missing."}

    if not message_text or not message_text.strip():
        return {"status": "error", "message": "No message content provided for sharing."}

    if resolved_provider == "greenapi":
        if not settings.GREENAPI_INSTANCE_ID or not settings.GREENAPI_TOKEN:
            return {
                "status": "error",
                "message": "Green API credentials are missing. Set GREENAPI_INSTANCE_ID and GREENAPI_TOKEN.",
            }
        chat_id = recipient if recipient.endswith("@c.us") else f"{recipient}@c.us"
        try:
            response = requests.post(
                f"https://7107.api.greenapi.com/waInstance{settings.GREENAPI_INSTANCE_ID}/sendMessage/{settings.GREENAPI_TOKEN}",
                json={"chatId": chat_id, "message": message_text[:4096]},
                headers={"Content-Type": "application/json"},
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
            data = response.json()
            if response.ok:
                return {"status": "success", "message": "Sent via Green API.", "response": data}
            return {"status": "error", "message": data}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    if resolved_provider == "ultramsg":
        if not settings.ULTRAMSG_INSTANCE_ID or not settings.ULTRAMSG_TOKEN:
            return {
                "status": "error",
                "message": "UltraMsg credentials are missing. Set ULTRAMSG_INSTANCE_ID and ULTRAMSG_TOKEN.",
            }
        try:
            response = requests.post(
                f"https://api.ultramsg.com/{settings.ULTRAMSG_INSTANCE_ID}/messages/chat",
                data={
                    "token": settings.ULTRAMSG_TOKEN,
                    "to": recipient,
                    "body": message_text[:4096],
                },
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
            data = response.json()
            if response.ok:
                return {"status": "success", "message": "Sent via UltraMsg.", "response": data}
            return {"status": "error", "message": data}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    if not settings.WHATSAPP_PHONE_NUMBER_ID or not settings.WHATSAPP_ACCESS_TOKEN:
        return {
            "status": "error",
            "message": "WhatsApp Cloud API credentials are missing.",
        }

    try:
        response = requests.post(
            f"https://graph.facebook.com/v17.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages",
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
            json={
                "messaging_product": "whatsapp",
                "to": recipient,
                "type": "text",
                "text": {"body": message_text[:4096]},
            },
            timeout=settings.REQUEST_TIMEOUT_SECONDS,
        )
        data = response.json()
        if response.ok:
            return {"status": "success", "message": "Sent via WhatsApp Cloud API.", "response": data}
        return {"status": "error", "message": data}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
"""Exact WHO AWaRe lookup and separately reviewable bilingual education."""
import hashlib
import json
import os
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from app.schemas import ExtractedPrescription

DATA = Path(__file__).resolve().parents[3] / "data"
MESSAGES = DATA / "amr_messages.json"
# Brand and common names that WHO lists under a combination's generic name.
BRANDS = {"augmentin": "Amoxicillin/clavulanic-acid", "co amoxiclav": "Amoxicillin/clavulanic-acid",
          # Common Indian single-ingredient antibiotic brands
          "cipmox": "Amoxicillin", "mox": "Amoxicillin", "novamox": "Amoxicillin", "azithral": "Azithromycin",
          "azee": "Azithromycin", "ciplox": "Ciprofloxacin", "taxim o": "Cefixime", "zifi": "Cefixime"}
DRAFT_STATES = {"draft", "research_draft"}


def _name(text):
    return re.sub(r"[-\s]+", " ", text.strip().casefold())


@lru_cache(maxsize=1)
def _catalog():
    with (DATA / "who_aware_antibiotics.json").open(encoding="utf-8") as handle:
        return json.load(handle)


def message_digest(message):
    covered = {k:message[k] for k in ("id","version","english","kannada","source","scope","expires")}
    return hashlib.sha256(json.dumps(covered, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def approved(message, category):
    if message.get("state") != "approved" or category not in message.get("scope", []):
        return False
    try:
        current = date.fromisoformat(message["expires"]) >= date.today()
        checksum = message_digest(message)
        return current and all(
            bool(message[role]["reviewer"].strip()) and
            message[role]["sha256"] == checksum and
            date.fromisoformat(message[role]["date"]) <= date.today()
            for role in ("clinical_review", "kannada_review"))
    except (KeyError, TypeError, AttributeError, ValueError):
        return False


def research_mode() -> bool:
    return os.getenv("CM_AUDIO_MODE", "research") == "research"


def _rows(drug_name: str) -> list[tuple[str, dict]]:
    target = _name(BRANDS.get(_name(drug_name), drug_name))
    rows = []
    for row in _catalog()["entries"]:
        product, _, route = row["name"].partition("_")
        if _name(product) == target:
            rows.append((route, row))
    return rows


def aware_entry(drug_name: str | None, route: str | None = None) -> dict | None:
    """Return the single WHO row for this drug and route, or None if absent/ambiguous."""
    if not drug_name:
        return None
    rows = _rows(drug_name)
    routes = {"oral": "oral", "intravenous": "IV"}
    eligible = [row for r, row in rows if not r or routes.get(route) == r] or (
        [row for _, row in rows] if route is None else [])
    return eligible[0] if len({row["category"] for row in eligible}) == 1 else None


def speakable(guidance: dict | None) -> bool:
    """Approved releases always; research drafts only in research mode."""
    if not guidance or not guidance.get("kannada"):
        return False
    return guidance.get("review_status") == "approved" or (
        guidance.get("review_status") == "research_draft" and research_mode())


def amr_guidance(rx: ExtractedPrescription) -> dict | None:
    if rx.unresolved or not rx.drug_name:
        return None
    catalog = _catalog()
    rows = _rows(rx.drug_name)
    if not rows:
        return None
    routes = {"oral":"oral", "intravenous":"IV"}
    eligible = [row for route,row in rows if not route or routes.get(rx.route) == route]
    categories = {row["category"] for row in eligible}
    if not categories and rx.route is None:
        categories = {row["category"] for _,row in rows}
    result = {"drug": rx.drug_name, "category":next(iter(categories)) if len(categories) == 1 else None,
              "review_status":"awaiting_review", "english":None,"kannada":None,"source":catalog["source"],
              "classification_version":"WHO AWaRe 2025"}
    if not eligible or len(categories) != 1:
        result["review_status"] = "route_unresolved"
        return result
    if rx.action in {"stop", "hold"}:
        result["review_status"] = "outside_scope"
        return result
    # Reread releases each request so withdrawal and expiry take effect.
    messages = json.loads(MESSAGES.read_text(encoding="utf-8"))["messages"]
    for message in messages:
        if approved(message, result["category"]):
            result.update(review_status="approved", english=message["english"], kannada=message["kannada"],
                          message_version=message["version"], message_sha256=message_digest(message),
                          guidance_source=message["source"])
            return result
    if research_mode():
        # Unsigned drafts are shown only in the local research workspace, and labeled.
        drafts = [m for m in messages if m.get("state") in DRAFT_STATES
                  and result["category"] in m.get("scope", [])]
        drafts.sort(key=lambda m: len(m.get("scope", [])))  # category-specific first
        if drafts:
            message = drafts[0]
            result.update(review_status="research_draft", english=message["english"],
                          kannada=message["kannada"], message_version=message["version"],
                          message_sha256=message_digest(message), guidance_source=message["source"],
                          review_note="Research draft based on NCDC/ICMR guidance. Not yet signed off "
                                      "by a clinician or Kannada reviewer.")
    return result

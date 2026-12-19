from difflib import SequenceMatcher
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.database import get_database
from app.models.schemas import (
    AssistantCommandOut,
    AssistantCommandRequest,
    ExpenseCreate,
    KhataEntryCreate,
    MovementType,
    OrderCreate,
    OrderItemIn,
    PaymentMode,
)
from app.routers.analytics import get_dashboard, get_inventory_health
from app.routers.customers import _build_customer_summary, record_khata_entry
from app.routers.finance import create_expense, get_cash_register
from app.routers.orders import create_order
from app.routers.products import record_stock_movement
from app.security import get_current_shop
from app.utils import serialize_product, utc_now

router = APIRouter(prefix="/api/assistant", tags=["Sanchay AI Assistant"])

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_DEVANAGARI_INDEP_VOWELS: dict[str, str] = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e",
}

_DEVANAGARI_CONSONANTS: dict[str, str] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}

_DEVANAGARI_MATRAS: dict[str, str] = {
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ॉ": "o", "ॅ": "e", "ं": "n", "ँ": "n", "ः": "h",
}

_WORD_NUMBERS: dict[str, int] = {
    "zero": 0, "one": 1, "ek": 1, "एक": 1,
    "two": 2, "do": 2, "don": 2, "दो": 2, "दोन": 2,
    "three": 3, "teen": 3, "तीन": 3,
    "four": 4, "char": 4, "chaar": 4, "चार": 4,
    "five": 5, "paanch": 5, "panch": 5, "paach": 5, "पांच": 5, "पाँच": 5, "पाच": 5,
    "six": 6, "chhe": 6, "saha": 6, "छह": 6, "सहा": 6,
    "seven": 7, "saat": 7, "सात": 7,
    "eight": 8, "aath": 8, "आठ": 8,
    "nine": 9, "nau": 9, "नौ": 9, "नऊ": 9,
    "ten": 10, "das": 10, "daha": 10, "दस": 10, "दहा": 10,
    "twelve": 12, "barah": 12, "bara": 12, "बारह": 12, "बारा": 12,
    "fifteen": 15, "pandrah": 15, "pandhra": 15, "पंद्रह": 15, "पंधरा": 15,
    "twenty": 20, "bees": 20, "vis": 20, "बीस": 20, "वीस": 20,
    "thirty": 30, "tees": 30, "तीस": 30,
    "fifty": 50, "pachas": 50, "pannas": 50, "पचास": 50, "पन्नास": 50,
    "hundred": 100, "sau": 100, "shambhar": 100, "सौ": 100, "शंभर": 100,
}

_LATIN_STOP_WORDS = {
    "add", "restock", "increase", "plus", "badhao", "badhava", "aaya", "jodo", "joda",
    "reduce", "remove", "decrease", "deduct", "minus", "kam", "kami", "ghatao", "damage", "damaged",
    "set", "stock", "inventory", "price", "rate", "selling", "kimat",
    "to", "of", "by", "in", "from", "for", "the", "a", "an", "me", "mein", "madhe", "madhye",
    "ko", "ka", "ki", "ke", "la", "cha", "che", "chi", "sathi", "karo", "kardo", "kara", "bana", "banao", "banva",
    "pcs", "pc", "pieces", "piece", "unit", "units", "pack", "packs", "strip", "strips", "nag",
    "bill", "bil", "invoice", "create", "issue", "make", "generate", "sell", "becho", "vika", "order",
    "cash", "rokad", "rokh", "upi", "card", "credit", "khata", "khate", "khatyat", "udhar", "udhari",
    "paid", "pay", "diya", "diye", "dile", "jama", "rupees", "rs", "rupaye", "please", "plz",
    "update", "change", "new", "customer", "grahak", "via", "on", "with", "ne", "keli",
}

_DEVANAGARI_HINT_MAP: dict[str, str] = {
    # Hindi & Marathi command keywords normalized to English tokens for unified matching
    "मदद": "help", "सहाय्य": "help", "कमांड": "commands",
    "जोड़ो": "add", "जोड़ें": "add", "बढ़ाओ": "add", "बढ़ाएं": "add", "वाढवा": "add", "टाका": "add", "जोडा": "add", "आया": "add", "रिस्टॉक": "restock",
    "कम": "reduce", "घटाओ": "reduce", "हटाओ": "remove", "काढा": "remove", "कमी": "reduce", "नुकसान": "damage",
    "सेट": "set", "स्टॉक": "stock", "स्टॉकमध्ये": "stock", "स्टॉकचा": "stock",
    "कीमत": "price", "किंमत": "price", "रेट": "price", "भाव": "price",
    "बिल": "bill", "पावती": "bill", "बनाओ": "create", "बनाएं": "create", "बनवा": "create", "काटो": "issue", "जारी": "issue", "बेचो": "sell", "विका": "sell",
    "खाता": "khata", "खाते": "khata", "खात्यात": "khata", "खात्यावर": "khata", "उधार": "udhar", "उधारी": "udhar", "जमा": "jama",
    "नकद": "cash", "रोख": "cash", "रुपए": "rupees", "रुपये": "rupees", "यूपीआई": "upi", "कार्ड": "card",
    "दिए": "paid", "दिया": "paid", "दिले": "paid", "मिले": "received", "मिळाले": "received", "पेमेंट": "paid",
    "आज": "today", "आजचा": "today", "आजची": "today", "आजकी": "today", "दैनिक": "daily",
    "बिक्री": "sales", "विक्री": "sales", "मुनाफा": "profit", "नफा": "profit", "फायदा": "profit",
    "रिपोर्ट": "reports", "अहवाल": "reports", "एनालिटिक्स": "analytics", "विश्लेषण": "analytics", "मांग": "demanding", "मागणी": "demanding",
    "खोलो": "open", "दिखाओ": "show", "बताओ": "show", "दाखवा": "show", "उघडा": "open",
    "ग्राहक": "customers", "होम": "home", "डैशबोर्ड": "dashboard",
    "और": "and", "आणि": "and", "व": "and", "तथा": "and",
    "के": "for", "लिए": "for", "साठे": "for", "साठी": "for", "को": "to", "में": "in", "से": "from",
}


def _devanagari_to_latin(word: str) -> str:
    word = word.translate(_DEVANAGARI_DIGITS)
    if not any("\u0900" <= ch <= "\u097f" for ch in word):
        return word.lower()
    out: list[str] = []
    i = 0
    n = len(word)
    while i < n:
        ch = word[i]
        if ch in _DEVANAGARI_INDEP_VOWELS:
            out.append(_DEVANAGARI_INDEP_VOWELS[ch])
            i += 1
        elif ch in _DEVANAGARI_CONSONANTS:
            cons = _DEVANAGARI_CONSONANTS[ch]
            nxt = word[i + 1] if i + 1 < n else ""
            if nxt == "्":
                out.append(cons)
                i += 2
            elif nxt in _DEVANAGARI_MATRAS:
                out.append(cons + _DEVANAGARI_MATRAS[nxt])
                i += 2
            else:
                # Add inherent 'a' unless end of word
                out.append(cons + ("a" if i + 1 < n and word[i + 1] in _DEVANAGARI_CONSONANTS else ""))
                i += 1
        elif ch in _DEVANAGARI_MATRAS:
            out.append(_DEVANAGARI_MATRAS[ch])
            i += 1
        elif ch == "्" or ch == "़":
            i += 1
        else:
            out.append(ch.lower())
            i += 1
    return "".join(out)


def _normalize_command(text: str) -> str:
    cleaned = re.sub(r"[₹।?!,;]+", " ", text.strip().translate(_DEVANAGARI_DIGITS))
    tokens = re.findall(r"[^\s]+", cleaned)
    normalized: list[str] = []
    for raw_tok in tokens:
        low_tok = raw_tok.lower()
        if low_tok in _WORD_NUMBERS:
            normalized.append(str(_WORD_NUMBERS[low_tok]))
            continue
        if low_tok in _DEVANAGARI_HINT_MAP:
            normalized.append(_DEVANAGARI_HINT_MAP[low_tok])
            continue
        # Strip common Hindi/Marathi postposition suffixes while mapping stem
        matched_hint = False
        for suf in ("साठी", "मध्ये", "वर", "ची", "चे", "चा", "ला", "ने"):
            if low_tok.endswith(suf) and len(low_tok) > len(suf) + 1:
                stem = low_tok[: -len(suf)]
                if stem in _DEVANAGARI_HINT_MAP:
                    normalized.append(_DEVANAGARI_HINT_MAP[stem])
                else:
                    normalized.append(_devanagari_to_latin(stem))
                normalized.append(_DEVANAGARI_HINT_MAP.get(suf, _devanagari_to_latin(suf)))
                matched_hint = True
                break
        if matched_hint:
            continue
        trans = _devanagari_to_latin(raw_tok)
        if trans in _WORD_NUMBERS:
            normalized.append(str(_WORD_NUMBERS[trans]))
        else:
            normalized.append(trans)
    return " ".join(normalized)


def _match_product(fragment: str, products: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, float]:
    raw_words = re.findall(r"[a-z0-9\u0900-\u097f]+", fragment.lower())
    frag_tokens = []
    for tok in raw_words:
        trans = _devanagari_to_latin(tok)
        if tok in _LATIN_STOP_WORDS or trans in _LATIN_STOP_WORDS or trans.isdigit():
            continue
        frag_tokens.append(trans)
    clean_frag = " ".join(frag_tokens).strip()
    if not clean_frag or not products:
        return None, 0.0

    best_doc: dict[str, Any] | None = None
    best_score = 0.0
    for prod in products:
        name = _devanagari_to_latin(prod.get("name") or "")
        brand = _devanagari_to_latin(prod.get("brand") or "")
        variant = _devanagari_to_latin(prod.get("variant") or "")
        sku = (prod.get("sku") or "").lower()
        combined = " ".join(part for part in [name, brand, variant, sku] if part).strip()
        if clean_frag == name or clean_frag == sku:
            return prod, 1.0

        score = 0.0
        if clean_frag in name:
            score = max(score, 0.90)
        elif name in clean_frag and len(name) >= 3:
            score = max(score, 0.86)
        elif clean_frag in combined:
            score = max(score, 0.78)

        prod_tokens = set(re.findall(r"[a-z0-9]+", combined))
        if frag_tokens and prod_tokens:
            overlap = 0.0
            for ft in frag_tokens:
                if ft in prod_tokens:
                    overlap += 1.0
                else:
                    best_tok_sim = max(SequenceMatcher(None, ft, pt).ratio() for pt in prod_tokens)
                    if best_tok_sim >= 0.72:
                        overlap += best_tok_sim
            score = max(score, (overlap / len(frag_tokens)) * 0.86)

        seq_ratio = SequenceMatcher(None, clean_frag, name).ratio()
        score = max(score, seq_ratio * 0.84)

        if score > best_score:
            best_score = score
            best_doc = prod

    if best_score < 0.44:
        return None, best_score
    return best_doc, best_score


def _match_customer(text: str, customers: list[dict[str, Any]]) -> dict[str, Any] | None:
    lowered = text.lower()
    phone_digits = re.findall(r"\b\d{10}\b", lowered)
    if phone_digits:
        for cust in customers:
            if cust.get("phone") == phone_digits[0]:
                return cust

    best: dict[str, Any] | None = None
    best_score = 0.0
    for cust in customers:
        cname = _devanagari_to_latin(cust.get("name") or "").strip()
        if not cname:
            continue
        if re.search(rf"\b{re.escape(cname)}\b", lowered):
            return cust
        for part in cname.split():
            if len(part) >= 3 and (re.search(rf"\b{re.escape(part)}\b", lowered) or part in lowered):
                score = len(part) / max(len(cname), 1) + 0.55
                if score > best_score:
                    best_score = score
                    best = cust
    return best


def _extract_customer_details(raw_norm: str, customers: list[dict[str, Any]]) -> tuple[str | None, str, str]:
    matched_cust = _match_customer(raw_norm, customers)
    phone_matches = re.findall(r"\b(\d{10})\b", raw_norm)
    phone = phone_matches[0] if phone_matches else (matched_cust.get("phone", "") if matched_cust else "")

    name = matched_cust["name"] if matched_cust else ""
    if not name:
        m_cust = re.search(
            r"\b(?:for|customer|client|buyer|to)\s+([a-z][a-z]+(?:\s+[a-z][a-z]+)?)(?=\s+(?:via|by|on|in|for|paid|pay|cash|upi|card|credit|khata|udhar|\d)|$)",
            raw_norm,
        )
        if m_cust:
            candidate = " ".join(w for w in m_cust.group(1).split() if w not in _LATIN_STOP_WORDS)
            if len(candidate) >= 2:
                name = candidate.title()

    if not name:
        m_prefix = re.search(
            r"\b([a-z][a-z]{1,20})\s+(?:for|khata|paid)\b",
            raw_norm,
        )
        if m_prefix and m_prefix.group(1) not in _LATIN_STOP_WORDS and m_prefix.group(1) not in {"today", "show", "create", "add"}:
            name = m_prefix.group(1).title()

    return (str(matched_cust["_id"]) if matched_cust else None), name, phone


def _extract_bill_items(raw_norm: str, products: list[dict[str, Any]], matched_cust_name: str) -> tuple[list[OrderItemIn], list[str]]:
    cleaned = raw_norm
    cleaned = re.sub(r"\b\d{10}\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:paid|jama|discount)\s+\d+(?:\.\d+)?\b", " ", cleaned)
    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:paid|rupees|rs)\b", " ", cleaned)
    if matched_cust_name:
        for tok in _devanagari_to_latin(matched_cust_name).split():
            if len(tok) >= 2:
                cleaned = re.sub(rf"\b(?:for|to|customer)\s+{re.escape(tok)}\b", " ", cleaned)
                cleaned = re.sub(rf"\b{re.escape(tok)}\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:to\s+)?[a-z]+\s+khata\b", " ", cleaned)

    segments = [s.strip() for s in re.split(r"\s*(?:,|\band\b|\baur\b|\+)\s*", cleaned) if s.strip()]
    qty_map: dict[str, int] = {}
    name_map: dict[str, str] = {}

    for seg in segments:
        nums = re.findall(r"\b(\d+)\b", seg)
        qty = int(nums[0]) if nums else 1
        qty = max(1, min(qty, 5000))
        prod, _ = _match_product(seg, products)
        if prod:
            pid = str(prod["_id"])
            qty_map[pid] = qty_map.get(pid, 0) + qty
            name_map[pid] = prod["name"]

    items = [OrderItemIn(product_id=pid, quantity=q) for pid, q in qty_map.items()]
    labels = [f"{q} × {name_map[pid]}" for pid, q in qty_map.items()]
    return items, labels


def _loc(lang: str, en: str, hi: str, mr: str) -> str:
    if lang == "hi":
        return hi
    if lang == "mr":
        return mr
    return en


@router.post("/command", response_model=AssistantCommandOut)
async def execute_assistant_command(
    payload: AssistantCommandRequest,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AssistantCommandOut:
    raw = payload.command.strip()
    lang = payload.language
    norm = _normalize_command(raw)
    cur = shop.get("currency_symbol", "₹")
    shop_id = str(shop["_id"])

    if re.search(r"\b(help|what can you do|commands|guide|examples)\b", norm):
        return AssistantCommandOut(
            intent="HELP",
            reply=_loc(
                lang,
                "Speak or type instructions like: \"Add 20 Matte Lipstick to stock\", \"Create bill for 2 Lipstick for Priya via UPI\", \"Priya paid 100 khata\", or \"Show today's daily analytics\".",
                "आप बोलकर या लिखकर ये निर्देश दे सकते हैं: \"20 मैट लिपस्टिक स्टॉक में जोड़ो\", \"प्रिया के लिए 2 लिपस्टिक का बिल बनाओ\", \"प्रिया ने 100 खाते में दिए\", या \"आज की बिक्री और मुनाफा दिखाओ\"।",
                "तुम्ही बोलून किंवा टाइप करून सांगू शकता: \"20 मॅट लिपस्टिक स्टॉकमध्ये वाढवा\", \"प्रियासाठी 2 लिपस्टिकचे बिल बनवा\", \"प्रियाने 100 खात्यात दिले\", किंवा \"आजची विक्री आणि नफा दाखवा\".",
            ),
            spoken_reply=_loc(
                lang,
                "Try saying add stock, create bill, or show daily analytics.",
                "स्टॉक जोड़ने, बिल बनाने या आज की बिक्री देखने के लिए बोलें।",
                "स्टॉक वाढवण्यासाठी, बिल बनवण्यासाठी किंवा आजची विक्री पाहण्यासाठी बोला.",
            ),
            suggestions=[
                _loc(lang, "Show today's daily analytics", "आज की बिक्री और मुनाफा दिखाओ", "आजची विक्री आणि नफा दाखवा"),
                _loc(lang, "Show low stock items", "कम स्टॉक आइटम दिखाओ", "कमी स्टॉक दाखवा"),
                _loc(lang, "Open billing", "बिलिंग खोलो", "बिलिंग उघडा"),
            ],
        )

    # 1. Navigation commands
    nav_only_match = re.fullmatch(
        r"(?:open|go to|show|view|switch to)\s+(home|dashboard|stock|inventory|bill|billing|orders|customers|khata|reports|analytics)",
        norm,
    )
    if nav_only_match:
        target = nav_only_match.group(1)
        tab_map = {
            "home": "home", "dashboard": "home",
            "stock": "stock", "inventory": "stock",
            "bill": "bill", "billing": "bill", "orders": "bill",
            "customers": "customers", "khata": "customers",
            "reports": "reports", "analytics": "reports",
        }
        chosen = tab_map[target]
        return AssistantCommandOut(
            intent="NAVIGATE",
            reply=_loc(
                lang,
                f"Opened the {chosen.title()} screen.",
                f"{chosen.title()} स्क्रीन खुल गई है।",
                f"{chosen.title()} स्क्रीन उघडली आहे.",
            ),
            spoken_reply=_loc(lang, f"Opened {chosen}.", f"{chosen} खुल गया।", f"{chosen} उघडले."),
            navigate_tab=chosen,
        )

    # 1b. Expenses & Galla Cash Register
    if re.search(r"\b(expense|expenses|kharch|kharcha)\b", norm):
        amt_match = re.search(r"\b(\d+(?:\.\d+)?)\b", norm)
        if amt_match and re.search(r"\b(add|log|save|paid|pay|spent|record|jodo|kara)\b", norm):
            amt = float(amt_match.group(1))
            if amt > 0:
                title_words = [
                    w for w in norm.split()
                    if not re.fullmatch(r"\d+(?:\.\d+)?", w)
                    and w not in {"add", "log", "save", "paid", "pay", "spent", "record", "expense", "expenses", "kharch", "kharcha", "cash", "upi", "card", "for", "of", "rupees", "rs", "jodo", "kara"}
                ]
                title = " ".join(title_words).strip().title() or "Shop Expense"
                pm = PaymentMode.UPI if "upi" in norm else PaymentMode.CARD if "card" in norm else PaymentMode.CASH
                exp = await create_expense(
                    payload=ExpenseCreate(title=title, category="Daily Expense", amount=amt, payment_mode=pm, note="Added via Sanchay AI"),
                    shop=shop,
                    db=db,
                )
                return AssistantCommandOut(
                    intent="LOG_EXPENSE",
                    reply=_loc(
                        lang,
                        f"Logged expense '{exp.title}' for {cur}{exp.amount:.0f} ({exp.payment_mode.value}).",
                        f"{exp.title} का {cur}{exp.amount:.0f} खर्च दर्ज हो गया ({exp.payment_mode.value})।",
                        f"{exp.title} चा {cur}{exp.amount:.0f} खर्च नोंदवला ({exp.payment_mode.value}).",
                    ),
                    spoken_reply=_loc(lang, f"Logged expense {exp.amount:.0f}.", f"{exp.amount:.0f} रुपये खर्च दर्ज हो गया।", f"{exp.amount:.0f} रुपये खर्च नोंदवला."),
                    navigate_tab="reports",
                    mutated=True,
                )

    if re.search(r"\b(galla|cash drawer|register|closing|net profit)\b", norm):
        reg = await get_cash_register(date=None, opening_cash=None, shop=shop, db=db)
        return AssistantCommandOut(
            intent="CASH_REGISTER",
            reply=_loc(
                lang,
                f"Today's Galla ({reg.date}): Cash Sales {cur}{reg.cash_sales:.0f}, UPI {cur}{reg.upi_sales:.0f}, Expenses {cur}{reg.total_expenses:.0f}, Expected Cash in Drawer: {cur}{reg.expected_cash_in_drawer:.0f}, Net Profit: {cur}{reg.net_profit:.0f}.",
                f"आज का गल्ला ({reg.date}): नकद बिक्री {cur}{reg.cash_sales:.0f}, यूपीआई {cur}{reg.upi_sales:.0f}, खर्च {cur}{reg.total_expenses:.0f}, गल्ले में नकद: {cur}{reg.expected_cash_in_drawer:.0f}, शुद्ध मुनाफा: {cur}{reg.net_profit:.0f}।",
                f"आजचा गल्ला ({reg.date}): रोख विक्री {cur}{reg.cash_sales:.0f}, यूपीआय {cur}{reg.upi_sales:.0f}, खर्च {cur}{reg.total_expenses:.0f}, गल्ल्यात रोख: {cur}{reg.expected_cash_in_drawer:.0f}, निव्वळ नफा: {cur}{reg.net_profit:.0f}.",
            ),
            spoken_reply=_loc(
                lang,
                f"Expected cash in drawer is {reg.expected_cash_in_drawer:.0f} and net profit is {reg.net_profit:.0f}.",
                f"गल्ले में नकद {reg.expected_cash_in_drawer:.0f} और शुद्ध मुनाफा {reg.net_profit:.0f} रुपये है।",
                f"गल्ल्यात {reg.expected_cash_in_drawer:.0f} रोख आणि निव्वळ नफा {reg.net_profit:.0f} रुपये आहे.",
            ),
            navigate_tab="reports",
        )

    if re.search(r"\b(expiring|expiry|expired|dead stock|unsold|slow moving)\b", norm):
        health = await get_inventory_health(expiry_days=60, dead_days=30, shop=shop, db=db)
        return AssistantCommandOut(
            intent="INVENTORY_HEALTH",
            reply=_loc(
                lang,
                f"Inventory Health: {health.total_expiring_count} item(s) expiring soon/expired and {health.total_dead_stock_count} dead-stock item(s) worth {cur}{health.total_dead_capital:.0f}.",
                f"इन्वेंटरी रिपोर्ट: {health.total_expiring_count} आइटम एक्सपायर होने वाले हैं और {health.total_dead_stock_count} डेड-स्टॉक आइटम ({cur}{health.total_dead_capital:.0f}) हैं।",
                f"इन्व्हेंटरी स्थिती: {health.total_expiring_count} वस्तू एक्सपायर होत आहेत आणि {health.total_dead_stock_count} डेड-स्टॉक वस्तू ({cur}{health.total_dead_capital:.0f}) आहेत.",
            ),
            spoken_reply=_loc(
                lang,
                f"{health.total_expiring_count} expiring and {health.total_dead_stock_count} dead stock items.",
                f"{health.total_expiring_count} आइटम एक्सपायर होने वाले हैं।",
                f"{health.total_expiring_count} वस्तू एक्सपायर होत आहेत.",
            ),
            navigate_tab="stock",
        )

    # 2. Low-stock inquiry
    if re.search(r"\b(low stock|out of stock|reorder|need restock)\b", norm) or ("low" in norm and "stock" in norm) or ("reduce" in norm and "stock" in norm and not re.search(r"\d", norm)):
        dash = await get_dashboard(date=None, demand_days=30, trend_days=7, shop=shop, db=db)
        low_list = dash.low_stock_products
        if not low_list:
            return AssistantCommandOut(
                intent="LOW_STOCK",
                reply=_loc(
                    lang,
                    "Great news! All products are currently well stocked.",
                    "अच्छी खबर! अभी सभी प्रोडक्ट पर्याप्त स्टॉक में हैं।",
                    "छान! सध्या सर्व वस्तूंचा स्टॉक पुरेसा आहे.",
                ),
                spoken_reply=_loc(lang, "All products are well stocked.", "सभी प्रोडक्ट पर्याप्त स्टॉक में हैं।", "सर्व वस्तूंचा स्टॉक पुरेसा आहे."),
                navigate_tab="stock",
                analytics=dash,
            )
        preview = ", ".join(f"{p.name} ({p.stock_qty} {p.unit})" for p in low_list[:5])
        return AssistantCommandOut(
            intent="LOW_STOCK",
            reply=_loc(
                lang,
                f"{len(low_list)} low-stock item(s): {preview}.",
                f"{len(low_list)} कम स्टॉक आइटम: {preview}।",
                f"{len(low_list)} कमी स्टॉक वस्तू: {preview}.",
            ),
            spoken_reply=_loc(
                lang,
                f"You have {len(low_list)} low stock items including {low_list[0].name}.",
                f"{len(low_list)} आइटम कम स्टॉक में हैं।",
                f"{len(low_list)} वस्तू कमी स्टॉकमध्ये आहेत.",
            ),
            navigate_tab="stock",
            analytics=dash,
            suggestions=[f"Add 15 {low_list[0].name} to stock"],
        )

    # 3. Daily analytics / sales / profit / demanding products
    if re.search(
        r"\b(analytics|daily|summary|sales|revenue|profit|demanding|top selling|today|reports?)\b",
        norm,
    ) and not re.search(r"\b(bill|sell|invoice|add|restock|reduce|remove)\b", norm):
        dash = await get_dashboard(date=None, demand_days=30, trend_days=7, shop=shop, db=db)
        s = dash.daily_summary
        top_part = ""
        if dash.top_demanding_products:
            top = dash.top_demanding_products[0]
            top_part = _loc(
                lang,
                f" Top demanding item: {top.product_name} ({top.units_sold} sold).",
                f" सबसे ज़्यादा मांग: {top.product_name} ({top.units_sold} बिके)।",
                f" सर्वाधिक मागणी: {top.product_name} ({top.units_sold} विकले).",
            )
        reply = _loc(
            lang,
            f"Today's Summary ({s.date}): {s.total_orders} bill(s), Revenue {cur}{s.total_revenue:.0f}, Estimated Profit +{cur}{s.estimated_profit:.0f}, Units sold: {s.total_units_sold}, Low stock: {s.low_stock_products_count}.{top_part}",
            f"आज का सार ({s.date}): {s.total_orders} बिल, कुल बिक्री {cur}{s.total_revenue:.0f}, अनुमानित मुनाफा +{cur}{s.estimated_profit:.0f}, बिके आइटम: {s.total_units_sold}, कम स्टॉक: {s.low_stock_products_count}।{top_part}",
            f"आजचा अहवाल ({s.date}): {s.total_orders} बिले, एकूण विक्री {cur}{s.total_revenue:.0f}, अंदाजे नफा +{cur}{s.estimated_profit:.0f}, विकलेल्या वस्तू: {s.total_units_sold}, कमी स्टॉक: {s.low_stock_products_count}.{top_part}",
        )
        spoken = _loc(
            lang,
            f"Today you made {s.total_orders} bills with sales {s.total_revenue:.0f} and profit {s.estimated_profit:.0f}.{top_part}",
            f"आज {s.total_orders} बिल बने हैं, कुल बिक्री {s.total_revenue:.0f} और मुनाफा {s.estimated_profit:.0f} रुपये है।",
            f"आज {s.total_orders} बिले झाली आहेत, एकूण विक्री {s.total_revenue:.0f} आणि नफा {s.estimated_profit:.0f} रुपये आहे.",
        )
        return AssistantCommandOut(
            intent="DAILY_ANALYTICS",
            reply=reply,
            spoken_reply=spoken,
            navigate_tab="reports",
            analytics=dash,
            suggestions=[
                _loc(lang, "Show low stock items", "कम स्टॉक आइटम दिखाओ", "कमी स्टॉक दाखवा"),
                _loc(lang, "Open billing", "बिलिंग खोलो", "बिलिंग उघडा"),
            ],
        )

    products = await db.products.find({"shop_id": shop_id, "is_active": True}).to_list(length=500)
    customers = await db.customers.find({"shop_id": shop_id}).to_list(length=1000)

    # 4. Khata payment or Khata inquiry
    if re.search(r"\b(khata|udhar|jama|due)\b", norm) and not re.search(
        r"\b(bill|invoice|sell|order|create|make|issue)\b", norm
    ) and not (_match_product(norm, products)[0] is not None and re.search(r"\b(add|restock)\b", norm)):
        matched_cust = _match_customer(norm, customers)
        amt_match = re.search(r"\b(\d+(?:\.\d+)?)\b", norm)
        if matched_cust and amt_match and re.search(r"\b(paid|pay|receive|received|jama|clear)\b", norm):
            amount = float(amt_match.group(1))
            if amount <= 0:
                return AssistantCommandOut(
                    intent="KHATA_PAYMENT",
                    success=False,
                    reply=_loc(lang, "Enter an amount greater than 0.", "0 से अधिक राशि बताएं।", "0 पेक्षा जास्त रक्कम सांगा."),
                    spoken_reply=_loc(lang, "Amount must be greater than zero.", "राशि शून्य से अधिक होनी चाहिए।", "रक्कम शून्यापेक्षा जास्त असावी."),
                )
            pmode = PaymentMode.UPI if "upi" in norm else PaymentMode.CARD if "card" in norm else PaymentMode.CASH
            insights = await record_khata_entry(
                customer_id=str(matched_cust["_id"]),
                payload=KhataEntryCreate(
                    amount=amount,
                    entry_type="PAYMENT",
                    payment_mode=pmode,
                    note="Recorded via Sanchay AI",
                ),
                shop=shop,
                db=db,
            )
            return AssistantCommandOut(
                intent="KHATA_PAYMENT",
                reply=_loc(
                    lang,
                    f"Recorded {cur}{amount:.0f} Khata payment from {insights.customer.name}. Balance: {cur}{insights.khata_balance:.0f}.",
                    f"{insights.customer.name} के खाते में {cur}{amount:.0f} जमा किए गए। नया बकाया: {cur}{insights.khata_balance:.0f}।",
                    f"{insights.customer.name} यांच्या खात्यात {cur}{amount:.0f} जमा केले. नवीन बाकी: {cur}{insights.khata_balance:.0f}.",
                ),
                spoken_reply=_loc(
                    lang,
                    f"Recorded {amount:.0f} from {insights.customer.name}.",
                    f"{insights.customer.name} के खाते में {amount:.0f} रुपये जमा हो गए।",
                    f"{insights.customer.name} यांच्या खात्यात {amount:.0f} रुपये जमा झाले.",
                ),
                navigate_tab="customers",
                mutated=True,
            )

        khata_docs = await db.khata_transactions.find({"shop_id": shop_id}).to_list(length=5000)
        shop_orders = await db.orders.find({"shop_id": shop_id, "status": "COMPLETED"}).to_list(length=2000)
        if matched_cust:
            summary = _build_customer_summary(matched_cust, shop_orders, khata_docs)
            return AssistantCommandOut(
                intent="CUSTOMER_SUMMARY",
                reply=_loc(
                    lang,
                    f"{summary.name} has Khata balance {cur}{summary.khata_balance:.0f} ({summary.total_orders} bills).",
                    f"{summary.name} का खाता बकाया {cur}{summary.khata_balance:.0f} है ({summary.total_orders} बिल)।",
                    f"{summary.name} यांची खाते बाकी {cur}{summary.khata_balance:.0f} आहे ({summary.total_orders} बिले).",
                ),
                spoken_reply=_loc(
                    lang,
                    f"{summary.name} khata balance is {summary.khata_balance:.0f}.",
                    f"{summary.name} का बकाया {summary.khata_balance:.0f} रुपये है।",
                    f"{summary.name} यांची बाकी {summary.khata_balance:.0f} रुपये आहे.",
                ),
                navigate_tab="customers",
            )
        pending = [c for c in (_build_customer_summary(c, shop_orders, khata_docs) for c in customers) if c.khata_balance > 0]
        pending.sort(key=lambda x: x.khata_balance, reverse=True)
        if not pending:
            return AssistantCommandOut(
                intent="CUSTOMER_SUMMARY",
                reply=_loc(lang, "No pending Khata balances right now!", "अभी किसी भी ग्राहक का खाता बकाया नहीं है!", "सध्या कोणाचीही खाते बाकी नाही!"),
                spoken_reply=_loc(lang, "No pending khata balances.", "कोई बकाया खाता नहीं है।", "कोणतीही खाते बाकी नाही."),
                navigate_tab="customers",
            )
        top_text = ", ".join(f"{c.name} ({cur}{c.khata_balance:.0f})" for c in pending[:5])
        return AssistantCommandOut(
            intent="CUSTOMER_SUMMARY",
            reply=_loc(
                lang,
                f"{len(pending)} customer(s) with pending Khata: {top_text}.",
                f"{len(pending)} ग्राहकों का खाता बकाया है: {top_text}।",
                f"{len(pending)} ग्राहकांची खाते बाकी आहे: {top_text}.",
            ),
            spoken_reply=_loc(
                lang,
                f"{len(pending)} customers have pending khata.",
                f"{len(pending)} ग्राहकों का खाता बकाया है।",
                f"{len(pending)} ग्राहकांची खाते बाकी आहे.",
            ),
            navigate_tab="customers",
        )

    # 5. Issue / Create Bill
    if re.search(r"\b(bill|invoice|sell|order|create|make|issue)\b", norm):
        if not products:
            return AssistantCommandOut(
                intent="CREATE_BILL",
                success=False,
                reply=_loc(
                    lang,
                    "No products in your shop yet. Please add products in Stock first.",
                    "आपकी दुकान में अभी कोई प्रोडक्ट नहीं है। पहले स्टॉक में प्रोडक्ट जोड़ें।",
                    "तुमच्या दुकानात अजून वस्तू नाहीत. आधी स्टॉकमध्ये वस्तू जोडा.",
                ),
                spoken_reply=_loc(lang, "Please add products first.", "पहले प्रोडक्ट जोड़ें।", "आधी वस्तू जोडा."),
                navigate_tab="stock",
            )
        cust_id, cust_name, cust_phone = _extract_customer_details(norm, customers)
        items, labels = _extract_bill_items(norm, products, cust_name)
        if not items:
            sample = products[0]["name"]
            return AssistantCommandOut(
                intent="CREATE_BILL",
                success=False,
                reply=_loc(
                    lang,
                    f"Couldn't match product for bill. Try: \"Create bill for 2 {sample}\".",
                    f"बिल के लिए प्रोडक्ट नहीं मिला। ऐसे बोलें: \"2 {sample} का बिल बनाओ\"।",
                    f"बिलासाठी वस्तू सापडली नाही. असे बोला: \"2 {sample} चे बिल बनवा\".",
                ),
                spoken_reply=_loc(lang, "Please repeat the product name and quantity.", "कृपया प्रोडक्ट का नाम और संख्या बताएं।", "कृपया वस्तूचे नाव आणि संख्या सांगा."),
                suggestions=[f"Create bill for 1 {sample}"],
            )

        payment_mode = PaymentMode.CASH
        if re.search(r"\b(khata|credit|udhar)\b", norm):
            payment_mode = PaymentMode.CREDIT
        elif "upi" in norm:
            payment_mode = PaymentMode.UPI
        elif "card" in norm:
            payment_mode = PaymentMode.CARD

        paid_amount: float | None = None
        m_paid = re.search(r"\bpaid\s+(\d+(?:\.\d+)?)\b|\b(\d+(?:\.\d+)?)\s+paid\b|\bjama\s+(\d+(?:\.\d+)?)\b", norm)
        if m_paid:
            paid_val_str = m_paid.group(1) or m_paid.group(2) or m_paid.group(3)
            paid_amount = float(paid_val_str)

        order_req = OrderCreate(
            customer_id=cust_id,
            customer_name=cust_name or "Walk-in Customer",
            customer_phone=cust_phone,
            items=items,
            discount_amount=0.0,
            payment_mode=payment_mode,
            paid_amount=paid_amount,
        )
        try:
            order = await create_order(payload=order_req, shop=shop, db=db)
        except HTTPException as exc:
            return AssistantCommandOut(
                intent="CREATE_BILL",
                success=False,
                reply=str(exc.detail),
                spoken_reply=str(exc.detail),
                navigate_tab="bill",
            )

        items_str = ", ".join(labels)
        reply = _loc(
            lang,
            f"Bill issued! {order.invoice_number} for {items_str} — Total {cur}{order.total_amount:.0f} ({order.payment_mode.value}).",
            f"बिल बन गया! {order.invoice_number} ({items_str}) — कुल {cur}{order.total_amount:.0f} ({order.payment_mode.value})।",
            f"बिल तयार झाले! {order.invoice_number} ({items_str}) — एकूण {cur}{order.total_amount:.0f} ({order.payment_mode.value}).",
        )
        if order.due_amount > 0:
            reply += _loc(
                lang,
                f" Added {cur}{order.due_amount:.0f} to {order.customer_name}'s Khata.",
                f" {order.customer_name} के खाते में {cur}{order.due_amount:.0f} जोड़े गए।",
                f" {order.customer_name} यांच्या खात्यात {cur}{order.due_amount:.0f} जोडले.",
            )
        return AssistantCommandOut(
            intent="CREATE_BILL",
            reply=reply,
            spoken_reply=_loc(
                lang,
                f"Bill created for {order.total_amount:.0f}.",
                f"{order.total_amount:.0f} रुपये का बिल बन गया है।",
                f"{order.total_amount:.0f} रुपयांचे बिल तयार झाले आहे.",
            ),
            navigate_tab="bill",
            mutated=True,
            order=order,
            suggestions=[_loc(lang, "Show today's daily analytics", "आज की बिक्री और मुनाफा दिखाओ", "आजची विक्री आणि नफा दाखवा")],
        )

    # 6. Update selling price
    if re.search(r"\b(price|rate)\b", norm):
        nums = re.findall(r"\b(\d+(?:\.\d+)?)\b", norm)
        prod, _ = _match_product(norm, products)
        if prod and nums:
            new_price = round(float(nums[-1]), 2)
            if new_price <= 0:
                return AssistantCommandOut(
                    intent="UPDATE_PRICE",
                    success=False,
                    reply=_loc(lang, "Selling price must be greater than 0.", "बिक्री कीमत 0 से अधिक होनी चाहिए।", "विक्री किंमत 0 पेक्षा जास्त असावी."),
                    spoken_reply=_loc(lang, "Price must be positive.", "कीमत शून्य से अधिक रखें।", "किंमत शून्यापेक्षा जास्त असावी."),
                )
            updated = await db.products.find_one_and_update(
                {"_id": prod["_id"], "shop_id": shop_id},
                {"$set": {"selling_price": new_price, "updated_at": utc_now()}},
                return_document=ReturnDocument.AFTER,
            )
            out_prod = serialize_product(updated)
            return AssistantCommandOut(
                intent="UPDATE_PRICE",
                reply=_loc(
                    lang,
                    f"Updated {out_prod.name} selling price to {cur}{out_prod.selling_price:.0f}.",
                    f"{out_prod.name} की कीमत बदलकर {cur}{out_prod.selling_price:.0f} कर दी गई।",
                    f"{out_prod.name} ची किंमत {cur}{out_prod.selling_price:.0f} केली आहे.",
                ),
                spoken_reply=_loc(
                    lang,
                    f"Updated {out_prod.name} price to {out_prod.selling_price:.0f}.",
                    f"{out_prod.name} की नई कीमत {out_prod.selling_price:.0f} रुपये है।",
                    f"{out_prod.name} ची नवीन किंमत {out_prod.selling_price:.0f} रुपये आहे.",
                ),
                navigate_tab="stock",
                mutated=True,
                updated_product=out_prod,
            )

    # 7. Stock adjustments
    is_reduce = bool(re.search(r"\b(reduce|remove|decrease|deduct|minus|damage|damaged)\b", norm))
    is_set = bool(re.search(r"\b(set stock|make stock|stock to|stock is)\b", norm))
    is_add = bool(re.search(r"\b(add|restock|increase|plus|stock|received)\b", norm))

    if is_reduce or is_set or is_add:
        nums = re.findall(r"\b(\d+)\b", norm)
        prod, _ = _match_product(norm, products)
        if not prod:
            sample = products[0]["name"] if products else "Lipstick"
            return AssistantCommandOut(
                intent="RESTOCK",
                success=False,
                reply=_loc(
                    lang,
                    f"Which product should I update? Try: \"Add 15 {sample} to stock\".",
                    f"किस प्रोडक्ट का स्टॉक बदलना है? बोलें: \"15 {sample} स्टॉक में जोड़ो\"।",
                    f"कोणत्या वस्तूचा स्टॉक बदलायचा? बोला: \"15 {sample} स्टॉकमध्ये वाढवा\".",
                ),
                spoken_reply=_loc(lang, "Which product should I update?", "किस प्रोडक्ट का स्टॉक बदलूं?", "कोणत्या वस्तूचा स्टॉक बदलू?"),
                suggestions=[f"Add 10 {sample} to stock"] if products else [],
            )
        if not nums:
            return AssistantCommandOut(
                intent="RESTOCK",
                success=False,
                reply=_loc(
                    lang,
                    f"How many units of {prod['name']}? Say: \"Add 10 {prod['name']} to stock\".",
                    f"{prod['name']} की कितनी संख्या बदलनी है?",
                    f"{prod['name']} ची किती संख्या बदलायची?",
                ),
                spoken_reply=_loc(lang, f"How many units of {prod['name']}?", f"{prod['name']} के कितने पीस?", f"{prod['name']} चे किती नग?"),
            )

        qty = int(nums[0])
        current_qty = int(prod["stock_qty"])
        if is_set:
            new_qty = max(0, qty)
            change_qty = new_qty - current_qty
            mtype = MovementType.ADJUSTMENT
        elif is_reduce:
            if qty > current_qty:
                return AssistantCommandOut(
                    intent="REDUCE_STOCK",
                    success=False,
                    reply=_loc(
                        lang,
                        f"Cannot reduce {qty} from {prod['name']}; only {current_qty} {prod.get('unit', 'pcs')} left.",
                        f"{prod['name']} में केवल {current_qty} स्टॉक बचा है, {qty} कम नहीं कर सकते।",
                        f"{prod['name']} चा फक्त {current_qty} स्टॉक शिल्लक आहे, {qty} कमी करता येत नाही.",
                    ),
                    spoken_reply=_loc(lang, f"Only {current_qty} available.", f"केवल {current_qty} स्टॉक बचा है।", f"फक्त {current_qty} शिल्लक आहे."),
                )
            change_qty = -qty
            new_qty = current_qty - qty
            mtype = MovementType.DAMAGE if "damage" in norm else MovementType.ADJUSTMENT
        else:
            change_qty = qty
            new_qty = current_qty + qty
            mtype = MovementType.RESTOCK

        updated = await db.products.find_one_and_update(
            {"_id": prod["_id"], "shop_id": shop_id},
            {"$set": {"stock_qty": new_qty, "updated_at": utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        await record_stock_movement(
            db=db,
            shop_id=shop_id,
            product=updated,
            change_qty=change_qty,
            previous_stock=current_qty,
            new_stock=new_qty,
            movement_type=mtype,
            note=f"Voice/AI ({lang}): {raw[:80]}",
        )
        out_prod = serialize_product(updated)
        reply = _loc(
            lang,
            f"Updated {out_prod.name} stock: {current_qty} -> {new_qty} {out_prod.unit}.",
            f"{out_prod.name} का स्टॉक अपडेट हो गया: {current_qty} -> {new_qty} {out_prod.unit}।",
            f"{out_prod.name} चा स्टॉक अपडेट झाला: {current_qty} -> {new_qty} {out_prod.unit}.",
        )
        return AssistantCommandOut(
            intent="REDUCE_STOCK" if change_qty < 0 else "SET_STOCK" if is_set else "RESTOCK",
            reply=reply,
            spoken_reply=_loc(
                lang,
                f"{out_prod.name} stock is now {new_qty}.",
                f"{out_prod.name} का नया स्टॉक {new_qty} है।",
                f"{out_prod.name} चा नवीन स्टॉक {new_qty} आहे.",
            ),
            navigate_tab="stock",
            mutated=True,
            updated_product=out_prod,
        )

    return AssistantCommandOut(
        intent="HELP",
        success=False,
        reply=_loc(
            lang,
            "Try saying: \"Add 15 Matte Lipstick to stock\", \"Create bill for 2 Matte Lipstick\", or \"Show daily analytics\".",
            "कृपया ऐसे बोलें: \"15 मैट लिपस्टिक स्टॉक में जोड़ो\", \"2 लिपस्टिक का बिल बनाओ\", या \"आज की बिक्री दिखाओ\"।",
            "कृपया असे बोला: \"15 मॅट लिपस्टिक स्टॉकमध्ये वाढवा\", \"2 लिपस्टिकचे बिल बनवा\", किंवा \"आजची विक्री दाखवा\".",
        ),
        spoken_reply=_loc(lang, "Please say add stock, create bill, or show analytics.", "स्टॉक, बिल या बिक्री देखने के लिए बोलें।", "स्टॉक, बिल किंवा विक्री पाहण्यासाठी बोला."),
        suggestions=[
            _loc(lang, "Show today's daily analytics", "आज की बिक्री और मुनाफा दिखाओ", "आजची विक्री आणि नफा दाखवा"),
            _loc(lang, "Show low stock items", "कम स्टॉक आइटम दिखाओ", "कमी स्टॉक दाखवा"),
            _loc(lang, f"Add 10 {products[0]['name']} to stock" if products else "Open stock", f"10 {products[0]['name']} स्टॉक में जोड़ो" if products else "स्टॉक खोलो", f"10 {products[0]['name']} स्टॉकमध्ये वाढवा" if products else "स्टॉक उघडा"),
        ],
    )

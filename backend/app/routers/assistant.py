import asyncio
import difflib
import json
import re
import urllib.error
import urllib.request
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from app.config import settings
from app.database import get_database
from app.models.schemas import (
    AssistantCommandOut,
    AssistantCommandRequest,
    AssistantLlmConfigRequest,
    AssistantStatusOut,
    CampaignCreate,
    CashClosingCreate,
    CustomerCreate,
    ExpenseCreate,
    KhataEntryCreate,
    MovementType,
    OrderCreate,
    OrderItemIn,
    OrderStatus,
    PaymentMode,
    ProductCreate,
    PurchaseCreate,
    PurchasePaymentCreate,
)
from app.routers.analytics import get_dashboard, get_inventory_health
from app.routers.customers import (
    create_or_update_customer,
    create_sale_notification,
    get_customer_insights,
    list_customers,
    record_khata_entry,
)
from app.routers.finance import (
    close_cash_register,
    create_expense,
    create_purchase,
    get_cash_register,
    pay_supplier_due,
)
from app.routers.orders import cancel_order, create_order
from app.routers.products import create_product, get_reorder_list, record_stock_movement, serialize_product
from app.security import decrypt_secret, encrypt_secret, get_current_shop
from app.utils import parse_utc_day_range, utc_now

router = APIRouter(prefix="/api/assistant", tags=["AI Assistant"])


def _tr(lang: str, en: str, hi: str, mr: str) -> str:
    if lang == "hi":
        return hi
    if lang == "mr":
        return mr
    return en


_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

_DEVANAGARI_CHAR_MAP = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "अं": "am", "अः": "ah", "ॲ": "a", "ऑ": "o",
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai",
    "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "a", "ं": "n", "ः": "h", "ँ": "n", "्": "", "़": "",
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "क्ष": "ksh", "ज्ञ": "gya", "ड़": "d", "ढ़": "dh", "फ़": "f", "ज़": "z", "क़": "k", "ख़": "kh", "ग़": "g",
}

_CONSONANTS = set("कखगघङचछजझञटठडढणतथदधनपफबभमयरलळवशषसहड़ढ़फ़ज़क़ख़ग़")
_MATRAS = set("ािीुूृेैोौॉॅंःँ्")

_DEVANAGARI_HINT_MAP: dict[str, str] = {
    # Greetings / help
    "नमस्ते": "hello", "नमस्कार": "hello", "हॅलो": "hello", "हाय": "hello", "मदद": "help", "मदत": "help", "हेल्प": "help",
    # Actions & closures
    "बंद करा": "close", "बंद कर": "close", "बंद करो": "close", "क्लोज करा": "close", "क्लोज कर": "close", "क्लोज करो": "close",
    "रद्द करा": "cancel", "रद्द कर": "cancel", "रद्द करो": "cancel", "रद्द": "cancel", "कैंसल": "cancel", "कॅन्सल": "cancel",
    "वाढवा": "add increase", "वाढव": "add increase", "बढ़ाओ": "add increase", "बढ़ा": "add increase",
    "जोडा": "add", "जोड़ो": "add", "जोड": "add", "टाका": "add", "टाक": "add", "डालो": "add", "डाल": "add",
    "लिहा": "add", "लिही": "add", "लिखो": "add", "लिख": "add", "ठेवा": "add", "ठेव": "add",
    "कमी करा": "reduce", "कमी कर": "reduce", "कमी": "low reduce", "कम करो": "reduce", "कम": "low", "घटाओ": "reduce", "काढा": "remove", "काढ": "remove", "हटाओ": "remove",
    "नुकसान": "damage", "खराब": "damage", "तुटले": "damage", "फुटले": "damage",
    "तयार करा": "create", "तयार कर": "create", "तैयार": "create", "बनवा": "create", "बनाओ": "create", "बना": "create",
    "बदला": "update", "बदल": "update", "बदलो": "update", "अपडेट": "update", "सेट करा": "set", "सेट कर": "set",
    "दाखवा": "show", "दाखव": "show", "दिखाओ": "show", "बताओ": "show", "बता": "show", "सांगा": "show", "सांग": "show",
    "किती शिल्लक": "how many left", "शिल्लक": "left stock", "किती उरले": "how many left", "कितने बचे": "how many left", "कितना बचा": "how many left",
    "कोणता": "which", "कोणाचे": "who", "कुणाचे": "who", "किसका": "who", "किसके": "who", "कौन": "who", "कोण": "who",
    "सगळे": "all", "सर्व": "all", "सारे": "all", "सब": "all", "सभी": "all", "यादी": "list", "लिस्ट": "list",
    "नवीन": "new", "नया": "new", "नयी": "new", "नई": "new",
    "बिल": "bill", "पावती": "bill", "इन्व्हॉइस": "bill", "रसीद": "bill",
    "घेतले": "bought", "घेतली": "bought", "लिया": "bought", "ली": "bought", "दिल्या": "gave", "विकले": "sold", "विकली": "sold", "बेचा": "sold", "बेची": "sold",
    "शेवटचे": "last", "शेवटचं": "last", "पिछला": "last", "आखिरी": "last", "लास्ट": "last",
    "ग्राहक": "customer", "ग्राहकांची": "customer", "ग्राहकांचे": "customer", "कस्टमर": "customer",
    "खाते": "khata", "खातं": "khata", "खात्या": "khata", "खाता": "khata",
    "उधार": "udhar", "उधारी": "udhar", "बाकी": "due", "येणे": "due", "येणं": "due", "बकाया": "due",
    "जमा": "paid jama", "भरले": "paid", "आले": "paid", "आया": "paid", "मिळाले": "paid", "दिले": "paid", "दिलं": "paid", "दिया": "paid",
    "रिमाइंडर": "reminder", "आठवण": "reminder", "मेसेज": "reminder", "पाठवा": "send", "पाठव": "send", "भेजो": "send", "भेज": "send",
    "व्हॉट्सॲप": "whatsapp", "व्हाट्सएप": "whatsapp",
    "ऑफर": "offer", "सेल": "offer", "डिस्काउंट": "discount", "सूट": "discount", "छूट": "discount",
    "प्रॉडक्ट": "product", "प्रोडक्ट": "product", "वस्तू": "product", "सामान": "product", "आइटम": "product",
    "स्टॉक": "stock", "माल": "stock",
    "किंमत": "price", "भाव": "price", "दाम": "price", "रेट": "price", "मोल": "price", "खर्च": "expense", "खर्चा": "expense", "एक्सपेंस": "expense",
    "चहा": "chai", "नाश्ता": "nasta", "भाडे": "rent", "भाडं": "rent", "किराया": "rent", "दूध": "milk",
    "लाईट": "electricity", "विजेचे": "electricity", "विज": "electricity", "बिजली": "electricity", "पगार": "salary", "वेतन": "salary", "पेट्रोल": "petrol",
    "गल्ला": "galla", "कॅश": "cash", "कैश": "cash", "रोख": "cash", "रोकड": "cash",
    "यूपीआय": "upi", "ऑनलाईन": "upi", "ऑनलाइन": "upi", "फोनपे": "upi", "गुगलपे": "upi", "कार्ड": "card",
    "सप्लायर": "supplier", "सप्लायर्स": "supplier", "होलसेल": "supplier", "व्यापारी": "supplier", "परचेस": "purchase", "खरेदी": "purchase", "खरीद": "purchase",
    "विक्री": "sales", "बिक्री": "sales", "धंदा": "revenue", "बिझनेस": "revenue", "नफा": "profit", "फायदा": "profit", "मुनाफा": "profit", "कमाई": "revenue",
    "हिशोब": "summary", "हिसाब": "summary", "आठवडा": "week", "हफ्ता": "week", "महिना": "month", "महिन्याची": "month", "महीने": "month",
    "आजची": "today", "आजचा": "today", "आजचे": "today", "आज": "today",
    "सर्वाधिक": "top", "जास्त": "most", "ज्यादा": "most", "महाग": "expensive", "स्वस्त": "cheap", "सस्ता": "cheap",
    "संपला": "out of stock", "संपलेला": "low stock", "संपले": "low stock", "खत्म": "low stock",
    "ऑर्डर लिस्ट": "reorder", "रीऑर्डर": "reorder",
    "एक्सपायरी": "expiry", "एक्सपायर": "expiry", "डेड स्टॉक": "dead stock", "हेल्थ": "health",
    "डाउनलोड": "download", "सीएसव्ही": "csv", "टॅली": "csv", "टैली": "csv", "एक्सेल": "csv", "एक्सपोर्ट": "export",
    "डार्क": "dark", "लाईट थीम": "light theme", "थीम": "theme", "मोड": "mode", "रंग": "palette",
    "मराठी": "marathi", "हिंदी": "hindi", "हिन्दी": "hindi", "इंग्लिश": "english", "इंग्रजी": "english", "भाषा": "language",
    "उघडा": "open", "उघड": "open", "खोलो": "open", "खोल": "open", "डॅशबोर्ड": "dashboard", "डैशबोर्ड": "dashboard", "सेटिंग्ज": "settings", "सेटिंग": "settings",
    "रुपये": "rupees", "रुपया": "rupees", "रु": "rupees", "नग": "pcs", "पीस": "pcs", "आत": "under", "खाली": "under", "वर": "above",
}

_NUMBER_WORDS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
    "ek": 1, "do": 2, "don": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paach": 5, "pach": 5, "paanch": 5,
    "chhe": 6, "che": 6, "saha": 6, "saat": 7, "sat": 7, "aath": 8, "ath": 8, "nau": 9, "nav": 9,
    "das": 10, "daha": 10, "gyarah": 11, "akra": 11, "barah": 12, "bara": 12, "pandrah": 15, "pandhra": 15,
    "bees": 20, "vees": 20, "vis": 20, "pachis": 25, "panchvis": 25, "tees": 30, "tis": 30,
    "chalis": 40, "chalees": 40, "pachas": 50, "pannas": 50, "saath": 60, "sath": 60,
    "sattar": 70, "assi": 80, "ainshi": 80, "nabbe": 90, "navvad": 90,
    "एक": 1, "दो": 2, "दोन": 2, "तीन": 3, "चार": 4, "पाच": 5, "पाँच": 5, "पांच": 5, "सहा": 6, "छह": 6,
    "सात": 7, "आठ": 8, "नऊ": 9, "नौ": 9, "दहा": 10, "दस": 10, "अकरा": 11, "ग्यारह": 11, "बारा": 12, "बारह": 12,
    "पंधरा": 15, "पंद्रह": 15, "वीस": 20, "बीस": 20, "पंचवीस": 25, "पच्चीस": 25, "तीस": 30,
    "चाळीस": 40, "चालीस": 40, "पन्नास": 50, "पचास": 50, "साठ": 60, "सत्तर": 70,
    "ऐंशी": 80, "अस्सी": 80, "नव्वद": 90, "नब्बे": 90,
}

_MULTIPLIER_WORDS: dict[str, int] = {
    "hundred": 100, "sau": 100, "so": 100, "shambhar": 100, "she": 100, "सौ": 100, "शंभर": 100, "शे": 100,
    "thousand": 1000, "hajar": 1000, "hazaar": 1000, "हजार": 1000,
}

_SPECIAL_COMPOUND_NUMBERS: dict[str, int] = {
    "दीडशे": 150, "डेढ़": 150, "अडीचशे": 250, "ढाई": 250, "सव्वाशे": 125, "सवा": 125,
    "दोनशे": 200, "तीनशे": 300, "चारशे": 400, "पाचशे": 500, "सहाशे": 600, "सातशे": 700, "आठशे": 800, "नऊशे": 900,
    "dedh": 150, "adichshe": 250, "donshe": 200, "teenshe": 300, "charshe": 400, "pachshe": 500,
}

_POSTPOSITION_SUFFIXES = (
    "मध्ये", "मधे", "पासून", "साठी", "कडे", "वर", "च्या", "चा", "ची", "चे", "चं",
    "ला", "ने", "नी", "ते", "को", "में", "से", "का", "की", "के", "पर",
    "chya", "cha", "chi", "che", "madhe", "madhye", "sathi", "la", "ne", "ko", "me", "mein", "ka", "ki", "ke", "se",
)

_STOP_WORDS = {
    "add", "create", "make", "bill", "invoice", "order", "for", "of", "the", "a", "an", "to", "in", "on", "at", "by",
    "from", "with", "and", "plus", "only", "please", "kindly", "can", "you", "tell", "me", "give", "show", "check",
    "called", "named", "name", "title", "kar", "karo", "kara", "kardo", "banao", "bana", "banva", "de", "do", "dena",
    "lihi", "liha", "likho", "jodo", "joda", "vadhav", "vadhva", "badhao", "kami", "ghatao", "chahiye", "hava", "havi",
    "rupees", "rupee", "rs", "inr", "pcs", "pc", "piece", "pieces", "nag", "qty", "stock", "price", "rate", "cost",
    "sell", "selling", "discount", "paid", "cash", "upi", "card", "khata", "udhar", "credit", "customer", "supplier",
    "expense", "kharch", "galla", "register", "close", "cancel", "radd", "offer", "sale", "promo", "code", "new", "navin",
    "naya", "product", "item", "today", "aaj", "dakhav", "dakhva", "dikhao", "batao", "sang", "sanga", "reminder",
    "whatsapp", "download", "export", "csv", "tally", "theme", "dark", "light", "language", "marathi", "hindi",
    "english", "open", "ugdha", "kholo", "kitna", "kiti", "baki", "jama", "payment", "pay", "due", "last", "shevatcha",
    "pichhla", "bought", "gave", "took", "sold", "purchased", "hai", "kya", "aahe", "ka", "what", "which", "how", "who",
    "are", "is", "do", "my", "all", "under", "above", "below", "with", "worth", "total", "spent", "on", "bro", "bhai",
}


def _transliterate_devanagari(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if i + 1 < n and text[i : i + 2] in _DEVANAGARI_CHAR_MAP:
            out.append(_DEVANAGARI_CHAR_MAP[text[i : i + 2]])
            i += 2
            continue
        ch = text[i]
        if ch in _DEVANAGARI_CHAR_MAP:
            out.append(_DEVANAGARI_CHAR_MAP[ch])
            if ch in _CONSONANTS and i + 1 < n:
                nxt = text[i + 1]
                if nxt not in _MATRAS and nxt in _CONSONANTS:
                    out.append("a")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _strip_suffix(tok: str) -> str:
    for suf in _POSTPOSITION_SUFFIXES:
        if len(tok) > len(suf) + 2 and tok.endswith(suf):
            return tok[: -len(suf)]
    return tok


def _replace_spoken_numbers(text: str) -> str:
    t = text.translate(_DEVANAGARI_DIGITS)
    for k, val in _SPECIAL_COMPOUND_NUMBERS.items():
        t = re.sub(rf"(?<!\w){re.escape(k)}(?!\w)", f" {val} ", t, flags=re.IGNORECASE)

    tokens = re.findall(r"[^\s,?!।]+", t)
    result: list[str] = []
    i = 0
    while i < len(tokens):
        raw = tokens[i]
        low = raw.lower().strip(".।?!")
        stripped = _strip_suffix(low)
        val: int | None = None
        if raw.isdigit():
            val = int(raw)
        elif low in _NUMBER_WORDS:
            val = _NUMBER_WORDS[low]
        elif stripped in _NUMBER_WORDS:
            val = _NUMBER_WORDS[stripped]
        elif low in _MULTIPLIER_WORDS:
            val = _MULTIPLIER_WORDS[low]

        if val is not None:
            total = val
            consumed = 1
            while i + consumed < len(tokens):
                nxt_low = tokens[i + consumed].lower().strip(".।?!")
                nxt_stripped = _strip_suffix(nxt_low)
                if nxt_low in _MULTIPLIER_WORDS:
                    mult = _MULTIPLIER_WORDS[nxt_low]
                    total = total * mult if total < mult else total + mult
                    consumed += 1
                    continue
                nxt_num = None
                if tokens[i + consumed].isdigit():
                    nxt_num = int(tokens[i + consumed])
                elif nxt_low in _NUMBER_WORDS:
                    nxt_num = _NUMBER_WORDS[nxt_low]
                elif nxt_stripped in _NUMBER_WORDS:
                    nxt_num = _NUMBER_WORDS[nxt_stripped]
                if nxt_num is not None and total >= 100 and nxt_num < 100:
                    total += nxt_num
                    consumed += 1
                    continue
                break
            result.append(str(total))
            i += consumed
            continue

        result.append(raw)
        i += 1
    return " ".join(result)


def _normalize_command(raw: str) -> tuple[str, str]:
    with_nums = _replace_spoken_numbers(raw.strip())
    replaced = with_nums
    for src in sorted(_DEVANAGARI_HINT_MAP.keys(), key=len, reverse=True):
        if src in replaced:
            replaced = replaced.replace(src, f" {_DEVANAGARI_HINT_MAP[src]} ")

    in_place = re.sub(
        r"[\u0900-\u097F]+",
        lambda m: f" {_transliterate_devanagari(m.group(0))} ",
        replaced,
    )
    merged = re.sub(r"\s+", " ", in_place.lower()).strip()
    return merged, with_nums


def _clean_latin_tokens(text: str) -> list[str]:
    raw_tokens = re.findall(r"[a-z0-9]+", text.lower())
    return [_strip_suffix(t) for t in raw_tokens if len(t) >= 2]


def _score_text_match(query_text: str, candidate_text: str) -> float:
    cand = candidate_text.lower().strip()
    q = query_text.lower().strip()
    if not cand or not q:
        return 0.0
    if cand in q:
        return 120.0 + len(cand)

    q_latin = _transliterate_devanagari(q).lower()
    cand_latin = _transliterate_devanagari(cand).lower()
    if cand_latin in q_latin:
        return 110.0 + len(cand_latin)

    cand_words = [w for w in _clean_latin_tokens(cand_latin) if w not in {"pcs", "pack", "ml", "gm"}]
    q_words = [w for w in _clean_latin_tokens(q_latin) if w not in _STOP_WORDS]
    if not cand_words or not q_words:
        return 0.0

    matched_score = 0.0
    hits = 0
    for cw in cand_words:
        best_word = 0.0
        for qw in q_words:
            if cw == qw:
                best_word = 1.0
                break
            if len(cw) >= 3 and len(qw) >= 3 and (cw in qw or qw in cw):
                best_word = max(best_word, 0.86)
            else:
                ratio = difflib.SequenceMatcher(None, cw, qw).ratio()
                if ratio >= 0.76:
                    best_word = max(best_word, ratio)
        if best_word >= 0.76:
            hits += 1
            matched_score += best_word

    if hits == 0:
        return 0.0
    coverage = hits / len(cand_words)
    if len(cand_words) >= 2 and hits == 1 and matched_score < 0.80:
        return 0.0
    return (matched_score * 35.0) + (coverage * 45.0)


def _match_product(text: str, products: list[dict[str, Any]], query_hint: str = "") -> dict[str, Any] | None:
    search_space = f"{query_hint} {text}".strip() if query_hint else text
    sku_tokens = set(re.findall(r"[A-Za-z0-9\-_]{3,}", search_space.upper()))

    best_prod = None
    best_score = 0.0
    for prod in products:
        sku = (prod.get("sku") or "").upper()
        if sku and sku in sku_tokens:
            return prod
        candidate_variants = [
            prod.get("name", ""),
            f"{prod.get('brand', '')} {prod.get('name', '')}".strip(),
            f"{prod.get('name', '')} {prod.get('variant', '')}".strip(),
        ]
        score = max(_score_text_match(search_space, c) for c in candidate_variants if c)
        if score > best_score:
            best_score = score
            best_prod = prod
    return best_prod if best_score >= 42.0 else None


def _match_customer(text: str, customers: list[dict[str, Any]], query_hint: str = "") -> dict[str, Any] | None:
    search_space = f"{query_hint} {text}".strip() if query_hint else text
    digits_in_cmd = set(re.findall(r"\b\d{10}\b", re.sub(r"[\s\-]+", "", search_space)))
    for c in customers:
        if c.get("phone") and c["phone"] in digits_in_cmd:
            return c

    best_cust = None
    best_score = 0.0
    for c in customers:
        score = _score_text_match(search_space, c.get("name", ""))
        if score > best_score:
            best_score = score
            best_cust = c
    return best_cust if best_score >= 44.0 else None


def _match_supplier(text: str, purchases: list[dict[str, Any]], query_hint: str = "") -> dict[str, Any] | None:
    search_space = f"{query_hint} {text}".strip() if query_hint else text
    best_p = None
    best_score = 0.0
    for p in purchases:
        due = float(p.get("total_amount", 0.0)) - float(p.get("paid_amount", 0.0))
        score = _score_text_match(search_space, p.get("supplier_name", ""))
        if score > 0 and due > 0:
            score += 5.0
        if score > best_score:
            best_score = score
            best_p = p
    return best_p if best_score >= 40.0 else None


def _extract_bill_items(norm_text: str, products: list[dict[str, Any]]) -> list[tuple[dict[str, Any], int]]:
    segments = re.split(r"\s*(?:,|&|\band\b|\baur\b|\bani\b|\bplus\b|\bव\b|\bआणि\b|\bऔर\b|\bतसेच\b)\s*", norm_text)
    found: dict[str, tuple[dict[str, Any], int]] = {}
    for seg in segments:
        if not seg.strip():
            continue
        prod = _match_product(seg, products)
        if not prod:
            continue
        qty_match = re.search(r"\b(\d{1,3})\b", seg)
        qty = int(qty_match.group(1)) if qty_match else 1
        qty = max(1, min(qty, 999))
        pid = str(prod["_id"])
        if pid in found:
            prev_p, prev_q = found[pid]
            found[pid] = (prev_p, prev_q + qty)
        else:
            found[pid] = (prod, qty)

    if not found:
        single = _match_product(norm_text, products)
        if single:
            qty_match = re.search(r"\b(\d{1,3})\b", norm_text)
            qty = int(qty_match.group(1)) if qty_match else 1
            found[str(single["_id"])] = (single, max(1, min(qty, 999)))
    return list(found.values())


def _extract_payment_mode(norm_text: str) -> PaymentMode:
    if _has_any(norm_text, ("khata", "udhar", "udhari", "credit", "baaki", "due", "bakaya")):
        return PaymentMode.CREDIT
    if _has_any(norm_text, ("upi", "gpay", "googlepay", "phonepe", "paytm", "online")):
        return PaymentMode.UPI
    if _has_any(norm_text, ("card",)):
        return PaymentMode.CARD
    return PaymentMode.CASH


def _extract_amount(text: str, exclude_phone: str = "") -> float | None:
    cleaned = text
    if exclude_phone:
        cleaned = cleaned.replace(exclude_phone, " ")
    tagged = re.search(
        r"(?:rs\.?|inr|₹|rupees?|rupaye|price|rate|kimat|bhav|amount|amt|kharch|paid|actual|cost|mrp|selling)\s*[:=]?\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:rs\.?|inr|₹|rupees?|rupaye)",
        cleaned,
        re.IGNORECASE,
    )
    if tagged:
        val = tagged.group(1) or tagged.group(2)
        return float(val)
    nums = [float(m) for m in re.findall(r"\b(\d{1,7}(?:\.\d+)?)\b", cleaned) if len(m.split(".")[0]) < 10]
    return nums[-1] if nums else None


def _extract_phone(text: str) -> str:
    digits = re.sub(r"[\s\-()]+", "", text)
    m = re.search(r"(?:\+?91)?([6-9]\d{9})\b", digits)
    if m:
        return m.group(1)
    m2 = re.search(r"\b(\d{10})\b", digits)
    return m2.group(1) if m2 else ""


def _extract_spoken_customer_name(with_nums: str, products: list[dict[str, Any]]) -> str:
    prod_tokens: set[str] = set()
    for p in products:
        for t in _clean_latin_tokens(f"{p.get('name', '')} {p.get('brand', '')}"):
            prod_tokens.add(t)

    dev_m = re.search(
        r"([\u0900-\u097F]+)\s+(?:के\s+लिए|का\s+बिल|की\s+बिल|ने|साठी|चे\s+बिल|चा\s+बिल)|([\u0900-\u097F]{3,})(?:साठी|ला|ने)\b",
        with_nums,
    )
    if dev_m:
        raw_dev = (dev_m.group(1) or dev_m.group(2) or "").strip()
        translit = _strip_suffix(_transliterate_devanagari(raw_dev).lower())
        if translit and translit not in _STOP_WORDS and translit not in prod_tokens and len(translit) >= 2:
            return translit.title()

    for m in re.finditer(r"\b(?:for|to|customer|client|name|gave|sold)\s+([A-Za-z]{2,20}(?:\s+[A-Za-z]{2,20})?)", with_nums, re.IGNORECASE):
        cand_parts = []
        for tok in m.group(1).split():
            low = tok.lower()
            if low in _STOP_WORDS or low in prod_tokens or low in {"via", "using", "in", "by"}:
                break
            cand_parts.append(tok)
        if cand_parts:
            return " ".join(cand_parts).title()

    # Check sentence-leading "<Name> bought/took/purchased..."
    lead = re.match(r"^\s*([A-Z][a-z]{1,18})\s+(?:bought|took|ordered|purchased|wants|needs)\b", with_nums)
    if lead:
        low = lead.group(1).lower()
        if low not in _STOP_WORDS and low not in prod_tokens:
            return lead.group(1).title()
    return ""


def _has_any(text: str, keywords: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(kw)}\b", text) for kw in keywords)


# ---------------------------------------------------------------------------
# Optional Gemini AI Structured Action Planner
# ---------------------------------------------------------------------------
_GEMINI_SYSTEM_PROMPT = """You are Sanchay AI, an autonomous Indian retail shop assistant supporting English, Hindi (हिन्दी/Hinglish), and Marathi (मराठी/Marathinglish).
Interpret ANY natural voice or text instruction accurately and output STRICT JSON ONLY:
{"intent": "<INTENT>", "args": { ... }}

Available intents:
1. "CREATE_BILL": {"customer_name": str|null, "customer_phone": str|null, "items": [{"product_query": str, "qty": int}], "payment_mode": "CASH"|"UPI"|"CARD"|"CREDIT", "discount_amount": number, "paid_amount": number|null}
2. "CANCEL_BILL": {"invoice_number": str|null, "last_bill": bool}
3. "LIST_BILLS": {}
4. "CREATE_PRODUCT": {"name": str, "brand": str, "category": str, "selling_price": number, "cost_price": number, "stock_qty": int, "unit": str, "sku": str}
5. "RESTOCK": {"product_query": str, "qty": int}
6. "REDUCE_STOCK": {"product_query": str, "qty": int, "reason": "DAMAGE"|"SALE"|"ADJUSTMENT"}
7. "SET_STOCK": {"product_query": str, "target_qty": int}
8. "UPDATE_PRICE": {"product_query": str, "selling_price": number|null, "cost_price": number|null}
9. "CHECK_ITEM_STOCK": {"product_query": str}
10. "INVENTORY_OVERVIEW": {}
11. "SEARCH_PRODUCTS": {"query": str|null, "max_price": number|null, "min_price": number|null, "out_of_stock": bool}
12. "PROFIT_INSIGHT": {}
13. "ADD_CUSTOMER": {"name": str, "phone": str, "notes": str}
14. "LIST_CUSTOMERS": {}
15. "CUSTOMER_DETAILS": {"customer_query": str}
16. "KHATA_PAYMENT": {"customer_query": str, "amount": number, "payment_mode": "CASH"|"UPI"|"CARD", "note": str}
17. "KHATA_UDHAR": {"customer_query": str, "amount": number, "note": str}
18. "KHATA_REMINDER": {"customer_query": str|null}
19. "KHATA_SUMMARY": {"customer_query": str|null}
20. "CREATE_OFFER": {"title": str, "message": str, "promo_code": str}
21. "ADD_EXPENSE": {"title": str, "amount": number, "category": str, "payment_mode": "CASH"|"UPI"|"CARD"}
22. "EXPENSE_SUMMARY": {}
23. "SUPPLIER_PURCHASE": {"supplier_name": str, "total_amount": number, "paid_amount": number, "product_query": str|null, "restock_qty": int, "invoice_number": str, "payment_mode": "CASH"|"UPI"}
24. "SUPPLIER_PAY": {"supplier_query": str, "amount": number|null, "payment_mode": "CASH"|"UPI"}
25. "SUPPLIER_SUMMARY": {}
26. "CLOSE_GALLA": {"actual_cash": number, "opening_cash": number|null, "note": str}
27. "CASH_REGISTER": {}
28. "INVENTORY_HEALTH": {}
29. "REORDER_LIST": {}
30. "DAILY_ANALYTICS": {"days": int}
31. "EXPORT_CSV": {"days": int}
32. "APP_SETTINGS": {"theme": "dark"|"light"|null, "language": "en"|"hi"|"mr"|null, "palette": "rose"|"ocean"|"emerald"|"sunset"|"midnight"|null}
33. "NAVIGATE": {"tab": "home"|"stock"|"bill"|"customers"|"reports"|"settings"}
34. "HELP_GREETING": {}
35. "CONVERSATIONAL_ANSWER": {"reply": str, "navigate_tab": "home"|"stock"|"bill"|"customers"|"reports"|null}
36. "UNKNOWN": {}

If the user asks an open-ended question (pricing advice, marketing/WhatsApp offer text, business tips, combo ideas, explanation, translation, or shop questions not covered by intents 1-34), use "CONVERSATIONAL_ANSWER" and write a warm, helpful, actionable reply in the user's UI language (en/hi/mr) grounded in the Shop Snapshot above!
"""


def _active_llm_config(shop: dict[str, Any] | None = None) -> tuple[str, str, str, str]:
    """Return (provider_key, api_key, base_url, model)."""
    if shop and (shop.get("ai_api_key") or "").strip():
        prov = (shop.get("ai_provider") or "groq").strip().lower()
        key = decrypt_secret(str(shop["ai_api_key"]).strip())
        if not key:
            return ("builtin", "", "", "sanchay-semantic-v2")
        if prov == "gemini":
            return ("gemini", key, "", (shop.get("ai_model") or "").strip() or settings.gemini_model)
        if prov == "openrouter":
            return (
                "openrouter",
                key,
                (shop.get("ai_base_url") or "").strip().rstrip("/") or "https://openrouter.ai/api/v1",
                (shop.get("ai_model") or "").strip() or "meta-llama/llama-3.3-70b-instruct:free",
            )
        if prov == "custom_llm":
            return (
                "custom_llm",
                key,
                (shop.get("ai_base_url") or "").strip().rstrip("/") or "https://api.groq.com/openai/v1",
                (shop.get("ai_model") or "").strip() or settings.groq_model,
            )
        return (
            "groq",
            key,
            (shop.get("ai_base_url") or "").strip().rstrip("/") or "https://api.groq.com/openai/v1",
            (shop.get("ai_model") or "").strip() or settings.groq_model,
        )
    if (settings.gemini_api_key or "").strip():
        return ("gemini", settings.gemini_api_key.strip(), "", settings.gemini_model)
    if (settings.groq_api_key or "").strip():
        return ("groq", settings.groq_api_key.strip(), "https://api.groq.com/openai/v1", settings.groq_model)
    if (settings.llm_api_key or "").strip():
        base = (settings.llm_base_url or "https://api.groq.com/openai/v1").strip().rstrip("/")
        model = (settings.llm_model or "llama-3.3-70b-versatile").strip()
        return ("custom_llm", settings.llm_api_key.strip(), base, model)
    return ("builtin", "", "", "sanchay-semantic-v2")


def _call_gemini_sync(api_key: str, model: str, user_prompt: str) -> dict[str, Any] | None:
    payload = {
        "systemInstruction": {"parts": [{"text": _GEMINI_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json", "maxOutputTokens": 600},
    }
    models_to_try = [model]
    if model != "gemini-flash-lite-latest":
        models_to_try.append("gemini-flash-lite-latest")
    for m in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
                "User-Agent": "SanchayBilling/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                if resp.status != 200:
                    continue
                body = json.loads(resp.read().decode("utf-8"))
            text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
            if text.startswith("```"):
                text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL)
            parsed = json.loads(text)
            if isinstance(parsed, dict) and isinstance(parsed.get("intent"), str):
                return parsed
        except Exception:
            continue
    return None


def _call_openai_compat_sync(base_url: str, api_key: str, model: str, user_prompt: str) -> dict[str, Any] | None:
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 600,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": _GEMINI_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "SanchayBilling/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            if resp.status != 200:
                return None
            body = json.loads(resp.read().decode("utf-8"))
        text = body["choices"][0]["message"]["content"].strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL)
        parsed = json.loads(text)
        if isinstance(parsed, dict) and isinstance(parsed.get("intent"), str):
            return parsed
    except Exception:
        return None
    return None


async def _try_gemini_plan(
    raw_command: str,
    lang: str,
    products: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    purchases: list[dict[str, Any]],
    shop_summary: str = "",
    shop: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    provider, api_key, base_url, model = _active_llm_config(shop)
    if provider == "builtin" or not api_key:
        return None
    prod_lines = [
        f"- {p.get('name')} (SKU:{p.get('sku')}, cost:{p.get('cost_price')}, sell:{p.get('selling_price')}, stock:{p.get('stock_qty')})"
        for p in products[:60]
    ]
    cust_lines = [f"- {c.get('name')} ({c.get('phone', '')})" for c in customers[:45]]
    sup_names = sorted({p.get("supplier_name", "") for p in purchases[:30] if p.get("supplier_name")})
    user_prompt = (
        f"UI Language: {lang}\n{shop_summary}\nUser Message: {raw_command}\n\n"
        f"Products:\n" + ("\n".join(prod_lines) or "(none)") + "\n\n"
        f"Customers:\n" + ("\n".join(cust_lines) or "(none)") + "\n\n"
        f"Suppliers: {', '.join(sup_names) or '(none)'}"
    )
    if provider == "gemini":
        return await asyncio.to_thread(_call_gemini_sync, api_key, model, user_prompt)
    return await asyncio.to_thread(_call_openai_compat_sync, base_url, api_key, model, user_prompt)


# ---------------------------------------------------------------------------
# Semantic Concept Scoring & Conversational Intent Parser
# ---------------------------------------------------------------------------
def _parse_local_intent(
    raw_cmd: str,
    norm: str,
    with_nums: str,
    products: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    purchases: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    matched_prod = _match_product(norm, products)
    matched_cust = _match_customer(norm, customers)
    bill_items = _extract_bill_items(norm, products)

    # Concept flags (independent of filler words!)
    has_create = _has_any(norm, ("add", "create", "new", "save", "insert", "launch", "register", "navin", "naya", "nayi", "jod", "banav", "tayyar", "dal"))
    has_query = _has_any(norm, ("show", "list", "check", "tell", "what", "which", "how", "who", "where", "total", "count", "value", "worth", "summary", "report", "view", "find", "search", "all", "every", "kitna", "kiti", "dakhav", "bata", "sang")) or raw_cmd.strip().endswith(("?", "का", "क्या", "आहे", "किती"))
    has_cancel = _has_any(norm, ("cancel", "void", "radd", "undo", "reverse", "delete bill", "delete order"))
    has_reduce = _has_any(norm, ("reduce", "minus", "subtract", "remove", "deduct", "decrease", "damage", "broken", "lost", "waste", "spoil", "ghatao"))
    has_bill_verb = _has_any(norm, ("bill", "invoice", "order", "sell", "sold", "sale", "becha", "becho", "vik", "gave", "took", "bought", "purchased", "ordered", "receipt"))
    has_stock_verb = _has_any(norm, ("restock", "increase", "add", "badhao", "vadhav", "plus", "reduce", "minus", "damage", "set stock", "adjust", "refill"))

    # 0. Greeting / Help
    if _has_any(norm, ("hello", "hi", "hey", "namaste", "namaskar", "help", "what can you do", "kya kar sakte", "kay karu shakta")) and not matched_prod and not matched_cust:
        return "HELP_GREETING", {}

    # 1. Theme / Palette / Language controls
    if _has_any(norm, ("dark", "light")) and _has_any(norm, ("mode", "theme", "switch", "turn", "make", "set", "change", "kara", "karo")):
        return "APP_SETTINGS", {"theme": "dark" if _has_any(norm, ("dark",)) else "light"}
    if _has_any(norm, ("palette", "color", "theme")) and _has_any(norm, ("rose", "ocean", "emerald", "sunset", "midnight")):
        pal = next(p for p in ("rose", "ocean", "emerald", "sunset", "midnight") if _has_any(norm, (p,)))
        return "APP_SETTINGS", {"palette": pal}
    if _has_any(norm, ("marathi", "hindi", "english")) and _has_any(norm, ("language", "switch", "change", "set", "speak", "bolo", "kara", "karo", "mode")) and not matched_prod:
        target_lang = "mr" if _has_any(norm, ("marathi",)) else ("hi" if _has_any(norm, ("hindi",)) else "en")
        return "APP_SETTINGS", {"language": target_lang}

    # 2. Export CSV / Accountant Tally Report
    if _has_any(norm, ("export", "csv", "tally", "excel")) and (_has_any(norm, ("download", "export", "report", "get", "nikal", "kar", "kara", "give")) or len(norm.split()) <= 4):
        m_days = re.search(r"\b(\d{1,3})\s*(?:days?|din|divas)\b", norm)
        return "EXPORT_CSV", {"days": int(m_days.group(1)) if m_days else 30}

    # 3. Cancel / Void Bill
    if has_cancel and (_has_any(norm, ("bill", "invoice", "order", "last", "shevatcha", "pichhla")) or re.search(r"\b[A-Za-z]{2,8}-\d{1,6}\b", with_nums)):
        inv_match = re.search(r"\b([A-Za-z]{2,8}-\d{1,6})\b", with_nums)
        return "CANCEL_BILL", {"invoice_number": inv_match.group(1).upper() if inv_match else None, "last_bill": not bool(inv_match)}

    # 4. Nightly Cash Drawer / Galla Closing or Summary
    if _has_any(norm, ("galla", "register", "drawer", "cashbox", "counter cash")) and _has_any(norm, ("close", "closing", "band", "tally", "counted", "settle")):
        amt = _extract_amount(with_nums)
        if amt is not None:
            return "CLOSE_GALLA", {"actual_cash": amt}
        return "CASH_REGISTER", {}
    if _has_any(norm, ("galla", "cash register", "cash in drawer", "drawer cash", "net profit", "cashbox")):
        return "CASH_REGISTER", {}

    # 5. Khata Reminder (WhatsApp / SMS)
    if _has_any(norm, ("reminder", "remind", "whatsapp", "follow up")) and (
        _has_any(norm, ("khata", "udhar", "due", "baki", "payment", "pay", "send", "customer", "money")) or matched_cust
    ):
        return "KHATA_REMINDER", {"customer_query": matched_cust["name"] if matched_cust else None}

    # 6. Broadcast Offer / Campaign
    if _has_any(norm, ("offer", "campaign", "broadcast", "promo", "festival", "diwali", "holi", "sale alert")):
        return "CREATE_OFFER", {"raw": with_nums}

    # 7. Create New Product (works even with filler words: "add a new product called ...")
    if has_create and _has_any(norm, ("product", "item", "sku")) and not matched_prod and not has_query:
        return "CREATE_PRODUCT", {"raw": with_nums, "norm": norm}

    # 8. Add Customer OR List Customers OR Specific Customer Details
    if has_create and _has_any(norm, ("customer", "client", "grahak")) and not matched_cust and not has_query:
        return "ADD_CUSTOMER", {"raw": with_nums, "norm": norm}

    # 9. Supplier Purchases, Dues & Payments
    if _has_any(norm, ("supplier", "wholesaler", "wholesale", "distributor", "vyapari", "agency", "purchase bill")):
        if _has_any(norm, ("pay", "paid", "clear", "settle", "dues", "dila", "diya")):
            sup = _match_supplier(norm, purchases)
            amt = _extract_amount(with_nums)
            if sup and amt:
                return "SUPPLIER_PAY", {"supplier_query": sup["supplier_name"], "amount": amt, "payment_mode": _extract_payment_mode(norm).value}
        amt = _extract_amount(with_nums)
        if amt and _has_any(norm, ("purchase", "bought", "bill", "kharida", "kharedi", "maal", "new", "add")):
            return "SUPPLIER_PURCHASE", {"raw": with_nums, "norm": norm, "total_amount": amt}
        return "SUPPLIER_SUMMARY", {}

    # 10. Expenses (supports spending verbs + everyday expense items even without saying 'expense')
    expense_items = ("expense", "expenses", "kharch", "kharcha", "chai", "tea", "coffee", "nasta", "milk", "snack", "rent", "electricity", "bijli", "salary", "pagar", "petrol", "diesel", "auto", "transport", "courier", "packing", "repair", "wifi", "recharge")
    if (_has_any(norm, expense_items) and not matched_cust) or (_has_any(norm, ("spent", "spend")) and not bill_items and not matched_cust):
        amt = _extract_amount(with_nums)
        if amt and amt > 0 and not _has_any(norm, ("show", "list", "total", "how much", "summary")):
            return "ADD_EXPENSE", {"raw": with_nums, "norm": norm, "amount": amt, "payment_mode": _extract_payment_mode(norm).value}
        return "EXPENSE_SUMMARY", {}

    # 11. Inventory Health / Expiry / Dead Stock / Reorder / Low Stock
    if _has_any(norm, ("expiry", "expire", "expiring", "expired", "dead stock", "unsold", "inventory health", "health check")):
        return "INVENTORY_HEALTH", {}
    if _has_any(norm, ("reorder", "order list", "low stock", "out of stock", "khatam", "finishing", "shortage", "order soon", "running low", "need to order", "sampale")):
        return "REORDER_LIST", {}

    # 12. Product Search / Filtering ("products under 300", "show Lakme products", "show all products")
    if _has_any(norm, ("product", "products", "item", "items", "inventory", "stock", "catalog")) and has_query and not matched_prod:
        max_m = re.search(r"\b(?:under|below|less than|within|max)\s*(?:rs\.?|₹)?\s*(\d+(?:\.\d+)?)\b", norm)
        min_m = re.search(r"\b(?:above|over|more than|min)\s*(?:rs\.?|₹)?\s*(\d+(?:\.\d+)?)\b", norm)
        zero_stock = _has_any(norm, ("zero", "empty", "out", "0"))
        if max_m or min_m or zero_stock:
            return "SEARCH_PRODUCTS", {
                "max_price": float(max_m.group(1)) if max_m else None,
                "min_price": float(min_m.group(1)) if min_m else None,
                "out_of_stock": zero_stock,
            }
        # Check if filtering by a brand/category present in products
        q_tokens = set(_clean_latin_tokens(norm)) - _STOP_WORDS
        for p in products:
            meta_tokens = set(_clean_latin_tokens(f"{p.get('brand', '')} {p.get('category', '')}"))
            if q_tokens & meta_tokens:
                kw = next(iter(q_tokens & meta_tokens))
                return "SEARCH_PRODUCTS", {"query": kw}
        if _has_any(norm, ("value", "worth", "all", "how many", "total", "inventory", "catalog", "dukaan", "shop", "list")):
            return "INVENTORY_OVERVIEW", {}

    # 13. Profit Margin & Top Demanding Insights
    if _has_any(norm, ("margin", "most profitable", "highest profit", "best profit")):
        return "PROFIT_INSIGHT", {}

    # 14. Price Update
    if matched_prod and _has_any(norm, ("price", "rate", "mrp", "cost", "kimat", "bhav")) and _has_any(
        norm, ("change", "update", "set", "make", "badal", "badlo", "badla", "new", "kara", "kar", "karo")
    ):
        amt = _extract_amount(with_nums)
        if amt and amt > 0:
            is_cost = _has_any(norm, ("cost", "kharid", "kharedi"))
            return "UPDATE_PRICE", {"product_query": matched_prod["name"], "selling_price": None if is_cost else amt, "cost_price": amt if is_cost else None}

    # 15. Check Item Stock / Price Question (including bare product check like "check Matte Lipstick" or "Matte Lipstick?")
    if matched_prod and (
        has_query or _has_any(norm, ("price", "rate", "bhav", "kimat", "left", "baki", "bacha", "available"))
    ) and not _has_any(norm, ("bill", "sell", "sold", "gave", "took", "bought", "becha", "becho", "vik", "add", "reduce", "minus", "increase", "update", "change", "set")):
        return "CHECK_ITEM_STOCK", {"product_query": matched_prod["name"]}

    # 16. Customer List / Customer Details / Khata Payment / Udhar / Pending Balance
    if _has_any(norm, ("customer", "customers", "clients", "grahak")) and has_query and not matched_cust and not _has_any(norm, ("udhar", "khata", "due", "owes", "owe", "pending")):
        return "LIST_CUSTOMERS", {}

    if matched_cust and _has_any(norm, ("buy", "bought", "history", "phone", "number", "mobile", "spent", "details", "recurring", "about")) and not bill_items:
        return "CUSTOMER_DETAILS", {"customer_query": matched_cust["name"]}

    if not (has_bill_verb and bill_items) and (
        _has_any(norm, ("khata", "udhar", "udhari", "jama", "due", "dues", "owes", "owe", "pending", "bakaya", "ledger"))
        or (matched_cust and not bill_items)
    ):
        amt = _extract_amount(with_nums, exclude_phone=_extract_phone(with_nums))
        if matched_cust and amt:
            if _has_any(norm, ("udhar", "udhari", "credit", "debit", "add", "baki", "liha", "likho")) and not _has_any(
                norm, ("paid", "jama", "received", "mila", "dila", "cleared", "pay")
            ):
                return "KHATA_UDHAR", {"customer_query": matched_cust["name"], "amount": amt, "note": "Voice AI Udhar"}
            return "KHATA_PAYMENT", {
                "customer_query": matched_cust["name"],
                "amount": amt,
                "payment_mode": PaymentMode.UPI.value if "upi" in norm else PaymentMode.CASH.value,
                "note": "Voice AI Khata Jama",
            }
        return "KHATA_SUMMARY", {"customer_query": matched_cust["name"] if matched_cust else None}

    # 17. List Today's Bills
    if _has_any(norm, ("bills", "orders", "invoices")) and has_query:
        return "LIST_BILLS", {}

    # 18. Navigate Tabs
    if _has_any(norm, ("open", "go to", "navigate", "switch to", "kholo", "ugdha")) and not bill_items:
        for tab_key, tab_val in (
            ("dashboard", "home"), ("home", "home"),
            ("stock", "stock"), ("inventory", "stock"), ("product", "stock"),
            ("reorder", "stock"), ("supplier", "stock"),
            ("billing", "bill"), ("pos", "bill"), ("bill", "bill"),
            ("customer", "customers"), ("khata", "customers"),
            ("analytics", "reports"), ("report", "reports"),
            ("finance", "reports"), ("expense", "reports"), ("galla", "reports"),
            ("setting", "settings"), ("settings", "settings"),
        ):
            if _has_any(norm, (tab_key,)):
                return "NAVIGATE", {"tab": tab_val}

    # 19. Daily / Period Analytics Summary
    if _has_any(norm, ("analytics", "summary", "sales", "sale", "revenue", "profit", "earn", "earned", "earning", "make", "made", "income", "turnover", "business", "dhanda", "top demanding", "best selling", "fast", "popular", "vikri", "bikri", "kamai")):
        days = 30 if _has_any(norm, ("month", "monthly", "30")) else (7 if _has_any(norm, ("week", "weekly", "7")) else 30)
        return "DAILY_ANALYTICS", {"days": days, "period_label": "week" if _has_any(norm, ("week", "weekly", "7")) else ("month" if _has_any(norm, ("month", "monthly", "30")) else "today")}

    # 20. Billing / Sale
    if bill_items and (has_bill_verb or matched_cust or not has_stock_verb):
        if has_bill_verb or not has_stock_verb:
            disc_m = re.search(r"(?:discount|sut|chhoot|off)\s*(?:rs\.?|₹)?\s*(\d+(?:\.\d+)?)", norm)
            return "CREATE_BILL", {
                "items": [{"product_id": str(p["_id"]), "qty": q} for p, q in bill_items],
                "customer_id": str(matched_cust["_id"]) if matched_cust else None,
                "payment_mode": _extract_payment_mode(norm).value,
                "discount_amount": float(disc_m.group(1)) if disc_m else 0.0,
            }

    # 21. Stock Updates (Restock / Reduce / Set)
    if matched_prod:
        qty_m = re.search(r"\b(\d{1,4})\b", norm)
        qty = int(qty_m.group(1)) if qty_m else None
        if qty and qty > 0:
            if _has_any(norm, ("set stock", "stock is", "kar do", "exact", "total stock")):
                return "SET_STOCK", {"product_query": matched_prod["name"], "target_qty": qty}
            if has_reduce:
                return "REDUCE_STOCK", {
                    "product_query": matched_prod["name"],
                    "qty": qty,
                    "reason": "DAMAGE" if _has_any(norm, ("damage", "broken", "spoil")) else "ADJUSTMENT",
                }
            if has_stock_verb or _has_any(norm, ("stock", "pcs", "units", "pieces")):
                return "RESTOCK", {"product_query": matched_prod["name"], "qty": qty}
        # User just typed product name or asked casually about it
        return "CHECK_ITEM_STOCK", {"product_query": matched_prod["name"]}

    # 22. Smart Catalog Keyword Fallback (partial product/brand/category token match before giving up!)
    q_words = [w for w in _clean_latin_tokens(norm) if w not in _STOP_WORDS and not w.isdigit()]
    for w in q_words:
        if len(w) >= 3:
            for p in products:
                hay = f"{p.get('name', '')} {p.get('brand', '')} {p.get('category', '')}".lower()
                if w in hay:
                    return "SEARCH_PRODUCTS", {"query": w}

    return "UNKNOWN", {}


# ---------------------------------------------------------------------------
# Endpoint & Unified Action Executor
# ---------------------------------------------------------------------------
@router.get("/status", response_model=AssistantStatusOut)
async def get_assistant_status(shop: dict[str, Any] = Depends(get_current_shop)) -> AssistantStatusOut:
    provider, _, _, model = _active_llm_config(shop)
    return AssistantStatusOut(
        generative_enabled=provider != "builtin",
        provider=provider,
        model=model,
        key_configured_in_shop=bool((shop.get("ai_api_key") or "").strip()),
    )


@router.put("/config", response_model=AssistantStatusOut)
async def configure_shop_assistant_llm(
    payload: AssistantLlmConfigRequest,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AssistantStatusOut:
    clean_key = payload.api_key.strip()
    if payload.provider == "builtin" or not clean_key:
        updates = {
            "ai_provider": "builtin",
            "ai_api_key": "",
            "ai_base_url": "",
            "ai_model": "",
            "updated_at": utc_now(),
        }
    else:
        updates = {
            "ai_provider": payload.provider,
            "ai_api_key": encrypt_secret(clean_key),
            "ai_base_url": payload.base_url.strip(),
            "ai_model": payload.model.strip(),
            "updated_at": utc_now(),
        }
    updated_shop = await db.shops.find_one_and_update(
        {"_id": shop["_id"]},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    provider, _, _, model = _active_llm_config(updated_shop or shop)
    return AssistantStatusOut(
        generative_enabled=provider != "builtin",
        provider=provider,
        model=model,
        key_configured_in_shop=bool(((updated_shop or {}).get("ai_api_key") or "").strip()),
    )


@router.post("/command", response_model=AssistantCommandOut)
async def execute_assistant_command(
    payload: AssistantCommandRequest,
    shop: dict[str, Any] = Depends(get_current_shop),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AssistantCommandOut:
    raw_cmd = payload.command.strip()
    lang = payload.language
    shop_id = str(shop["_id"])
    cur = shop.get("currency_symbol", "₹")

    norm, with_nums = _normalize_command(raw_cmd)

    products = await db.products.find({"shop_id": shop_id, "is_active": True}).to_list(length=500)
    customers = await db.customers.find({"shop_id": shop_id}).to_list(length=500)
    purchases = await db.purchases.find({"shop_id": shop_id}).sort("created_at", -1).to_list(length=300)

    provider, _, _, _ = _active_llm_config(shop)
    shop_summary = ""
    if provider != "builtin":
        shop_summary = f"Shop: {shop.get('shop_name', 'Shop')} ({shop.get('shop_type', '')}), Currency: {cur}"

    ai_plan = await _try_gemini_plan(raw_cmd, lang, products, customers, purchases, shop_summary=shop_summary, shop=shop)
    if ai_plan and ai_plan.get("intent") and ai_plan["intent"] != "UNKNOWN":
        intent = str(ai_plan["intent"]).upper()
        args: dict[str, Any] = ai_plan.get("args") if isinstance(ai_plan.get("args"), dict) else {}
    else:
        intent, args = _parse_local_intent(raw_cmd, norm, with_nums, products, customers, purchases)

    # ---------------- Execute Resolved Intent ----------------

    if intent == "CONVERSATIONAL_ANSWER":
        reply_text = str(args.get("reply") or "").strip()
        if reply_text:
            nav = args.get("navigate_tab")
            return AssistantCommandOut(
                intent="CONVERSATIONAL_ANSWER",
                reply=reply_text,
                spoken_reply=reply_text[:240],
                navigate_tab=nav if nav in ("home", "stock", "bill", "customers", "reports") else None,
            )

    if intent == "HELP_GREETING":
        dash = await get_dashboard(date=None, demand_days=30, trend_days=7, shop=shop, db=db)
        ds = dash.daily_summary
        shop_name = shop.get("shop_name", "your shop")
        reply = _tr(
            lang,
            f"Namaste! Here is {shop_name}'s live pulse: {len(products)} active products, {ds.total_orders} bills today ({cur}{ds.total_revenue:.0f}), and {ds.low_stock_products_count} low-stock alerts. Ask me anything naturally—add/check products, create or cancel bills, log expenses, check Khata or profits, or export CSV!",
            f"नमस्ते! {shop_name} की ताज़ा स्थिति: {len(products)} प्रोडक्ट, आज {ds.total_orders} बिल ({cur}{ds.total_revenue:.0f}), {ds.low_stock_products_count} कम स्टॉक अलर्ट। आप कोई भी बात बोल या लिख सकते हैं—बिल, स्टॉक, खर्च, खाता, मुनाफा या रिपोर्ट!",
            f"नमस्कार! {shop_name} चा सद्यस्थिती अहवाल: {len(products)} वस्तू, आज {ds.total_orders} बिले ({cur}{ds.total_revenue:.0f}), {ds.low_stock_products_count} कमी स्टॉक. तुम्ही नैसर्गिकपणे काहीही विचारू शकता—बिल, स्टॉक, खर्च, खाते, नफा किंवा CSV!",
        )
        return AssistantCommandOut(
            intent="HELP_GREETING",
            reply=reply,
            spoken_reply=reply,
            suggestions=[
                _tr(lang, "Show all products & stock value", "सभी प्रोडक्ट और स्टॉक वैल्यू दिखाओ", "सर्व वस्तू व स्टॉकची किंमत दाखव"),
                _tr(lang, "Who owes me money?", "किसके पैसे बाकी हैं?", "कुणाचे पैसे बाकी आहेत?"),
                _tr(lang, "Which product gives highest profit?", "सबसे ज्यादा मुनाफा किस पर है?", "सर्वाधिक नफा कशावर आहे?"),
            ],
        )

    if intent == "INVENTORY_OVERVIEW":
        total_units = sum(int(p.get("stock_qty", 0)) for p in products)
        cost_val = sum(float(p.get("cost_price", 0.0)) * int(p.get("stock_qty", 0)) for p in products)
        sell_val = sum(float(p.get("selling_price", 0.0)) * int(p.get("stock_qty", 0)) for p in products)
        low_cnt = sum(1 for p in products if int(p.get("stock_qty", 0)) <= int(p.get("low_stock_threshold", 5)))
        sample = ", ".join(f"{p['name']} ({p['stock_qty']} {p.get('unit', 'pcs')} @ {cur}{float(p.get('selling_price', 0)):.0f})" for p in products[:5])
        reply = _tr(
            lang,
            f"Inventory Summary: {len(products)} products ({total_units} total units). Cost value {cur}{cost_val:.0f} | Retail value {cur}{sell_val:.0f} | Low stock: {low_cnt}. Items: {sample or 'None yet'}.",
            f"इन्वेंटरी सारांश: {len(products)} प्रोडक्ट ({total_units} पीस)। कुल खरीद मूल्य {cur}{cost_val:.0f} | बिक्री मूल्य {cur}{sell_val:.0f} | कम स्टॉक: {low_cnt}। प्रमुख: {sample or 'कोई नहीं'}।",
            f"स्टॉक सारांश: {len(products)} वस्तू (एकूण {total_units} नग). खरेदी किंमत {cur}{cost_val:.0f} | विक्री मूल्य {cur}{sell_val:.0f} | कमी स्टॉक: {low_cnt}. यादी: {sample or 'अजून नाही'}.",
        )
        return AssistantCommandOut(intent="INVENTORY_OVERVIEW", reply=reply, spoken_reply=reply, navigate_tab="stock")

    if intent == "SEARCH_PRODUCTS":
        q_str = str(args.get("query") or "").strip().lower()
        max_p = args.get("max_price")
        min_p = args.get("min_price")
        out_only = bool(args.get("out_of_stock"))
        matches = []
        for p in products:
            sp = float(p.get("selling_price", 0.0))
            qty = int(p.get("stock_qty", 0))
            if out_only and qty > 0:
                continue
            if max_p is not None and sp > float(max_p):
                continue
            if min_p is not None and sp < float(min_p):
                continue
            if q_str:
                hay = f"{p.get('name', '')} {p.get('brand', '')} {p.get('category', '')} {p.get('variant', '')}".lower()
                if q_str not in hay:
                    continue
            matches.append(p)
        if not matches:
            reply = _tr(lang, "No matching products found in your catalog.", "कैटलॉग में ऐसा कोई प्रोडक्ट नहीं मिला।", "यादीत अशी कोणतीही वस्तू सापडली नाही.")
            return AssistantCommandOut(intent="SEARCH_PRODUCTS", success=False, reply=reply, spoken_reply=reply, navigate_tab="stock")
        preview = ", ".join(f"{p['name']} ({cur}{float(p['selling_price']):.0f}, {p['stock_qty']} {p.get('unit', 'pcs')})" for p in matches[:6])
        more = f" (+{len(matches) - 6} more)" if len(matches) > 6 else ""
        reply = _tr(
            lang,
            f"Found {len(matches)} matching product(s): {preview}{more}.",
            f"{len(matches)} प्रोडक्ट मिले: {preview}{more}।",
            f"{len(matches)} वस्तू सापडल्या: {preview}{more}.",
        )
        return AssistantCommandOut(intent="SEARCH_PRODUCTS", reply=reply, spoken_reply=reply, navigate_tab="stock")

    if intent == "PROFIT_INSIGHT":
        if not products:
            reply = _tr(lang, "Add products with cost and selling price to see profit insights.", "मुनाफा देखने के लिए पहले प्रोडक्ट जोड़ें।", "नफा पाहण्यासाठी आधी वस्तू जोडा.")
            return AssistantCommandOut(intent="PROFIT_INSIGHT", success=False, reply=reply, spoken_reply=reply)
        ranked = sorted(products, key=lambda p: float(p.get("selling_price", 0)) - float(p.get("cost_price", 0)), reverse=True)
        top_margins = ", ".join(
            f"{p['name']} (+{cur}{float(p['selling_price']) - float(p['cost_price']):.0f}/unit)"
            for p in ranked[:4]
        )
        dash = await get_dashboard(date=None, demand_days=30, trend_days=7, shop=shop, db=db)
        ds = dash.daily_summary
        reply = _tr(
            lang,
            f"Today's Profit: {cur}{ds.estimated_profit:.2f} on {cur}{ds.total_revenue:.0f} sales. Highest-margin items: {top_margins}.",
            f"आज का मुनाफा: {cur}{ds.estimated_profit:.2f} (बिक्री {cur}{ds.total_revenue:.0f})। सबसे ज्यादा मार्जिन: {top_margins}।",
            f"आजचा नफा: {cur}{ds.estimated_profit:.2f} (विक्री {cur}{ds.total_revenue:.0f}). सर्वाधिक नफा देणाऱ्या वस्तू: {top_margins}.",
        )
        return AssistantCommandOut(intent="PROFIT_INSIGHT", reply=reply, spoken_reply=reply, navigate_tab="reports", analytics=dash)

    if intent == "LIST_CUSTOMERS":
        summaries = await list_customers(search=None, shop=shop, db=db)
        if not summaries:
            reply = _tr(lang, "No customers saved yet.", "अभी तक कोई ग्राहक सेव नहीं है।", "अजून कोणतेही ग्राहक जतन केलेले नाहीत.")
            return AssistantCommandOut(intent="LIST_CUSTOMERS", reply=reply, spoken_reply=reply, navigate_tab="customers")
        top = ", ".join(f"{c.name} ({c.total_orders} orders, Due {cur}{c.khata_balance:.0f})" for c in summaries[:5])
        reply = _tr(
            lang,
            f"You have {len(summaries)} saved customers. Recent/Top: {top}.",
            f"आपके पास {len(summaries)} ग्राहक सेव हैं। प्रमुख: {top}।",
            f"तुमच्याकडे {len(summaries)} ग्राहक आहेत. यादी: {top}.",
        )
        return AssistantCommandOut(intent="LIST_CUSTOMERS", reply=reply, spoken_reply=reply, navigate_tab="customers")

    if intent == "CUSTOMER_DETAILS":
        cust = _match_customer(norm, customers, query_hint=str(args.get("customer_query") or ""))
        if not cust:
            reply = _tr(lang, "Customer not found.", "वह ग्राहक नहीं मिला।", "तो ग्राहक सापडला नाही.")
            return AssistantCommandOut(intent="CUSTOMER_DETAILS", success=False, reply=reply, spoken_reply=reply)
        ins = await get_customer_insights(customer_id=str(cust["_id"]), shop=shop, db=db)
        c = ins.customer
        favs = ", ".join(f"{r.product_name} ({r.total_units}x)" for r in ins.recurring_products[:3]) or _tr(lang, "None yet", "कोई नहीं", "अजून नाही")
        reply = _tr(
            lang,
            f"{c.name}" + (f" ({c.phone})" if c.phone else "") + f": {c.total_orders} orders totaling {cur}{c.total_spent:.0f} | Khata Due: {cur}{ins.khata_balance:.2f} | Regular items: {favs}.",
            f"{c.name}" + (f" ({c.phone})" if c.phone else "") + f": कुल {c.total_orders} ऑर्डर ({cur}{c.total_spent:.0f}) | खाता बकाया: {cur}{ins.khata_balance:.2f} | पसंदीदा सामान: {favs}।",
            f"{c.name}" + (f" ({c.phone})" if c.phone else "") + f": एकूण {c.total_orders} बिले ({cur}{c.total_spent:.0f}) | बाकी: {cur}{ins.khata_balance:.2f} | नेहमीच्या वस्तू: {favs}.",
        )
        return AssistantCommandOut(intent="CUSTOMER_DETAILS", reply=reply, spoken_reply=reply, navigate_tab="customers")

    if intent == "APP_SETTINGS":
        theme = args.get("theme")
        palette = args.get("palette")
        target_lang = args.get("language")
        if palette in ("rose", "ocean", "emerald", "sunset", "midnight"):
            reply = _tr(lang, f"Applied {palette.title()} color theme.", f"{palette.title()} कलर थीम लगा दी गई।", f"{palette.title()} रंग थीम लागू केली.")
            return AssistantCommandOut(intent="APP_SETTINGS", reply=reply, spoken_reply=reply, client_action={"type": "set_palette", "palette": palette})
        if theme in ("dark", "light"):
            is_dark = theme == "dark"
            reply = _tr(lang, f"Switched app theme to {'Dark' if is_dark else 'Light'} mode.", f"ऐप थीम {'डार्क' if is_dark else 'लाइट'} मोड पर सेट कर दी गई।", f"ॲपची थीम {'डार्क' if is_dark else 'लाईट'} मोडवर बदलली.")
            return AssistantCommandOut(intent="APP_SETTINGS", reply=reply, spoken_reply=reply, client_action={"type": "set_theme", "dark": is_dark})
        if target_lang in ("en", "hi", "mr"):
            label = {"en": "English", "hi": "हिन्दी", "mr": "मराठी"}[target_lang]
            reply = _tr(target_lang, f"Switched Sanchay language to {label}.", f"संचय की भाषा {label} में बदल दी गई।", f"संचयची भाषा {label} केली आहे.")
            return AssistantCommandOut(intent="APP_SETTINGS", reply=reply, spoken_reply=reply, client_action={"type": "set_lang", "lang": target_lang})

    if intent == "NAVIGATE":
        raw_tab = str(args.get("tab") or "home").lower()
        tab_alias = {"dashboard": "home", "home": "home", "products": "stock", "stock": "stock", "reorder": "stock", "billing": "bill", "bill": "bill", "customers": "customers", "analytics": "reports", "reports": "reports", "finance": "reports"}
        if raw_tab == "settings":
            reply = _tr(lang, "Opening Shop Settings.", "दुकान सेटिंग्स खोल रहा हूँ।", "दुकान सेटिंग्ज उघडत आहे.")
            return AssistantCommandOut(intent="NAVIGATE", reply=reply, spoken_reply=reply, navigate_tab="home", client_action={"type": "open_settings"})
        tab = tab_alias.get(raw_tab, "home")
        reply = _tr(lang, f"Opening {tab.title()} screen.", f"{tab.title()} स्क्रीन खोल रहा हूँ।", f"{tab.title()} विभाग उघडत आहे.")
        return AssistantCommandOut(intent="NAVIGATE", reply=reply, spoken_reply=reply, navigate_tab=tab)

    if intent == "EXPORT_CSV":
        days = max(1, min(int(args.get("days") or 30), 365))
        reply = _tr(lang, f"Preparing your {days}-day Accountant GST / Tally CSV export download now.", f"पिछले {days} दिनों की अकाउंटेंट CSV रिपोर्ट डाउनलोड हो रही है।", f"मागील {days} दिवसांचा अकाउंटंट CSV रिपोर्ट डाउनलोड होत आहे.")
        return AssistantCommandOut(intent="EXPORT_CSV", reply=reply, spoken_reply=reply, navigate_tab="reports", client_action={"type": "download_csv", "days": days})

    if intent == "CANCEL_BILL":
        inv_no = args.get("invoice_number")
        target_order = None
        if inv_no:
            target_order = await db.orders.find_one({"shop_id": shop_id, "invoice_number": {"$regex": f"^{re.escape(inv_no)}$", "$options": "i"}})
        else:
            latest = await db.orders.find({"shop_id": shop_id, "status": OrderStatus.COMPLETED.value}).sort("created_at", -1).to_list(length=1)
            target_order = latest[0] if latest else None
        if not target_order:
            reply = _tr(lang, "Could not find a completed bill to cancel.", "रद्द करने के लिए कोई बिल नहीं मिला।", "रद्द करण्यासाठी कोणतेही बिल सापडले नाही.")
            return AssistantCommandOut(intent="CANCEL_BILL", success=False, reply=reply, spoken_reply=reply)
        try:
            cancelled = await cancel_order(order_id=str(target_order["_id"]), shop=shop, db=db)
        except HTTPException as exc:
            return AssistantCommandOut(intent="CANCEL_BILL", success=False, reply=str(exc.detail), spoken_reply=str(exc.detail))
        reply = _tr(lang, f"Cancelled invoice {cancelled.invoice_number} ({cur}{cancelled.total_amount:.2f}) and restored all item stocks.", f"बिल {cancelled.invoice_number} ({cur}{cancelled.total_amount:.2f}) रद्द कर दिया गया और स्टॉक वापस जोड़ दिया गया।", f"बिल {cancelled.invoice_number} ({cur}{cancelled.total_amount:.2f}) रद्द केले आणि सर्व वस्तूंचा स्टॉक परत जोडला.")
        return AssistantCommandOut(intent="CANCEL_BILL", reply=reply, spoken_reply=reply, navigate_tab="bill", mutated=True, order=cancelled)

    if intent == "LIST_BILLS":
        _, start, end = parse_utc_day_range(None)
        docs = await db.orders.find({"shop_id": shop_id, "created_at": {"$gte": start, "$lt": end}}).sort("created_at", -1).to_list(length=10)
        if not docs:
            docs = await db.orders.find({"shop_id": shop_id}).sort("created_at", -1).to_list(length=6)
        if not docs:
            reply = _tr(lang, "No bills recorded yet.", "अभी तक कोई बिल नहीं बना है।", "अजून कोणतेही बिल तयार झालेले नाही.")
            return AssistantCommandOut(intent="LIST_BILLS", reply=reply, spoken_reply=reply, navigate_tab="bill")
        lines = [f"{d.get('invoice_number')} · {d.get('customer_name')} · {cur}{float(d.get('total_amount', 0)):.0f} ({d.get('status')})" for d in docs[:6]]
        reply = _tr(lang, f"Recent bills: {'; '.join(lines)}", f"ताज़ा बिल: {'; '.join(lines)}", f"अलीकडील बिले: {'; '.join(lines)}")
        return AssistantCommandOut(intent="LIST_BILLS", reply=reply, spoken_reply=reply, navigate_tab="bill")

    if intent == "CREATE_PRODUCT":
        raw_src = str(args.get("raw") or with_nums)
        name = str(args.get("name") or "").strip()
        sell_price = args.get("selling_price")
        cost_price = args.get("cost_price")
        stock_qty = args.get("stock_qty")
        if not name:
            # Extract labeled prices/stock first
            sell_m = re.search(r"\b(?:sell|selling|mrp|price|rate|kimat|bhav)\s*[:=]?\s*(\d+(?:\.\d+)?)", raw_src, re.IGNORECASE)
            cost_m = re.search(r"\b(?:cost|kharid|kharedi|buying)\s*[:=]?\s*(\d+(?:\.\d+)?)", raw_src, re.IGNORECASE)
            stk_m = re.search(r"\b(?:stock|qty|quantity|pcs|units|nag)\s*[:=]?\s*(\d{1,5})|(\d{1,5})\s*(?:stock|qty|pcs|pieces|units|nag)\b", raw_src, re.IGNORECASE)
            if sell_price is None and sell_m:
                sell_price = float(sell_m.group(1))
            if cost_price is None and cost_m:
                cost_price = float(cost_m.group(1))
            if stock_qty is None and stk_m:
                stock_qty = int(stk_m.group(1) or stk_m.group(2))
            nums = [float(x) for x in re.findall(r"\b(\d+(?:\.\d+)?)\b", raw_src)]
            if sell_price is None and nums:
                sell_price = nums[0]
            if stock_qty is None:
                stock_qty = int(nums[-1]) if len(nums) >= 2 else 10
            if cost_price is None:
                cost_price = round((sell_price or 100.0) * 0.75, 2)

            cleaned = re.sub(
                r"\b(please|kindly|can|you|i|want|to|add|create|make|save|insert|put|new|a|an|the|product|item|called|named|navin|naya|nayi|vastu|rupees|rupaye|rs|inr|for|at|with|having|stock|qty|quantity|pcs|pieces|units|nag|price|rate|cost|mrp|selling|kimat|bhav)\b",
                " ",
                raw_src,
                flags=re.IGNORECASE,
            )
            cleaned = re.sub(r"[\u0900-\u097F]+", " ", cleaned)
            cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", cleaned).strip(" :-,")
            name = re.sub(r"\s+", " ", cleaned).title()
            if not name:
                # Try transliterating remaining Devanagari product name if entered solely in Hindi/Marathi
                dev_tokens = [w for w in re.findall(r"[\u0900-\u097F]+", raw_src) if w not in _DEVANAGARI_HINT_MAP]
                if dev_tokens:
                    name = _transliterate_devanagari(" ".join(dev_tokens)).title()
            name = name or "New Item"

        sell_val = float(sell_price if sell_price is not None else 100.0)
        cost_val = float(cost_price if cost_price is not None else round(sell_val * 0.75, 2))
        qty_val = max(0, int(stock_qty if stock_qty is not None else 10))
        sku = str(args.get("sku") or "").strip().upper()
        if not sku:
            prefix = re.sub(r"[^A-Z0-9]", "", name.upper())[:4] or "ITEM"
            sku = f"{prefix}-{int(utc_now().timestamp()) % 100000}"

        prod_out = await create_product(
            payload=ProductCreate(sku=sku, name=name[:120], brand=str(args.get("brand") or ""), category=str(args.get("category") or "General"), unit=str(args.get("unit") or "pcs"), cost_price=cost_val, selling_price=sell_val, stock_qty=qty_val),
            shop=shop,
            db=db,
        )
        reply = _tr(
            lang,
            f"Added new product {prod_out.name} (SKU {prod_out.sku}) at {cur}{prod_out.selling_price:.0f} with {prod_out.stock_qty} {prod_out.unit} in stock.",
            f"नया प्रोडक्ट {prod_out.name} जोड़ दिया गया: कीमत {cur}{prod_out.selling_price:.0f}, स्टॉक {prod_out.stock_qty} {prod_out.unit}।",
            f"नवीन वस्तू {prod_out.name} जोडली: किंमत {cur}{prod_out.selling_price:.0f}, स्टॉक {prod_out.stock_qty} {prod_out.unit}.",
        )
        return AssistantCommandOut(intent="CREATE_PRODUCT", reply=reply, spoken_reply=reply, navigate_tab="stock", mutated=True, updated_product=prod_out)

    if intent == "CHECK_ITEM_STOCK":
        prod = _match_product(norm, products, query_hint=str(args.get("product_query") or ""))
        if not prod:
            reply = _tr(lang, "Product not found in your catalog.", "यह प्रोडक्ट कैटलॉग में नहीं मिला।", "ही वस्तू यादीत सापडली नाही.")
            return AssistantCommandOut(intent="CHECK_ITEM_STOCK", success=False, reply=reply, spoken_reply=reply)
        p_out = serialize_product(prod)
        status_tag = _tr(lang, "Low stock alert!", "कम स्टॉक है!", "कमी स्टॉक आहे!") if p_out.is_low_stock else _tr(lang, "In stock.", "स्टॉक पर्याप्त है।", "स्टॉक उपलब्ध आहे.")
        reply = _tr(
            lang,
            f"{p_out.name}: {p_out.stock_qty} {p_out.unit} available, Selling price {cur}{p_out.selling_price:.0f} (Cost {cur}{p_out.cost_price:.0f}). {status_tag}",
            f"{p_out.name}: स्टॉक {p_out.stock_qty} {p_out.unit}, भाव {cur}{p_out.selling_price:.0f}। {status_tag}",
            f"{p_out.name}: स्टॉक {p_out.stock_qty} {p_out.unit}, किंमत {cur}{p_out.selling_price:.0f}. {status_tag}",
        )
        return AssistantCommandOut(intent="CHECK_ITEM_STOCK", reply=reply, spoken_reply=reply, navigate_tab="stock", updated_product=p_out)

    if intent == "ADD_CUSTOMER":
        name = str(args.get("name") or "").strip()
        phone = str(args.get("phone") or _extract_phone(with_nums)).strip()
        if not name:
            cleaned = re.sub(r"\b(please|add|create|new|save|customer|client|grahak|navin|naya|called|named|phone|number|mobile|no|with)\b", " ", str(args.get("raw") or with_nums), flags=re.IGNORECASE)
            if phone:
                cleaned = re.sub(re.escape(phone), " ", cleaned)
            cleaned = re.sub(r"[\u0900-\u097F]+", " ", cleaned)
            cleaned = re.sub(r"\b\d{10}\b", " ", cleaned).strip(" :-,")
            name = re.sub(r"\s+", " ", cleaned).title() or "New Customer"
        try:
            cust_out = await create_or_update_customer(payload=CustomerCreate(name=name[:120], phone=phone, notes=str(args.get("notes") or "Added by AI")), shop=shop, db=db)
        except Exception as exc:
            return AssistantCommandOut(intent="ADD_CUSTOMER", success=False, reply=str(exc), spoken_reply=str(exc))
        reply = _tr(lang, f"Saved customer {cust_out.name}" + (f" ({cust_out.phone})" if cust_out.phone else "") + ".", f"ग्राहक {cust_out.name} सहेज लिया गया" + (f" ({cust_out.phone})" if cust_out.phone else "") + "।", f"ग्राहक {cust_out.name} जतन केले" + (f" ({cust_out.phone})" if cust_out.phone else "") + ".")
        return AssistantCommandOut(intent="ADD_CUSTOMER", reply=reply, spoken_reply=reply, navigate_tab="customers", mutated=True)

    if intent == "KHATA_REMINDER":
        summaries = await list_customers(search=None, shop=shop, db=db)
        with_dues = sorted([c for c in summaries if c.khata_balance > 0], key=lambda c: c.khata_balance, reverse=True)
        target = None
        cq = str(args.get("customer_query") or "")
        if cq or _match_customer(norm, customers):
            mc = _match_customer(norm, customers, query_hint=cq)
            if mc:
                target = next((c for c in summaries if c.id == str(mc["_id"])), None)
        if not target and with_dues:
            target = with_dues[0]
        if not target or target.khata_balance <= 0:
            reply = _tr(lang, "No pending Khata balance found to send a reminder.", "रिमाइंडर भेजने के लिए किसी ग्राहक का उधार बकाया नहीं है।", "रिमाइंडर पाठवण्यासाठी कोणाचीही उधारी बाकी नाही.")
            return AssistantCommandOut(intent="KHATA_REMINDER", success=False, reply=reply, spoken_reply=reply, navigate_tab="customers")

        shop_name = shop.get("shop_name", "Sanchay Shop")
        upi_note = f" UPI: {shop['upi_id']}" if shop.get("upi_id") else ""
        wa_msg = _tr(
            lang,
            f"Namaste {target.name}, gentle payment reminder from {shop_name}: your pending Khata balance is {cur}{target.khata_balance:.2f}.{upi_note} Thank you!",
            f"नमस्ते {target.name}, {shop_name} की ओर से विनम्र अनुरोध: आपका खाता बकाया {cur}{target.khata_balance:.2f} है।{upi_note} कृपया भुगतान करें। धन्यवाद!",
            f"नमस्कार {target.name}, {shop_name} कडून नम्र विनंती: तुमची बाकी उधारी {cur}{target.khata_balance:.2f} रुपये आहे.{upi_note} कृपया लवकरात लवकर जमा करा. धन्यवाद!",
        )
        reply = _tr(
            lang,
            f"Prepared payment reminder for {target.name} ({cur}{target.khata_balance:.2f})." + ("" if target.phone else " Add their phone number to send directly on WhatsApp."),
            f"{target.name} ({cur}{target.khata_balance:.2f}) के लिए व्हाट्सएप रिमाइंडर तैयार है।",
            f"{target.name} ({cur}{target.khata_balance:.2f}) साठी व्हॉट्सॲप रिमाइंडर तयार आहे.",
        )
        return AssistantCommandOut(
            intent="KHATA_REMINDER",
            reply=reply,
            spoken_reply=reply,
            navigate_tab="customers",
            client_action={"type": "open_whatsapp", "phone": target.phone, "customer_name": target.name, "amount": target.khata_balance, "message": wa_msg},
        )

    if intent == "CREATE_OFFER":
        title = str(args.get("title") or "").strip()
        promo = str(args.get("promo_code") or "").strip().upper()
        message = str(args.get("message") or "").strip()
        if not title:
            raw_clean = re.sub(r"\b(create|make|send|offer|campaign|sale|notify|all|customers|bana|banao|banva|tayyar|kar|karo)\b", " ", str(args.get("raw") or with_nums), flags=re.IGNORECASE)
            raw_clean = re.sub(r"\s+", " ", raw_clean).strip(" :-,")
            title = raw_clean[:50].title() if raw_clean else "Special Shop Offer"
            message = f"Special offer at {shop.get('shop_name', 'our shop')}: {raw_clean or 'Flat discount on cosmetics & gifts today!'}"
        if not promo:
            pm = re.search(r"\bcode\s+([A-Za-z0-9]{3,16})\b", raw_cmd, re.IGNORECASE)
            promo = pm.group(1).upper() if pm else "SAVE10"
        camp = await create_sale_notification(payload=CampaignCreate(title=title[:120], message=(message or title)[:600], promo_code=promo), shop=shop, db=db)
        reply = _tr(lang, f"Created offer '{camp.title}' (Code: {camp.promo_code or 'NONE'}) ready for {camp.recipients_count} customers.", f"ऑफर '{camp.title}' (कोड: {camp.promo_code or 'NONE'}) {camp.recipients_count} ग्राहकों के लिए तैयार हो गया।", f"'{camp.title}' ऑफर (कोड: {camp.promo_code or 'NONE'}) {camp.recipients_count} ग्राहकांसाठी तयार झाली आहे.")
        return AssistantCommandOut(intent="CREATE_OFFER", reply=reply, spoken_reply=reply, navigate_tab="customers", client_action={"type": "subtab", "custSubTab": "notify"}, mutated=True)

    if intent == "CLOSE_GALLA":
        actual = float(args.get("actual_cash") or 0.0)
        opening = args.get("opening_cash")
        closing = await close_cash_register(
            payload=CashClosingCreate(opening_cash=float(opening) if opening is not None else 0.0, actual_cash_counted=actual, note=str(args.get("note") or "Closed via Sanchay AI")),
            date=None,
            shop=shop,
            db=db,
        )
        diff_label = _tr(lang, "Exact match!", "बिल्कुल सही हिसाब!", "अगदी अचूक हिशोब!") if abs(closing.difference) < 0.01 else _tr(lang, f"Diff {cur}{closing.difference:+.2f}", f"अंतर {cur}{closing.difference:+.2f}", f"फरक {cur}{closing.difference:+.2f}")
        reply = _tr(lang, f"Closed today's Galla: Actual {cur}{closing.actual_cash_counted:.2f}, Expected {cur}{closing.expected_cash:.2f} ({diff_label}).", f"आज का गल्ला बंद किया गया: नकद {cur}{closing.actual_cash_counted:.2f}, अपेक्षित {cur}{closing.expected_cash:.2f} ({diff_label})।", f"आजचा गल्ला बंद केला: मोजलेली रोख {cur}{closing.actual_cash_counted:.2f}, अपेक्षित {cur}{closing.expected_cash:.2f} ({diff_label}).")
        return AssistantCommandOut(intent="CLOSE_GALLA", reply=reply, spoken_reply=reply, navigate_tab="reports", client_action={"type": "subtab", "reportsSubTab": "galla"}, mutated=True)

    if intent == "CASH_REGISTER":
        reg = await get_cash_register(date=None, opening_cash=None, shop=shop, db=db)
        reply = _tr(
            lang,
            f"Today's Galla: Expected Cash in Drawer {cur}{reg.expected_cash_in_drawer:.2f} | Cash sales {cur}{reg.cash_sales:.0f} | UPI {cur}{reg.upi_sales:.0f} | Expenses {cur}{reg.total_expenses:.0f} | Net Profit {cur}{reg.net_profit:.2f}.",
            f"आज का गल्ला: नकद {cur}{reg.expected_cash_in_drawer:.2f} | कैश बिक्री {cur}{reg.cash_sales:.0f} | UPI {cur}{reg.upi_sales:.0f} | खर्च {cur}{reg.total_expenses:.0f} | शुद्ध लाभ {cur}{reg.net_profit:.2f}।",
            f"आजचा गल्ला: रोख {cur}{reg.expected_cash_in_drawer:.2f} | रोख विक्री {cur}{reg.cash_sales:.0f} | UPI {cur}{reg.upi_sales:.0f} | खर्च {cur}{reg.total_expenses:.0f} | निव्वळ नफा {cur}{reg.net_profit:.2f}.",
        )
        return AssistantCommandOut(intent="CASH_REGISTER", reply=reply, spoken_reply=reply, navigate_tab="reports", client_action={"type": "subtab", "reportsSubTab": "galla"})

    if intent == "ADD_EXPENSE":
        amt = float(args.get("amount") or 0.0)
        if amt <= 0:
            reply = _tr(lang, "Please specify the expense amount.", "कृपया खर्च की राशि बताएं।", "कृपया खर्चाची रक्कम सांगा.")
            return AssistantCommandOut(intent="ADD_EXPENSE", success=False, reply=reply, spoken_reply=reply)
        title = str(args.get("title") or "").strip()
        if not title:
            cleaned = re.sub(r"\b(add|log|record|spent|spend|paid|on|for|expense|expenses|kharch|kharcha|rupees|rupaye|rs|inr|cash|upi|card|via|by|kar|lihi|liha|likho|shop|my)\b", " ", str(args.get("raw") or with_nums), flags=re.IGNORECASE)
            cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", cleaned).strip(" :-,")
            title = re.sub(r"\s+", " ", cleaned).title() or "Shop Expense"
        pm = PaymentMode(str(args.get("payment_mode") or "CASH"))
        exp = await create_expense(payload=ExpenseCreate(title=title[:120], category=str(args.get("category") or "Shop Expense"), amount=amt, payment_mode=pm, note="Added via AI"), shop=shop, db=db)
        reply = _tr(lang, f"Logged expense '{exp.title}' of {cur}{exp.amount:.2f} ({exp.payment_mode.value}).", f"खर्च '{exp.title}' {cur}{exp.amount:.2f} ({exp.payment_mode.value}) दर्ज हो गया।", f"'{exp.title}' खर्च {cur}{exp.amount:.2f} ({exp.payment_mode.value}) नोंदवला गेला.")
        return AssistantCommandOut(intent="ADD_EXPENSE", reply=reply, spoken_reply=reply, navigate_tab="reports", client_action={"type": "subtab", "reportsSubTab": "galla"}, mutated=True)

    if intent == "EXPENSE_SUMMARY":
        _, start, end = parse_utc_day_range(None)
        exps = await db.expenses.find({"shop_id": shop_id, "is_active": True, "created_at": {"$gte": start, "$lt": end}}).to_list(length=200)
        tot = sum(float(e.get("amount", 0.0)) for e in exps)
        reply = _tr(lang, f"Today's expenses: {len(exps)} entries totaling {cur}{tot:.2f}.", f"आज कुल {len(exps)} खर्च दर्ज हुए हैं, कुल राशि {cur}{tot:.2f}।", f"आजचे एकूण {len(exps)} खर्च आहेत, एकूण रक्कम {cur}{tot:.2f}.")
        return AssistantCommandOut(intent="EXPENSE_SUMMARY", reply=reply, spoken_reply=reply, navigate_tab="reports", client_action={"type": "subtab", "reportsSubTab": "galla"})

    if intent == "SUPPLIER_PURCHASE":
        total = float(args.get("total_amount") or 0.0)
        paid = float(args.get("paid_amount") if args.get("paid_amount") is not None else total)
        sup_name = str(args.get("supplier_name") or "").strip()
        if not sup_name:
            cleaned = re.sub(r"\b(supplier|wholesale|purchase|bill|bought|stock|from|rupees|rs|paid|cash|upi|add|log)\b", " ", str(args.get("raw") or with_nums), flags=re.IGNORECASE)
            cleaned = re.sub(r"\b\d+(?:\.\d+)?\b", " ", cleaned).strip(" :-,")
            sup_name = re.sub(r"\s+", " ", cleaned).title() or "Wholesale Supplier"
        prod = _match_product(norm, products, query_hint=str(args.get("product_query") or ""))
        rqty = int(args.get("restock_qty") or 0)
        pur = await create_purchase(
            payload=PurchaseCreate(supplier_name=sup_name[:120], invoice_number=str(args.get("invoice_number") or ""), product_id=str(prod["_id"]) if prod else None, restock_qty=rqty if prod else 0, total_amount=max(1.0, total), paid_amount=max(0.0, min(total, paid)), payment_mode=PaymentMode(str(args.get("payment_mode") or "CASH"))),
            shop=shop,
            db=db,
        )
        reply = _tr(lang, f"Recorded supplier purchase from {pur.supplier_name}: Total {cur}{pur.total_amount:.2f}, Paid {cur}{pur.paid_amount:.2f}, Due {cur}{pur.due_amount:.2f}.", f"सप्लायर {pur.supplier_name} से खरीद दर्ज: कुल {cur}{pur.total_amount:.2f}, भुगतान {cur}{pur.paid_amount:.2f}, बाकी {cur}{pur.due_amount:.2f}।", f"सप्लायर {pur.supplier_name} कडून खरेदी नोंदवली: एकूण {cur}{pur.total_amount:.2f}, जमा {cur}{pur.paid_amount:.2f}, बाकी {cur}{pur.due_amount:.2f}.")
        return AssistantCommandOut(intent="SUPPLIER_PURCHASE", reply=reply, spoken_reply=reply, navigate_tab="stock", client_action={"type": "subtab", "stockSubTab": "suppliers"}, mutated=True)

    if intent == "SUPPLIER_PAY":
        sup_doc = _match_supplier(norm, purchases, query_hint=str(args.get("supplier_query") or ""))
        if not sup_doc:
            reply = _tr(lang, "Supplier purchase with pending due not found.", "बकाया वाला सप्लायर बिल नहीं मिला।", "बाकी असलेले सप्लायर बिल सापडले नाही.")
            return AssistantCommandOut(intent="SUPPLIER_PAY", success=False, reply=reply, spoken_reply=reply, navigate_tab="stock")
        due = max(0.0, float(sup_doc["total_amount"]) - float(sup_doc.get("paid_amount", 0.0)))
        pay_amt = float(args.get("amount") or due)
        updated_pur = await pay_supplier_due(purchase_id=str(sup_doc["_id"]), payload=PurchasePaymentCreate(amount=pay_amt, payment_mode=PaymentMode(str(args.get("payment_mode") or "CASH"))), shop=shop, db=db)
        reply = _tr(lang, f"Paid {cur}{pay_amt:.2f} to {updated_pur.supplier_name}. Remaining due: {cur}{updated_pur.due_amount:.2f}.", f"{updated_pur.supplier_name} को {cur}{pay_amt:.2f} भुगतान किया। शेष बकाया: {cur}{updated_pur.due_amount:.2f}।", f"{updated_pur.supplier_name} ला {cur}{pay_amt:.2f} दिले. उर्वरित बाकी: {cur}{updated_pur.due_amount:.2f}.")
        return AssistantCommandOut(intent="SUPPLIER_PAY", reply=reply, spoken_reply=reply, navigate_tab="stock", client_action={"type": "subtab", "stockSubTab": "suppliers"}, mutated=True)

    if intent == "SUPPLIER_SUMMARY":
        total_due = sum(max(0.0, float(p["total_amount"]) - float(p.get("paid_amount", 0.0))) for p in purchases)
        due_list = [f"{p['supplier_name']} ({cur}{float(p['total_amount']) - float(p.get('paid_amount', 0)):.0f})" for p in purchases if float(p["total_amount"]) - float(p.get("paid_amount", 0)) > 0][:5]
        reply = _tr(lang, f"Total supplier dues: {cur}{total_due:.2f}. Pending: {', '.join(due_list) or 'None'}.", f"सप्लायर को कुल बाकी: {cur}{total_due:.2f}। विवरण: {', '.join(due_list) or 'कोई नहीं'}।", f"सप्लायर्सची एकूण बाकी: {cur}{total_due:.2f}. यादी: {', '.join(due_list) or 'कोणीही नाही'}.")
        return AssistantCommandOut(intent="SUPPLIER_SUMMARY", reply=reply, spoken_reply=reply, navigate_tab="stock", client_action={"type": "subtab", "stockSubTab": "suppliers"})

    if intent == "INVENTORY_HEALTH":
        health = await get_inventory_health(expiry_days=60, dead_days=30, shop=shop, db=db)
        reply = _tr(lang, f"Inventory Health: {health.total_expiring_count} products expiring/expired within 60 days, and {health.total_dead_stock_count} dead-stock items (value {cur}{health.total_dead_capital:.0f}).", f"इन्वेंटरी हेल्थ: {health.total_expiring_count} आइटम एक्सपायर होने वाले हैं, और {health.total_dead_stock_count} डेड-स्टॉक आइटम हैं (कीमत {cur}{health.total_dead_capital:.0f})।", f"स्टॉक हेल्थ: {health.total_expiring_count} वस्तू लवकरच एक्सपायर होत आहेत, आणि {health.total_dead_stock_count} डेड-स्टॉक वस्तू आहेत (किंमत {cur}{health.total_dead_capital:.0f}).")
        return AssistantCommandOut(intent="INVENTORY_HEALTH", reply=reply, spoken_reply=reply, navigate_tab="stock", client_action={"type": "subtab", "stockSubTab": "health"})

    if intent == "REORDER_LIST":
        items = await get_reorder_list(shop=shop, db=db)
        if not items:
            reply = _tr(lang, "All products are well stocked! Nothing to reorder.", "सभी प्रोडक्ट पर्याप्त स्टॉक में हैं।", "सर्व वस्तू पुरेशा स्टॉकमध्ये आहेत.")
            return AssistantCommandOut(intent="REORDER_LIST", reply=reply, spoken_reply=reply, navigate_tab="stock", client_action={"type": "subtab", "stockSubTab": "reorder"})
        top_names = ", ".join(f"{it.product_name} ({it.current_stock} {it.unit})" for it in items[:5])
        reply = _tr(lang, f"{len(items)} items need reorder: {top_names}.", f"{len(items)} प्रोडक्ट कम स्टॉक में हैं: {top_names}।", f"{len(items)} वस्तूंचा स्टॉक कमी आहे: {top_names}.")
        return AssistantCommandOut(intent="REORDER_LIST", reply=reply, spoken_reply=reply, navigate_tab="stock", client_action={"type": "subtab", "stockSubTab": "reorder"})

    if intent in ("KHATA_PAYMENT", "KHATA_UDHAR"):
        cust = _match_customer(norm, customers, query_hint=str(args.get("customer_query") or ""))
        amt = float(args.get("amount") or 0.0)
        if not cust or amt <= 0:
            reply = _tr(lang, "Please specify customer name and valid amount.", "कृपया ग्राहक का नाम और सही राशि बताएं।", "कृपया ग्राहकाचे नाव आणि योग्य रक्कम सांगा.")
            return AssistantCommandOut(intent=intent, success=False, reply=reply, spoken_reply=reply)
        etype = "MANUAL_UDHAR" if intent == "KHATA_UDHAR" else "PAYMENT"
        pm = PaymentMode(str(args.get("payment_mode") or "CASH"))
        insights = await record_khata_entry(customer_id=str(cust["_id"]), payload=KhataEntryCreate(amount=amt, entry_type=etype, payment_mode=pm, note=str(args.get("note") or "Sanchay AI")), shop=shop, db=db)
        action_word = _tr(lang, "Added Udhar", "उधार जोड़ा", "उधारी नोंदवली") if etype == "MANUAL_UDHAR" else _tr(lang, "Received Khata payment", "खाता जमा किया", "खाते जमा घेतले")
        reply = _tr(lang, f"{action_word} {cur}{amt:.2f} for {cust['name']}. New balance: {cur}{insights.khata_balance:.2f}.", f"{cust['name']} के खाते में {action_word} {cur}{amt:.2f}। नया बकाया: {cur}{insights.khata_balance:.2f}।", f"{cust['name']} यांच्या खात्यात {action_word} {cur}{amt:.2f}. नवीन बाकी: {cur}{insights.khata_balance:.2f}.")
        return AssistantCommandOut(intent=intent, reply=reply, spoken_reply=reply, navigate_tab="customers", mutated=True)

    if intent == "KHATA_SUMMARY":
        summaries = await list_customers(search=None, shop=shop, db=db)
        cq = str(args.get("customer_query") or "")
        if cq or _match_customer(norm, customers):
            mc = _match_customer(norm, customers, query_hint=cq)
            if mc:
                cs = next((c for c in summaries if c.id == str(mc["_id"])), None)
                if cs:
                    reply = _tr(lang, f"{cs.name}: Khata due is {cur}{cs.khata_balance:.2f} | Total orders: {cs.total_orders} ({cur}{cs.total_spent:.0f}).", f"{cs.name}: कुल खाता बकाया {cur}{cs.khata_balance:.2f} | कुल ऑर्डर {cs.total_orders}।", f"{cs.name}: एकूण उधारी बाकी {cur}{cs.khata_balance:.2f} | एकूण बिले {cs.total_orders}.")
                    return AssistantCommandOut(intent="KHATA_SUMMARY", reply=reply, spoken_reply=reply, navigate_tab="customers")
        dues = [c for c in summaries if c.khata_balance > 0]
        total_due = sum(c.khata_balance for c in dues)
        top_str = ", ".join(f"{c.name} ({cur}{c.khata_balance:.0f})" for c in sorted(dues, key=lambda x: x.khata_balance, reverse=True)[:4])
        reply = _tr(lang, f"Total Khata due across {len(dues)} customers is {cur}{total_due:.2f}. Pending: {top_str or 'All settled!'}.", f"{len(dues)} ग्राहकों पर कुल उधारी {cur}{total_due:.2f} बाकी है। प्रमुख: {top_str or 'सब चुकता'}।", f"{len(dues)} ग्राहकांची एकूण उधारी {cur}{total_due:.2f} बाकी आहे. प्रमुख: {top_str or 'सर्व चुकते झाले'}.")
        return AssistantCommandOut(intent="KHATA_SUMMARY", reply=reply, spoken_reply=reply, navigate_tab="customers")

    if intent == "DAILY_ANALYTICS":
        days = int(args.get("days") or 30)
        period_lbl = str(args.get("period_label") or "today")
        dash = await get_dashboard(date=None, demand_days=days, trend_days=7 if period_lbl != "month" else 30, shop=shop, db=db)
        ds = dash.daily_summary
        top_item = dash.top_demanding_products[0].product_name if dash.top_demanding_products else _tr(lang, "None yet", "कोई नहीं", "कोणतेही नाही")
        if period_lbl in ("week", "month"):
            trend_total = sum(pt.revenue for pt in dash.revenue_trend)
            trend_orders = sum(pt.orders_count for pt in dash.revenue_trend)
            reply = _tr(
                lang,
                f"Last {len(dash.revenue_trend)} days: {trend_orders} bills, revenue {cur}{trend_total:.2f}. Today: {ds.total_orders} bills ({cur}{ds.total_revenue:.0f}), Profit {cur}{ds.estimated_profit:.0f}. Top product: {top_item}.",
                f"पिछले {len(dash.revenue_trend)} दिन: {trend_orders} बिल, कुल बिक्री {cur}{trend_total:.2f}। आज: {ds.total_orders} बिल ({cur}{ds.total_revenue:.0f}), मुनाफा {cur}{ds.estimated_profit:.0f}। सबसे अधिक बिकने वाला: {top_item}।",
                f"आजचा अहवाल व मागील {len(dash.revenue_trend)} दिवस: {trend_orders} बिले, एकूण विक्री {cur}{trend_total:.2f}. आज: {cur}{ds.total_revenue:.0f}, नफा {cur}{ds.estimated_profit:.0f}. सर्वाधिक मागणी: {top_item}.",
            )
        else:
            reply = _tr(
                lang,
                f"Today: {ds.total_orders} bills, revenue {cur}{ds.total_revenue:.2f}, profit {cur}{ds.estimated_profit:.2f}. Top product: {top_item}. Low stock: {len(dash.low_stock_products)}.",
                f"आज का रिपोर्ट: {ds.total_orders} बिल, बिक्री {cur}{ds.total_revenue:.2f}, मुनाफा {cur}{ds.estimated_profit:.2f}। सबसे अधिक बिकने वाला: {top_item}।",
                f"आजचा अहवाल: {ds.total_orders} बिले, एकूण विक्री {cur}{ds.total_revenue:.2f}, नफा {cur}{ds.estimated_profit:.2f}. सर्वाधिक मागणी: {top_item}.",
            )
        return AssistantCommandOut(intent="DAILY_ANALYTICS", reply=reply, spoken_reply=reply, navigate_tab="reports", analytics=dash)

    if intent == "CREATE_BILL":
        resolved_items: list[tuple[dict[str, Any], int]] = []
        raw_items = args.get("items") or []
        for it in raw_items:
            if isinstance(it, dict):
                if it.get("product_id"):
                    p = next((x for x in products if str(x["_id"]) == str(it["product_id"])), None)
                else:
                    p = _match_product(norm, products, query_hint=str(it.get("product_query") or ""))
                if p:
                    resolved_items.append((p, max(1, int(it.get("qty") or 1))))
        if not resolved_items:
            resolved_items = _extract_bill_items(norm, products)
        if not resolved_items:
            reply = _tr(lang, "Could not match any product in your catalog for that bill.", "इस बिल के लिए कैटलॉग में कोई प्रोडक्ट नहीं मिला।", "या बिलासाठी यादीतील कोणतीही वस्तू सापडली नाही.")
            return AssistantCommandOut(intent="CREATE_BILL", success=False, reply=reply, spoken_reply=reply)

        cust = None
        if args.get("customer_id"):
            cust = next((c for c in customers if str(c["_id"]) == str(args["customer_id"])), None)
        elif args.get("customer_name"):
            cust = _match_customer(norm, customers, query_hint=str(args["customer_name"]))
        else:
            cust = _match_customer(norm, customers)

        pm = PaymentMode(str(args.get("payment_mode") or "CASH"))
        discount = float(args.get("discount_amount") or 0.0)
        paid_amt = args.get("paid_amount")
        spoken_cust_name = ""
        if not cust:
            spoken_cust_name = str(args.get("customer_name") or "").strip() or _extract_spoken_customer_name(with_nums, products)
            if not cust and spoken_cust_name and pm == PaymentMode.CREDIT:
                saved_cust = await create_or_update_customer(payload=CustomerCreate(name=spoken_cust_name, phone=str(args.get("customer_phone") or _extract_phone(with_nums))), shop=shop, db=db)
                cust = {"_id": saved_cust.id, "name": saved_cust.name, "phone": saved_cust.phone}
        try:
            order_out = await create_order(
                payload=OrderCreate(
                    customer_id=str(cust["_id"]) if cust else None,
                    customer_name=cust["name"] if cust else (spoken_cust_name or "Walk-in Customer"),
                    customer_phone=cust.get("phone", "") if cust else str(args.get("customer_phone") or _extract_phone(with_nums)),
                    items=[OrderItemIn(product_id=str(p["_id"]), quantity=q) for p, q in resolved_items],
                    discount_amount=discount,
                    payment_mode=pm,
                    paid_amount=float(paid_amt) if paid_amt is not None else None,
                ),
                shop=shop,
                db=db,
            )
        except HTTPException as exc:
            return AssistantCommandOut(intent="CREATE_BILL", success=False, reply=str(exc.detail), spoken_reply=str(exc.detail))

        item_summary = ", ".join(f"{it.quantity}x {it.product_name}" for it in order_out.items)
        reply = _tr(lang, f"Bill {order_out.invoice_number} created for {order_out.customer_name}: {item_summary} = {cur}{order_out.total_amount:.2f} ({order_out.payment_mode.value}).", f"{order_out.customer_name} का बिल {order_out.invoice_number} बन गया: {item_summary} = {cur}{order_out.total_amount:.2f} ({order_out.payment_mode.value})।", f"{order_out.customer_name} यांचे बिल {order_out.invoice_number} तयार झाले: {item_summary} = {cur}{order_out.total_amount:.2f} ({order_out.payment_mode.value}).")
        return AssistantCommandOut(intent="CREATE_BILL", reply=reply, spoken_reply=reply, navigate_tab="bill", mutated=True, order=order_out)

    if intent == "UPDATE_PRICE":
        prod = _match_product(norm, products, query_hint=str(args.get("product_query") or ""))
        if not prod:
            reply = _tr(lang, "Product not found to update price.", "कीमत बदलने के लिए प्रोडक्ट नहीं मिला।", "किंमत बदलण्यासाठी वस्तू सापडली नाही.")
            return AssistantCommandOut(intent="UPDATE_PRICE", success=False, reply=reply, spoken_reply=reply)
        upd: dict[str, Any] = {"updated_at": utc_now()}
        if args.get("selling_price") is not None:
            upd["selling_price"] = round(float(args["selling_price"]), 2)
        if args.get("cost_price") is not None:
            upd["cost_price"] = round(float(args["cost_price"]), 2)
        updated = await db.products.find_one_and_update({"_id": prod["_id"], "shop_id": shop_id}, {"$set": upd}, return_document=ReturnDocument.AFTER)
        p_out = serialize_product(updated)
        reply = _tr(lang, f"Updated {p_out.name}: Selling price {cur}{p_out.selling_price:.0f}, Cost {cur}{p_out.cost_price:.0f}.", f"{p_out.name} का भाव बदलकर {cur}{p_out.selling_price:.0f} कर दिया गया।", f"{p_out.name} ची नवीन किंमत {cur}{p_out.selling_price:.0f} सेट केली.")
        return AssistantCommandOut(intent="UPDATE_PRICE", reply=reply, spoken_reply=reply, navigate_tab="stock", mutated=True, updated_product=p_out)

    if intent in ("RESTOCK", "REDUCE_STOCK", "SET_STOCK"):
        prod = _match_product(norm, products, query_hint=str(args.get("product_query") or ""))
        if not prod:
            reply = _tr(lang, "Could not match that product in your stock.", "स्टॉक में वह प्रोडक्ट नहीं मिला।", "स्टॉकमध्ये ती वस्तू सापडली नाही.")
            return AssistantCommandOut(intent=intent, success=False, reply=reply, spoken_reply=reply)
        prev_stock = int(prod.get("stock_qty", 0))
        if intent == "SET_STOCK":
            delta = max(0, int(args.get("target_qty") or prev_stock)) - prev_stock
            mtype = MovementType.ADJUSTMENT
        elif intent == "REDUCE_STOCK":
            delta = -max(1, int(args.get("qty") or 1))
            mtype = MovementType.DAMAGE if str(args.get("reason") or "") == "DAMAGE" else MovementType.ADJUSTMENT
        else:
            delta = max(1, int(args.get("qty") or 1))
            mtype = MovementType.RESTOCK

        if delta == 0:
            p_out = serialize_product(prod)
            reply = _tr(lang, f"{p_out.name} stock is already {p_out.stock_qty} {p_out.unit}.", f"{p_out.name} का स्टॉक पहले से {p_out.stock_qty} है।", f"{p_out.name} चा स्टॉक आधीच {p_out.stock_qty} आहे.")
            return AssistantCommandOut(intent=intent, reply=reply, spoken_reply=reply, navigate_tab="stock", updated_product=p_out)
        if prev_stock + delta < 0:
            reply = _tr(lang, f"Insufficient stock for {prod['name']} (Available: {prev_stock}).", f"{prod['name']} का स्टॉक कम है (उपलब्ध: {prev_stock})।", f"{prod['name']} चा स्टॉक अपुरा आहे (उपलब्ध: {prev_stock}).")
            return AssistantCommandOut(intent=intent, success=False, reply=reply, spoken_reply=reply)

        updated = await db.products.find_one_and_update({"_id": prod["_id"], "shop_id": shop_id}, {"$inc": {"stock_qty": delta}, "$set": {"updated_at": utc_now()}}, return_document=ReturnDocument.AFTER)
        new_stock = int(updated["stock_qty"])
        await record_stock_movement(db=db, shop_id=shop_id, product=updated, change_qty=delta, previous_stock=prev_stock, new_stock=new_stock, movement_type=mtype, note=f"Sanchay AI: {raw_cmd[:90]}")
        p_out = serialize_product(updated)
        reply = _tr(lang, f"Updated {p_out.name} stock: {prev_stock} → {new_stock} {p_out.unit}.", f"{p_out.name} का स्टॉक अपडेट: {prev_stock} → {new_stock} {p_out.unit}।", f"{p_out.name} चा स्टॉक बदलला: {prev_stock} → {new_stock} {p_out.unit}.")
        return AssistantCommandOut(intent=intent, reply=reply, spoken_reply=reply, navigate_tab="stock", mutated=True, updated_product=p_out)

    fallback = _tr(
        lang,
        "I didn't find a matching item, customer, or shop action for that message. Try asking about your stock, sales/profits, Khata dues, expenses, or say a product/customer name.",
        "इस संदेश से जुड़ा कोई प्रोडक्ट, ग्राहक या दुकान कार्य नहीं मिला। आप स्टॉक, बिक्री/मुनाफा, उधार, खर्च या किसी प्रोडक्ट/ग्राहक का नाम पूछ सकते हैं।",
        "या संदेशाशी संबंधित वस्तू, ग्राहक किंवा दुकान काम सापडले नाही. तुम्ही स्टॉक, विक्री/नफा, उधारी, खर्च किंवा एखाद्या वस्तूचे/ग्राहकाचे नाव विचारू शकता.",
    )
    return AssistantCommandOut(
        intent="UNKNOWN",
        success=False,
        reply=fallback,
        spoken_reply=fallback,
        suggestions=[
            _tr(lang, "Show all products & stock value", "सभी प्रोडक्ट और स्टॉक वैल्यू दिखाओ", "सर्व वस्तू व स्टॉकची किंमत दाखव"),
            _tr(lang, "Who owes me money?", "किसके पैसे बाकी हैं?", "कुणाचे पैसे बाकी आहेत?"),
            _tr(lang, "Show today's sales summary", "आज की बिक्री बताओ", "आजची विक्री दाखव"),
            _tr(lang, "Which product gives highest profit?", "सबसे ज्यादा मुनाफा किस पर है?", "सर्वाधिक नफा कशावर आहे?"),
        ],
    )

"""Case updates and localized intake prompts. Clinical content is published separately."""

import asyncio
import re

from app.speech.intelligence import extract_context, extract_locally
from .breathing import FOLLOW_UP, breathing_reply


# The responses are administrative text, independent of clinical translations.
COPY = {
    "en": ("I have opened your report.", "I saved your update with this case.", "Where is the incident now? Give an address or nearby landmark.", "How many people currently need help? You can say you don't know.", "Are there any immediate hazards responders should know about?"),
    "te": ("మీ నివేదికను తెరిచాను.", "మీ సమాచారాన్ని ఈ కేసులో నమోదు చేశాను.", "ఘటన ఇప్పుడు ఎక్కడ ఉంది? చిరునామా లేదా సమీప గుర్తును చెప్పండి.", "ప్రస్తుతం ఎంతమందికి సహాయం కావాలి? తెలియకపోతే తెలియదని చెప్పవచ్చు.", "సహాయక బృందానికి తెలియాల్సిన తక్షణ ప్రమాదాలు ఏమైనా ఉన్నాయా?"),
    "hi": ("मैंने आपकी रिपोर्ट खोल ली है।", "आपकी नई जानकारी इस मामले में दर्ज कर दी है।", "घटना अभी कहाँ है? पता या पास की पहचान बताएं।", "अभी कितने लोगों को मदद चाहिए? पता न हो तो बता दें।", "क्या कोई तत्काल खतरा है जिसके बारे में बचाव दल को पता होना चाहिए?"),
    "ta": ("உங்கள் அறிக்கையைத் திறந்துள்ளேன்.", "உங்கள் புதிய தகவலை இந்த வழக்கில் பதிவு செய்துள்ளேன்.", "சம்பவம் இப்போது எங்கே உள்ளது? முகவரி அல்லது அருகிலுள்ள அடையாளத்தைக் கூறுங்கள்.", "இப்போது எத்தனை பேருக்கு உதவி தேவை? தெரியாவிட்டால் சொல்லலாம்.", "மீட்புக் குழு அறிய வேண்டிய உடனடி ஆபத்துகள் உள்ளனவா?"),
    "kn": ("ನಿಮ್ಮ ವರದಿಯನ್ನು ತೆರೆದಿದ್ದೇನೆ.", "ನಿಮ್ಮ ಹೊಸ ಮಾಹಿತಿಯನ್ನು ಈ ಪ್ರಕರಣದಲ್ಲಿ ದಾಖಲಿಸಿದ್ದೇನೆ.", "ಘಟನೆ ಈಗ ಎಲ್ಲಿದೆ? ವಿಳಾಸ ಅಥವಾ ಹತ್ತಿರದ ಗುರುತನ್ನು ತಿಳಿಸಿ.", "ಈಗ ಎಷ್ಟು ಜನರಿಗೆ ಸಹಾಯ ಬೇಕು? ತಿಳಿದಿಲ್ಲದಿದ್ದರೆ ಹಾಗೆ ಹೇಳಬಹುದು.", "ರಕ್ಷಣಾ ತಂಡಕ್ಕೆ ತಿಳಿಸಬೇಕಾದ ತಕ್ಷಣದ ಅಪಾಯಗಳಿವೆಯೇ?"),
    "ml": ("നിങ്ങളുടെ റിപ്പോർട്ട് തുറന്നിട്ടുണ്ട്.", "നിങ്ങളുടെ പുതിയ വിവരം ഈ കേസിൽ രേഖപ്പെടുത്തി.", "സംഭവം ഇപ്പോൾ എവിടെയാണ്? വിലാസമോ സമീപത്തെ അടയാളമോ പറയുക.", "ഇപ്പോൾ എത്ര പേർക്ക് സഹായം വേണം? അറിയില്ലെങ്കിൽ അത് പറയാം.", "രക്ഷാപ്രവർത്തകർ അറിയേണ്ട അടിയന്തര അപകടങ്ങൾ ഉണ്ടോ?"),
}
FIELDS = ("location", "assistance_needed", "hazards")

# Keep explicit denials narrow so a report such as "nothing helped, he is not breathing"
# cannot silence an active emergency.
NO_EMERGENCY = re.compile(
    r"(?:no[, ]+)?(?:nothing(?: happen(?:ed)?| happeed)?|no emergency|false alarm|this is (?:just )?a test|"
    r"कुछ नहीं हुआ|कोई आपात स्थिति नहीं है|ఏమీ జరగలేదు|எதுவும் நடக்கவில்லை|ಏನೂ ಆಗಿಲ್ಲ|ഒന്നും സംഭവിച്ചില്ല)",
    re.IGNORECASE,
)
TOPICS = {
    "cpr": r"\bcpr\b|not breathing|cardiac arrest|सीपीआर|सांस नहीं|సీపీఆర్|శ్వాస లేదు|சிபிஆர்|சுவாசிக்கவில்லை|ಸಿಪಿಆರ್|സിപിആർ",
    "choking": r"chok(?:e|ing)|दम घुट|గొంతులో ఇరుక|மூச்சுத் திணற|ಉಸಿರುಗಟ್ಟ|ശ്വാസം മുട്ട",
    "bleeding": r"bleed|रक्तस्राव|खून बह|రక్తస్రావం|இரத்தப்போக்கு|ರಕ್ತಸ್ರಾವ|രക്തസ്രാവം",
    "burns": r"\bburns?\b|जलने|కాలిన గాయం|தீக்காயம்|ಸುಟ್ಟ ಗಾಯ|പൊള്ളൽ",
    "electrical": r"electric shock|electrocut|बिजली का झटका|విద్యుత్ షాక్|மின்சாரம் தாக்க|ವಿದ್ಯುತ್ ಆಘಾತ|വൈദ്യുതാഘാതം",
    "fire": r"extinguisher|put out (?:a |the )?fire|off (?:a |the )?fire|\bfire\b|आग|మంట|தீயை|ಬೆಂಕಿ|തീ അണ",
    "drowning": r"drown|डूब|మునిగిపో|மூழ்க|ಮುಳುಗ|മുങ്ങി",
    "flood": r"flood|बाढ़|వరద|வெள்ளம்|ಪ್ರವಾಹ|വെള്ളപ്പൊക്കം",
    "fracture": r"fracture|broken bone|हड्डी टूट|ఎముక విరి|எலும்பு முறி|ಮೂಳೆ ಮುರಿತ|അസ്ഥി ഒടിവ്",
    "unconscious": r"unconscious|unresponsive|बेहोश|స్పృహ లేదు|மயக்கம்|ಪ್ರಜ್ಞಾಹೀನ|ബോധമില്ല",
    "road_collision": r"road (?:crash|accident)|collision|सड़क दुर्घटना|రోడ్డు ప్రమాదం|சாலை விபத்து|ರಸ್ತೆ ಅಪಘಾತ|റോഡ് അപകടം",
}
PATIENT_GROUPS = {
    "infant": r"\b(?:infant|baby)\b|शिशु|శిశువు|கைக்குழந்தை|ಶಿಶು|ശിശു",
    "child": r"\bchild\b|बच्चा|పిల్లవాడు|குழந்தை|ಮಗು|കുട്ടി",
    "adult": r"\badult\b|वयस्क|పెద్దవారు|வயது வந்தவர்|ವಯಸ್ಕ|മുതിർന്നയാൾ",
}
# No incident, topic selected, clarify age, ask what the person wants.
RESPONSES = {
    "en": ("Understood. There's no emergency. You can still ask how to handle a situation, such as CPR or a fire.", "I’ve opened the guidance for your question in the side panel.", "Is this for an adult, a child, or a baby?", "What would you like help with? You can describe what’s happening or ask about a technique."),
    "hi": ("समझ गया। कोई आपात स्थिति नहीं है। आप सीपीआर या आग से बचाव के बारे में पूछ सकते हैं।", "आपके सवाल की जानकारी बगल के पैनल में है।", "यह किसी वयस्क, बच्चे या शिशु के लिए है?", "आपको किस बारे में मदद चाहिए? स्थिति बताएं या कोई तरीका पूछें।"),
    "te": ("అర్థమైంది. అత్యవసర పరిస్థితి లేదు. సీపీఆర్ లేదా అగ్ని భద్రత గురించి అడగవచ్చు.", "మీ ప్రశ్నకు సంబంధించిన మార్గదర్శకం పక్క ప్యానెల్‌లో ఉంది.", "ఇది పెద్దవారి కోసమా, పిల్లల కోసమా, శిశువు కోసమా?", "మీకు ఏ విషయంలో సహాయం కావాలి? పరిస్థితిని వివరించండి లేదా ఒక పద్ధతి గురించి అడగండి."),
    "ta": ("புரிந்தது. அவசரநிலை இல்லை. சிபிஆர் அல்லது தீ பாதுகாப்பு பற்றிக் கேட்கலாம்.", "உங்கள் கேள்விக்கான வழிகாட்டுதல் பக்கப் பகுதியில் உள்ளது.", "இது பெரியவர், குழந்தை அல்லது கைக்குழந்தைக்கானதா?", "உங்களுக்கு என்ன உதவி வேண்டும்? நிலைமையை விவரிக்கவும் அல்லது ஒரு முறையைப் பற்றிக் கேட்கவும்."),
    "kn": ("ಅರ್ಥವಾಯಿತು. ತುರ್ತು ಪರಿಸ್ಥಿತಿ ಇಲ್ಲ. ಸಿಪಿಆರ್ ಅಥವಾ ಅಗ್ನಿ ಸುರಕ್ಷತೆ ಬಗ್ಗೆ ಕೇಳಬಹುದು.", "ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಸಂಬಂಧಿಸಿದ ಮಾರ್ಗದರ್ಶನ ಪಕ್ಕದ ಫಲಕದಲ್ಲಿದೆ.", "ಇದು ವಯಸ್ಕರಿಗೆ, ಮಗುವಿಗೆ ಅಥವಾ ಶಿಶುವಿಗೆ ಸಂಬಂಧಿಸಿದ್ದೇ?", "ನಿಮಗೆ ಏನು ಸಹಾಯ ಬೇಕು? ಪರಿಸ್ಥಿತಿಯನ್ನು ವಿವರಿಸಿ ಅಥವಾ ವಿಧಾನವನ್ನು ಕೇಳಿ."),
    "ml": ("മനസ്സിലായി. അടിയന്തര സാഹചര്യമില്ല. സിപിആർ അല്ലെങ്കിൽ അഗ്നി സുരക്ഷയെക്കുറിച്ച് ചോദിക്കാം.", "നിങ്ങളുടെ ചോദ്യത്തിനുള്ള മാർഗനിർദേശം വശത്തെ പാനലിലുണ്ട്.", "ഇത് മുതിർന്നയാൾക്കോ കുട്ടിക്കോ ശിശുവിനോ വേണ്ടിയാണോ?", "എന്ത് സഹായമാണ് വേണ്ടത്? സാഹചര്യം വിവരിക്കുകയോ ഒരു രീതി ചോദിക്കുകയോ ചെയ്യാം."),
}


def match_topic(text):
    for topic, pattern in TOPICS.items():
        if re.search(pattern, text, re.IGNORECASE):
            return topic
    return "general"


def no_emergency(text):
    return bool(NO_EMERGENCY.fullmatch(text.strip().rstrip(".!?।").strip()))


async def assess_case(incident, language, state, history, update=None):
    opened, saved, *prompts = COPY[language]
    acknowledged, guidance_reply, ask_age, clarify = RESPONSES[language]
    new_state = state is None
    state = dict(state or {})
    old_facts = state.get("facts", {})
    facts = dict(old_facts)
    turn = update.strip() if update is not None else incident.description
    if (update is not None or "guidance_topic" not in state) and no_emergency(turn) and (
        turn.lower() not in {"nothing", "no nothing"} or facts.get("category") in (None, "other")
    ):
        state.pop("breathing_check", None)
        state.update(mode="learning", guidance_topic="general", patient_group="unknown", pending=None,
                     awaiting_age=False, breathing_resolved=True,
                     facts={"category": incident.category, "location": None, "assistance_needed": None, "hazards": None})
        return state, acknowledged, ""
    topic = match_topic(turn) if update is not None or new_state else "general"
    follows_up = update is not None and bool(FOLLOW_UP.search(turn))
    if topic in {"general", "cpr", "unconscious"}:
        reply = breathing_reply(
            state, language, turn, history,
            follows_up=follows_up, opening=update is None,
        )
        if reply:
            state.setdefault("facts", {
                "category": incident.category, "location": incident.address or None,
                "assistance_needed": incident.casualties_count, "hazards": incident.immediate_hazards,
            })
            return state, *reply
    group = next((group for group, pattern in PATIENT_GROUPS.items() if re.search(pattern, turn, re.IGNORECASE)), "unknown")
    previous_topic = state.get("guidance_topic", "general")
    age_answer = (
        topic == "general" and group != "unknown" and previous_topic in {"cpr", "choking"}
        and (state.get("awaiting_age") or re.match(r"what about|and (?:for|a)|for (?:an? )?", turn, re.IGNORECASE))
    )
    if age_answer:
        topic = previous_topic
    if topic != "general":
        if topic == previous_topic and group == "unknown":
            group = state.get("patient_group", "unknown")
        state.update(guidance_topic=topic, patient_group=group)
        state["awaiting_age"] = topic in ("cpr", "choking") and group == "unknown"
    is_question = follows_up or update is not None and (
        re.search(r"[?？]|कैसे|क्या करूँ|ఎలా|ఏం చేయాలి|எப்படி|என்ன செய்ய|ಹೇಗೆ|ಏನು ಮಾಡ|എങ്ങനെ|എന്ത് ചെയ്യ", turn)
        or re.match(r"how |show |what |can i |should i ", turn, re.IGNORECASE)
    )
    if update is None and state.get("mode") == "learning":
        return state, acknowledged, ask_age if state.get("awaiting_age") else ""
    if is_question and topic == "general" and follows_up:
        topic = previous_topic
        if topic == "general" and facts.get("category") in {"road_collision", "fire"}:
            topic = facts["category"]
        state["guidance_topic"] = topic
    if update is not None and topic != "general" and (is_question or state.get("mode") == "learning"):
        if not is_question and not age_answer:
            state.update(mode="active", asked=[], pending=None)
        else:
            question = ask_age if state.get("awaiting_age") else ""
            return state, guidance_reply, question
    if update is not None and (is_question or state.get("mode") == "learning" and topic == "general"):
        pending = state.get("pending")
        return state, clarify, prompts[FIELDS.index(pending)] if pending else ""
    if new_state or not facts or update is not None:
        source = "\n".join([incident.description, *history, *([update] if update else [])])
        try:
            extracted = await asyncio.wait_for(extract_context(source, language), timeout=8)
        except TimeoutError:
            extracted = extract_locally(source, language)
        latest = extract_locally(update, language) if update else None
        if new_state:
            facts = {
                "location": incident.address or extracted.location_text or None,
                "assistance_needed": None if extracted.counts_unclear else incident.casualties_count,
                "hazards": incident.immediate_hazards or extracted.immediate_hazards or None,
                "category": incident.category if incident.category != "other" else extracted.category,
            }
        if latest and latest.counts_unclear:
            facts["assistance_needed"] = None
        elif latest and latest.assistance_needed is not None:
            facts["assistance_needed"] = latest.assistance_needed
        elif facts.get("assistance_needed") is None and not extracted.counts_unclear:
            facts["assistance_needed"] = extracted.assistance_needed
        if latest:
            if latest.location_text:
                facts["location"] = latest.location_text
            if latest.immediate_hazards:
                facts["hazards"] = latest.immediate_hazards
            elif not facts.get("hazards"):
                facts["hazards"] = extracted.immediate_hazards or None
            if latest.category in ("fire", "road_collision", "disaster"):
                facts["category"] = latest.category

    pending = state.get("pending")
    asked = list(state.get("asked", []))
    if update is not None and pending:
        value = update.strip().rstrip(".!।")
        denied = value.lower() in {"none", "no one", "nobody", "no hazards", "nothing", "no nothing", "లేదు", "नहीं", "இல்லை", "ಇಲ್ಲ", "ഇല്ല"}
        if pending == "assistance_needed":
            if re.fullmatch(r"\d{1,6}", value) and int(value) <= 100000:
                facts[pending] = int(value)
            elif denied and value.lower() != "no hazards":
                facts[pending] = 0
        elif pending == "hazards" and denied:
            facts[pending] = value
        pending = None
    # The outstanding question survives reloads and language changes.
    if pending is None:
        pending = next((field for field in FIELDS if field not in asked and facts.get(field) is None), None)
        if pending:
            asked.append(pending)
    state.update(facts=facts, asked=asked, pending=pending)
    if update is not None and topic != "general":
        return state, guidance_reply, ask_age if state.get("awaiting_age") else (
            prompts[FIELDS.index(pending)] if pending else ""
        )
    if update is None and state.get("awaiting_age"):
        return state, opened, ask_age
    return state, opened if update is None else saved, prompts[FIELDS.index(pending)] if pending else ""

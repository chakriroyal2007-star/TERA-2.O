"""Case updates and localized intake prompts. Clinical content is published separately."""

import asyncio
import re

from app.speech.intelligence import extract_context, extract_locally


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


async def assess_case(incident, language, state, history, update=None):
    opened, saved, *prompts = COPY[language]
    new_state = state is None
    state = dict(state or {})
    old_facts = state.get("facts", {})
    facts = dict(old_facts)
    if new_state or update is not None:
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
        value = update.strip()
        if pending == "assistance_needed" and re.fullmatch(r"\d{1,6}", value) and int(value) <= 100000:
            facts[pending] = int(value)
        pending = None
    # The outstanding question survives reloads and language changes.
    if pending is None:
        pending = next((field for field in FIELDS if field not in asked and facts.get(field) is None), None)
        if pending:
            asked.append(pending)
    state.update(facts=facts, asked=asked, pending=pending)
    return state, opened if update is None else saved, prompts[FIELDS.index(pending)] if pending else ""

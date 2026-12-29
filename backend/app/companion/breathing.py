"""Dispatcher-first follow-up for reported breathing trouble."""
import re

BREATHING_TROUBLE = re.compile(
    r"\b(?:unable to|can(?:not|'t)|could(?: not|n't)|struggl(?:e|ing) to)\s+(?:breathe?|breathing)\b|"
    r"\b(?:not breathing|no breathing|only gasping|difficulty breathing|trouble breathing|short of breath)\b|"
    r"सांस नहीं|साँस नहीं|सांस लेने में दिक्कत|శ్వాస లేదు|ఊపిరి ఆడటం లేదు|சுவாசிக்கவில்லை|மூச்சு விட முடியவில்லை|"
    r"ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ|ശ്വസിക്കാൻ കഴിയുന്നില്ല|ശ്വാസമെടുക്കുന്നില്ല",
    re.IGNORECASE,
)
FOLLOW_UP = re.compile(
    r"\b(?:what (?:to|should i|can i|do i) do|what now|next step|how (?:to|do i|can i) "
    r"(?:identify|tell|check|know|recognize|recognise)|what does (?:that|it) mean)\b|"
    r"कैसे|क्या करूँ|ఎలా|ఏం చేయాలి|எப்படி|என்ன செய்ய|ಹೇಗೆ|ಏನು ಮಾಡ|എങ്ങനെ|എന്ത് ചെയ്യ",
    re.IGNORECASE,
)
IDENTIFY = re.compile(r"\b(?:identify|tell|check|know|recogni[sz]e)\b|पहचान|గుర్తించ|அடையாளம்|ಗುರುತಿಸ|തിരിച്ചറിയ", re.IGNORECASE)
UNRESPONSIVE = re.compile(r"\b(?:unresponsive|unconscious|won't wake|doesn't respond|not responding|not awake|not responsive)\b", re.IGNORECASE)
RESPONSIVE = re.compile(r"\b(?:awake|responding|responsive|can talk|speaking)\b", re.IGNORECASE)
ABNORMAL = re.compile(r"\b(?:not breathing|no breathing|only gasping|just gasping)\b", re.IGNORECASE)

# Live guidance, recognition, responsiveness question, breathing question,
# dispatcher-guided CPR, response to normal breathing.
COPY = {
    "en": (
        "If they’re having trouble breathing now, call 112 in India immediately. Put the phone on speaker and tell the dispatcher what you’re seeing.",
        "Call 112 first. If it’s safe, speak to them and gently tap their shoulder to check for a response. If they don’t respond, look for regular chest movement and listen for normal breathing. Occasional gasps are abnormal. Tell the dispatcher what you see.",
        "Are they awake and responding to you right now?",
        "Are they breathing normally, only gasping, or taking no breaths?",
        "If they’re unresponsive and aren’t breathing normally, call 112 on speaker and start CPR with the dispatcher’s instructions. Don’t wait for a video.",
        "Tell the dispatcher they’re breathing normally and whether they respond to you. Keep watching their breathing and report any change immediately.",
    ),
    "hi": (
        "अगर अभी सांस लेने में दिक्कत है, तो भारत में तुरंत 112 पर कॉल करें। फोन स्पीकर पर रखें और जो दिख रहा है वह बताएं।",
        "पहले 112 पर कॉल करें। सुरक्षित हो तो उनसे बात करें और कंधे पर हल्के से थपथपाएँ। जवाब न मिले तो छाती की नियमित हलचल देखें और सांस की आवाज़ सुनें। बीच-बीच में हांफना सामान्य सांस नहीं है।",
        "क्या वे अभी होश में हैं और आपको जवाब दे रहे हैं?",
        "क्या सांस सामान्य है, केवल हांफ रहे हैं, या बिल्कुल सांस नहीं ले रहे?",
        "अगर जवाब नहीं दे रहे और सांस सामान्य नहीं है, तो 112 स्पीकर पर लगाएँ और ऑपरेटर के निर्देश पर सीपीआर शुरू करें। वीडियो का इंतज़ार न करें।",
        "ऑपरेटर को बताएं कि सांस सामान्य है और वे जवाब दे रहे हैं या नहीं। सांस में बदलाव हो तो तुरंत बताएं।",
    ),
    "te": (
        "ఇప్పుడు శ్వాస తీసుకోవడంలో ఇబ్బంది ఉంటే వెంటనే 112కి కాల్ చేయండి. స్పీకర్ ఆన్ చేసి మీరు గమనిస్తున్నది చెప్పండి.",
        "ముందుగా 112కి కాల్ చేయండి. సురక్షితమైతే వారితో మాట్లాడి భుజంపై మెల్లగా తట్టండి. స్పందన లేకపోతే ఛాతీ క్రమంగా కదులుతోందా, శ్వాస శబ్దం వస్తోందా చూడండి. అప్పుడప్పుడు గాలి కోసం గుటకలు పెట్టడం సాధారణ శ్వాస కాదు.",
        "వారు ఇప్పుడు మెలకువగా ఉండి మీకు స్పందిస్తున్నారా?",
        "వారు సాధారణంగా శ్వాస తీసుకుంటున్నారా, గాలి కోసం మాత్రమే తడబడుతున్నారా, లేక శ్వాస అసలు లేదా?",
        "స్పందన లేక సాధారణ శ్వాస లేకపోతే 112ని స్పీకర్‌లో పెట్టి ఆపరేటర్ సూచనలతో సీపీఆర్ ప్రారంభించండి. వీడియో కోసం వేచి ఉండవద్దు.",
        "శ్వాస సాధారణంగా ఉందని, వారు స్పందిస్తున్నారో లేదో ఆపరేటర్‌కు చెప్పండి. శ్వాసలో మార్పు వస్తే వెంటనే చెప్పండి.",
    ),
    "ta": (
        "இப்போது மூச்சு விட சிரமம் இருந்தால் உடனே 112ஐ அழையுங்கள். ஒலிபெருக்கியை இயக்கி நீங்கள் பார்ப்பதைச் சொல்லுங்கள்.",
        "முதலில் 112ஐ அழையுங்கள். பாதுகாப்பாக இருந்தால் பேசித் தோளை மெதுவாகத் தட்டுங்கள். பதில் இல்லையெனில் மார்பு சீராக அசைகிறதா என்றும் இயல்பான மூச்சுச் சத்தம் கேட்கிறதா என்றும் பாருங்கள். அவ்வப்போது மூச்சுக்காகத் திணறுவது இயல்பான சுவாசமல்ல.",
        "அவர் விழிப்புடன் இருந்து உங்களுக்கு இப்போது பதிலளிக்கிறாரா?",
        "இயல்பாகச் சுவாசிக்கிறாரா, மூச்சுக்காகத் திணறுகிறாரா, அல்லது மூச்சே இல்லையா?",
        "பதிலளிக்காமல் இயல்பான சுவாசமும் இல்லையெனில் 112ஐ ஒலிபெருக்கியில் அழைத்து, ஆபரேட்டர் வழிகாட்டலின்படி சிபிஆர் தொடங்குங்கள். காணொளிக்காகக் காத்திருக்க வேண்டாம்.",
        "மூச்சு இயல்பாக உள்ளதையும் அவர் பதிலளிக்கிறாரா என்பதையும் ஆபரேட்டரிடம் சொல்லுங்கள். மாற்றத்தை உடனே தெரிவியுங்கள்.",
    ),
    "kn": (
        "ಈಗ ಉಸಿರಾಟದ ತೊಂದರೆ ಇದ್ದರೆ ತಕ್ಷಣ 112ಕ್ಕೆ ಕರೆ ಮಾಡಿ. ಸ್ಪೀಕರ್ ಆನ್ ಮಾಡಿ ನೀವು ನೋಡುತ್ತಿರುವುದನ್ನು ತಿಳಿಸಿ.",
        "ಮೊದಲು 112ಕ್ಕೆ ಕರೆ ಮಾಡಿ. ಸುರಕ್ಷಿತವಾಗಿದ್ದರೆ ಮಾತಾಡಿ ಭುಜವನ್ನು ಮೆಲ್ಲಗೆ ತಟ್ಟಿ. ಪ್ರತಿಕ್ರಿಯೆ ಇಲ್ಲದಿದ್ದರೆ ಎದೆಯ ನಿಯಮಿತ ಚಲನೆ ಮತ್ತು ಉಸಿರಾಟದ ಶಬ್ದವನ್ನು ಗಮನಿಸಿ. ಆಗಾಗ ಗಾಳಿಗಾಗಿ ಏದುಸಿರು ಬಿಡುವುದು ಸಾಮಾನ್ಯ ಉಸಿರಾಟವಲ್ಲ.",
        "ಅವರು ಈಗ ಎಚ್ಚರವಾಗಿದ್ದು ನಿಮಗೆ ಪ್ರತಿಕ್ರಿಯಿಸುತ್ತಿದ್ದಾರೆಯೇ?",
        "ಅವರು ಸಾಮಾನ್ಯವಾಗಿ ಉಸಿರಾಡುತ್ತಿದ್ದಾರೆಯೇ, ಏದುಸಿರು ಮಾತ್ರ ಬಿಡುತ್ತಿದ್ದಾರೆಯೇ, ಅಥವಾ ಉಸಿರಾಟವೇ ಇಲ್ಲವೇ?",
        "ಪ್ರತಿಕ್ರಿಯೆ ಇಲ್ಲದೆ ಉಸಿರಾಟ ಸಾಮಾನ್ಯವಾಗಿಲ್ಲದಿದ್ದರೆ 112ಕ್ಕೆ ಸ್ಪೀಕರ್‌ನಲ್ಲಿ ಕರೆ ಮಾಡಿ ಆಪರೇಟರ್ ಸೂಚನೆಯಂತೆ ಸಿಪಿಆರ್ ಪ್ರಾರಂಭಿಸಿ. ವೀಡಿಯೊಗಾಗಿ ಕಾಯಬೇಡಿ.",
        "ಉಸಿರಾಟ ಸಾಮಾನ್ಯವಾಗಿದೆ ಮತ್ತು ಅವರು ಪ್ರತಿಕ್ರಿಯಿಸುತ್ತಿದ್ದಾರೆಯೇ ಎಂದು ಆಪರೇಟರ್‌ಗೆ ತಿಳಿಸಿ. ಬದಲಾವಣೆ ಇದ್ದರೆ ತಕ್ಷಣ ತಿಳಿಸಿ.",
    ),
    "ml": (
        "ഇപ്പോൾ ശ്വസിക്കാൻ ബുദ്ധിമുട്ടുണ്ടെങ്കിൽ ഉടൻ 112 വിളിക്കുക. സ്പീക്കർ ഓണാക്കി നിങ്ങൾ കാണുന്നത് പറയുക.",
        "ആദ്യം 112 വിളിക്കുക. സുരക്ഷിതമാണെങ്കിൽ സംസാരിച്ച് തോളിൽ മെല്ലെ തട്ടുക. പ്രതികരണമില്ലെങ്കിൽ നെഞ്ച് ക്രമമായി ചലിക്കുന്നുണ്ടോ എന്ന് നോക്കുകയും ശ്വാസത്തിന്റെ ശബ്ദം കേൾക്കുകയും ചെയ്യുക. ഇടയ്ക്കിടെ വായുവിനായി പിടയുന്നത് സാധാരണ ശ്വാസമല്ല.",
        "അവർ ഇപ്പോൾ ഉണർന്നിരിക്കുകയും നിങ്ങളോട് പ്രതികരിക്കുകയും ചെയ്യുന്നുണ്ടോ?",
        "അവർ സാധാരണ ശ്വസിക്കുന്നുണ്ടോ, വായുവിനായി പിടയുകയാണോ, അതോ ശ്വാസമില്ലേ?",
        "പ്രതികരണമില്ലാതെ സാധാരണ ശ്വാസവുമില്ലെങ്കിൽ 112 സ്പീക്കറിൽ വിളിച്ച് ഓപ്പറേറ്ററുടെ നിർദേശത്തോടെ സിപിആർ തുടങ്ങുക. വീഡിയോയ്ക്കായി കാത്തിരിക്കരുത്.",
        "ശ്വാസം സാധാരണയാണെന്നും അവർ പ്രതികരിക്കുന്നുണ്ടോ എന്നും ഓപ്പറേറ്ററോട് പറയുക. മാറ്റമുണ്ടെങ്കിൽ ഉടൻ അറിയിക്കുക.",
    ),
}


def breathing_reply(state, language, turn, history, *, follows_up, opening=False):
    """Return a direct answer and one specific question while breathing is unresolved."""
    emergency, identify, responsive_question, breathing_question, cpr, normal_reply = COPY[language]
    if opening and state.get("breathing_resolved"):
        return None
    check = state.get("breathing_check")
    if check is None and not state.get("breathing_resolved") and (follows_up or opening):
        if any(BREATHING_TROUBLE.search(message) for message in history):
            check = {}
    if check is None and not BREATHING_TROUBLE.search(turn):
        return None
    check = dict(check or {})
    response = check.get("responsive")
    breathing = check.get("breathing")
    answer = turn.lower().strip(" .!?")
    if not follows_up:
        if UNRESPONSIVE.search(turn) or (check.get("pending") == "responsive" and answer in {"no", "नहीं", "లేదు", "இல்லை", "ಇಲ್ಲ", "ഇല്ല"}):
            response = False
        elif RESPONSIVE.search(turn) or (check.get("pending") == "responsive" and answer in {"yes", "हाँ", "అవును", "ஆம்", "ಹೌದು", "അതെ"}):
            response = True
        if ABNORMAL.search(turn):
            breathing = "abnormal"
        elif re.search(r"\b(?:breathing normally|normal breathing)\b", turn, re.IGNORECASE):
            breathing = "normal"
    if breathing == "normal":
        state.pop("breathing_check", None)
        state.update(guidance_topic="general", pending=None, breathing_resolved=True)
        return normal_reply, ""
    pending = "responsive" if response is None else "breathing"
    state.update(mode="active", guidance_topic="breathing", pending=None, breathing_resolved=False,
                 breathing_check={"responsive": response, "breathing": breathing, "pending": pending})
    if response is False and breathing == "abnormal":
        state.update(guidance_topic="cpr", patient_group="unknown", awaiting_age=False)
        return cpr, ""
    if follows_up and IDENTIFY.search(turn):
        return identify, breathing_question if response is not None else responsive_question
    return emergency, breathing_question if response is not None else responsive_question

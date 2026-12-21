"""Small cited, multilingual safety library for Maharashtra. No private report access."""

import math
import re
import unicodedata
from collections import Counter
from datetime import UTC, date, datetime

AUTHORITY = "Maharashtra State Disaster Management Authority"
BASE = "https://sdma.maharashtra.gov.in/en/"
REVIEW = "2026-12-19"
VALID_UNTIL = "2027-06-19"
VERSION = "2026.12.1"
INDEX = {"en": 0, "hi": 1, "mr": 2}

# Entries are concise paraphrases. Translations are local, not official editions.
CARDS = {
    "flood": (
        ("Flood safety", "बाढ़ से सुरक्षा", "पुरापासून संरक्षण"),
        (
            "Keep out of moving floodwater, even if it looks shallow. Do not drive into a flooded street. Discard food touched by floodwater.",
            "बहते बाढ़ के पानी में न उतरें, चाहे वह उथला लगे। पानी से भरी सड़क पर गाड़ी न चलाएँ। बाढ़ के पानी के संपर्क में आया भोजन फेंक दें।",
            "पुराचे पाणी उथळ वाटले तरी वाहत्या पाण्यात उतरू नका. पाणी साचलेल्या रस्त्यावरून गाडी चालवू नका. पुराचे पाणी लागलेले अन्न टाकून द्या.",
        ),
        (
            "flood",
            "floods",
            "flooded",
            "flooding",
            "floodwater",
            "floodwaters",
            "flash flood",
            "बाढ़",
            "बाढ",
            "पूर",
            "पुरात",
            "पुराचे",
            "पुराच्या",
            "पुरापासून",
            "जलभराव",
        ),
    ),
    "earthquake": (
        (
            "Earthquake safety indoors",
            "भूकंप के दौरान घर में सुरक्षा",
            "भूकंपाच्या वेळी घरात सुरक्षित राहा",
        ),
        (
            "If you are indoors during shaking, drop down, take cover under a nearby sturdy table and hold on. Stay clear of glass. Wait until the shaking ends and it is safe to leave.",
            "भूकंप के समय घर में हों तो नीचे झुकें, पास की मज़बूत मेज़ के नीचे शरण लें और उसे पकड़े रहें। काँच से दूर रहें। झटके रुकने और बाहर जाने का रास्ता सुरक्षित होने तक अंदर ही रहें।",
            "भूकंपाच्या वेळी घरात असाल तर खाली वाका, जवळच्या मजबूत टेबलाखाली आसरा घ्या आणि ते घट्ट धरून ठेवा. काचेपासून दूर राहा. हादरे थांबून बाहेर जाणे सुरक्षित होईपर्यंत आतच राहा.",
        ),
        (
            "earthquake",
            "earthquakes",
            "quake",
            "tremor",
            "tremors",
            "भूकंप",
            "भूकम्प",
            "भूकंपात",
            "भूकंपाच्या",
            "भूकंपाचे",
            "भूकंपापासून",
            "भूकंपाचा",
            "भूकंपामुळे",
        ),
    ),
    "landslide": (
        ("Landslide signs", "भूस्खलन के संकेत", "दरड कोसळण्याची चिन्हे"),
        (
            "Watch for falling rocks, new cracks and sinking buildings. Move away from the path of a landslide and valleys below it without delay.",
            "गिरते पत्थरों, नई दरारों और धँसती इमारतों पर ध्यान दें। भूस्खलन के रास्ते और उसके नीचे की घाटियों से तुरंत दूर जाएँ।",
            "दगड पडणे, नवीन भेगा आणि इमारती खचणे यांकडे लक्ष द्या. दरड कोसळण्याच्या मार्गापासून आणि त्याखालील दऱ्यांपासून लगेच दूर जा.",
        ),
        (
            "landslide",
            "landslides",
            "rockfall",
            "mudslide",
            "भूस्खलन",
            "भूस्खलनात",
            "भूस्खलनाच्या",
            "दरड",
            "दरडी",
            "दरडीत",
        ),
    ),
    "cyclone": (
        ("Cyclone warnings", "चक्रवात की चेतावनी", "चक्रीवादळाचा इशारा"),
        (
            "Follow official cyclone warnings. A sudden lull as the centre passes can be temporary. Stay inside during that lull because strong winds can return from the opposite direction.",
            "चक्रवात की आधिकारिक चेतावनियों पर ध्यान दें। चक्रवात का केंद्र गुजरने पर कुछ देर शांति हो सकती है। इस दौरान बाहर न जाएँ। विपरीत दिशा से फिर तेज़ हवाएँ चल सकती हैं।",
            "चक्रीवादळाबाबत अधिकृत सूचनांकडे लक्ष द्या. वादळाचा मध्यभाग जाताना काही काळ वारा थांबू शकतो. या काळात बाहेर पडू नका. विरुद्ध दिशेने पुन्हा जोराचा वारा वाहू शकतो.",
        ),
        (
            "cyclone",
            "cyclones",
            "hurricane",
            "typhoon",
            "चक्रवात",
            "चक्रीवादळ",
            "चक्रीवादळात",
            "चक्रीवादळाचा",
            "चक्रीवादळाच्या",
            "चक्रवाती",
        ),
    ),
    "wildfire": (
        ("Forest fire prevention", "जंगल की आग की रोकथाम", "वणवा प्रतिबंध"),
        (
            "Report an unattended or spreading forest fire immediately to fire services and local forest officials. Keep lit cigarettes and matches away from vegetation.",
            "जंगल में लावारिस या फैलती आग दिखे तो तुरंत दमकल और स्थानीय वन अधिकारियों को सूचित करें। जलती सिगरेट और माचिस को पेड़-पौधों से दूर रखें।",
            "जंगलात लक्ष नसलेली किंवा पसरत जाणारी आग दिसल्यास अग्निशमन दलाला आणि स्थानिक वन अधिकाऱ्यांना त्वरित कळवा. पेटती सिगारेट आणि काडी झाडाझुडपांपासून दूर ठेवा.",
        ),
        (
            "wildfire",
            "wildfires",
            "forest fire",
            "forest fires",
            "jungle fire",
            "वनाग्नि",
            "जंगल की आग",
            "जंगल में आग",
            "वणवा",
            "वनवा",
            "वणव्यापासून",
            "जंगलातील आग",
            "जंगलात आग",
        ),
    ),
}
CARDS.update(
    {
        "heat": (
            ("Extreme heat", "भीषण गर्मी", "उष्णतेची लाट"),
            (
                "Avoid strenuous outdoor work in peak heat, especially noon to 3 pm. Never leave a child or pet in a parked vehicle.",
                "तेज़ गर्मी में, खासकर दोपहर 12 से 3 बजे, बाहर भारी काम से बचें। खड़ी गाड़ी में बच्चे या पालतू जानवर को न छोड़ें।",
                "कडक उन्हात, विशेषतः दुपारी १२ ते ३, बाहेर जड काम टाळा. उभ्या वाहनात मुले किंवा पाळीव प्राणी ठेवू नका.",
            ),
            (
                "heat",
                "extreme heat",
                "heatwave",
                "heat wave",
                "लू",
                "गर्मी",
                "उष्णता",
                "उष्णतेची लाट",
            ),
        ),
        "drought": (
            ("Drought planning", "सूखे की तैयारी", "दुष्काळाचे नियोजन"),
            (
                "Ask your local agriculture office about crops that need less water and whether drip or sprinkler irrigation suits your farm.",
                "कम पानी वाली फसलों और खेत के लिए उपयुक्त टपक या फव्वारा सिंचाई पर स्थानीय कृषि कार्यालय की सलाह लें।",
                "कमी पाणी लागणारी पिके आणि ठिबक किंवा तुषार सिंचनाबाबत स्थानिक कृषी कार्यालयाचा सल्ला घ्या.",
            ),
            ("drought", "dry spell", "सूखा", "सूखे", "दुष्काळ", "अवर्षण"),
        ),
        "storm": (
            ("Thunderstorms and lightning", "आंधी और बिजली", "वादळ आणि वीज"),
            (
                "When you hear thunder, go inside a substantial building. Stay away from isolated trees and avoid using corded phones.",
                "गरज सुनते ही पक्की इमारत के अंदर जाएँ। अकेले पेड़ से दूर रहें और तार वाले फोन का उपयोग न करें।",
                "गडगडाट ऐकू येताच पक्क्या इमारतीत जा. एकट्या झाडापासून दूर राहा आणि तार असलेला फोन वापरू नका.",
            ),
            (
                "storm",
                "storms",
                "lightning",
                "thunderstorm",
                "thunder",
                "बिजली",
                "आंधी",
                "वीज",
                "गडगडाट",
            ),
        ),
    }
)
FALLBACK = (
    "No current, unambiguous guidance for this question. Check official local advice. For emergencies in India, call 112.",
    "इस सवाल के लिए स्पष्ट और अद्यतन निर्देश उपलब्ध नहीं हैं। स्थानीय प्रशासन की सलाह देखें। भारत में आपातकाल के लिए 112 पर कॉल करें।",
    "या प्रश्नासाठी स्पष्ट व अद्ययावत मार्गदर्शन उपलब्ध नाही. स्थानिक प्रशासनाच्या सूचना पाहा. भारतात आपत्कालीन मदतीसाठी 112 वर कॉल करा.",
)


def library(language: str) -> list[dict]:
    i = INDEX[language]
    return [
        {
            "hazard": hazard,
            "title": title[i],
            "text": content[i],
            "publisher": "India Meteorological Department"
            if hazard == "storm"
            else AUTHORITY
            if hazard != "wildfire"
            else "District Gadchiroli, Government of Maharashtra",
            "url": "https://mausam.imd.gov.in/Forecast/mcmarq/mcmarq_data/dos-donts-ts20252.pdf"
            if hazard == "storm"
            else BASE + "dos-and-donts/"
            if hazard != "wildfire"
            else "https://gadchiroli.gov.in/forest-fire/",
            "jurisdiction": "Maharashtra, India",
            "language": language,
            "version": VERSION,
            "reviewed_at": REVIEW,
            "valid_until": VALID_UNTIL,
        }
        for hazard, (title, content, _) in CARDS.items()
    ]


def normalize(text: str) -> str:
    return " ".join(
        re.sub(
            r"[^\w\u0900-\u097f]+|[।॥]",
            " ",
            unicodedata.normalize("NFC", text.casefold()),
        ).split()
    )


def embedding(text: str) -> Counter:
    """Sparse character trigram embedding normalized to unit length."""
    vec = Counter(
        gram
        for w in normalize(text).split()
        for gram in ((" " + w + " ")[i : i + 3] for i in range(len(w)))
        if len(gram) == 3
    )
    norm = math.sqrt(sum(x * x for x in vec.values()))
    return Counter({k: v / norm for k, v in vec.items()})


def similarity(a: Counter, b: Counter) -> float:
    return sum(v * b[k] for k, v in a.items())


def retrieve(
    language: str, query: str = "", *, today: date | None = None, cards=None
) -> dict:
    today = today or datetime.now(UTC).date()
    rows = (
        library(language)
        if cards is None
        else [x for x in cards if x["language"] == language]
    )

    def abstain(reason):
        return {"guides": [], "reason": reason, "fallback": FALLBACK[INDEX[language]]}

    if query.strip():
        clean = " " + normalize(query) + " "
        topics = {
            h
            for h, (_, _, words) in CARDS.items()
            if any(" " + normalize(w) + " " in clean for w in words)
        }
        if len(topics) > 1:
            return abstain("conflict")
        if not topics or any(
            " " + w + " " in clean
            for w in (
                "dose",
                "treatment",
                "medicine",
                "address",
                "route",
                "routes",
                "predict",
                "forecast",
                "when",
                "where",
                "will",
                "today",
                "insurance",
                "compensation",
                "injury",
                "दवा",
                "रास्ता",
                "कहाँ",
                "कब",
                "औषध",
                "मार्ग",
                "कधी",
                "कुठे",
                "आज",
            )
        ):
            return abstain("unsupported")
        rows = [r for r in rows if r["hazard"] in topics]
        query_vec = embedding(query)
        rows.sort(
            key=lambda r: similarity(
                query_vec, embedding(r["title"] + " " + r["text"])
            ),
            reverse=True,
        )
    if not rows:
        return abstain("unsupported")
    if any(not r["reviewed_at"] <= today.isoformat() <= r["valid_until"] for r in rows):
        return abstain("outdated")
    if len({r["hazard"] for r in rows}) != len(rows):
        return abstain("conflict")
    return {"guides": rows, "reason": None, "fallback": None}


def contacts(language: str) -> list[dict]:
    return [
        {
            "name": names[INDEX[language]],
            "number": number,
            "url": BASE,
            "publisher": AUTHORITY,
        }
        for number, names in (
            ("112", ("Emergency services", "आपातकालीन सेवाएँ", "आपत्कालीन सेवा")),
            ("108", ("Ambulance", "एम्बुलेंस", "रुग्णवाहिका")),
            (
                "1070",
                ("Disaster response and relief", "आपदा सहायता", "आपत्ती मदत व बचाव"),
            ),
        )
    ]


# District directory entries. Coordinates are approximate campus references only.
HOSPITALS = {
    "Pune": [
        ("jehangir", "Jehangir Hospital", "32 Sassoon Road, Pune", 18.53038, 73.87666),
        ("kamla", "Kamla Nehru Hospital", "Mangalwar Peth, Pune", 18.52294, 73.86212),
        (
            "aundh",
            "Aundh Government Hospital",
            "Vidyapeeth Road, Aundh, Pune",
            None,
            None,
        ),
    ],
    "Nagpur": [
        (
            "gmch",
            "Government Medical College and Hospital",
            "Medical Square, Nagpur",
            21.12600,
            79.09700,
        ),
        ("daga", "Daga Memorial Hospital", "Gandhibagh, Nagpur", 21.15313, 79.10345),
        (
            "iggmc",
            "Indira Gandhi Government Medical College and Hospital",
            "Central Avenue Road, Nagpur",
            21.15343,
            79.09397,
        ),
    ],
    "Mumbai": [
        ("kem", "KEM Hospital", "Acharya Donde Marg, Parel, Mumbai", 19.0017, 72.8418),
        ("jj", "J J Hospital", "J J Marg, Nagpada, Mumbai", 18.96383, 72.83478),
        (
            "stgeorge",
            "St George Hospital",
            "Fort, near CSMT, Mumbai",
            18.94069,
            72.83788,
        ),
    ],
}


def facilities(region: str) -> list[dict]:
    domain, publisher = {
        "Pune": ("pune.gov.in/en", "District Pune"),
        "Mumbai": ("mumbaicity.gov.in/en", "Mumbai City Collectorate"),
        "Nagpur": ("nagpur.gov.in", "District Nagpur"),
    }[region]
    return [
        {
            "id": code,
            "name": name,
            "location": addr,
            "lat": lat,
            "lng": lng,
            "kind": "hospital",
            "capacity": None,
            "url": f"https://{domain}/public-utility-category/hospitals/",
            "publisher": publisher,
            "reviewed_at": "2026-12-21" if region == "Nagpur" else REVIEW,
        }
        for code, name, addr, lat, lng in HOSPITALS[region]
    ]

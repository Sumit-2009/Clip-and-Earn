"""Display-only Hindi transcription helpers. Word clocks always stay with the source."""

import re
import unicodedata
from functools import lru_cache

ROMAN = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
        "k kh g gh ng ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split(),
    )
)
VOWELS = dict(
    zip(
        "अआइईउऊऋएऐओऔऑािीुूृेैोौॉंँः।०१२३४५६७८९",
        "a aa i ee u oo ri e ai o au o a i i u oo ri e ai o au o n n h . 0 1 2 3 4 5 6 7 8 9".split(),
    )
)
LEXICON = dict(
    pair.split("=")
    for pair in """
भाई=bhai भाइयों=bhaiyon ये=ye यह=ye वह=woh वो=woh क्या=kya यार=yaar हुआ=hua हुए=hue गई=gayi
हो=ho गया=gaya गयी=gayi किया=kiya नहीं=nahi मैंने=maine मैं=main तुम=tum हमें=humein क्यों=kyun
है=hai हैं=hain एक=ek तो=to हैना=haina अब=ab कैसे=kaise ऐसे=aise अभी=abhi यहाँ=yahan यहां=yahan
बहुत=bahut फिर=phir सही=sahi में=mein बस=bas देखो=dekho मतलब=matlab लेकिन=lekin क्योंकि=kyunki
पहले=pehle करना=karna करते=karte वाला=wala चाहिए=chahiye उसके=uske और=aur भी=bhi दोस्तो=dosto
दोस्तों=dosto गेम=game गेमिंग=gaming लेवल=level लास्ट=last मैच=match किल=kill क्लच=clutch
वीडियो=video लाइक=like चैनल=channel सब्सक्राइब=subscribe यूट्यूब=YouTube इंडिया=India हिंदी=Hindi
कंप्यूटर=computer मोबाइल=mobile पुलिस=police आज=aaj साथ=saath आप=aap था=tha थी=thi थे=the
हुआ=hua यही=yahi फिर=phir इसको=isko इसकी=iski बिल्कुल=bilkul तोड़=tod थोड़ा=thoda
आगे=aage कहते=kehte करती=karti करते=karte कर=kar रहे=rahe लिए=liye कोई=koi होता=hota
होगा=hoga रही=rahi ऐसे=aise सबसे=sabse बिना=bina मैं=main मेरा=mera मेरी=meri मुझसे=mujhse
होते=hote मुझे=mujhe अपने=apne उसे=use जाना=jana होगी=hogi वीर=veer रहे=rahe
वीडियोज=videos फाइनल=final लाइव=live राउंड=round प्लेयर=player चैट=chat टीम=team चैनल=channel
स्कोर=score शॉट=shot रिएक्शन=reaction प्ले=play जीता=jeeta हार=haar गया=gaya प्रोग्रामिंग=programming
""".split()
)
TOKEN = re.compile(r"[a-zA-Z0-9_+#'’-]+|[\u0900-\u0963\u0966-\u097f]+")


def latin(word):
    if word in LEXICON:
        return LEXICON[word]
    result = ""
    pending = False
    for ch in unicodedata.normalize("NFD", word):
        if ch == "्":
            pending = False
            continue
        if ch == "़":
            if result.endswith(("j", "ph", "k")):
                result = re.sub(r"(j|ph|k)$", lambda m: {"j": "z", "ph": "f", "k": "q"}[m[0]], result)
            continue
        if pending and (ch in ROMAN or ch in "ंँः"):
            result += "a"
        result += ROMAN.get(ch, VOWELS.get(ch, ch))
        pending = ch in ROMAN
    return result


@lru_cache(maxsize=16)
def mapping(vocabulary):
    pairs = {}
    for line in vocabulary.splitlines():
        left, _, right = line.partition("=")
        if TOKEN.fullmatch(left.strip()) and 0 < len(right.strip()) <= 40 and not re.search(r"[{}\\]", right):
            pairs[left.strip().casefold()] = right.strip()
    return pairs


def display(text, style, first=True):
    roman = style.get("caption_script") == "roman"
    custom = mapping(style.get("vocabulary", "")) if style.get("corrections", True) else {}

    def token(m):
        w = m[0]
        if w.casefold() in custom:
            return custom[w.casefold()]
        if not roman or not "\u0900" <= w[0] <= "\u097f":
            return w
        r = latin(w)
        if first and not text[: m.start()].strip():
            return r[:1].upper() + r[1:]
        return r

    return TOKEN.sub(token, text).replace("।", ".") if roman else TOKEN.sub(token, text) if custom else text

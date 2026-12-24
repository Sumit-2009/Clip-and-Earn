"""English, Hindi and Hinglish lexicons used by the local (no-API) moment detector.

They are deliberately transparent: every score the engine reports can be traced
back to a phrase or a measured audio/visual signal.
"""
from __future__ import annotations

STOPWORDS = set("""
a about above after again against all am an and any are aren't as at be because been before being below between
both but by can can't cannot could couldn't did didn't do does doesn't doing don't down during each few for from
further had hadn't has hasn't have haven't having he he'd he'll he's her here here's hers herself him himself his
how how's i i'd i'll i'm i've if in into is isn't it it's its itself let's me more most mustn't my myself no nor
not of off on once only or other ought our ours ourselves out over own same shan't she she'd she'll she's should
shouldn't so some such than that that's the their theirs them themselves then there there's these they they'd
they'll they're they've this those through to too under until up very was wasn't we we'd we'll we're we've were
weren't what what's when when's where where's which while who who's whom why why's with won't would wouldn't you
you'd you'll you're you've your yours yourself yourselves um uh uhm hmm yeah yes okay ok like just really gonna
wanna got get gets going know mean right well oh actually literally kind sort thing things stuff lot also even
still back now go went come came say said says one two
every ever never always something anything everything nothing someone anyone everyone people person time times
day days today year years week weeks thing make made makes making take took takes want wants wanted need needs
think thought thinks look looking looked feel felt little much many good great first last next sure maybe
probably pretty around another start started right whole part kind true basically definitely course
okay alright guys gonna talk talking tell told show welcome thank thanks listening yeah yep nope wait
""".split())

FILLERS = ["um", "uh", "uhm", "erm", "hmm", "you know", "i mean", "like,", "sort of", "kind of"]

DANGLING_START = {"and", "but", "so", "because", "or", "which", "also", "then", "plus", "although", "though",
                  "cause", "'cause", "anyway"}
PRONOUN_START = {"he", "she", "they", "it", "this", "that", "these", "those", "him", "her", "them", "there"}
BACKREF = ["as i said", "like i said", "like i mentioned", "as i mentioned", "earlier", "going back to",
           "the other thing", "that's why i", "what i said"]

HOOK_PHRASES = ["imagine", "listen", "here's the thing", "here's why", "here is why", "the truth is", "the secret",
                "nobody talks about", "no one talks about", "nobody tells you", "the biggest mistake", "stop",
                "you need to", "you have to", "you should", "the reason", "what if", "did you know", "have you ever",
                "the problem is", "the craziest", "the best", "the worst", "this is why", "let me tell you",
                "i'll tell you", "unpopular opinion", "hot take", "most people", "everyone thinks", "never",
                "number one", "the first thing"]
SURPRISE = ["wait", "what", "no way", "oh my god", "oh my gosh", "holy", "insane", "crazy", "unbelievable",
            "i can't believe", "are you serious", "you're kidding", "shocked", "wow", "whoa", "what the", "bro what",
            "how did", "omg", "seriously", "plot twist"]
LAUGH = ["haha", "hahaha", "lol", "lmao", "[laughter]", "(laughs)", "laughing", "that's hilarious", "so funny",
         "i'm dying", "dead", "hilarious", "hehe", "funniest"]
OPINION = ["i think", "i believe", "honestly", "in my opinion", "to be honest", "the truth is", "overrated",
           "underrated", "i hate", "i love", "i disagree", "i agree", "controversial", "should never", "should always",
           "the problem with", "i'm convinced", "nobody should"]
EMOTION = ["love", "hate", "scared", "afraid", "cried", "crying", "tears", "angry", "furious", "happy", "sad",
           "devastated", "excited", "amazing", "terrible", "horrible", "beautiful", "heart", "proud", "grateful",
           "hurt", "pain", "lonely", "fear", "anxious", "depressed", "hope", "dream", "passion", "regret", "sorry",
           "miss", "lost", "died", "death", "family", "mom", "dad"]
INFO = ["because", "the reason", "how to", "step", "means", "which means", "for example", "for instance", "percent",
        "%", "data", "research", "study", "studies", "the key", "important", "first", "second", "third", "finally",
        "strategy", "framework", "lesson", "learned", "tip", "trick", "rule", "principle", "explain", "works",
        "actually", "fact", "science", "result", "results", "money", "million", "billion", "thousand"]
STORY = ["i remember", "one time", "one day", "when i was", "years ago", "back then", "so i", "and then",
         "happened", "story", "told me", "i was like", "she was like", "he was like", "we were", "i walked",
         "the first time", "last week", "last year", "that night", "suddenly", "all of a sudden", "turns out",
         "ended up", "next thing", "in the end"]
MOTIVATION = ["you can", "never give up", "keep going", "believe", "discipline", "success", "fail", "failure",
              "goal", "goals", "dream", "work hard", "grind", "mindset", "change your life", "consistency",
              "hustle", "comfort zone", "excuses", "growth"]
BUSINESS = ["business", "company", "startup", "revenue", "profit", "customers", "market", "marketing", "sales",
            "product", "investor", "investors", "funding", "growth", "scale", "brand", "ceo", "founder", "money",
            "deal", "strategy", "team", "hire", "hiring"]
GAMING = ["let's go", "lets go", "no way", "clutch", "gg", "bro", "dude", "oh my god", "what was that", "run",
          "go go go", "get him", "behind you", "he's there", "shoot", "shot", "headshot", "died", "dead", "killed",
          "kill", "win", "won", "lost", "lose", "victory", "insane", "noob", "lag", "glitch", "bug", "boss",
          "level", "respawn", "ammo", "help", "watch this", "look at this", "yes", "nooo", "noo", "why",
          "are you kidding", "rage", "trolling", "speedrun", "first try", "one shot", "low health"]
GTA = ["cops", "cop", "police", "wanted", "stars", "five stars", "heist", "chase", "getaway", "mission", "car",
       "crash", "crashed", "bank", "robbery", "rob", "drive", "driving", "motorcycle", "helicopter", "plane",
       "jail", "busted", "wasted", "vice city", "leonida", "gang", "money", "store", "gun", "explosion"]
RAGE = ["i hate this", "are you kidding me", "why", "what is this", "this game", "trash", "unbelievable",
        "come on", "seriously", "every time", "broken", "ridiculous", "stupid", "rigged"]
FAIL = ["nooo", "noo", "oh no", "died", "dead", "wasted", "busted", "fail", "failed", "missed", "lost", "crash",
        "crashed", "fell", "oops", "my bad", "what happened"]
WIN = ["let's go", "lets go", "yes", "we did it", "won", "win", "victory", "clutch", "gg", "first try", "got him",
       "easy", "made it", "escaped"]
SCARE = ["what was that", "oh my god", "jumpscare", "scared", "scary", "ahh", "aah", "behind me", "nope",
         "terrified", "jumped"]
PROFANITY = ["fuck", "fucking", "shit", "damn", "hell", "bitch", "ass", "wtf", "crap", "bullshit"]
META = ["welcome back", "welcome to the", "thanks for watching", "thank you for watching", "thanks for listening",
         "thank you so much for listening", "see you next", "see you in the next", "subscribe", "like and subscribe",
         "hit the bell", "smash that like", "that's all for today", "today we are talking about",
         "today we're talking about", "in today's video", "in this episode", "sponsored by", "this video is sponsored",
         "link in the description", "patreon", "promo code", "before we get started", "let's get into it"]
INTENSIFIERS =["so", "very", "really", "extremely", "insanely", "absolutely", "completely", "totally",
                "literally", "super", "crazy"]

STYLE_HASHTAGS = {
    "podcast": ["podcast", "podcastclips"], "gaming": ["gaming", "gamingclips"], "interview": ["interview"],
    "educational": ["learn", "education"], "reaction": ["reaction"], "business": ["business", "entrepreneur"],
    "motivation": ["motivation", "mindset"], "storytelling": ["storytime"], "general": [],
}

# Hindi and code-switched speech. Keep script variants together for local scoring.
STOPWORDS.update("hai hain tha thi aur phir bhi toh mein ye woh kar hai ek se ka ke ki ko तो है हैं था थी के की और में ये एक को से भी पर".split())
HOOK_PHRASES += ["socho agar", "kya aap jaante", "asli wajah", "pata hai", "soch ke dekho",
                 "क्या आपको पता", "कल्पना करो", "असली वजह", "सबसे बड़ी गलती", "सोचो अगर"]
INFO += ["kyunki", "iska matlab", "udaharan", "kaise kare", "क्योंकि", "उदाहरण", "इसका मतलब", "तरीका"]
STORY += ["ek din", "fir kya hua", "एक बार", "एक दिन", "फिर क्या हुआ"]
SURPRISE += ["kya ho gaya", "kaise hua", "arey yaar", "kya baat hai", "arre bhai",
             "क्या हो गया", "ये कैसे हुआ", "अरे भाई", "क्या बात है", "कमाल"]
GAMING += ["banda peeche", "revive kar", "cover de", "goli chala", "last banda", "हेडशॉट", "क्लच",
           "पीछे देख", "कवर दे", "रिवाइव", "आखिरी बंदा"]
WIN += ["jeet gaye", "jeet gaya", "kya clutch", "जीत गए", "जीत गया", "बचा लिया"]
FAIL += ["haar gaye", "mar gaya", "out ho gaya", "मर गया", "हार गए", "आउट हो गया"]
RAGE += ["kya kar raha", "lag ho raha", "क्या कर रहा", "गुस्सा", "क्या बकवास"]
SCARE += ["darr gaya", "dar gaya", "डर गया", "डर लग रहा"]

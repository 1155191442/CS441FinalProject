"""Run with:  python test_scrub.py   (or: python -m pytest test_scrub.py)"""
from scrub import scrub, scrub_detail, split_sentences, normalize, word_count

# (title, text, substrings that must be gone, substrings that must survive)
REMOVE_CASES = [
    ("Great speaker",
     "Sounds great.I received this speaker for free in exchange for my honest review.Battery lasts 8 hours.",
     ["exchange", "free", "honest"], ["Sounds great.", "Battery lasts 8 hours."]),
    ("Nice hub", "Works well. Disclosure: I was sent a free unit for review. Ports are tight.",
     ["Disclosure", "sent", "free unit"], ["Works well.", "Ports are tight."]),
    ("Nice hub", "Works well. All opinions are my own. Ports are tight.", ["opinions are my own"], ["Ports are tight."]),
    ("Nice hub", "Works well. I was not required to write a positive review. Ports are tight.",
     ["required"], ["Works well.", "Ports are tight."]),
    ("Nice hub", "Works well. Ports are tight. Thanks, Amazon Vine!", ["Vine", "Thanks"], ["Ports are tight."]),
    ("Vine review: nice hub", "Works well.", ["Vine"], ["Works well."]),
    ("Nice hub (received free for review)", "Works well.", ["free", "review"], ["Nice hub"]),
    ("Nice hub", "They literally rock!* sample provided for review.", ["sample"], ["They literally rock!"]),
    ("Nice hub", "Build is solid.-------------DISCLOSURE-------------I was supplied a sample of these "
     "headphones for test and evaluation, and I promised that my review is fair and honest with no bias.",
     ["DISCLOSURE", "sample", "supplied"], ["Build is solid."]),
    ("Nice hub", "Good sound.[Sample provided for review]", ["Sample"], ["Good sound."]),
    ("Nice hub", "Courtesy of the Amazon Vine program, I have received a Pure Jongo S3 for review. It is loud.",
     ["Courtesy", "Vine"], ["It is loud."]),
    ("Nice hub", "I got this from Anker Inc. in exchange for a review. It is loud.", ["Anker", "exchange"], ["It is loud."]),
    ("Nice hub", "It is loud. The manufacturer sent me this unit to try. Bass is weak.", ["sent me"], ["It is loud.", "Bass is weak."]),
    ("Nice hub", "It is loud. If I had paid for this I would return it. Bass is weak.", ["paid"], ["Bass is weak."]),
    ("Nice hub", "It is loud. [This review was collected as part of a promotion.]", ["promotion"], ["It is loud."]),
    ("Nice hub", "It is loud. I received this as a Tech Insider Network member. Bass is weak.", ["Insider"], ["Bass is weak."]),
    ("Nice hub", "It is loud. This speaker (which I received free for review) has weak bass.", ["free"], ["It is loud.", "has weak bass"]),
    ("Nice hub", "FEATURES:USB Version: 3.0, 2.0, 1.1I was supplied a sample for the purpose of review.",
     ["supplied"], ["FEATURES:USB Version: 3.0, 2.0, 1.1"]),
    ("Nice hub", "Great product!!Disclaimer: I was provided a free copy for testing.", ["Disclaimer"], ["Great product!!"]),
    ("Nice hub", "WARRANTY:1 YearSample provided for review.", ["Sample"], ["WARRANTY:1 Year"]),
    ("Nice hub", "It is loud. Sunvallytek actually sent me this hub to test. Bass is weak.", ["sent me"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I received this item for free to test it, and I have!!! Bass is weak.", ["free"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I accepted them for review thinking I would pass them on. Bass is weak.", ["for review"], ["Bass is weak."]),
    ("Nice hub", "I needed an adapter, and luckily this one came available for review. It works well.", ["for review"], ["It works well."]),
    ("Nice hub", "It is tidy. The Brainwavz S1 was presented for review, but at this price it is a go. Bass is weak.", ["for review"], ["Bass is weak."]),
    ("Nice hub", "It is loud. My 'for review' unit came without a manual. Bass is weak.", ["for review"], ["Bass is weak."]),
    ("Nice hub", "I was super excited to receive their M2 Bluetooth 2.1 Speaker for review. Bass is weak.", ["for review"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I took the offer to see and review them. Bass is weak.", ["offer"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I recieved this product to test out and review. Bass is weak.", ["recieved"], ["Bass is weak."]),
    ("Nice hub", "A forum member on the Monster team chose me as one of the people to review the Pro Copper. Bass is weak.", ["chose me"], ["Bass is weak."]),
    ("Nice hub", "I had the chance to receive and review the Joby stand. Bass is weak.", ["chance"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I had the opportunity to try this for two weeks. Bass is weak.", ["opportunity"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I review everything as if I paid for it. Bass is weak.", ["as if"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I received an Extra Large version of this case to try out. Bass is weak.", ["Extra Large"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I received this item from OXA to give it a review. Bass is weak.", ["OXA"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I have received this USB hub from Sharkk as a product test, and I love it. Bass is weak.", ["Sharkk"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I received my remote as part of the test program. Bass is weak.", ["remote"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I received this device from Anker on the premise that I would give my personal opinion. Bass is weak.", ["Anker"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I was recently asked by Learning Resources to test out the new Luna. Bass is weak.", ["Luna"], ["Bass is weak."]),
    ("Nice hub", "It is loud. When the manufacturer asked if I would also review their speaker, I agreed. Bass is weak.", ["agreed"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I had to check with the manufacturer, who had asked me to test these. Bass is weak.", ["asked"], ["Bass is weak."]),
    ("Nice hub", "It is loud. iClever offered me a review keyboard. Bass is weak.", ["iClever"], ["Bass is weak."]),
    ("Nice hub", "It is loud. Product provided by Oxa.", ["Oxa"], ["It is loud."]),
    ("Nice hub", "It is loud. I thank the manufacturer for a pair to review. Bass is weak.", ["thank"], ["Bass is weak."]),
    ("Nice hub", "It is loud. He gave me a set of Turbine Pro Golds to take home and review, and I did. Bass is weak.", ["Turbine"], ["Bass is weak."]),
    ("Nice hub", "It is loud. This is my opinion after receiving and testing this product myself.", ["receiving"], ["It is loud."]),
    ("Nice hub", "It is loud. I was told I did not need to review it but I am happy to do so. Bass is weak.", ["told"], ["Bass is weak."]),
    ("Nice hub", "It is loud. These are my honest feelings about the item. Bass is weak.", ["honest"], ["Bass is weak."]),
    ("Nice hub", "It is loud. My sample came in white. Bass is weak.", ["white"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I received the test product in a padded envelope. Bass is weak.", ["envelope"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I was not paid for my opinion and have no affiliation with the maker. Bass is weak.", ["affiliation"], ["Bass is weak."]),
    ("Nice hub", "It is loud. The design that I have for review has black leather on top. Bass is weak.", ["leather"], ["Bass is weak."]),
    ("Nice hub", "It is loud. So when the opportunity came my way to test a real waterproof player I was ready. Bass is weak.", ["waterproof"], ["Bass is weak."]),
    ("Nice hub", "It is loud. I had to review it within 3 weeks so I did not have much time. Bass is weak.", ["weeks"], ["Bass is weak."]),
    ("Nice hub", "It&#8217;s loud. I received this product at a discount in exchange for my honest and unbiased review.",
     ["discount", "unbiased", "&#8217;"], ["It\u2019s loud."]),
]
# text that must come back untouched (apart from normalisation)
KEEP_CASES = [
    "The hands-free mode works well and other reviews agree.",
    "I bought this at Best Buy last week. Bass is strong, and the sample rate goes to 96 kHz.",
    "You give up some bass in exchange for portability.",
    "To be honest, I expected more. I exchanged it for the larger model.",
    "Free shipping with Prime. The app is a free download.",
    "It gives me about 8 hours of battery. The grapevine says a new model is coming.",
    "I tested it for a week. Overall, I would buy it again.",
    "Use the scroll wheel on the back of the camera to zoom on the shot for review.",
    "As soon as you finish the shot, it is available for review on the LCD.",
    "Tracks can be dumped to a computer for review later. Now that I have had it a year, time for review.",
    "I received this speaker in the mail, and was excited to try it out on all of our devices.",
    "I plugged it in the first day that I received the package just to test it out.",
    "I received it last week and decided to write a review. I asked them to try to reproduce my problem.",
    "The sample rate is fine and my sample photos look sharp. There is no connection until you pair it.",
    "I received it on Monday and I have to give it a great review. It was hard to review at first.",
]


def test_remove():
    for title, text, gone, stay in REMOVE_CASES:
        t, x, removed = scrub(title, text)
        out = t + " \\n " + x
        for g in gone:
            assert g.lower() not in out.lower(), (g, out)
        for s in stay:
            assert s in out, (s, out)
        assert removed, (title, text)


def test_keep():
    for text in KEEP_CASES:
        t, x, removed = scrub("Nice hub", text)
        assert x == normalize(text), (text, x, removed)
        assert removed == "" and t == "Nice hub"


def test_idempotent_and_types():
    for title, text, _, _ in REMOVE_CASES:
        t, x, _ = scrub(title, text)
        assert scrub(t, x) == (t, x, "")
    assert scrub(None, float("nan")) == ("", "", "")
    assert word_count("a b  c") == 3


def test_gates_change_nothing():
    """The literal gates are only a speed-up: results must be identical with them switched off."""
    import scrub as S
    texts = [(t, x) for t, x, _, _ in REMOVE_CASES] + [("Nice hub", x) for x in KEEP_CASES]
    gated = [S.scrub_detail(t, x) for t, x in texts]
    S.USE_GATES = False
    try:
        plain = [S.scrub_detail(t, x) for t, x in texts]
    finally:
        S.USE_GATES = True
    assert gated == plain


def test_split():
    assert split_sentences("Works great.I received it. Fine") == ["Works great.", "I received it.", "Fine"]
    assert split_sentences("Sold by Anker Inc. in 2013. Good") == ["Sold by Anker Inc. in 2013.", "Good"]


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)

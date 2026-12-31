"""Glass: the caption style measured frame by frame from the owner's reel Dd76h-2RpSv (2026-12-31). It uses the Every Word
font and glass letters (p1m/graphics/everyword.py) with its own rules:

  colour says what the word means   money and good news green, bad news red, everything else aqua or blue
  white words in three weights      thin connecting words, medium, bold for the words that carry a little weight
  hologram graphics                 p1m/graphics/hologram.py, on the word that names the thing

Never tilted, never in perspective (owner: "I do not like the tilted/perspective captions")."""
from __future__ import annotations

import re

# (light over a dark picture, deep over a bright one), measured on the reel
PAIRS: dict[str, tuple[str, str]] = {
    "green": ("#54DC44", "#1F7A3E"), "lime": ("#B8FF4E", "#2C8F3C"), "red": ("#F0514C", "#A3141B"),
    "aqua": ("#AAF2E8", "#2F93A8"), "cyan": ("#9CDCEA", "#2B7F9E"), "blue": ("#8CC8F6", "#2560C0"),
    "navy": ("#6FA8F0", "#1E1A45"), "sand": ("#DCD8B4", "#8E8AA0"),
}
NEUTRAL = ("aqua", "blue", "cyan")
THIN, MEDIUM, BOLD, BIG = 400, 500, 600, 600
TRACKING = -0.05

BAD = set("""stop stops stopped stopping lose loses losing lost loss losses fail fails failed failing failure mistake mistakes wrong worst
worse bad problem problems expensive overpriced waste wasted wasting risk risky danger dangerous pain painful struggle struggling broke debt
dead death fear afraid scared hate quit quitting stress stressed stressful scam scams avoid never nothing nobody isn't aren't don't doesn't didn't
won't can't cannot wasn't weren't shouldn't no not opposite difficult impossible sick injury injured hurt bully bullies bullied late behind
missing miss missed reject rejected denied lies liar ugly dirty broken crash crisis suck sucks sucked awful terrible horrible garbage trash
boring annoying annoyed angry worry worried worries lazy weak nightmare""".split())
GOOD = set("""money dollar dollars cash profit profits profitable income revenue paid earn earned earning earnings save saves saved saving savings
free sales grow grows growing growth business possible win wins winning winner success successful best great rich wealth wealthy value worth
equity bonus discount off approved guaranteed gain gains percent million millions billion thousand thousands results scale scales scaling
opportunity invest investing investment refund""".split())


def _w(t: str) -> str:
    return re.sub(r"[^\w'$%]", "", t.lower().replace("’", "'"))


def meaning(text: str) -> str:
    """'bad', 'good' or 'neutral' for a big word (or a short run of them)."""
    ws = [_w(w) for w in text.split()]
    if any(re.match(r"\$\d", w) or w.endswith("%") for w in ws):
        return "good"
    if any(w in BAD for w in ws):
        return "bad"
    return "good" if any(w in GOOD for w in ws) else "neutral"


def pair_for(text: str, k: int, neutral: list[tuple[str, str]] | None = None) -> tuple[str, str]:
    """The colour pair of the k-th big word: by meaning first, else the neutral ones in turn (the brand's, when given)."""
    m = meaning(text)
    if m == "bad":
        return PAIRS["red"]
    if m == "good":
        return PAIRS["green" if k % 2 else "lime"]
    cols = neutral or [PAIRS[n] for n in NEUTRAL]
    return cols[k % len(cols)]


THIN_WORDS = set("""a an the and or but so of to in on at for with from by as is are was were be been am it it's its i i'm im my me you your you're
we we're our they their he she his her this that these those if when then than how what who which do does did has have had can will
would could just very more a's there here into over about up out""".split())


def white_weight(text: str) -> int:
    """Thin for connecting words, bold for a word that carries something."""
    ws = [_w(w) for w in text.split()]
    return THIN if all(w in THIN_WORDS for w in ws) else BOLD

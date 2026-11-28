"""Pattern catalogs used to classify rules text (Comprehensive Rules 113).

Every catalog is an ordered tuple of ``(variant name, regex)``. A text may
match several entries of a catalog (multi-label). Catalogs are plain data so
new patterns can be added without touching the classifier (Open/Closed).

Variant names must be unique inside their catalog and human readable: they
become feature names in the UVL models.
"""

from __future__ import annotations

import re

Catalog = tuple[tuple[str, "re.Pattern[str]"], ...]


def _catalog(*entries: tuple[str, str]) -> Catalog:
    return tuple((name, re.compile(rx, re.IGNORECASE)) for name, rx in entries)


# --- Triggered abilities (rule 603): "[When/Whenever/At] [condition], [effect]"
TRIGGER_CONDITIONS = _catalog(
    ("Enters the battlefield", r"\benters?\b(?! the battlefield tapped)"),
    ("Leaves the battlefield", r"\bleaves? the battlefield\b"),
    ("Dies", r"\bdies?\b|put into a graveyard from the battlefield"),
    ("Is put into a graveyard", r"put into (a|your|an opponent's|its owner's) graveyard"),
    ("Attacks", r"\battacks?\b|\bis attacking\b"),
    ("Blocks", r"\bblocks?\b|\bis blocked\b|\bbecomes blocked\b"),
    ("Deals combat damage", r"deals? combat damage"),
    ("Deals damage", r"\bdeals? (noncombat )?damage\b"),
    ("Is dealt damage", r"\bis dealt damage\b|\bare dealt damage\b|\bis dealt\b"),
    ("Casts a spell", r"\bcasts?\b"),
    ("Spell is countered", r"\bis countered\b"),
    ("Draws a card", r"\bdraws?\b"),
    ("Discards a card", r"\bdiscards?\b"),
    ("Gains or loses life", r"\b(gains?|loses?) life\b"),
    ("Becomes tapped", r"\bbecomes? tapped\b|\bis tapped\b|\bbecomes? untapped\b"),
    ("Becomes the target", r"becomes? the target"),
    ("Is turned face up", r"turned face up"),
    ("Is sacrificed", r"\bis sacrificed\b|\bsacrifices?\b"),
    ("Counter is placed", r"counters? (is|are) (put|placed)"),
    ("Taps for mana", r"\btaps? .* for mana\b"),
    ("Plays a land", r"\bplays? (a|an|one or more|another) lands?\b"),
    ("Cycles a card", r"\bcycles?\b|\bcycled\b"),
    ("Chaos or planar event", r"chaos ensues|\bplaneswalk|\bencounter\b|set this scheme in motion|\bcrank\b|\babandon\b"),
    ("Fights or exploits", r"\bfights?\b|\bexploits?\b|\bexerts?\b"),
    ("Controls no permanents", r"\byou control no\b|\byou have no\b|\bcontrols? no\b|\bhave no cards\b"),
    ("Day or night", r"\b(day|night) becomes\b|becomes? (day|night)"),
    ("Dice or coin", r"\brolls?\b|\bflips?\b"),
    ("Counters change", r"\bcounters? (is|are) removed\b|puts? one or more .* counters?|\bcounters?\b"),
    ("Cards change zone", r"\b(leave|leaves|put into) (exile|your graveyard|a graveyard|the graveyard)|\bcards? (is|are) put\b|\bone or more cards\b"),
    ("Becomes attached", r"becomes? attached|\bunattached\b"),
    ("Level or status change", r"\bbecomes? (level|monstrous|renowned|a monster)|tempts you|\bcommits? a crime\b|\bbecomes? (the )?(monarch|saddled|plotted)"),
    ("End of combat", r"\bend of combat\b"),
    ("Beginning of upkeep", r"beginning of .*\bupkeep\b"),
    ("Beginning of draw step", r"beginning of .*\bdraw step\b"),
    ("Beginning of combat", r"beginning of .*\bcombat\b"),
    ("Beginning of end step", r"beginning of .*\bend step\b|beginning of the end of combat"),
    ("Beginning of main phase", r"beginning of .*\bmain phase\b|beginning of .*precombat|beginning of .*postcombat"),
    ("Beginning of turn", r"beginning of .*\bturn\b|beginning of each (turn|player)"),
)

# --- Activated abilities (rule 602): "[Cost]: [Effect]" -----------------------
ACTIVATION_COSTS = _catalog(
    ("Tap this permanent", r"\{T\}|\btap (this|~)\b"),
    ("Untap this permanent", r"\{Q\}"),
    ("Mana payment", r"\{[0-9XWUBRGCSP/]+\}"),
    ("Sacrifice as a cost", r"\bsacrifice\b"),
    ("Discard as a cost", r"\bdiscard\b"),
    ("Pay life", r"\bpay \d+ life\b|\bpay x life\b|\bpay life\b"),
    ("Exile as a cost", r"\bexile\b"),
    ("Remove counters", r"\bremove\b.*\bcounters?\b"),
    ("Return as a cost", r"\breturn\b"),
    ("Tap other permanents", r"\btap (an? |two |three |x )?(untapped|other)\b"),
    ("Put counters as a cost", r"\bput\b.*\bcounters?\b"),
    ("Loyalty cost", r"^[+\u2212\u2013-]?\s*\[?[+\u2212\u2013-]?(\d+|X)\]?$"),
    ("Reveal as a cost", r"\breveal\b"),
    ("Mill as a cost", r"\bmill\b|\bputs?\b.*\bgraveyard\b"),
)

# --- Effects (keyword actions, rule 701, plus common wording) -----------------
EFFECTS = _catalog(
    ("Destroy", r"\bdestroys?\b"),
    ("Exile", r"\bexiles?\b"),
    ("Counter", r"\bcounters? (target|that|it|all|each)\b"),
    ("Create", r"\bcreates?\b|\bput (a|an|\w+) [^.]*tokens?\b"),
    ("Draw", r"\bdraws?\b"),
    ("Discard", r"\bdiscards?\b"),
    ("Deal damage", r"\bdeals? (\d+|x|that much|twice)?\s*(\w+ )?damage\b|\bdeals? damage\b"),
    ("Gain life", r"\bgains? (\d+|x|that much)? ?life\b|\bgains? life\b"),
    ("Lose life", r"\bloses? (\d+|x|that much)? ?life\b|\bloses? life\b"),
    ("Mill", r"\bmills?\b|\bputs? the top .* into .* graveyard\b"),
    ("Search", r"\bsearch(es)? (your|its controller's|target|their|that player's|an opponent's)? ?(library|graveyard)\b|\bsearch\b"),
    ("Shuffle", r"\bshuffles?\b"),
    ("Return to hand", r"\breturn[s]? [^.]* to (its owner's|their owner's|your|owner's) hand\b"),
    ("Return from graveyard", r"\breturns? [^.]* from [^.]*graveyard\b"),
    ("Put counters", r"\bputs? [^.]*\bcounters?\b|\bremoves? [^.]*\bcounters?\b|\bdistribute\b"),
    ("Pump", r"\bgets? [+\u2212\u2013-][\dX]+/[+\u2212\u2013-][\dX]+|\bgets? [+\u2212\u2013-][\dX]+/[+\u2212\u2013-]"),
    ("Becomes or animates", r"\bbecomes?\b"),
    ("Put onto battlefield or library", r"\bonto the battlefield\b|\bon top of\b|\bon the bottom of\b|\binto (its owner's|their owner's|your|that player's) library\b"),
    ("Cast or play", r"\byou may (cast|play)\b|\bcast (it|that|target)\b|\bplay (it|that)\b"),
    ("Level up", r"^level \d+"),
    ("Grant abilities", r"\b(gains?|have|has)\b (?!life)[a-z]"),
    ("Tap", r"\btaps? (target|all|up to|that|each)\b"),
    ("Untap", r"\buntaps? \b"),
    ("Sacrifice", r"\bsacrifices?\b"),
    ("Add mana", r"\badd (one|two|three|\{|x|an amount|that much)"),
    ("Scry", r"\bscry\b"),
    ("Surveil", r"\bsurveil\b"),
    ("Regenerate", r"\bregenerate\b"),
    ("Prevent damage", r"\bprevent\b"),
    ("Fight", r"\bfights?\b"),
    ("Goad", r"\bgoad"),
    ("Copy", r"\bcopy\b|\bcopies\b"),
    ("Attach", r"\battach(es)?\b"),
    ("Gain control", r"\bgains? control\b|\bcontrol of\b"),
    ("Reveal", r"\breveals?\b|\blook at\b|\blooks at\b"),
    ("Choose", r"\bchoose\b|\bchooses\b"),
    ("Transform", r"\btransforms?\b|\bphases? out\b|\bmeld\b"),
    ("Restrict", r"\bcan't\b|\bcannot\b|\bdoesn't untap\b|\bdon't untap\b"),
    ("Additional turn or phase", r"\bextra turn\b|\badditional (combat|turn)\b"),
    ("Vote or coin flip", r"\bvote\b|\bflip a coin\b|\broll\b"),
)

# --- Replacement effects (rule 614) -------------------------------------------
REPLACEMENT_PATTERNS = _catalog(
    ("Instead", r"\binstead\b"),
    ("Skip", r"\bskip\b"),
    ("Enters tapped", r"enters the battlefield tapped|enter the battlefield tapped"),
    ("Enters with counters", r"enters the battlefield with|enter the battlefield with"),
    ("As it enters", r"^as .*\benters?\b"),
    ("Enters as a copy", r"enter(s)? (the battlefield )?as a copy"),
    ("Would event", r"\bwould\b"),
    ("Prevention", r"\bprevent\b"),
)

# --- Static abilities (rule 604) ----------------------------------------------
STATIC_PATTERNS = _catalog(
    ("Aura or equipment bonus", r"^(enchanted|equipped|fortified) \w+( you control| an opponent controls)? (gets?|has|have|can|can't|doesn't|attacks|loses|is|are)"),
    ("Modifies power and toughness", r"\b(gets?|get) [+\u2212\u2013-][\dX]+/[+\u2212\u2013-][\dX]+"),
    ("Grants abilities", r"\b(have|has|gains?)\b (?!life)[a-z]"),
    ("Restriction", r"\bcan't\b|\bcannot\b|\bdoesn't untap\b|\bdon't untap\b|\bcan block only\b|\bcan attack only\b"),
    ("Permission", r"\bcan attack as though\b|\bcan block as though\b|\bmay (play|cast)\b|\bcan be blocked\b|\bas though\b"),
    ("Cost modification", r"\bcosts? (\{[^}]+\}|\d+|x)+ (less|more)\b|\bcost (less|more)\b|\bcosts? \{"),
    ("Alternative or additional cost", r"rather than pay|as an additional cost|you may pay .* rather"),
    ("Conditional", r"\bas long as\b|\bif you control\b|\bif an opponent controls\b|\bduring your turn\b|\bduring each\b|\bunless\b|\bonly if\b|\bonly during\b"),
    ("Characteristic-defining", r"\bpower (and toughness )?(is|are) equal to\b|\bpower and toughness are each equal\b|\bis (all|every) colors?\b|\bis colorless\b"),
    ("Affects other permanents", r"^(other |all |each )?[\w\s,]*?(creatures?|lands?|permanents?|artifacts?|enchantments?|spells?|players?)( you control| your opponents control| your opponents)? (get|have|has|can|can't|cost|enter|doesn't|don't|attack|block|gain)"),
    ("Play restriction", r"\bplay (only|no more)\b|\bcast .* only\b|\bactivate only\b|\bcan't be cast\b"),
    ("Protection or hexproof grant", r"\bprotection from\b|\bhexproof\b|\bshroud\b"),
    ("Mana or lands", r"\bmana\b|\blands? you control\b|\bplay an additional land\b"),
    ("Reveal or information", r"\breveal\b|\blook at\b|\bplay with .* revealed\b|\bplay with the top card\b"),
    ("Forced combat", r"attacks each (combat|turn)|able to block|blocks? each (combat|turn)|must (attack|block)"),
    ("Optional untap", r"choose not to untap|doesn't untap|don't untap"),
    ("Level up stats", r"^level \d|^\{TK\}|^\d+/\d+$|^\[?\d+/\d+\]?$"),
    ("Enters as a copy", r"enter the battlefield as a copy|as a copy of"),
    ("Control change", r"\byou control (enchanted|equipped)\b|\bgain control\b"),
    ("Tribal lord", r"\b(other )?[A-Z][a-z]+s? (creatures? )?you control (get|have)"),
)

# Fallback names (unmatched lines).
OTHER_TRIGGER = "Other trigger"
OTHER_COST = "Other cost"
OTHER_EFFECT = "Other effect"
OTHER_REPLACEMENT = "Other replacement"
OTHER_STATIC = "Other static"

# -*- coding: utf-8 -*-
"""Claude Wrapped: the 17 profiles, one character each.

The profile is computed, not chosen: everyone with the same habits gets the same profile, so people can compare
("I'm a Night Owl, you?"). Each signal gets a score: below its threshold `lo` it is under 1; at `lo` it is 1, and
it grows on a log scale up to 2 at `hi`. The highest score wins, even below 1; ties go to the profile listed first.
With fewer than 150 messages, the profile is the Rising Star.
"""
from __future__ import division

import math

# id, FR title, EN title, FR short, EN short, FR tagline, EN tagline
CATALOG = [
    ('crameur', 'Le Crameur de tokens', 'The Token Burner', 'Crameur de tokens', 'Token Burner',
     'Quelque part, un datacenter tourne rien que pour toi.', 'Somewhere, a datacenter is running just for you.'),
    ('accro', 'L\u2019Accro', 'The Addict', 'Accro', 'Addict',
     'Claude te voit plus souvent que ta famille.', 'Claude sees you more often than your family does.'),
    ('flemmard', 'Le Flemmard de luxe', 'The Luxury Slacker', 'Flemmard de luxe', 'Luxury Slacker',
     'Tu \u00e9cris une ligne, Claude fait la journ\u00e9e.', 'You write one line, Claude does the whole day.'),
    ('dictateur', 'Le Petit Dictateur', 'The Tiny Tyrant', 'Petit Dictateur', 'Tiny Tyrant',
     'Tu coupes Claude en pleine phrase. Il a pris l\u2019habitude.', 'You cut Claude off mid-sentence. It\u2019s used to it.'),
    ('charretier', 'Le Charretier', 'The Sailor Mouth', 'Charretier', 'Sailor Mouth',
     'Tu parles \u00e0 Claude comme \u00e0 ton imprimante. Il ne t\u2019en veut pas.', 'You talk to Claude like it\u2019s your printer. No hard feelings.'),
    ('noctambule', 'Le Noctambule', 'The Night Owl', 'Noctambule', 'Night Owl',
     'Quand tout le monde dort, toi tu construis avec Claude.', 'While everyone sleeps, you build with Claude.'),
    ('automatiseur', 'L’Automatiseur', 'The Automator', 'Automatiseur', 'Automator',
     'Tu as appris à Claude à travailler sans toi.', 'You taught Claude to work without you.'),
    ('chef_orchestre', 'Le Chef d’orchestre', 'The Conductor', 'Chef d’orchestre', 'Conductor',
     'Tes outils, Claude les fait tous jouer ensemble.', 'Claude gets all your tools playing together.'),
    ('leve_tot', 'Le Lève-tôt', 'The Early Bird', 'Lève-tôt', 'Early Bird',
     'Le café n’est pas encore chaud que Claude bosse déjà.', 'The coffee isn’t even hot and Claude is already at work.'),
    ('weekend', 'Le Pro du week-end', 'The Weekend Warrior', 'Pro du week-end', 'Weekend Warrior',
     'Le week-end ? Le meilleur moment pour avancer.', 'Weekends? The best time to get things done.'),
    ('marathonien', 'Le Marathonien', 'The Marathoner', 'Marathonien', 'Marathoner',
     'Pas un jour sans Claude. Ou presque.', 'Not a day without Claude. Almost.'),
    ('explorateur', 'L’Explorateur', 'The Explorer', 'Explorateur', 'Explorer',
     'Tu envoies Claude fouiller le web à ta place.', 'You send Claude to dig through the web for you.'),
    ('conteur', 'Le Conteur', 'The Storyteller', 'Conteur', 'Storyteller',
     'Tu donnes le contexte, tout le contexte. Claude adore.', 'You give context, all of it. Claude loves it.'),
    ('minimaliste', 'Le Minimaliste', 'The Minimalist', 'Minimaliste', 'Minimalist',
     'Trois mots te suffisent. Claude comprend le reste.', 'Three words are enough. Claude gets the rest.'),
    ('curieux', 'Le Curieux', 'The Curious Mind', 'Curieux', 'Curious Mind',
     'Tu poses des questions. Beaucoup. C’est comme ça qu’on avance.', 'You ask questions. Lots. That’s how you get ahead.'),
    ('batisseur', 'Le Bâtisseur', 'The Builder', 'Bâtisseur', 'Builder',
     'Une ligne après l’autre, tu construis pour de vrai.', 'Line after line, you actually build things.'),
    ('etoile', 'L’Étoile montante', 'The Rising Star', 'Étoile montante', 'Rising Star',
     'Tu débutes avec Claude, et ça se voit déjà.', 'You’re just getting started, and it already shows.'),
]
BY_ID = {c[0]: c for c in CATALOG}

# id -> (lo, hi): where the signal starts to count, and where it is extreme
RANGES = {
    'crameur': (1500, 60000),          # API-equivalent value, USD
    'accro': (250, 2000),              # hours together
    'flemmard': (25, 150),             # Claude actions per message you typed
    'dictateur': (2, 12),              # times you interrupted Claude, per 100 messages
    'charretier': (4, 40),             # swear words per 1000 messages
    'noctambule': (0.10, 0.35),        # share of messages between midnight and 5 am
    'automatiseur': (20, 1500),        # scheduled task runs
    'chef_orchestre': (5, 40),         # connectors used
    'leve_tot': (0.16, 0.40),          # share of messages between 5 am and 9 am
    'weekend': (0.32, 0.65),           # share of messages on Saturday and Sunday
    'marathonien': (21, 200),          # best streak, in days
    'explorateur': (3000, 150000),     # browser actions + web searches and reads
    'conteur': (220, 1200),            # median message length, characters
    'minimaliste': (1 / 50, 1 / 15),   # 1 / median message length
    'curieux': (0.30, 0.75),           # share of messages with a question mark
    'batisseur': (30000, 3000000),     # lines of code added
}


def signals(s):
    msgs = max(1, s['volume']['messages'])
    hrs = s.get('hours') or [0] * 24
    med = max(1, s['volume'].get('median_chars') or 1)
    pol = s['politeness']
    return {
        'crameur': s['tokens']['cost_usd'],
        'accro': s['time']['hours'],
        'flemmard': s['claude']['actions'] / msgs,
        'dictateur': 100 * pol.get('interrupts', 0) / msgs,
        'charretier': 1000 * sum((pol.get('swears') or {}).values()) / msgs,
        'noctambule': s['night']['share'],
        'automatiseur': s['time']['scheduled_runs'],
        'chef_orchestre': len(s.get('connectors') or []),
        'leve_tot': sum(hrs[5:9]) / msgs,
        'weekend': s.get('weekend_share') or 0,
        'marathonien': s['streak']['best'],
        'explorateur': s['tools']['browser'] + s['tools']['web'],
        'conteur': med,
        'minimaliste': 1 / med,
        'curieux': s['politeness']['questions'] / msgs,
        'batisseur': s['claude'].get('lines_added') or 0,
    }


def score(v, lo, hi):
    if v <= 0:
        return 0.0
    if v < lo:
        return v / lo
    return 1 + math.log(v / lo) / math.log(hi / lo)


def rank(s):
    """[(id, score)] from best to worst, without the fallback."""
    sig = signals(s)
    order = [c[0] for c in CATALOG if c[0] in RANGES]
    sc = [(k, score(sig[k], *RANGES[k])) for k in order]
    return sorted(sc, key=lambda x: (-round(x[1], 6), order.index(x[0])))


def pick(s, forced=None):
    """(main id, [other ids that also qualify, best first, up to 2])"""
    r = rank(s)
    if forced in BY_ID:
        main = forced
    elif s['volume']['messages'] < 150 or not r:
        main = 'etoile'
    else:
        main = r[0][0]
    others = [k for k, v in r if v >= 1 and k != main][:2]
    return main, others

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude Wrapped, step 2: render.

Turns stats.json (+ an optional story.json written by Claude) into one
self-contained HTML deck, claude-wrapped.html. Open it in any browser.

Usage:
  python3 render.py --dir ./claude-wrapped            # reads stats.json, story.json, prompts.json there
  python3 render.py --dir ./claude-wrapped --out ~/Desktop/claude-wrapped.html

Standard library only. Python 3.8 or newer.
"""
from __future__ import print_function

import argparse
import collections
import html
import json
import os
import re
import sys
from datetime import datetime, date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import profiles  # noqa: E402
ASSETS = os.path.normpath(os.path.join(HERE, '..', 'assets'))

MONTHS = {
    'fr': ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'],
    'en': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
}
MONTHS_SHORT = {
    'fr': ['Janv.', 'Févr.', 'Mars', 'Avr.', 'Mai', 'Juin', 'Juil.', 'Août', 'Sept.', 'Oct.', 'Nov.', 'Déc.'],
    'en': ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
}
DAYS = {
    'fr': ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'],
    'en': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
}
WORDS = {
    'fr': {2: 'deux', 3: 'trois', 4: 'quatre', 5: 'cinq', 6: 'six', 7: 'sept', 8: 'huit', 9: 'neuf', 10: 'dix'},
    'en': {2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine', 10: 'ten'},
}
LANGS = [
    ('Markdown', ('.md', '.mdx')), ('Python', ('.py', '.ipynb')), ('TypeScript', ('.ts', '.tsx')),
    ('JavaScript', ('.js', '.jsx', '.mjs', '.cjs')), ('HTML', ('.html', '.htm')), ('CSS', ('.css', '.scss')),
    ('JSON', ('.json',)), ('Swift', ('.swift',)), ('Go', ('.go',)), ('Rust', ('.rs',)), ('Java', ('.java',)),
    ('Kotlin', ('.kt',)), ('Ruby', ('.rb',)), ('PHP', ('.php',)), ('SQL', ('.sql',)), ('Shell', ('.sh', '.zsh', '.bash')),
    ('YAML', ('.yml', '.yaml')), ('Vue', ('.vue',)), ('Svelte', ('.svelte',)), ('C / C++', ('.c', '.h', '.cpp', '.hpp')),
    ('C#', ('.cs',)), ('CSV', ('.csv',)), ('Text', ('.txt',)),
]


def esc(s):
    return html.escape(str(s if s is not None else ''), quote=False)


def attr(s):
    return html.escape(str(s if s is not None else ''), quote=True)


def fr_typo(text):
    text = text.replace("'", '\u2019')
    text = re.sub(r'[ \t]+([:;!?\u00bb])', '\u00a0\\1', text)
    text = re.sub(r'\u00ab[ \t]*', '\u00ab\u00a0', text)
    text = re.sub(r'(\d) (h|%|\$|€|M)(?=[\s,.;:)]|$)', '\\1\u00a0\\2', text)
    return text


def en_typo(text):
    return text.replace("'", '\u2019')


def typo_html(h, fr):
    parts = re.split(r'(<script.*?</script>|<style.*?</style>|<[^>]+>)', h, flags=re.S)
    f = fr_typo if fr else en_typo
    for i in range(0, len(parts), 2):
        parts[i] = f(parts[i])
    return ''.join(parts)


def load(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


class Deck(object):
    def __init__(self, stats, story, prompts, config):
        self.s, self.st, self.cfg = stats, story or {}, config or {}
        self.prompts = [p[1] for p in (prompts or [])]
        self.lang = (self.st.get('lang') or stats.get('lang_guess') or 'fr').lower()[:2]
        if self.lang not in ('fr', 'en'):
            self.lang = 'en'
        self.fr = self.lang == 'fr'
        per = stats['period']
        self.year = per.get('year')
        self.first = datetime.fromisoformat(per['first'])
        self.last = datetime.fromisoformat(per['last'])
        self.today = date.fromisoformat(per['today'])
        self.name = (self.st.get('name') or stats.get('account_name') or '').strip()
        self.captions = self.st.get('captions') or {}
        self._proj = None
        self._prof = None
        # discreet: no project, conversation or file names anywhere (for posting a screen recording)
        self.discreet = bool(self.st.get('discreet'))

    # ---------- words and numbers
    def t(self, fr, en):
        return fr if self.fr else en

    def n(self, x):
        s = '{:,}'.format(int(round(x or 0)))
        return s.replace(',', '\u00a0') if self.fr else s

    def money(self, usd):
        usd = float(usd or 0)
        step = 100 if usd >= 10000 else (10 if usd >= 1000 else 1)
        v = int(round(usd / step) * step)
        return (self.n(v) + '\u00a0$') if self.fr else ('$' + self.n(v))

    def big(self, x):
        x = float(x or 0)
        if x >= 1e9:
            v = round(x / 1e9, 1 if x < 1e10 else 0)
            v = int(v) if v == int(v) else v
            s = str(v).replace('.', ',') if self.fr else str(v)
            return s + self.t(' milliards', ' billion')
        if x >= 1e6:
            v = round(x / 1e6, 1 if x < 1e7 else 0)
            v = int(v) if v == int(v) else v
            s = str(v).replace('.', ',') if self.fr else str(v)
            return s + self.t('\u00a0M', 'M')
        return self.n(x)

    def pct(self, x):
        v = int(round((x or 0) * 100))
        return '%d\u00a0%%' % v if self.fr else '%d%%' % v

    def hours(self, h):
        h = float(h or 0)
        v = self.n(h) if h >= 10 else (('%.1f' % h).replace('.', ',') if self.fr else '%.1f' % h)
        return v + '\u00a0h'

    def hour(self, h):
        if self.fr:
            return '%d\u00a0h' % h
        return 'midnight' if h == 0 else ('noon' if h == 12 else ('%d AM' % h if h < 12 else '%d PM' % (h - 12)))

    def hm(self, dt):
        if self.fr:
            return '%d\u00a0h\u00a0%02d' % (dt.hour, dt.minute)
        h = dt.hour % 12 or 12
        return '%d:%02d %s' % (h, dt.minute, 'AM' if dt.hour < 12 else 'PM')

    def day(self, d, weekday=True, year=False, cap=False):
        if isinstance(d, str):
            d = date.fromisoformat(d[:10])
        if self.fr:
            s = ('%s %d %s' % (DAYS['fr'][d.weekday()], d.day, MONTHS['fr'][d.month - 1])) if weekday else (
                '%d %s' % (d.day, MONTHS['fr'][d.month - 1]))
            if d.day == 1:
                s = s.replace(' 1 ', ' 1er ') if weekday else s.replace('1 ', '1er ', 1)
            if year:
                s += ' %d' % d.year
        else:
            s = ('%s, %s %d' % (DAYS['en'][d.weekday()], MONTHS['en'][d.month - 1], d.day)) if weekday else (
                '%s %d' % (MONTHS['en'][d.month - 1], d.day))
            if year:
                s += ', %d' % d.year
        return (s[:1].upper() + s[1:]) if cap else s

    def word_num(self, k):
        return WORDS[self.lang].get(k, self.n(k))

    def count(self, rx):
        try:
            c = re.compile(rx, re.I)
        except re.error:
            c = re.compile(re.escape(rx), re.I)
        return sum(len(c.findall(t)) for t in self.prompts)

    def cnt(self, value, pre='', suf=''):
        """Attributes that make a big number count up when its slide appears."""
        return ' data-count="%d" data-pre="%s" data-suf="%s"' % (int(round(value or 0)), attr(pre), attr(suf))

    def cap(self, sid, default):
        c = self.captions.get(sid)
        return esc(c) if c else default

    # ---------- derived things
    def period_label(self):
        a = self.day(self.first.date(), weekday=False)
        b = self.day(self.last.date(), weekday=False)
        return a + ' \u2192 ' + b

    def sources_label(self):
        if self.st.get('sources_label'):
            return self.st['sources_label']
        m = self.s['sources']['messages']
        has_cw = m.get('cowork', 0) > 0
        has_code = any(k != 'cowork' and v > 0 for k, v in m.items())
        parts = (['Claude Code'] if has_code else []) + (['Cowork'] if has_cw else [])
        return self.t(' et ', ' and ').join(parts) or 'Claude'

    def this_year(self, cap=True):
        s = self.t('cette année', 'this year') if self.year else self.t('au total', 'all in all')
        return (s[:1].upper() + s[1:]) if cap else s

    def year_label(self):
        return str(self.year) if self.year else self.t('Ton année', 'Your year')

    def projects(self):
        if self._proj is not None:
            return self._proj
        self._unmatched = [0.0, 0, []]
        convs = self.s.get('conversations') or []
        groups = self.st.get('projects') or []
        G = collections.OrderedDict()
        if groups:
            for g in groups:
                G[g['name']] = [0.0, 0, 0]
            for c in convs:
                hay = '%s %s' % (c.get('title') or '', c.get('folder') or '')
                for g in groups:
                    try:
                        ok = re.search(g.get('match') or re.escape(g['name']), hay, re.I)
                    except re.error:
                        ok = g['name'].lower() in hay.lower()
                    if ok:
                        v = G[g['name']]
                        v[0] += c['hours']; v[1] += c['messages']; v[2] += 1
                        break
                else:
                    self._unmatched[0] += c['hours']; self._unmatched[1] += 1
                    self._unmatched[2].append((c['hours'], c.get('title') or ''))
        else:
            names = collections.defaultdict(collections.Counter)
            for c in convs:
                title = (c.get('title') or '').strip()
                key = re.sub(r'[^\w]+', ' ', title.lower()).strip()
                if not key:
                    continue
                names[key][title] += 1
                v = G.setdefault(key, [0.0, 0, 0])
                v[0] += c['hours']; v[1] += c['messages']; v[2] += 1
            G = collections.OrderedDict((names[k].most_common(1)[0][0], v) for k, v in G.items())
        out = [(k, v[0], v[1], v[2]) for k, v in G.items() if v[0] >= 0.5]
        out.sort(key=lambda x: -x[1])
        self._proj = out
        return out

    def signature(self):
        ph = self.st.get('phrases') or {}
        sig = ph.get('signature')
        if sig and sig.get('label'):
            c = sig.get('count')
            if c is None:
                c = self.count(sig.get('regex') or r'\b%s\b' % re.escape(sig['label']))
            return sig['label'], c
        top = (self.s.get('phrases') or {}).get('top_short') or []
        if top:
            return top[0][0], top[0][1]
        return None, 0

    def chips(self):
        ph = self.st.get('phrases') or {}
        out = []
        for ch in ph.get('chips') or []:
            if not ch.get('label'):
                continue
            c = ch.get('count')
            if c is None:
                c = self.count(ch.get('regex') or r'\b%s\b' % re.escape(ch['label']))
            out.append((ch['label'], c))
        out.sort(key=lambda x: -x[1])
        if not out:
            sig = self.signature()[0]
            out = [(a, b) for a, b in (self.s.get('phrases') or {}).get('top_short') or [] if a != sig][:6]
        return [x for x in out if x[1] > 0][:6]

    def profile(self):
        """(title, tagline, [(value, label)] x3) of the computed profile; see profiles.py."""
        if self._prof is None:
            forced = (self.st.get('profile') or {}).get('id')
            pid, others = profiles.pick(self.s, forced)
            self._prof = (pid, others)
        pid = self._prof[0]
        c = profiles.BY_ID[pid]
        return (c[1] if self.fr else c[2]), (c[5] if self.fr else c[6]), self.profile_stats(pid)

    def profile_id(self):
        self.profile()
        return self._prof[0]

    def profile_others(self):
        self.profile()
        return [profiles.BY_ID[k][3 if self.fr else 4] for k in self._prof[1]]

    def character(self, pid=None):
        try:
            with open(os.path.join(ASSETS, 'characters', (pid or self.profile_id()) + '.svg'), encoding='utf-8') as fh:
                return fh.read().strip()
        except (IOError, OSError):
            return ''

    def profile_stats(self, pid):
        s = self.s
        hrs = s['hours']
        peak = (self.hour(hrs.index(max(hrs))), self.t('ton heure de pointe', 'your peak hour'))
        msgs = s['volume']['messages']
        med = s['volume']['median_chars']
        conn = s.get('connectors') or []
        T, C, team, pol = s['tools'], s['claude'], s['team'], s['politeness']
        wd = s.get('weekdays') or [0] * 7
        top_short = (s['phrases'].get('top_short') or [['', 0]])[0]
        q1, q2 = self.t('\u00ab\u00a0', '\u201c'), self.t('\u00a0\u00bb', '\u201d')
        sw = sorted(((v, k) for k, v in (pol.get('swears') or {}).items() if v), reverse=True)
        sig, sig_n = self.signature()
        per_day = s['time']['hours'] / max(1, s['time']['days_active'])
        table = {
            'crameur': [(self.money(s['tokens']['cost_usd']), self.t('de Claude au tarif de l\'API', 'of Claude at API prices')),
                        (self.big(s['tokens']['output']), self.t('tokens écrits rien que pour toi', 'tokens written just for you')),
                        (self.big(s['tokens']['cache_read']), self.t('tokens relus pour suivre le fil', 'tokens re-read to keep the thread'))],
            'accro': [(self.hours(s['time']['hours']), self.t('passées avec Claude', 'spent with Claude')),
                      (self.n(s['time']['days_active']), self.t('jours avec Claude', 'days with Claude')),
                      (self.hours(per_day), self.t('par jour actif, en moyenne', 'per active day, on average'))],
            'flemmard': [(self.n(C['actions'] / max(1, msgs)), self.t('actions de Claude pour chacun de tes messages', 'Claude actions for each of your messages')),
                         (self.n(C['actions']), self.t('actions lancées par Claude', 'actions taken by Claude')),
                         (self.n(med), self.t('caractères par message, en général', 'characters per message, typically'))],
            'dictateur': [(self.n(pol.get('interrupts', 0)), self.t('fois où tu as coupé Claude', 'times you cut Claude off')),
                          ((q1 + sig + q2) if sig else self.n(msgs), (self.t('%s fois', '%s times') % self.n(sig_n)) if sig else self.t('messages envoyés', 'messages sent')),
                          (self.n(pol.get('thanks', 0)), self.t('« merci », seulement', '“thank you”s, that’s all'))],
            'charretier': [(self.n(sum(v for v, _ in sw)), self.t('gros mots lâchés', 'swear words')),
                           ((q1 + sw[0][1] + q2) if sw else '0', (self.t('%s fois', '%s times') % self.n(sw[0][0])) if sw else ''),
                           (self.n(pol.get('please', 0)), self.t('« stp » quand même', '“please”s, all the same'))],
            'noctambule': [(self.pct(s['night']['share']), self.t('de tes messages entre minuit et 5 h', 'of your messages between midnight and 5 AM')),
                           (self.n(s['night']['messages']), self.t('messages envoyés en pleine nuit', 'messages sent in the dead of night')), peak],
            'leve_tot': [(self.pct(sum(hrs[5:9]) / max(1, msgs)), self.t('de tes messages entre 5 h et 9 h', 'of your messages between 5 and 9 AM')),
                         (self.n(sum(hrs[5:9])), self.t('messages avant 9 h', 'messages before 9 AM')), peak],
            'automatiseur': [(self.n(s['time']['scheduled_runs']), self.t('tâches lancées toutes seules', 'tasks that ran on their own')),
                             (self.n(team['subagents']), self.t('sous-agents envoyés en mission', 'sub-agents sent on missions')),
                             (self.n(len(conn)), self.t('connecteurs branchés', 'connectors plugged in'))],
            'chef_orchestre': [(self.n(len(conn)), self.t('connecteurs branchés', 'connectors plugged in')),
                               (self.n(sum(c['calls'] for c in conn)), self.t('appels à tes outils', 'calls to your tools')),
                               (self.n(team['subagents']), self.t('sous-agents en renfort', 'sub-agents called in'))],
            'batisseur': [(self.big(C.get('lines_added') or 0), self.t('lignes de code écrites', 'lines of code written')),
                          (self.n(C.get('bash') or 0), self.t('commandes dans le terminal', 'terminal commands')),
                          (self.n(s['files'].get('distinct') or 0), self.t('fichiers touchés', 'files touched'))],
            'minimaliste': [(self.n(med), self.t('caractères par message, en général', 'characters per message, typically')),
                            (self.n(msgs), self.t('messages envoyés', 'messages sent')),
                            ((q1 + top_short[0] + q2) if top_short[0] else self.n(s['time']['days_active']),
                             (self.t('%s fois', '%s times') % self.n(top_short[1])) if top_short[0] else self.t('jours actifs', 'active days'))],
            'conteur': [(self.n(med), self.t('caractères par message, en général', 'characters per message, typically')),
                        (self.n(s['volume']['words']), self.t('mots écrits à Claude', 'words written to Claude')),
                        (self.n(s['volume']['longest_chars']), self.t('caractères dans ton plus long message', 'characters in your longest message'))],
            'marathonien': [(self.n(s['streak']['best']), self.t('jours d\'affilée, ton record', 'days in a row, your record')),
                            (self.n(s['time']['days_active']), self.t('jours avec Claude', 'days with Claude')),
                            (self.hours(s['time']['hours']), self.t('passées ensemble', 'spent together'))],
            'explorateur': [(self.n(T['web']), self.t('recherches et pages lues sur le web', 'web searches and page reads')),
                            (self.n(T['browser']), self.t('actions dans un navigateur', 'browser actions')),
                            (self.n(C['actions']), self.t('actions lancées par Claude', 'actions taken by Claude'))],
            'curieux': [(self.n(pol['questions']), self.t('questions posées', 'questions asked')),
                        (self.n(pol['why']), self.t('fois « pourquoi »', 'times \u201cwhy\u201d')),
                        (self.pct(pol['questions'] / max(1, msgs)), self.t('de tes messages sont des questions', 'of your messages are questions'))],
            'weekend': [(self.pct(s.get('weekend_share') or 0), self.t('de tes messages le week-end', 'of your messages on weekends')),
                        (self.n(wd[5] + wd[6]), self.t('messages le samedi et le dimanche', 'messages on Saturdays and Sundays')), peak],
            'etoile': [(self.n(msgs), self.t('messages envoyés', 'messages sent')),
                       (self.hours(s['time']['hours']), self.t('passées ensemble', 'spent together')),
                       (self.n(s['time']['days_active']), self.t('jours avec Claude', 'days with Claude'))],
        }
        return table[pid]

    # ---------- markup helpers
    @staticmethod
    def circ(x, y, d, color, i):
        return ('<div class="circle f" style="left:%dpx; top:%dpx; width:%dpx; height:%dpx; background:%s; --i:%d"></div>'
                % (x, y, d, d, color, i))

    # ---------- slides
    def s_cover(self):
        greet = (esc(self.name) + self.t(', voici ton année avec Claude.', ', here is your year with Claude.')) if self.name else \
            self.t('Voici ton année avec Claude.', 'Here is your year with Claude.')
        h = self.circ(1150, 110, 640, '#FF6B3D', 0) + self.circ(1480, 610, 330, '#A893F8', 3) + self.circ(1060, 690, 90, '#F7F1E7', 4)
        h += '<div class="spacer"></div><p class="eyebrow r" style="--i:0">Claude Wrapped</p>'
        h += ('<h1 class="r" style="--i:1">%s</h1>' % esc(self.year_label())) if self.year else \
            '<h2 class="r" style="--i:1">%s</h2>' % esc(self.year_label())
        h += '<p class="lead r" style="--i:2; width:900px; margin-top:24px">%s</p>' % greet
        h += '<p class="small soft r" style="--i:3; width:1000px; margin-top:16px">%s \u00b7 %s</p>' % (
            esc(self.period_label()), esc(self.sources_label()))
        aside = self.t('Chiffres lus sur cet ordinateur, dans l\'historique de %s, du %s au %s. Une conversation reprise ou dupliquée ne compte qu\'une fois. Les conversations sur claude.ai (web et mobile) ne sont pas comptées.',
                       'Numbers read on this computer, from the history of %s, %s to %s. A resumed or duplicated conversation counts once. Conversations on claude.ai (web and mobile) are not included.') % (
            esc(self.sources_label()), esc(self.day(self.first.date(), False, True)), esc(self.day(self.last.date(), False, True)))
        return 'cover', 'dark', h, aside

    def s_debut(self):
        fm = self.s['first_message']
        dt = datetime.fromisoformat(fm['at'])
        txt = re.sub(r'\s+', ' ', fm['text']).strip()
        if len(txt) > 200:
            txt = txt[:200].rsplit(' ', 1)[0] + ' [\u2026]'
        head = '%s, %s' % (self.day(dt.date(), cap=True), self.hm(dt))
        size = '' if len(head) <= 24 else ' style="--i:1; font-size:96px"'
        src = 'Cowork' if fm['src'] == 'cowork' else 'Claude Code'
        default = self.t('Ton tout premier message %s, dans %s. Depuis, tu en as envoyé %s.',
                         'Your very first message %s, in %s. Since then, you have sent %s.') % (
            self.t("de l'année", 'of the year') if self.year else '', src, self.n(self.s['volume']['messages']))
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Là où tout a commencé', 'Where it all started')
        h += '<h2 class="r"%s>%s</h2>' % (size or ' style="--i:1"', esc(head))
        h += '<div class="spacer"></div><div class="quote r" style="--i:2; width:1400px"><p class="lead">%s%s%s</p></div>' % (
            self.t('« ', '“'), esc(txt), self.t(' »', '”'))
        h += '<div class="spacer"></div><p class="small soft r" style="--i:3; width:1500px">%s</p>' % self.cap('debut', re.sub(r'\s+', ' ', default))
        aside = self.t('Premier message trouvé : %s à %s, dans une conversation intitulée « %s ».',
                       'First message found: %s at %s, in a conversation titled “%s”.') % (
            esc(self.day(dt.date(), year=True)), esc(self.hm(dt)), esc(fm.get('title') or '?'))
        return 'debut', 'cream', h, aside

    def s_messages(self):
        v = self.s['volume']
        words, med = v['words'], v['median_chars']
        novels = words / 90000.0
        if novels >= 1.5:
            k = int(round(novels))
            wtxt = self.t('De quoi remplir %s romans.', 'Enough to fill %s novels.') % self.word_num(k)
        elif novels >= 0.75:
            wtxt = self.t('De quoi remplir un roman entier.', 'Enough to fill a whole novel.')
        else:
            wtxt = self.t('Soit environ %s pages de livre.', 'About %s book pages.') % self.n(max(1, words / 250.0))
        if med < 100:
            mtxt = self.t('La longueur de ton message type. Tu vas droit au but.', 'Your typical message. Straight to the point.')
        elif med < 300:
            mtxt = self.t('La longueur de ton message type. Ni trop court, ni trop long.', 'Your typical message. Not too short, not too long.')
        else:
            mtxt = self.t('La longueur de ton message type. Tu aimes donner du contexte.', 'Your typical message. You like giving context.')
        h = self.circ(1440, 128, 352, '#A893F8', 2)
        h += '<p class="eyebrow r" style="--i:0">%s</p>' % (self.this_year() + self.t(', tu as envoyé', ', you sent'))
        h += '<h1 class="r" style="--i:1"%s>%s</h1>' % (self.cnt(v['messages']), self.n(v['messages']))
        h += '<p class="lead r" style="--i:2">%s</p>' % self.t('messages à Claude', 'messages to Claude')
        h += '<div class="spacer"></div><div class="row r" style="--i:3">'
        h += '<div class="card" style="flex:1"><h3>%s %s</h3><p class="small soft">%s</p></div>' % (self.n(words), self.t('mots', 'words'), wtxt)
        h += '<div class="card" style="flex:1"><h3>%s %s</h3><p class="small soft">%s</p></div></div>' % (
            self.n(med), self.t('caractères', 'characters'), mtxt)
        aside = self.t('Messages tapés par toi, hors tâches planifiées, messages système et résumés automatiques. %s caractères : la longueur médiane.',
                       'Messages you typed, excluding scheduled tasks, system messages and automatic summaries. %s characters: the median length.') % self.n(med)
        return 'messages', 'dark', h, aside

    def s_temps(self):
        tm = self.s['time']
        hrs = tm['hours']
        d8 = int(round(hrs / 8.0))
        lead = self.t('Soit %s journées de 8 heures, côte à côte.', 'That is %s eight-hour days, side by side.') % self.n(d8) if d8 >= 2 else \
            self.t('Côte à côte.', 'Side by side.')
        cards = [(tm['days_active'], self.t('jours où tu as parlé à Claude', 'days you talked to Claude')),
                 (tm['conversations'], self.t('conversations lancées', 'conversations started'))]
        if tm['scheduled_runs'] > 0:
            cards.append((tm['scheduled_runs'], self.t('tâches lancées toutes seules, sans toi', 'tasks that ran on their own, without you')))
        else:
            cards.append((self.s['volume']['messages'] / max(1, tm['days_active']), self.t('messages par jour actif, en moyenne', 'messages per active day, on average')))
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Le temps passé ensemble', 'Time spent together')
        h += '<h1 class="r" style="--i:1"%s>%s</h1>' % (self.cnt(hrs, suf='\u00a0h'), self.hours(hrs))
        h += '<p class="lead r" style="--i:2">%s</p><div class="spacer"></div><div class="grid3 r" style="--i:3">' % lead
        for v, l in cards:
            h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div>' % (self.n(v), l)
        h += '</div>'
        aside = self.t('%s : le total des minutes où il se passait quelque chose dans au moins une de tes conversations (les conversations en parallèle ne comptent qu\'une fois).',
                       '%s: every minute where something happened in at least one of your conversations (parallel conversations count once).') % self.hours(hrs)
        return 'temps', 'cream', h, aside

    def s_claude(self):
        c = self.s['claude']
        cards = [(c['responses'], self.t('réponses écrites', 'replies written')),
                 (c['actions'], self.t('actions lancées : fichiers, terminal, navigateur, web…', 'actions taken: files, terminal, browser, web…'))]
        if c['bash']:
            cards.append((c['bash'], self.t('commandes tapées dans le terminal', 'commands typed in the terminal')))
        if c['lines_added']:
            cards.append((c['lines_added'], self.t('lignes de code ajoutées (et %s supprimées)', 'lines of code added (and %s removed)') % self.n(c['lines_removed'])))
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('De son côté', 'Meanwhile')
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="grid2">' % self.t('Pendant ce temps, Claude a…', 'Meanwhile, Claude…')
        for i, (v, l) in enumerate(cards):
            h += '<div class="card r" style="--i:%d"><h3 class="%s"%s>%s</h3><p class="small soft">%s</p></div>' % (
                i + 1, 'hot' if i == 0 else '', self.cnt(v), self.n(v), l)
        h += '</div>'
        aside = self.t('Compté sur toutes les conversations, sous-agents et tâches planifiées compris.',
                       'Counted across all conversations, including sub-agents and scheduled tasks.')
        if c['lines_added']:
            aside += ' ' + (self.t('Lignes de code : celles que Claude Code compte lui-même, plus une estimation pour le reste.',
                                   'Lines of code: as counted by Claude Code itself, plus an estimate for the rest.') if c.get('lines_from_app') else
                            self.t('Lignes de code : estimées d\'après les fichiers que Claude a écrits ou modifiés.',
                                   'Lines of code: estimated from the files Claude wrote or edited.'))
        return 'claude', 'dark', h, aside

    def s_tokens(self):
        tk = self.s['tokens']
        cost = tk['cost_usd']
        h = self.circ(1400, 128, 392, '#16120E', 2)
        h += '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('En coulisses', 'Behind the scenes')
        h += '<p class="lead r" style="--i:1; width:1180px">%s</p>' % (
            self.t('Au tarif de l\'API, ton année vaudrait environ', 'At API prices, your year would be worth about') if self.year else
            self.t('Au tarif de l\'API, tout ça vaudrait environ', 'At API prices, all of this would be worth about'))
        mtxt = self.money(cost)
        h += '<h1 class="r" style="--i:2; margin-top:16px"%s>%s</h1>' % (
            self.cnt(float(mtxt.replace('\u00a0', '').replace('$', '').replace(',', '')),
                     pre='' if self.fr else '$', suf='\u00a0$' if self.fr else ''), mtxt)
        h += '<div class="spacer"></div><div class="card r" style="--i:3; width:1180px">'
        line = self.t('<span class="hot bold">%s</span> de tokens écrits rien que pour toi.', '<span class="hot bold">%s</span> tokens written just for you.') % self.big(tk['output'])
        if tk['cache_read'] >= 1e6:
            line += ' ' + self.t('Et %s relus pour ne jamais perdre le fil.', 'And %s re-read so it never lost the thread.') % self.big(tk['cache_read'])
        h += '<p class="lead">%s</p>' % line
        plan = self.st.get('plan') or {}
        monthly = float(plan.get('monthly_usd') or 0)
        if monthly > 0:
            months = (self.last.year - self.first.year) * 12 + self.last.month - self.first.month + 1
            paid = monthly * months
            ratio = cost / paid if paid else 0
            if ratio >= 1.5:
                h += '<p class="small soft">%s</p>' % (self.t(
                    'Ton abonnement %s : environ %s sur ces %s mois. Rentabilisé \u00d7%s.',
                    'Your %s plan: about %s over these %s months. Paid back \u00d7%s.') % (
                    esc(plan.get('name') or ''), self.money(paid), self.n(months), self.n(ratio)))
        h += '</div>'
        parts = [self.t('%s tokens de sortie, %s lus depuis le cache.', '%s output tokens, %s read from cache.') % (self.big(tk['output']), self.big(tk['cache_read'])),
                 self.t('Relus : avant chaque réponse et chaque action, Claude relit toute la conversation. C\'est normal, et ces tokens-là coûtent 10 fois moins cher.',
                        'Re-read: before every reply and every action, Claude reads the whole conversation again. That is normal, and those tokens cost 10 times less.')]
        if tk.get('cost_from_app'):
            parts.append(self.t('Claude Code calcule lui-même le coût de chaque session au tarif public de l\'API : %s.',
                                'Claude Code computes the cost of each session itself, at public API prices: %s.') % self.money(tk['cost_from_app']))
        if tk.get('cost_estimated'):
            parts.append(self.t('Le reste (%s) est estimé d\'après les tokens et le prix public de chaque modèle.',
                                'The rest (%s) is estimated from tokens and each model\'s public price.') % self.money(tk['cost_estimated']))
        parts.append(self.t('Ce n\'est pas ce que tu as payé : c\'est ce que ça aurait coûté sans abonnement.',
                            'This is not what you paid: it is what it would have cost without a subscription.'))
        return 'tokens', 'coral', h, ' '.join(parts)

    def s_projets(self):
        P = self.projects()
        if not P:
            return None
        top = P[:5]
        mx = top[0][1] or 1
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % (self.t('Ton top %d', 'Your top %d') % len(top))
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="col">' % self.t(
            'Les projets qui t\'ont pris le plus d\'heures', 'The projects that took the most hours')
        for i, (name, hrs, msgs, n) in enumerate(top):
            h += ('<div class="rank r" style="--i:%d"><h3 class="rank-n%s">%d</h3><p class="lead bold rank-name">%s</p>'
                  '<div class="rank-track"><div class="bar%s" style="width:%dpx"></div><p class="lead bold">%s</p></div></div>') % (
                i + 1, ' hot' if i == 0 else '', i + 1, esc(name), ' bar-hot' if i == 0 else '', max(48, int(760 * hrs / mx)), self.hours(hrs))
        h += '</div><div class="spacer"></div>'
        default = self.t('Heures actives, projets regroupés d\'après le titre de tes conversations. Deux conversations menées en même temps comptent chacune.',
                         'Active hours, projects grouped from your conversation titles. Two conversations running at the same time each count.')
        if len(P) > 5:
            default = (self.t('Juste derrière : %s, %s. ', 'Right behind: %s, %s. ') % (esc(P[5][0]), self.hours(P[5][1]))) + default
        h += '<p class="small soft r" style="--i:5; width:1600px">%s</p>' % self.cap('projets', default)
        aside = ' \u00b7 '.join('%s%s%s %s, %s %s' % (esc(n), self.t(' : ', ': '), self.n(c), self.t('conversations', 'conversations'), self.n(m), self.t('messages', 'messages')) for n, _, m, c in top)
        return 'projets', 'cream', h, aside

    def s_marathon(self):
        m = self.s.get('marathon')
        if not m or m['hours'] < 1:
            return None
        title = (m.get('title') or self.t('Sans titre', 'Untitled')).strip()
        if self.discreet:
            title = self.t('Une seule conversation', 'One single conversation')
        if len(title) > 44:
            title = title[:42].rstrip() + '\u2026'
        size = ' font-size:%dpx;' % (120 if len(title) <= 22 else (96 if len(title) <= 30 else 76))
        st = datetime.fromisoformat(m['start'].replace(' ', 'T'))
        lead = (self.t('Ouverte le %s. Tu ne l\'as plus lâchée.', 'Opened on %s. You never let it go.') if m['hours'] >= 5 else
                self.t('Ouverte le %s.', 'Opened on %s.')) % self.day(st.date())
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Ta session marathon', 'Your marathon session')
        h += '<h2 class="r" style="--i:1;%s width:1500px">%s</h2>' % (size, esc(title))
        h += '<p class="lead r" style="--i:2; margin-top:24px">%s</p><div class="spacer"></div><div class="grid3 r" style="--i:3">' % lead
        h += '<div class="card"><h3 class="hot">%s</h3><p class="small soft">%s</p></div>' % (self.hours(m['hours']), self.t('de travail actif dans une seule conversation', 'of active work in one conversation'))
        h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div>' % (self.n(m['messages']), self.t('messages envoyés', 'messages sent'))
        h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div></div>' % (self.n(m['actions']), self.t('actions lancées par Claude', 'actions taken by Claude'))
        aside = self.t('La conversation la plus longue de l\'année en temps actif.', 'Your longest conversation of the year in active time.')
        return 'marathon', 'dark', h, aside

    def s_record(self):
        r = self.s['record_day']
        if r['messages'] < 5:
            return None
        d = date.fromisoformat(r['date'])
        h = self.circ(1380, 560, 412, '#16120E', 2) + self.circ(1640, 150, 150, '#F7F1E7', 4)
        h += '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Ton jour le plus intense', 'Your most intense day')
        h += '<h2 class="r" style="--i:1">%s</h2><div class="spacer"></div>' % esc(self.day(d, cap=True))
        h += '<h1 class="r" style="--i:2"%s>%s</h1>' % (self.cnt(r['messages']), self.n(r['messages']))
        h += '<p class="lead r" style="--i:3">%s</p><div class="spacer"></div>' % self.t('messages en une seule journée.', 'messages in a single day.')
        default = ''
        if r.get('titles') and r['titles'][0][0] and not self.discreet:
            default = self.t('Au programme : %s (%s messages).', 'On the menu: %s (%s messages).') % (esc(r['titles'][0][0]), self.n(r['titles'][0][1]))
        if default or self.captions.get('record'):
            h += '<p class="small r" style="--i:4; width:1100px">%s</p>' % self.cap('record', default)
        nxt = r.get('next') or []
        aside = self.t('Sur %s jours actifs.', 'Out of %s active days.') % self.n(self.s['time']['days_active'])
        if len(nxt) >= 2:
            aside += ' ' + self.t('Viennent ensuite le %s (%s messages) et le %s (%s).', 'Next come %s (%s messages) and %s (%s).') % (
                self.day(nxt[0][0], False), self.n(nxt[0][1]), self.day(nxt[1][0], False), self.n(nxt[1][1]))
        return 'record', 'coral', h, aside

    def s_mois(self):
        M = self.s['months'][-18:]
        if len(M) < 2:
            return None
        mx = max(v for _, v in M) or 1
        best = max(M, key=lambda x: x[1])
        bm = int(best[0][5:7])
        partial = self.s.get('partial_last_month')
        first_half = sum(v for _, v in M[:len(M) // 2])
        second_half = sum(v for _, v in M[len(M) // 2:])
        eyebrow = self.t('Ta montée en puissance', 'Your ramp-up') if second_half > first_half * 1.3 else self.t('Mois par mois', 'Month by month')
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % eyebrow
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="chart">' % (
            self.t('%s, ton mois record : <span class="hot">%s messages</span>', '%s, your record month: <span class="hot">%s messages</span>') % (
                MONTHS[self.lang][bm - 1].capitalize(), self.n(best[1])))
        multi_year = len(set(k[:4] for k, _ in M)) > 1
        for i, (k, v) in enumerate(M):
            hot = k == best[0]
            lab = MONTHS_SHORT[self.lang][int(k[5:7]) - 1]
            if multi_year and (i == 0 or k[5:7] == '01'):
                lab += " '" + k[2:4]
            if partial and k == partial['month']:
                lab += '*'
            h += ('<div class="chart-col r" style="--i:%d"><p class="small %s">%s</p><div class="chart-bar%s" style="height:%dpx"></div>'
                  '<p class="small%s">%s</p></div>') % (
                i // 2, 'hot bold' if hot else 'soft', self.n(v), ' chart-bar-hot' if hot else '', max(4, int(400 * v / mx)), ' bold' if hot else '', esc(lab))
        h += '</div>'
        note = self.t('Messages envoyés chaque mois.', 'Messages sent each month.')
        if partial:
            note += ' ' + self.t('* %s : %s jours seulement.', '* %s: only %s days so far.') % (
                MONTHS[self.lang][int(partial['month'][5:7]) - 1].capitalize(), self.n(partial['days']))
        h += '<p class="small soft r" style="--i:4; margin-top:32px">%s</p>' % self.cap('mois', note)
        aside = self.t('Messages tapés par toi, mois par mois, à l\'heure de cet ordinateur. Total sur la période : %s.',
                       'Messages you typed, month by month, in this computer\'s time. Total for the period: %s.') % self.n(sum(v for _, v in self.s['months']))
        return 'mois', 'dark', h, aside

    def s_horloge(self):
        H = self.s['hours']
        total = sum(H) or 1
        peak = H.index(max(H))
        mx = max(H) or 1
        night = self.s['night']
        if night['share'] >= 0.1:
            head = self.t('%s, ton heure de pointe. Mais la nuit ne t\'arrête pas.', '%s, your peak hour. But night doesn\'t stop you.')
        elif peak < 12:
            head = self.t('%s, ton heure de pointe. Plutôt du matin.', '%s, your peak hour. A morning person.')
        elif peak >= 20:
            head = self.t('%s, ton heure de pointe. Le soir, c\'est ton moment.', '%s, your peak hour. Evenings are your time.')
        else:
            head = self.t('%s, ton heure de pointe.', '%s, your peak hour.')
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Ton horloge', 'Your clock')
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="hours r" style="--i:2">' % (head % self.hour(peak))
        for k in range(24):
            cls = ' hour-peak' if k == peak else (' hour-night' if k < 5 else '')
            tick = ('%d\u00a0h' % k if self.fr else (['12a', '3a', '6a', '9a', '12p', '3p', '6p', '9p'][k // 3])) if k % 3 == 0 else '&#160;'
            if k == peak:
                tick = '%d\u00a0h' % k if self.fr else self.hour(k)
            h += '<div class="hour-col" style="--i:%d"><div class="hour-bar%s" style="height:%dpx"></div><p class="tick%s">%s</p></div>' % (
                k, cls, max(3, int(300 * H[k] / mx)), ' hot bold' if k == peak else '', tick)
        h += '</div>'
        wd = self.s['weekdays']
        bd = wd.index(max(wd))
        h += '<div class="grid3 r" style="--i:3; margin-top:48px">'
        h += '<div class="stat"><h3 class="violet">%s</h3><p class="small soft">%s</p></div>' % (
            self.pct(night['share']), self.t('de tes messages entre minuit et 5 h (barres violettes) : %s messages.',
                                             'of your messages between midnight and 5 AM (purple bars): %s messages.') % self.n(night['messages']))
        h += '<div class="stat"><h3>%s</h3><p class="small soft">%s</p></div>' % (
            DAYS[self.lang][bd].capitalize(), self.t('ton jour le plus chargé, avec %s messages.', 'your busiest day, with %s messages.') % self.n(wd[bd]))
        h += '<div class="stat"><h3>%s</h3><p class="small soft">%s</p></div></div>' % (
            self.pct(self.s['weekend_share']), self.t('de tes messages envoyés le week-end.', 'of your messages sent on weekends.'))
        aside = self.t('Messages envoyés par heure de la journée, heure de cet ordinateur. Le pic : %s messages à %s.',
                       'Messages sent per hour of the day, in this computer\'s time zone. The peak: %s messages at %s.') % (self.n(H[peak]), self.hour(peak))
        return 'horloge', 'cream', h, aside

    def s_serie(self):
        sk = self.s['streak']
        if sk['best'] < 3:
            return None
        a = self.day(sk['start'])
        ongoing = sk.get('ongoing')
        b = self.t('aujourd\'hui', 'today') if ongoing else self.day(sk['end'])
        h = self.circ(1300, 128, 500, '#16120E', 1) + self.circ(1250, 560, 160, '#F7F1E7', 3)
        h += '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Ta plus longue série', 'Your longest streak')
        h += '<h1 class="r" style="--i:1"%s>%s</h1>' % (self.cnt(sk['best'], suf=self.t('\u00a0jours', ' days')), self.n(sk['best']) + self.t('\u00a0jours', ' days'))
        h += '<p class="lead r" style="--i:2; width:1150px; margin-top:24px">%s</p>' % (
            self.t('d\'affilée avec Claude, du %s %s %s, sans un seul jour off.', 'in a row with Claude, from %s %s %s, without a single day off.') % (
                a, self.t('à' if ongoing else 'au', 'to'), b))
        h += '<div class="spacer"></div>'
        if ongoing:
            h += '<h3 class="r" style="--i:3">%s</h3>' % self.t('Et la série continue.', 'And the streak goes on.')
        aside = self.t('Jours consécutifs avec au moins un message envoyé, du %s au %s.', 'Consecutive days with at least one message sent, %s to %s.') % (
            self.day(sk['start'], False), self.day(sk['end'], False, True))
        return 'serie', 'lilac', h, aside

    def s_phrases(self):
        sig, n = self.signature()
        chips = self.chips()
        if not sig or n < 3:
            return None
        q1, q2 = self.t('« ', '“'), self.t(' »', '”')
        label = self.t('Ta phrase fétiche', 'Your signature line') if ' ' in sig.strip() else self.t('Ton mot préféré', 'Your favorite word')
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Les phrases que Claude a le plus lues', 'The phrases Claude read the most')
        h += '<h3 class="r" style="--i:1">%s%s<span class="hot">%s%s%s</span>, %s %s.</h3><div class="spacer"></div><div class="grid3">' % (
            label, self.t(' : ', ': '), q1, esc(sig), q2, self.n(n), self.t('fois', 'times'))
        for i, (lab, c) in enumerate(chips):
            h += '<div class="chip r" style="--i:%d"><h3>%s%s%s</h3><p class="small soft">%s %s</p></div>' % (
                1 + i % 3 + i // 3, q1, esc(lab), q2, self.n(c), self.t('fois', 'times'))
        h += '</div>'
        aside = self.t('Comptage dans tous tes messages, majuscules ou pas.', 'Counted across all your messages, any case.')
        return 'phrases', 'dark', h, aside

    def s_politesse(self):
        p = self.s['politeness']
        msgs = max(1, self.s['volume']['messages'])
        rate = 100.0 * (p['please'] + p['thanks']) / msgs
        head = self.t('Un modèle de politesse.', 'A model of politeness.') if rate >= 8 else (
            self.t('Poli… mais pressé.', 'Polite… but in a hurry.') if rate >= 2 else self.t('Efficace avant tout.', 'Efficiency first.'))
        q1, q2 = self.t('« ', '“'), self.t(' »', '”')
        row1 = [(p['please'], self.t('fois « stp » ou « s\'il te plaît »', 'times “please”')),
                (p['thanks'], self.t('« merci »', '“thank you”'))]
        row2 = [(p['why'], self.t('« pourquoi », sur %s questions posées', '“why”, out of %s questions asked') % self.n(p['questions'])),
                (p['interrupts'], self.t('fois où tu as coupé Claude en plein élan', 'times you cut Claude off mid-flight'))]
        sw = [(w, c) for w, c in sorted(p['swears'].items(), key=lambda x: -x[1]) if c > 0][:3]
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Le bilan politesse', 'The politeness report')
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="grid2 r" style="--i:2">' % head
        for v, l in row1:
            h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div>' % (self.n(v), l)
        h += '</div><div class="grid3 r" style="--i:3; margin-top:32px">'
        for v, l in row2:
            h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div>' % (self.n(v), l)
        if sw:
            h += '<div class="card"><h3 class="hot">%s</h3><p class="small soft">%s</p></div>' % (
                ' \u00b7 '.join(self.n(c) for _, c in sw),
                self.t(' et ', ' and ').join(', '.join(q1 + w + q2 for w, _ in sw).rsplit(', ', 1)))
        else:
            h += '<div class="card"><h3>0</h3><p class="small soft">%s</p></div>' % self.t('gros mot. Respect.', 'swear words. Respect.')
        h += '</div>'
        aside = self.t('%s points d\'interrogation dans tes messages. %s interruptions avec la touche Échap.',
                       '%s question marks in your messages. %s interruptions with the Esc key.') % (self.n(p['questions']), self.n(p['interrupts']))
        return 'politesse', 'cream', h, aside

    def s_profil(self):
        title, text, stats = self.profile()
        h = self.circ(1232, 150, 560, '#F7F1E7', 1)
        h += '<div class="char f" style="left:1242px; top:186px; width:540px; --i:2">%s</div>' % self.character()
        h += '<p class="eyebrow r" style="--i:0">%s</p>' % (self.t('Ton profil Claude %s', 'Your Claude profile %s') % (self.year or '')).strip()
        h += '<h2 class="r" style="--i:1; width:1040px">%s</h2>' % esc(title)
        h += '<p class="lead r" style="--i:2; width:1000px; margin-top:24px">%s</p>' % esc(text)
        others = self.profile_others()
        if others:
            h += '<p class="small bold r" style="--i:3; width:1000px; margin-top:20px">%s %s</p>' % (
                self.t('Avec une touche de :', 'With a touch of:'), esc(' \u00b7 '.join(others)))
        h += '<div class="spacer"></div><div class="grid3 r" style="--i:4">'
        for v, l in stats:
            h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div>' % (esc(v), esc(l))
        h += '</div>'
        aside = self.t('17 profils possibles, calculés pareil pour tout le monde : dépense, heures, outils, gros mots, régularité. Celui qui ressort le plus fort gagne.',
                       '17 possible profiles, computed the same way for everyone: spend, hours, tools, swearing, regularity. The strongest one wins.')
        return 'profil', 'lilac', h, aside

    def s_outils(self):
        T = self.s['tools']
        bash = [b for b in T.get('bash_top') or []][:6]
        if T['browser'] + T['web'] < 50 and not bash:
            return None
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Les outils de Claude', 'Claude\'s tools')
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="row">' % self.t('Claude a mis les mains partout.', 'Claude got its hands on everything.')
        h += '<div class="col r" style="--i:2; flex:1; gap:32px">'
        h += '<div class="card"><h3 class="hot">%s</h3><p class="small soft">%s</p></div>' % (
            self.n(T['browser']), self.t('actions dans un navigateur : clics, pages ouvertes, formulaires', 'browser actions: clicks, pages opened, forms'))
        h += '<div class="card"><h3>%s</h3><p class="small soft">%s</p></div></div>' % (
            self.n(T['web']), self.t('recherches et lectures de pages web', 'web searches and page reads'))
        if bash:
            h += '<div class="card r" style="--i:3; flex:1"><p class="small soft">%s</p><div class="list" style="margin-top:12px">' % self.t('Le podium du terminal', 'Terminal podium')
            for i, (cmd, c) in enumerate(bash):
                h += '<div class="li"><p class="lead num">%d</p><p class="lead bold name">%s</p><p class="lead soft">%s</p></div>' % (i + 1, esc(cmd), self.n(c))
            h += '</div></div>'
        h += '</div>'
        aside = self.t('Navigateur : le navigateur intégré à l\'app, Chrome et les outils du même genre. Web : recherches et lectures de pages, tous moteurs confondus.',
                       'Browser: the app\'s built-in browser, Chrome and similar tools. Web: searches and page reads, all engines.')
        return 'outils', 'dark', h, aside

    def s_connecteurs(self):
        C = list(self.s.get('connectors') or [])
        names = self.st.get('connector_names') or {}
        if names:
            for c in C:
                for i in c.get('ids') or []:
                    if i in names:
                        c['name'] = names[i]
                if c['name'] in names:
                    c['name'] = names[c['name']]
            merged = collections.OrderedDict()
            for c in C:
                k = c['name'].lower()
                if k in merged:
                    merged[k]['calls'] += c['calls']
                else:
                    merged[k] = dict(c)
            C = sorted(merged.values(), key=lambda c: -c['calls'])
        C = [c for c in C if c['calls'] > 0]
        if not C:
            return None
        N = len(C)
        top = C[:10]
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % (self.t('Tes %s connecteurs', 'Your %s connectors') % self.n(N) if N > 1 else self.t('Ton connecteur', 'Your connector'))
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="row">' % (
            self.t('Les dix que Claude a le plus sollicités', 'The ten Claude called the most') if N > 10 else self.t('Ceux que Claude a le plus sollicités', 'The ones Claude called the most'))
        for col in (top[:5], top[5:10]):
            if not col:
                continue
            h += '<div class="list r" style="--i:2; flex:1">'
            for c in col:
                idx = top.index(c) + 1
                h += '<div class="li"><p class="lead num">%02d</p><p class="lead bold name">%s</p><p class="lead soft">%s</p></div>' % (idx, esc(c['name']), self.n(c['calls']))
            h += '</div>'
        h += '</div><div class="spacer"></div>'
        default = self.t('Nombre d\'appels sur l\'année.', 'Number of calls over the year.')
        if N > 10:
            default = (self.t('Suivent %s… ', 'Then %s… ') % ', '.join(esc(c['name']) for c in C[10:14])) + default
        h += '<p class="small soft r" style="--i:3">%s</p>' % self.cap('connecteurs', default)
        aside = self.t('Hors outils propres à l\'app (navigateur intégré, suivi des tâches, terminal).', 'Excluding the app\'s own tools (built-in browser, task list, terminal).')
        return 'connecteurs', 'cream', h, aside

    def s_fichiers(self):
        F = self.s['files']
        if F['edits'] < 20:
            return None
        langs = collections.Counter()
        for e, c in F['ext']:
            name = None
            for nm, exts in LANGS:
                if e in exts:
                    name = nm
                    break
            langs[name or (e.lstrip('.').upper() if e != '(none)' else self.t('Sans extension', 'No extension'))] += c
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Tes fichiers', 'Your files')
        h += '<h1 class="r mid" style="--i:1"%s>%s</h1>' % (self.cnt(F['edits']), self.n(F['edits']))
        h += '<p class="lead r" style="--i:2">%s</p><div class="spacer"></div><div class="row" style="align-items:flex-end">' % (
            self.t('modifications sur %s fichiers', 'edits across %s files') % self.n(F['distinct']))
        h += '<div class="list r" style="--i:3; width:700px">'
        for nm, c in langs.most_common(5):
            h += '<div class="li"><p class="lead bold" style="width:200px">%s</p><p class="lead name">%s</p></div>' % (self.n(c), esc(nm))
        h += '</div>'
        if F['top']:
            t0 = F['top'][0]
            h += '<p class="lead r" style="--i:4; flex:1">%s</p>' % (self.t(
                'Le fichier le plus retouché : <span class="hot bold">%s</span>, %s fois.', 'Your most edited file: <span class="hot bold">%s</span>, %s times.') % (esc(t0['name']), self.n(t0['count'])))
        h += '</div>'
        aside = self.t('Créations et modifications de fichiers par Claude, comptées par extension.', 'Files created and edited by Claude, counted by extension.')
        return 'fichiers', 'dark', h, aside

    def s_equipe(self):
        T = self.s['team']
        cards = []
        if T['subagents']:
            cards.append((T['subagents'], self.t('sous-agents envoyés en mission', 'sub-agents sent on missions')))
        st = T.get('scheduled_top') or []
        if st and st[0][1] >= 5 and not self.discreet:
            cards.append((st[0][1], self.t('exécutions de ta tâche planifiée « %s »', 'runs of your scheduled task “%s”') % esc(st[0][0])))
        elif T['scheduled_runs']:
            cards.append((T['scheduled_runs'], self.t('tâches planifiées exécutées', 'scheduled task runs')))
        if T.get('skills_own'):
            names = '' if self.discreet else ', '.join(esc(k.split(':')[-1]) for k, _ in (T.get('skills_own_top') or [])[:3])
            cards.append((T['skills_own'], (self.t('skills utilisés : %s…', 'skills used: %s…') % names) if names else self.t('skills utilisés', 'skills used')))
        if T.get('pages_created'):
            cards.append((T['pages_created'], self.t('pages Claude créées', 'Claude pages created')))
        if len(cards) < 4 and T.get('models_count', 0) > 1:
            cards.append((T['models_count'], self.t('modèles Claude différents', 'different Claude models')))
        if len(cards) < 2:
            return None
        h = '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Ton équipe invisible', 'Your invisible team')
        h += '<h3 class="r" style="--i:1">%s</h3><div class="spacer"></div><div class="grid2">' % self.t('Claude n\'a jamais bossé seul.', 'Claude never worked alone.')
        for i, (v, l) in enumerate(cards[:4]):
            h += '<div class="card r" style="--i:%d"><h3%s>%s</h3><p class="small soft">%s</p></div>' % (i + 1, ' class="hot"' if i == 0 else '', self.n(v), l)
        h += '</div>'
        bits = []
        if T.get('models') and T.get('top_model_share'):
            bits.append(self.t('%s a signé %s des réponses.', '%s wrote %s of the replies.') % (esc(T['models'][0][0]), self.pct(T['top_model_share'])))
        if T.get('compactions'):
            bits.append(self.t('Et %s fois, une conversation a débordé : Claude l\'a résumée pour tenir.',
                               'And %s times, a conversation overflowed: Claude summarized it to keep going.') % self.n(T['compactions']))
        if bits:
            h += '<p class="small soft r" style="--i:4; margin-top:32px">%s</p>' % self.cap('equipe', ' '.join(bits))
        aside = self.t('%s modèles Claude différents utilisés.', '%s different Claude models used.') % self.n(T.get('models_count') or 0)
        return 'equipe', 'cream', h, aside

    def recap_stats(self):
        P = [] if self.discreet else self.projects()
        sig = self.signature()[0]
        hrs = self.s['hours']
        st = []
        if P:
            st.append((self.t('Top projet', 'Top project'), P[0][0]))
        else:
            st.append((self.t('Conversations', 'Conversations'), self.n(self.s['time']['conversations'])))
        st.append((self.t('Heures ensemble', 'Hours together'), self.hours(self.s['time']['hours'])))
        st.append((self.t('Messages', 'Messages'), self.n(self.s['volume']['messages'])))
        if self.s['streak']['best'] >= 2:
            st.append((self.t('Série record', 'Best streak'), self.n(self.s['streak']['best']) + self.t('\u00a0jours', ' days')))
        else:
            st.append((self.t('Jours actifs', 'Active days'), self.n(self.s['time']['days_active'])))
        st.append((self.t('Heure de pointe', 'Peak hour'), self.hour(hrs.index(max(hrs)))))
        if sig:
            st.append((self.t('Mot préféré', 'Favorite word'), self.t('« %s »', '“%s”') % sig))
        else:
            st.append((self.t('Jours actifs', 'Active days'), self.n(self.s['time']['days_active'])))
        return st

    def s_recap(self):
        st = self.recap_stats()
        title = self.profile()[0]
        h = self.circ(1330, 150, 470, '#F7F1E7', 1) + self.circ(1600, 640, 200, '#FF6B3D', 3)
        h += '<div class="char f" style="left:1345px; top:196px; width:440px; --i:2">%s</div>' % self.character()
        h += '<p class="eyebrow r" style="--i:0">%s</p>' % self.t('Ton année en une carte', 'Your year in one card')
        h += '<div class="paper r" style="--i:1; width:1150px"><div class="paper-head">'
        h += '<p class="small bold" style="letter-spacing:4px; text-transform:uppercase">Claude Wrapped %s</p><p class="small bold">%s</p></div>' % (
            esc(self.year or ''), esc(self.name))
        h += '<div class="grid3" style="gap:40px 32px">'
        for i, (l, v) in enumerate(st):
            h += '<div><p class="small lbl">%s</p><h3%s>%s</h3></div>' % (esc(l), ' class="hot"' if i == 0 else '', esc(v))
        h += '</div><p class="lead bold">%s %s</p></div>' % (self.t('Profil :', 'Profile:'), esc(title))
        h += '<div class="row r" style="--i:2; margin-top:40px; gap:24px">'
        h += '<button class="btn" data-action="card">%s</button>' % self.t('Télécharger ma carte (format story)', 'Download my card (story format)')
        h += '</div>'
        aside = self.t('La carte en 1080 \u00d7 1920 : pour une story Instagram, TikTok ou LinkedIn.', 'The 1080 \u00d7 1920 card: for an Instagram, TikTok or LinkedIn story.')
        return 'recap', 'dark', h, aside

    def repo_link(self):
        return (self.cfg.get('repo') or '').strip()

    def credit_line(self):
        # last slide only: the repo link, then who shared the skill
        handle = (self.cfg.get('credit') or '').strip()
        repo = self.repo_link()
        parts = []
        if repo:
            parts.append(self.t('Fais ton Claude Wrapped : %s', 'Make your Claude Wrapped: %s') % repo)
        if handle:
            parts.append(self.t('un skill partagé par %s', 'a skill shared by %s') % handle)
        return ' · '.join(parts)

    def s_fin(self):
        who = (', ' + esc(self.name)) if self.name else ''
        h = self.circ(1240, 128, 552, '#16120E', 1) + self.circ(1130, 560, 180, '#F7F1E7', 3)
        h += '<div class="spacer"></div>'
        h += '<h2 class="r" style="--i:0; width:1080px">%s%s.</h2>' % (
            (self.t('Merci pour %s', 'Thanks for %s') % self.year) if self.year else self.t('Merci', 'Thank you'), who)
        h += '<p class="lead r" style="--i:1; margin-top:24px">%s</p><div class="spacer"></div>' % (
            (self.t('On remet ça en %d ?', 'Same again in %d?') % (self.year + 1)) if self.year else self.t('On continue ?', 'Shall we keep going?'))
        h += '<p class="small r" style="--i:2; width:1300px">%s</p>' % (self.t(
            'Chiffres tirés de %s sur cet ordinateur, du %s au %s. Tes conversations sur claude.ai ne sont pas comptées.',
            'Numbers from %s on this computer, %s to %s. Your conversations on claude.ai are not included.') % (
            esc(self.sources_label()), self.day(self.first.date(), False), self.day(self.last.date(), False, True)))
        cl = self.credit_line()
        if cl:
            h += '<p class="small bold r" style="--i:3; margin-top:16px">%s</p>' % esc(cl)
        return 'fin', 'coral', h, self.t('Fin du Wrapped.', 'The end.')

    ORDER = ['cover', 'debut', 'messages', 'temps', 'claude', 'tokens', 'projets', 'marathon', 'record', 'mois', 'horloge',
             'serie', 'phrases', 'politesse', 'profil', 'outils', 'connecteurs', 'fichiers', 'equipe', 'recap', 'fin']

    def card_stats(self, st):
        # the story card: hours, messages, streak, favorite word (never a project or conversation name)
        keep = [self.t('Heures ensemble', 'Hours together'), self.t('Messages', 'Messages'), self.t('Série record', 'Best streak'),
                self.t('Jours actifs', 'Active days'), self.t('Mot préféré', 'Favorite word'), self.t('Heure de pointe', 'Peak hour')]
        d = dict(st)
        return [[k, d[k]] for k in keep if k in d][:4]

    def card_data(self):
        st = self.recap_stats()
        title = self.profile()[0]
        fix = fr_typo if self.fr else en_typo
        return self._fix_card(fix, dict(
            eyebrow='Claude Wrapped %s' % (self.year or ''),
            title=self.name or self.t('Mon année', 'My year'),
            subtitle=self.t('Mon année avec Claude', 'My year with Claude'),
            money=self.money(self.s['tokens']['cost_usd']) if self.s['tokens']['cost_usd'] >= 1 else '',
            moneyLabel=self.t('de Claude au tarif de l\'API', 'of Claude at API prices').replace("'", '\u2019'),
            stats=self.card_stats(st),
            profileLabel=self.t('Mon profil', 'My profile'),
            profile=title.replace("'", '\u2019'),
            tagline=self.profile()[1].replace("'", '\u2019'),
            character=self.character(),
            # the card goes on other people's stories: the repo link only, never a handle
            creditLabel=self.t('Fais ton Claude Wrapped :', 'Make your Claude Wrapped:') if self.repo_link() else '',
            creditLink=self.repo_link() or 'Claude Wrapped',
        ))

    @staticmethod
    def _fix_card(fix, d):
        for k, v in d.items():
            if k == 'character':
                continue
            if isinstance(v, str):
                d[k] = fix(v)
            elif isinstance(v, list):
                d[k] = [[fix(x) for x in row] for row in v]
        return d

    def render(self):
        hide = set(self.st.get('hide') or [])
        if self.discreet:
            hide |= {'projets', 'debut', 'fichiers'}
        out = []
        for sid in self.ORDER:
            if sid in hide:
                continue
            try:
                r = getattr(self, 's_' + sid)()
            except Exception as ex:  # one broken slide must not kill the deck
                print('slide %s skipped: %r' % (sid, ex), file=sys.stderr)
                r = None
            if not r:
                continue
            i, cls, body, aside = r
            out.append('<section id="%s" class="%s">%s<aside>%s</aside></section>' % (i, cls, body, aside))
        with open(os.path.join(ASSETS, 'deck.css'), encoding='utf-8') as fh:
            css = fh.read()
        with open(os.path.join(ASSETS, 'viewer.js'), encoding='utf-8') as fh:
            js = fh.read()
        data = dict(lang=self.lang, card=self.card_data(),
                    file='claude-wrapped-%s%s.png' % (self.year or 'story', ('-' + re.sub(r'[^\w-]+', '', self.name.lower())) if self.name else ''))
        title = 'Claude Wrapped %s%s' % (self.year or '', (' \u00b7 ' + self.name) if self.name else '')
        hint = self.t('\u2190 \u2192 ou clic pour avancer \u00b7 i pour savoir comment c\'est compté \u00b7 f plein écran',
                      '\u2190 \u2192 or click to move \u00b7 i to see how it is counted \u00b7 f fullscreen')
        doc = ('<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1">'
               '<title>%s</title>'
               '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
               '<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:wght@400..800&family=DM+Sans:wght@400;500;700&display=swap" rel="stylesheet">'
               '<style>%s</style></head><body><div id="bars"></div><div id="stage">%s</div><div id="hint">%s</div>'
               '<script>window.WRAPPED = %s;</script><script>%s</script></body></html>\n') % (
            self.lang, esc(title), css, '\n'.join(out), hint,
            json.dumps(data, ensure_ascii=False).replace('</', '<\\/'), js)
        return typo_html(doc, self.fr), len(out)


def main():
    ap = argparse.ArgumentParser(description='Claude Wrapped: render the deck.')
    ap.add_argument('--dir', default=os.path.join(os.path.expanduser('~'), 'claude-wrapped-%d' % date.today().year),
                    help='folder with stats.json (and story.json, prompts.json); default ~/claude-wrapped-<year>')
    ap.add_argument('--stats')
    ap.add_argument('--story')
    ap.add_argument('--out')
    ap.add_argument('--text', action='store_true', help='also print the text of every slide, to check it without a browser')
    a = ap.parse_args()
    stats = load(a.stats or os.path.join(a.dir, 'stats.json'))
    if not stats:
        print('stats.json not found in %s: run collect.py first, or pass --dir with the folder collect.py printed.' % a.dir)
        sys.exit(2)
    story = load(a.story or os.path.join(a.dir, 'story.json'), {})
    prompts = load(os.path.join(os.path.dirname(a.stats) if a.stats else a.dir, 'prompts.json'), [])
    config = load(os.path.join(ASSETS, 'config.json'), {})
    d = Deck(stats, story, prompts, config)
    doc, n = d.render()
    out = a.out or os.path.join(a.dir, 'claude-wrapped.html')
    with open(out, 'w', encoding='utf-8') as fh:
        fh.write(doc)
    print('OK %d slides -> %s' % (n, os.path.abspath(out)))
    if story.get('projects'):
        print('\nProjects (hours, messages, conversations):')
        for name, hrs, msgs, cnt in d.projects():
            print('  %6.1f h %5d %4d  %s' % (hrs, msgs, cnt, name))
        um = d._unmatched
        print('  %6.1f h        %4d  (not in any group)' % (um[0], um[1]))
        for hrs, title in sorted(um[2], reverse=True)[:8]:
            print('           unmatched: %5.1f h  %s' % (hrs, title[:70]))
    if a.text:
        for m in re.finditer(r'<section id="([^"]+)"[^>]*>(.*?)<aside>(.*?)</aside></section>', doc, re.S):
            body = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', m.group(2))).strip()
            print('\n[%s] %s' % (m.group(1), html.unescape(body)))
            if m.group(3).strip():
                print('   (i) ' + html.unescape(re.sub(r'<[^>]+>', '', m.group(3))).strip())


if __name__ == '__main__':
    main()

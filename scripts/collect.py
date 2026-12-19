#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Claude Wrapped, step 1: collect.

Reads the local history of Claude Code and Cowork on this computer and writes
stats.json (all the numbers) and prompts.json (your own messages, used only to
count phrases). Everything stays on this computer: nothing is sent anywhere.

Usage:
  python3 collect.py --out ./claude-wrapped            # current calendar year
  python3 collect.py --out ./claude-wrapped --year 2026
  python3 collect.py --out ./claude-wrapped --since 2026-01-01 --until 2026-12-31
  python3 collect.py --out ./claude-wrapped --all      # everything ever
  python3 collect.py --out ./claude-wrapped --source ~/somewhere/projects

Standard library only. Python 3.8 or newer.
"""
from __future__ import print_function

import argparse
import collections
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, date

HOME = os.path.expanduser('~')
SEP = os.sep

# --------------------------------------------------------------------------
# Where the history lives
# --------------------------------------------------------------------------

def app_data_dirs():
    """Folders where desktop apps keep their data, per OS."""
    out = []
    if sys.platform == 'darwin':
        out.append(os.path.join(HOME, 'Library', 'Application Support'))
    elif os.name == 'nt':
        for var in ('APPDATA', 'LOCALAPPDATA'):
            if os.environ.get(var):
                out.append(os.environ[var])
    else:
        out.append(os.environ.get('XDG_CONFIG_HOME') or os.path.join(HOME, '.config'))
    return out


def find_roots(extra):
    """Return [(dir, kind, label)]. kind is 'code' (Claude Code) or 'cowork'."""
    roots, seen = [], set()

    def add(path, kind, label):
        path = os.path.realpath(os.path.expanduser(path))
        if os.path.isdir(path) and path not in seen:
            seen.add(path)
            roots.append((path, kind, label))

    cfg = os.environ.get('CLAUDE_CONFIG_DIR')
    if cfg:
        add(os.path.join(cfg, 'projects'), 'code', os.path.basename(cfg.rstrip('/\\')) or '.claude')
    try:
        names = sorted(os.listdir(HOME))
    except OSError:
        names = []
    for n in names:
        # ~/.claude, plus extra profiles such as ~/.claude-pro or ~/.claude_work
        if n == '.claude' or (n.startswith('.claude') and n[7:8] in ('-', '_')):
            add(os.path.join(HOME, n, 'projects'), 'code', n)
    for base in app_data_dirs():
        try:
            subs = sorted(os.listdir(base))
        except OSError:
            continue
        for n in subs:
            if n.lower().startswith('claude'):
                add(os.path.join(base, n, 'local-agent-mode-sessions'), 'cowork', n)
    for e in extra or []:
        add(e, 'code', os.path.basename(e.rstrip('/\\')))
    return roots


PRUNE = {'node_modules', '.git', '.venv', 'venv', '__pycache__', 'skills-plugin', '.cache'}


def list_jsonl(roots, since_epoch):
    files, seen = [], set()
    marker = SEP + '.claude' + SEP + 'projects' + SEP
    for root, kind, label in roots:
        for d, dirs, fs in os.walk(root):
            dirs[:] = [x for x in dirs if x not in PRUNE]
            for f in fs:
                if not f.endswith('.jsonl'):
                    continue
                p = os.path.join(d, f)
                if kind == 'cowork' and marker not in p:
                    continue
                try:
                    if since_epoch and os.path.getmtime(p) < since_epoch - 86400:
                        continue
                    rp = os.path.realpath(p)
                except OSError:
                    continue
                if rp in seen:
                    continue
                seen.add(rp)
                files.append((rp, kind, label))
    return files


def read_session_meta():
    """Titles, account first name and connector names that the desktop app keeps
    next to its sessions (small local_*.json files)."""
    titles, connectors, names = {}, {}, collections.Counter()
    for base in app_data_dirs():
        try:
            subs = os.listdir(base)
        except OSError:
            continue
        for n in subs:
            if not n.lower().startswith('claude'):
                continue
            for sub in ('local-agent-mode-sessions', 'claude-code-sessions'):
                top = os.path.join(base, n, sub)
                if not os.path.isdir(top):
                    continue
                for d, dirs, fs in os.walk(top):
                    depth = d[len(top):].count(SEP)
                    if depth >= 2:
                        dirs[:] = []
                    for f in fs:
                        if not (f.startswith('local_') and f.endswith('.json')):
                            continue
                        try:
                            p = os.path.join(d, f)
                            if os.path.getsize(p) > 5000000:
                                continue
                            with open(p, encoding='utf-8') as fh:
                                m = json.load(fh)
                        except Exception:
                            continue
                        if not isinstance(m, dict):
                            continue
                        t = m.get('title')
                        if t:
                            for k in ('sessionId', 'cliSessionId'):
                                if m.get(k):
                                    titles[m[k]] = t
                        if m.get('accountName'):
                            names[str(m['accountName']).split()[0]] += 1
                        for s in m.get('remoteMcpServersConfig') or []:
                            if isinstance(s, dict) and s.get('uuid') and s.get('name'):
                                connectors[s['uuid']] = s['name']
    return titles, connectors, (names.most_common(1)[0][0] if names else None)


# --------------------------------------------------------------------------
# Reading one transcript file
# --------------------------------------------------------------------------

SKIP_PREFIX = ('<command-', '<local-command', '<task-notification', '<scheduled-task', '<system-reminder',
               'Caveat:', '<bash-', '<side-sessions', '<ci-monitor', '[Request interrupted', '<user-prompt-submit-hook',
               '<session-start-hook', '<teammate-message', '<channel-message', '[Cross-session delivery notice]')
EDIT_TOOLS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')


def to_epoch(s):
    if not s or not isinstance(s, str):
        return None
    try:
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        # Python < 3.11 wants 0, 3 or 6 decimals
        m = re.match(r'(.*T\d\d:\d\d:\d\d)\.(\d+)(.*)$', s)
        if m:
            s = m.group(1) + '.' + (m.group(2) + '000000')[:6] + m.group(3)
        return datetime.fromisoformat(s).timestamp()
    except Exception:
        return None


def text_of(content):
    if isinstance(content, str):
        return content, False
    parts, tool_result = [], False
    for b in content or []:
        if not isinstance(b, dict):
            continue
        if b.get('type') == 'text':
            t = b.get('text') or ''
            if not t.lstrip().startswith(SKIP_PREFIX) or not parts:
                parts.append(t)
        elif b.get('type') == 'tool_result':
            tool_result = True
    return '\n'.join(parts), tool_result


def nlines(s):
    return (s.count('\n') + 1) if isinstance(s, str) and s else 0


BASH_RX = re.compile(r'(?:cd\s+[^;&|]+(?:&&|;)\s*)*(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+)*(?:sudo\s+|time\s+|exec\s+)?([\w./~+-]+)')


def process(job):
    path, kind, label = job
    parts = path.split(SEP)
    sub = 'subagents' in parts
    parent = None
    if sub:
        i = parts.index('subagents')
        parent = parts[i - 1] if i > 0 else None
    m = re.search(r'(local_[0-9a-f-]{36})', path)
    r = dict(path=path, src='cowork' if kind == 'cowork' else label, sub=sub, parent=parent,
             fid=os.path.basename(path)[:-6], local=m.group(1) if m else None,
             sid=None, cwd=None, title=None, events=[], prompts=[], intr=[], cost=None,
             scheduled=False, msgs={})
    try:
        fh = open(path, 'rb')
    except OSError:
        return r
    with fh:
        for ln, raw in enumerate(fh):
            if raw.startswith(b'{"type":"'):
                if not (raw.startswith(b'{"type":"cost-state"') or raw.startswith(b'{"type":"custom-title"')
                        or raw.startswith(b'{"type":"ai-title"') or raw.startswith(b'{"type":"summary"')):
                    if (b'"type":"assistant"' not in raw[:200] and b'"type":"user"' not in raw[:200]
                            and b'"queued_command"' not in raw):
                        continue
            elif (b'"type":"assistant"' not in raw and b'"type":"user"' not in raw
                    and b'"queued_command"' not in raw):
                continue
            try:
                d = json.loads(raw)
            except Exception:
                continue
            if not isinstance(d, dict):
                continue
            t = d.get('type')
            if t == 'attachment':
                # a message typed while Claude was still working is stored as a queued_command attachment
                a = d.get('attachment') or {}
                kind_ = str((a.get('origin') or {}).get('kind'))
                if (a.get('type') != 'queued_command' or d.get('isSidechain')
                        or kind_ not in ('human', 'None') or a.get('commandMode') not in ('prompt', None)):
                    continue
                pr = a.get('prompt')
                if isinstance(pr, list):
                    pr = '\n'.join(b.get('text') or '' for b in pr if isinstance(b, dict) and b.get('type') == 'text')
                s = pr.strip() if isinstance(pr, str) else ''
                if not s or s.startswith(SKIP_PREFIX):
                    continue
                when = to_epoch(a.get('timestamp') or d.get('timestamp'))
                if when:
                    r['events'].append(('u', when))
                r['prompts'].append((when, s[:4000], kind_))
                continue
            if t == 'custom-title':
                r['title'] = d.get('customTitle') or r['title']
                continue
            if t == 'ai-title':
                if not r['title']:
                    r['title'] = d.get('aiTitle') or d.get('title')
                continue
            if t == 'summary':
                if not r['title'] and d.get('summary'):
                    r['title'] = d.get('summary')
                continue
            if t == 'cost-state':
                r['cost'] = {k: d.get(k) for k in ('totalCostUSD', 'totalLinesAdded', 'totalLinesRemoved')}
                continue
            if t not in ('user', 'assistant'):
                continue
            r['sid'] = r['sid'] or d.get('sessionId')
            r['cwd'] = r['cwd'] or d.get('cwd')
            if d.get('turnOrigin') == 'scheduled':
                r['scheduled'] = True
            when = to_epoch(d.get('timestamp'))
            msg = d.get('message') or {}
            if not isinstance(msg, dict):
                continue
            if t == 'user':
                txt, tr = text_of(msg.get('content'))
                if tr:
                    continue
                if '[Request interrupted' in txt:
                    r['intr'].append(when)
                    continue
                kind_ = str((d.get('origin') or {}).get('kind'))
                if (d.get('isMeta') or d.get('promptSource') == 'system' or d.get('isSidechain')
                        or kind_ in ('task-notification', 'peer') or d.get('isCompactSummary')):
                    if d.get('isCompactSummary'):
                        r['prompts'].append((when, 'This session is being continued', kind_))
                    continue
                s = txt.strip()
                if not s or s.startswith(SKIP_PREFIX):
                    continue
                if when:
                    r['events'].append(('u', when))
                r['prompts'].append((when, s[:4000], kind_))
            else:
                mid = msg.get('id') or ('%s#%d' % (path, ln))
                if when:
                    r['events'].append(('a', when))
                e = r['msgs'].get(mid)
                if e is None:
                    u = msg.get('usage') or {}
                    st = u.get('server_tool_use') or {}
                    mo = msg.get('model')
                    e = r['msgs'][mid] = dict(
                        m=mo if mo and mo != '<synthetic>' else None,
                        u=[u.get(k) if isinstance(u.get(k), int) else 0 for k in
                           ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')],
                        w=st.get('web_search_requests') if isinstance(st.get('web_search_requests'), int) else 0,
                        tl=[], la=0, lr=0, t=when)
                for b in msg.get('content') or []:
                    if not isinstance(b, dict) or b.get('type') != 'tool_use':
                        continue
                    name = b.get('name') or '?'
                    inp = b.get('input') or {}
                    if not isinstance(inp, dict):
                        inp = {}
                    key = ''
                    if name in EDIT_TOOLS:
                        key = inp.get('file_path') or inp.get('notebook_path') or ''
                        if name == 'Write':
                            e['la'] += nlines(inp.get('content'))
                        elif name == 'Edit':
                            e['la'] += nlines(inp.get('new_string')); e['lr'] += nlines(inp.get('old_string'))
                        elif name == 'MultiEdit':
                            for ed in inp.get('edits') or []:
                                if isinstance(ed, dict):
                                    e['la'] += nlines(ed.get('new_string')); e['lr'] += nlines(ed.get('old_string'))
                    elif name == 'Bash':
                        cmd = (inp.get('command') or '').strip()
                        mm = BASH_RX.match(cmd)
                        if mm:
                            key = os.path.basename(mm.group(1))
                    elif name == 'Skill':
                        key = str(inp.get('skill') or '?')
                    elif name in ('Agent', 'Task'):
                        key = str(inp.get('subagent_type') or 'general')
                    elif name == 'Artifact':
                        if inp.get('action') in (None, 'publish') and (inp.get('file_path') or inp.get('root')):
                            key = 'update' if inp.get('url') else 'new'
                    elif 'artifact' in name.lower() and re.search(r'publish|create_from_type', name):
                        key = 'update' if inp.get('slug') else 'new'
                    e['tl'].append((name, key))
    return r


# --------------------------------------------------------------------------
# Helpers for the numbers
# --------------------------------------------------------------------------

def W(u):
    """Tokens weighted by their price relative to input tokens (Anthropic's standard ratios)."""
    return u[0] + 5 * u[1] + 0.1 * u[2] + 1.25 * u[3]


# Public API input price, USD per million tokens. Output = 5x, cache read = 0.1x, cache write = 1.25x.
KNOWN_PRICES = [
    (r'opus-4-[5-9]|opus-4\.[5-9]', 5.0),
    (r'opus-4|opus-3|claude-3-opus', 15.0),
    (r'sonnet-[34]|3-[57]-sonnet|3-sonnet', 3.0),
    (r'haiku-4', 1.0),
    (r'3-5-haiku|haiku-3-5', 0.8),
    (r'3-haiku|haiku-3', 0.25),
]
DEFAULT_PRICES = [(r'opus', 5.0), (r'sonnet', 3.0), (r'haiku', 1.0), (r'', 5.0)]


def known_rate(model):
    mo = (model or '').lower()
    for rx, p in KNOWN_PRICES:
        if re.search(rx, mo):
            return p / 1e6
    return None


def default_rate(model):
    mo = (model or '').lower()
    for rx, p in DEFAULT_PRICES:
        if re.search(rx, mo):
            return p / 1e6
    return 5e-6


def active_seconds(times, gap=600):
    times = sorted(times)
    tot = 0.0
    for a, b in zip(times, times[1:]):
        d = b - a
        if d < gap:
            tot += d
    return tot


UUID_RX = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
INTERNAL_RX = re.compile(r'^(ccd_|claude_browser|claude-in-chrome|claude_in_chrome|claude_preview|computer-use|workspace$|cowork|'
                         r'terminal$|scheduled-tasks|mcp-registry|visualize|memory$|claude-artifacts|session_info|'
                         r'claude_code_ios_simulator|easel$|ide$|remote-devices)', re.I)
BROWSER_RX = re.compile(r'claude_browser|claude-in-chrome|claude_in_chrome|claude_preview|playwright|puppeteer|chrome-devtools|browsermcp', re.I)
WEB_RX = re.compile(r'^(WebSearch|WebFetch)$|web_search|web_fetch|search_web|fetch_url|firecrawl_(scrape|search|map|crawl|agent)|_exa$|tavily|brave_web', re.I)
PRETTY = {'github': 'GitHub', 'gmail': 'Gmail', 'figma': 'Figma', 'notion': 'Notion', 'linear': 'Linear', 'slack': 'Slack',
          'stripe': 'Stripe', 'vercel': 'Vercel', 'supabase': 'Supabase', 'exa': 'Exa', 'context7': 'Context7',
          'playwright': 'Playwright', 'sentry': 'Sentry', 'asana': 'Asana', 'atlassian': 'Atlassian', 'canva': 'Canva',
          'hubspot': 'HubSpot', 'airtable': 'Airtable', 'zapier': 'Zapier', 'n8n': 'n8n', 'webflow': 'Webflow',
          'whimsical-desktop': 'Whimsical', 'google_drive': 'Google Drive', 'google_calendar': 'Google Calendar'}
# Guess a service from the tool names when the app does not give us its name.
GUESS = [
    (r'firecrawl', 'Firecrawl'), (r'notion', 'Notion'), (r'stripe', 'Stripe'), (r'webflow|data_sites_tool', 'Webflow'),
    (r'use_figma|get_design_context|figma', 'Figma'), (r'execute_sql|apply_migration', 'Supabase'),
    (r'list_deployments|get_runtime_logs', 'Vercel'), (r'create_pull_request|search_code|get_file_contents', 'GitHub'),
    (r'search_threads|get_thread|label_thread', 'Gmail'), (r'suggest_time|respond_to_event', 'Google Calendar'),
    (r'read_file_content|download_file_content|list_recent_files', 'Google Drive'),
    (r'list_bases|list_records_for_table|list_tables_for_base', 'Airtable'), (r'list-brand-kits|export-design', 'Canva'),
    (r'scenarios_|app-modules', 'Make'), (r'n8n|search_workflows|get_workflow_details', 'n8n'),
    (r'list_cycles|linear', 'Linear'), (r'slack', 'Slack'), (r'jira|confluence', 'Jira / Confluence'),
    (r'hubspot|search_crm_objects', 'HubSpot'), (r'asana', 'Asana'), (r'clickup', 'ClickUp'), (r'monday', 'monday.com'),
    (r'sentry', 'Sentry'), (r'zapier', 'Zapier'), (r'shopify', 'Shopify'), (r'calendly|event_types-', 'Calendly'),
    (r'edit_flowchart|whimsical', 'Whimsical'), (r'miro', 'Miro'), (r'hyperframes|heygen', 'HeyGen'),
    (r'text_to_speech|elevenlabs', 'ElevenLabs'), (r'posthog', 'PostHog'), (r'intercom', 'Intercom'),
    (r'outlook|sharepoint|teams_', 'Microsoft 365'), (r'dropbox', 'Dropbox'), (r'box_', 'Box'), (r'attio', 'Attio'),
    (r'pipedrive', 'Pipedrive'), (r'circle|community_member', 'Circle'), (r'activecampaign|add_contact_to_automation', 'ActiveCampaign'),
    (r'describe_funnels|create_funnel', 'Systeme.io'), (r'initiate_project|remix_project', 'Lovable'),
    (r'create_transfer_request|list_bank_accounts', 'Qonto'), (r'resolve-library-id', 'Context7'),
    (r'browser_navigate', 'Playwright'), (r'web_search_exa', 'Exa'), (r'haloscan', 'Haloscan'),
]


def server_of(tool):
    p = tool.split('__')
    return p[1] if len(p) >= 3 else (p[1] if len(p) == 2 else '')


def pretty_server(srv, names, tools_used):
    if srv in names:
        return names[srv], True
    if UUID_RX.match(srv):
        blob = ' '.join(tools_used).lower()
        for rx, nm in GUESS:
            if re.search(rx, blob):
                return nm, False
        return 'Connecteur ' + srv[:8], False
    s = srv
    if s.startswith('claude_ai_'):
        s = s[len('claude_ai_'):]
    if s.startswith('plugin_'):
        bits = s.split('_')
        s = bits[-1] if len(bits) > 2 else s[7:]
    low = s.lower()
    if low in PRETTY:
        return PRETTY[low], True
    s = s.replace('_', ' ').replace('-', ' ').strip()
    return (s[:1].upper() + s[1:]) if s else srv, True


def pretty_model(m):
    if not m:
        return None
    mo = m.lower().replace('claude-', '')
    mo = re.sub(r'-\d{8}$', '', mo)
    fam = re.search(r'(opus|sonnet|haiku|fable|mythos)', mo)
    nums = re.findall(r'\d+', mo)
    if not fam:
        return m
    name = fam.group(1).capitalize()
    if nums:
        name += ' ' + '.'.join(nums[:2])
    return name


STOP = set("""
a à au aux avec ce ces cette cet c ça ca d dans de des du elle en et est être il ils je j l la le les leur lui ma mais me même mes moi mon ne n nos notre nous on ou où par pas pour qu que qui sa se ses si son sur ta te tes toi ton tu un une vos votre vous y s t m est c'est j'ai qu'il que les plus fait faire faut bien aussi tout tous comme ai as a été sont suis va vas peux peut veux dois
quand donc comment quoi là qu'on on ya y'a juste avant après alors encore déjà fais met mets mettre dis dit vois voir sous entre très trop car ni non oui ok ici ça ceux celle celui cela leurs dont puis vers chez sans genre trucs veut faut peut-être etc bah ben bon bref enfin
the a an and or but if of to in on at for with by from is are was were be been it its this that these those i you he she we they me my your our their not no do does did have has had will would can could should just so then than there here what which who how when also into out up down over all any some more most other such only own same too very
""".split())


WORD_NOISE = re.compile(r'```.*?```|https?://\S+|www\.\S+|\S+@\S+\.\S+|<[^>]{1,200}>|\S*[/\\]\S+|\S+\.(?:md|py|js|ts|tsx|html|css|json|txt|mp4|mov|png|jpg|pdf)\b', re.S | re.I)
CODE_LINE = re.compile(r'^.*(?:[;{}]\s*$|\b\d+(?:[.,]\d+)?\s?(?:ms|px|kib|mib|gib|kb|mb|gb|fps)\b|^\s*(?:at |File "|Traceback|\$ |> |\d{1,2}:\d{2}:\d{2})).*$', re.M | re.I)
TECH_WORDS = {'px', 'kib', 'mib', 'gib', 'kb', 'mb', 'gb', 'ms', 'rem', 'vh', 'vw', 'rgba', 'rgb', 'hsl', 'div', 'span', 'const',
              'var', 'null', 'undefined', 'src', 'href', 'stderr', 'stdout', 'http', 'https', 'www', 'json', 'html', 'css', 'utf'}
BUILTIN_SKILLS = {'claude-api', 'dataviz', 'update-config', 'keybindings-help', 'code-review', 'simplify', 'loop', 'schedule', 'init',
                  'security-review', 'run', 'plugin-authoring', 'workflow-authoring', 'fewer-permission-prompts', 'claude-approvals',
                  'ship', 'ship-local', 'steward', 'review', 'pr-comments', 'statusline', 'debug', 'skill-creator', 'artifact-emulator',
                  'docx', 'pdf', 'pptx', 'xlsx', 'docs', 'artifact-design', 'frontend-design', 'canvas-design', 'brand-guidelines',
                  'internal-comms', 'theme-factory', 'algorithmic-art', 'slack-gif-creator', 'webapp-testing', 'mcp-builder',
                  'web-artifacts-builder', 'doc-coauthoring', 'google-workspace', 'chrome-browser', 'computer-use', 'deep-research',
                  'consolidate-memory', 'import-memory', 'explain-usage', 'morning', 'setup-claude',
                  'ship-pr', 'built-in-browser'}
SHELL_WORDS = {'for', 'while', 'if', 'then', 'do', 'done', 'cd', 'export', 'set', 'source', '.', 'true', 'false', '[', '[[',
               'case', 'function', 'echo', 'printf', 'sleep', 'eval', 'exec', 'time', 'unset', 'local', '{', '(', 'until'}


def name_key(n):
    n = re.sub(r'\.(io|com|ai|app|so|dev)$', '', n.strip().lower())
    n = re.sub(r'[^a-z0-9]', '', n)
    return re.sub(r'(?:mcp|server|api|search|connector)+$', '', n) or n


def streak_of(days, today):
    if not days:
        return dict(best=0, start=None, end=None, current=0, current_start=None, ongoing=False)
    ds = sorted(days)
    best = cur = 1
    cs = bs = be = ds[0]
    for a, b in zip(ds, ds[1:]):
        if (b - a).days == 1:
            cur += 1
        else:
            cur = 1
            cs = b
        if cur > best:
            best, bs, be = cur, cs, b
    ongoing = (today - ds[-1]).days <= 1
    return dict(best=best, start=bs.isoformat(), end=be.isoformat(), current=cur if ongoing else 0,
                current_start=cs.isoformat() if ongoing else None, ongoing=ongoing and be == ds[-1])


def count_rx(texts, rx):
    c = re.compile(rx, re.I)
    return sum(len(c.findall(t)) for t in texts)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description='Claude Wrapped: collect stats from local Claude history.')
    ap.add_argument('--out', help='output folder (default: ~/claude-wrapped-<year>)')
    ap.add_argument('--year', type=int, help='calendar year (default: current year)')
    ap.add_argument('--since', help='start date YYYY-MM-DD')
    ap.add_argument('--until', help='end date YYYY-MM-DD (inclusive)')
    ap.add_argument('--all', action='store_true', help='the whole history')
    ap.add_argument('--source', action='append', default=[], help='extra folder holding Claude Code transcripts')
    ap.add_argument('--workers', type=int, default=0)
    a = ap.parse_args()

    t0 = time.time()
    now = datetime.now()
    today = now.date()
    if a.all:
        since, until = None, None
    elif a.since or a.until:
        since = datetime.strptime(a.since, '%Y-%m-%d') if a.since else None
        until = (datetime.strptime(a.until, '%Y-%m-%d') + timedelta(days=1)) if a.until else None
    else:
        y = a.year or today.year
        since, until = datetime(y, 1, 1), datetime(y + 1, 1, 1)
    s_ep = since.timestamp() if since else None
    u_ep = until.timestamp() if until else None

    def inside(ts):
        return ts is not None and (s_ep is None or ts >= s_ep) and (u_ep is None or ts < u_ep)

    if not a.out:
        a.out = os.path.join(HOME, 'claude-wrapped-%s' % ('all' if a.all else (since.year if since else 'all')))
    roots = find_roots(a.source)
    jobs = list_jsonl(roots, s_ep)
    if not jobs:
        print('NO_DATA: no Claude Code or Cowork history found on this computer.')
        print('Looked in: ' + (', '.join(r[0] for r in roots) or '~/.claude/projects and the Claude app data folder'))
        sys.exit(2)
    jobs.sort(key=lambda j: -os.path.getsize(j[0]))
    print('Reading %d files from %d place(s)...' % (len(jobs), len(roots)), flush=True)

    res = None
    try:
        import multiprocessing
        n = a.workers or max(1, min(8, (os.cpu_count() or 2)))
        if n > 1 and len(jobs) > 20:
            with multiprocessing.Pool(n) as pool:
                res = pool.map(process, jobs, chunksize=1)
    except Exception as ex:  # pragma: no cover
        print('(parallel read failed, reading one by one: %s)' % ex)
        res = None
    if res is None:
        res = [process(j) for j in jobs]

    titles, conn_names, account = read_session_meta()
    for r in res:
        if not r['title']:
            r['title'] = titles.get(r['local']) or titles.get(r['sid']) or titles.get(r['fid'])

    # ---- keep only the period
    for r in res:
        r['events'] = [e for e in r['events'] if inside(e[1])]
        r['prompts'] = [p for p in r['prompts'] if inside(p[0])]
        r['intr'] = [i for i in r['intr'] if inside(i)]
        allm = r['msgs']
        keep = {k: v for k, v in allm.items() if inside(v['t'])}
        if r['cost'] and allm and len(keep) < len(allm):
            tot = sum(W(v['u']) for v in allm.values()) or 1
            frac = sum(W(v['u']) for v in keep.values()) / tot
            r['cost'] = {k: (v * frac if isinstance(v, (int, float)) else v) for k, v in r['cost'].items()}
        r['msgs'] = keep
    res = [r for r in res if r['events'] or r['msgs'] or r['prompts']]
    if not res:
        print('NO_DATA_IN_PERIOD: history found, but nothing in the chosen period. Try --all.')
        sys.exit(3)

    # ---- de-duplicate: a resumed or forked conversation copies the old messages.
    def first_ts(r):
        ts = [e[1] for e in r['events']] + [m['t'] for m in r['msgs'].values() if m['t']]
        return min(ts) if ts else 9e12
    res.sort(key=first_ts)
    seen_ev, seen_p, seen_m, seen_i = set(), set(), set(), set()
    for r in res:
        r['oev'] = [e for e in r['events'] if e not in seen_ev]
        seen_ev.update(r['events'])
        r['op'] = [p for p in r['prompts'] if (p[0], p[1]) not in seen_p]
        seen_p.update((p[0], p[1]) for p in r['prompts'])
        r['om'] = {k: v for k, v in r['msgs'].items() if k not in seen_m}
        seen_m.update(r['msgs'])
        r['oi'] = [i for i in r['intr'] if i not in seen_i]
        seen_i.update(r['intr'])
        r['own'] = (len(r['op']) / len(r['prompts'])) if r['prompts'] else (
            (len(r['om']) / len(r['msgs'])) if r['msgs'] else 1.0)

    main_files = [r for r in res if not r['sub']]
    sub_files = [r for r in res if r['sub']]

    # ---- your messages
    BAD = ('This session is being continued', '<artifact-content-authored-by-others', '<artifact-view-context',
           'Browserslist:')
    compactions = 0
    P = []  # (epoch, text, file)
    for r in main_files:
        r['cp'] = []
        if r['scheduled']:
            continue
        for ts, txt, k in r['op']:
            if txt.startswith(BAD):
                compactions += txt.startswith(('This session is being continued', '<artifact-content-authored-by-others'))
                continue
            c = re.sub(r'<widget_context_hint>.*', '', txt, flags=re.S)
            c = re.sub(r'<uploaded_files>.*?</uploaded_files>', '', c, flags=re.S)
            c = re.sub(r'<system-reminder>.*?</system-reminder>', '', c, flags=re.S).strip()
            if c:
                P.append((ts, c, r))
                r['cp'].append(ts)
    P.sort(key=lambda p: p[0])
    if not P:
        print('NO_MESSAGES: no message typed by you in the period.')
        sys.exit(3)
    texts = [p[1] for p in P]
    loc = lambda ts: datetime.fromtimestamp(ts)

    human = [r for r in main_files if not r['scheduled'] and r['cp']]
    sched = [r for r in main_files if r['scheduled']]
    for r in res:
        r['act'] = active_seconds([e[1] for e in r['oev']])
        if not r['title']:
            fp = next((p for p in r['op'] if p[1] and not p[1].startswith(BAD)), None)
            r['title'] = (re.sub(r'\s+', ' ', fp[1])[:60]) if fp else None

    # ---- time
    minutes = set()
    for r in main_files:
        if r['scheduled']:
            continue
        for e in r['oev']:
            minutes.add(int(e[1] // 60))
    hours_total = len(minutes) / 60.0
    days = collections.Counter(loc(p[0]).date() for p in P)

    # ---- Claude's side
    allm = [m for r in res for m in r['om'].values()]
    tl = [t for m in allm for t in m['tl']]
    tools = collections.Counter(t[0] for t in tl)
    bash = collections.Counter(t[1] for t in tl if t[0] == 'Bash' and t[1] and t[1] not in SHELL_WORDS)

    # ---- cost: the apps note it themselves per session (cost-state). Elsewhere: tokens x public price.
    subs_by_parent = collections.Counter(r['parent'] for r in sub_files if r['om'])
    covered = set()
    cost_app, la_app, lr_app = 0.0, 0, 0
    for r in main_files:
        c = r['cost'] or {}
        if (c.get('totalCostUSD') or 0) > 0 and r['own'] >= 0.5:
            covered.add(r['fid'])
            cost_app += c.get('totalCostUSD') or 0
            la_app += int(c.get('totalLinesAdded') or 0)
            lr_app += int(c.get('totalLinesRemoved') or 0)
    # calibrate unknown models on clean sessions (one file, no sub-agents, nothing copied)
    clean = [r for r in main_files if r['fid'] in covered and r['own'] >= 0.99 and not subs_by_parent[r['fid']]]
    unk_rate = None
    if len(clean) >= 3:
        c_tot = sum(r['cost']['totalCostUSD'] for r in clean)
        c_known, w_unk = 0.0, 0.0
        for r in clean:
            for m in r['msgs'].values():
                kr = known_rate(m['m'])
                if kr is None:
                    w_unk += W(m['u'])
                else:
                    c_known += kr * W(m['u'])
        if w_unk > 0 and c_tot > c_known:
            unk_rate = (c_tot - c_known) / w_unk

    def rate(model):
        kr = known_rate(model)
        if kr is not None:
            return kr
        return unk_rate if unk_rate else default_rate(model)

    cost_est, la_est, lr_est = 0.0, 0, 0
    est_by_src = collections.Counter()
    for r in res:
        is_cov = (r['fid'] in covered) if not r['sub'] else (r['parent'] in covered)
        if is_cov:
            continue
        for m in r['om'].values():
            v = rate(m['m']) * W(m['u'])
            cost_est += v
            est_by_src[r['src']] += v
            la_est += m['la']
            lr_est += m['lr']
    U = [0, 0, 0, 0]
    for m in allm:
        for i in range(4):
            U[i] += m['u'][i]

    # ---- conversations, projects
    def actions_of(r):
        return sum(len(m['tl']) for m in r['om'].values())
    convs = []
    for r in sorted(human, key=lambda r: -r['act']):
        st = min([e[1] for e in r['oev']] + r['cp'])
        convs.append(dict(title=(r['title'] or '').strip()[:90], folder=os.path.basename((r['cwd'] or '').rstrip('/\\')),
                          hours=round(r['act'] / 3600.0, 2), messages=len(r['cp']), actions=actions_of(r),
                          start=loc(st).strftime('%Y-%m-%d %H:%M'), src=r['src']))
    marathon = convs[0] if convs else None

    # ---- rhythm
    hr = collections.Counter(loc(p[0]).hour for p in P)
    wd = collections.Counter(loc(p[0]).weekday() for p in P)
    mo = collections.Counter(loc(p[0]).strftime('%Y-%m') for p in P)
    first_m, last_m = min(mo), max(mo)
    months = []
    y, m_ = int(first_m[:4]), int(first_m[5:])
    while '%04d-%02d' % (y, m_) <= last_m:
        k = '%04d-%02d' % (y, m_)
        months.append([k, mo.get(k, 0)])
        m_ += 1
        if m_ > 12:
            y, m_ = y + 1, 1
    last_day = loc(P[-1][0]).date()
    rec_day, rec_n = days.most_common(1)[0]
    rec_titles = collections.Counter(p[2]['title'] or '' for p in P if loc(p[0]).date() == rec_day).most_common(3)
    night = sum(hr[h] for h in range(5))

    # ---- words and phrases
    n_words = sum(len(t.split()) for t in texts)
    ctexts = [CODE_LINE.sub(' ', WORD_NOISE.sub(' ', t)) for t in texts]
    words = re.findall(r"[^\W\d_][\w'’-]*", ' '.join(ctexts).lower())
    wc = collections.Counter(w.strip("'’-") for w in words)
    top_words = [(w, c) for w, c in wc.most_common(400) if w and w not in STOP and w not in TECH_WORDS and len(w) > 1 and not w.isdigit()][:60]
    shorts = collections.Counter(re.sub(r'[\s.!?…]+$', '', t.strip().lower()) for t in texts if len(t) <= 30)
    top_short = [(s, c) for s, c in shorts.most_common(40) if s][:30]
    bi = collections.Counter()
    for t in ctexts:
        ws = [w for w in re.findall(r"[^\W\d_][\w'’]*", t.lower())]
        for i in range(len(ws) - 1):
            if ws[i] in TECH_WORDS or ws[i + 1] in TECH_WORDS:
                continue
            if ws[i] not in STOP or ws[i + 1] not in STOP:
                bi[ws[i] + ' ' + ws[i + 1]] += 1
    top_bigrams = [(b, c) for b, c in bi.most_common(40)]

    lens = sorted(len(t) for t in texts)
    polite = dict(
        please=count_rx(texts, r"\bstp\b|\bsvp\b|s['’]il (?:te|vous) pla[iî]t|\bplease\b|\bpls\b|\bplz\b"),
        thanks=count_rx(texts, r"\bmerci\b|\bthanks\b|\bthank you\b|\bthx\b"),
        why=count_rx(texts, r"\bpourquoi\b|\bwhy\b"),
        questions=count_rx(texts, r"\?"),
        interrupts=sum(len(r['oi']) for r in main_files),
        swears={w: count_rx(texts, rx) for w, rx in (
            ('merde', r'\bmerde'), ('bordel', r'\bbordel'), ('putain', r'\bputain|\bptn\b'),
            ('fuck', r'\bfuck'), ('shit', r'\bshit\b'), ('damn', r'\bdamn\b'), ('wtf', r'\bwtf\b'))},
    )
    fr_score = sum(wc[w] for w in ('je', 'tu', 'le', 'la', 'est', 'pas', 'les', 'que', 'stp', 'fais'))
    en_score = sum(wc[w] for w in ('the', 'you', 'is', 'it', 'please', 'this', 'can', 'what', 'and', 'to'))

    # ---- tools, connectors, files
    browser = sum(c for n, c in tools.items() if BROWSER_RX.search(n))
    web = sum(c for n, c in tools.items() if WEB_RX.search(n.split('__')[-1]) or WEB_RX.search(n)) + sum(m['w'] for m in allm)
    srv_tools = collections.defaultdict(collections.Counter)
    for n, c in tools.items():
        if n.startswith('mcp__'):
            s = server_of(n)
            if s and not INTERNAL_RX.match(s):
                srv_tools[s][n.split('__', 2)[-1]] += c
    conn = collections.OrderedDict()
    for s, tc in sorted(srv_tools.items(), key=lambda x: -sum(x[1].values())):
        name, sure = pretty_server(s, conn_names, list(tc))
        if name.lower() in ('visualize',):
            continue
        if name.lower() in PRETTY:
            name = PRETTY[name.lower()]
        e = conn.setdefault(name_key(name), dict(name=name, calls=0, ids=[], sure=sure, sample=[]))
        if name[:1].isupper() and not e['name'][:1].isupper():
            e['name'] = name
        e['calls'] += sum(tc.values())
        e['ids'].append(s)
        e['sure'] = e['sure'] and sure
        e['sample'] = (e['sample'] + [t for t, _ in tc.most_common(4)])[:6]
    connectors = sorted(conn.values(), key=lambda e: -e['calls'])

    files = collections.Counter(t[1] for t in tl if t[0] in EDIT_TOOLS and t[1])
    ext = collections.Counter()
    for f, c in files.items():
        ext[os.path.splitext(f)[1].lower() or '(none)'] += c
    top_files = []
    for f, c in files.most_common(6):
        top_files.append(dict(name=os.path.basename(f), parent=os.path.basename(os.path.dirname(f)), count=c))

    models = collections.Counter(pretty_model(m['m']) for m in allm if m['m'])
    skills = collections.Counter(t[1] for t in tl if t[0] == 'Skill' and t[1])
    skills_own = collections.Counter({k: v for k, v in skills.items()
                                      if not k.startswith(('anthropic-skills:', 'cowork-plugin-management:'))
                                      and k.split(':')[-1] not in BUILTIN_SKILLS})
    sched_titles = collections.Counter((r['title'] or '?')[:60] for r in sched)
    pages_new = sum(1 for t in tl if t[1] == 'new' and 'artifact' in t[0].lower())

    srcs = collections.Counter(p[2]['src'] for p in P)
    fp = P[0]
    stats = dict(
        version=1,
        generated_at=now.isoformat(timespec='seconds'),
        period=dict(since=since.date().isoformat() if since else None,
                    until=(until - timedelta(days=1)).date().isoformat() if until else None,
                    first=loc(P[0][0]).isoformat(timespec='minutes'), last=loc(P[-1][0]).isoformat(timespec='minutes'),
                    today=today.isoformat(), year=(since.year if since and until and until.year - since.year == 1 else None)),
        account_name=account,
        lang_guess='fr' if fr_score >= en_score else 'en',
        sources=dict(messages=dict(srcs), roots=[dict(kind=k, label=l) for _, k, l in roots],
                     files=len(res), conversations=len(human)),
        first_message=dict(at=loc(fp[0]).isoformat(timespec='minutes'), text=fp[1][:400], src=fp[2]['src'],
                           title=fp[2]['title']),
        volume=dict(messages=len(P), words=n_words, median_chars=lens[len(lens) // 2], longest_chars=lens[-1]),
        time=dict(hours=round(hours_total, 1), days_active=len(days), conversations=len(human),
                  scheduled_runs=len(sched)),
        claude=dict(responses=len(allm), actions=len(tl), bash=tools.get('Bash', 0),
                    lines_added=la_app + la_est, lines_removed=lr_app + lr_est,
                    lines_from_app=bool(la_app), subagent_files=sum(1 for r in sub_files if r['om']),
                    agent_calls=sum(1 for t in tl if t[0] in ('Agent', 'Task'))),
        tokens=dict(input=U[0], output=U[1], cache_read=U[2], cache_write=U[3],
                    cost_usd=round(cost_app + cost_est), cost_from_app=round(cost_app), cost_estimated=round(cost_est),
                    estimated_by_source={k: round(v) for k, v in est_by_src.items()},
                    unknown_model_rate_per_mtok_input=round(unk_rate * 1e6, 3) if unk_rate else None),
        conversations=convs[:400],
        marathon=marathon,
        record_day=dict(date=rec_day.isoformat(), messages=rec_n,
                        titles=[[t, c] for t, c in rec_titles],
                        next=[[d.isoformat(), c] for d, c in days.most_common(3)[1:]]),
        months=months,
        partial_last_month=dict(month=last_m, days=last_day.day) if last_m == today.strftime('%Y-%m') else None,
        hours=[hr[h] for h in range(24)],
        weekdays=[wd[i] for i in range(7)],
        night=dict(messages=night, share=round(night / len(P), 3)),
        weekend_share=round((wd[5] + wd[6]) / len(P), 3),
        streak=streak_of(list(days), today),
        phrases=dict(top_short=top_short, top_words=top_words, top_bigrams=top_bigrams),
        politeness=polite,
        tools=dict(browser=browser, web=web, bash_top=bash.most_common(8),
                   top=[[n, c] for n, c in tools.most_common(15)]),
        connectors=connectors,
        files=dict(edits=sum(files.values()), distinct=len(files), top=top_files, ext=ext.most_common(8)),
        team=dict(subagents=sum(1 for r in sub_files if r['om']), scheduled_runs=len(sched),
                  scheduled_top=sched_titles.most_common(3), skills=len(skills), skills_top=skills.most_common(8), skills_own=len(skills_own), skills_own_top=skills_own.most_common(8),
                  pages_created=pages_new, compactions=compactions,
                  models=[[m, c] for m, c in models.most_common()], models_count=len(models),
                  top_model_share=round(models.most_common(1)[0][1] / sum(models.values()), 3) if models else None),
    )

    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, 'stats.json'), 'w', encoding='utf-8') as fh:
        json.dump(stats, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, 'prompts.json'), 'w', encoding='utf-8') as fh:
        json.dump([[loc(p[0]).isoformat(timespec='minutes'), p[1]] for p in P], fh, ensure_ascii=False)

    # ---- short report for Claude to read
    s = stats
    print('OK in %.0fs -> %s' % (time.time() - t0, os.path.abspath(a.out)))
    print('period %s -> %s | lang %s | name %s' % (s['period']['first'][:10], s['period']['last'][:10], s['lang_guess'], account))
    print('sources (messages): %s' % s['sources']['messages'])
    print('messages %d | words %d | hours %.0f | active days %d | conversations %d | scheduled runs %d' % (
        len(P), n_words, hours_total, len(days), len(human), len(sched)))
    print('responses %d | actions %d | lines +%d -%d | cost ~%d USD (app %d, estimated %d)' % (
        len(allm), len(tl), la_app + la_est, lr_app + lr_est, cost_app + cost_est, cost_app, cost_est))
    print('streak %s | record day %s (%d) | peak hour %dh' % (s['streak']['best'], rec_day, rec_n, hr.most_common(1)[0][0]))
    print('\nTop conversations (hours, messages, folder, title):')
    for c in convs[:45]:
        print('  %6.1f h %5d  %-22s %s' % (c['hours'], c['messages'], c['folder'][:22], c['title'][:70]))
    print('\nShort messages you send most:', ', '.join('%s (%d)' % x for x in top_short[:15]))
    print('Top words:', ', '.join('%s (%d)' % x for x in top_words[:25]))
    print('Top word pairs:', ', '.join('%s (%d)' % x for x in top_bigrams[:20]))
    print('Connectors:', ', '.join('%s%s (%d)' % (c['name'], '' if c['sure'] else '?', c['calls']) for c in connectors[:15]))


if __name__ == '__main__':
    main()

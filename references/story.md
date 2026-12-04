# story.json: the personal layer

`story.json` sits next to `stats.json`. `render.py` reads it to:
- name things;
- group projects;
- choose phrases;
- adjust a few captions.

Every field is optional: without the file, the deck still renders with automatic defaults, but it is much less personal. Every number on a slide comes from `stats.json` or from a regex count over `prompts.json`. Nothing in this file can set a statistic by hand.

Regexes are Python syntax, case-insensitive. In JSON, double each backslash: `"\\bgo\\b"`.

## Fields

| field | type | what it does |
|---|---|---|
| `lang` | `"fr"` or `"en"` | Language of the slides. Default: guessed from the messages. |
| `name` | string | First name on the cover, recap and last slide. Default: `account_name` from the app. Use `""` for none. |
| `sources_label` | string | Replaces "Claude Code et Cowork" on the cover and last slide. |
| `projects` | list of `{name, match}` | Groups conversations by regex over `title + folder`. The first group that matches wins. Hours, messages and conversation counts are computed. |
| `phrases.signature` | `{label, regex}` | "Ton mot préféré : « go », 356 fois." The label is shown in quotes. The regex is counted over all messages. |
| `phrases.chips` | list of `{label, regex}` | Up to 6 tiles under the signature, shown from the highest count down. Tiles with a count of 0 are dropped. |
| `profile` | `{id}` | Leave it out: the profile is computed (see `scripts/profiles.py`). Set an id only if the user asks for another profile: `crameur`, `accro`, `flemmard`, `dictateur`, `charretier`, `noctambule`, `automatiseur`, `chef_orchestre`, `leve_tot`, `weekend`, `marathonien`, `explorateur`, `conteur`, `minimaliste`, `curieux`, `batisseur`, `etoile`. |
| `discreet` | `true` | No project, conversation or file name anywhere. For decks that will be filmed or posted. |
| `plan` | `{name, monthly_usd}` | Adds "Ton abonnement Max : environ 2 000 $ sur ces 10 mois. Rentabilisé ×26." Only shown when the ratio is at least 1.5. |
| `connector_names` | `{id or current name: new name}` | Renames connectors. Entries that end up with the same name are merged. |
| `captions` | `{slide_id: text}` | Replaces the small bottom line of a slide. Works on `debut`, `projets`, `record`, `mois`, `connecteurs` and `equipe`. |
| `hide` | list of slide ids | Slides to leave out. |

Slide ids, in order:
`cover`, `debut`, `messages`, `temps`, `claude`, `tokens`, `projets`, `marathon`, `record`, `mois`, `horloge`, `serie`, `phrases`, `politesse`, `profil`, `outils`, `connecteurs`, `fichiers`, `equipe`, `recap`, `fin`.

Slides with too little data hide themselves. Examples: no streak of 3 days or more, no connector, fewer than 20 file edits.

## Plans (monthly price, USD)

- Pro: 20
- Max 5x: 100
- Max 20x: 200
- Team, Enterprise or API: leave `plan` out.

## Example

```json
{
  "lang": "fr",
  "name": "Alex",
  "projects": [
    {"name": "Le site du resto", "match": "resto|menu|réservation"},
    {"name": "Newsletter", "match": "newsletter|substack|emailing"},
    {"name": "Mon SaaS", "match": "saas|dashboard|stripe|onboarding"},
    {"name": "Automatisations", "match": "n8n|zapier|make\\.com|automati"},
    {"name": "Missions clients", "match": "client|devis|facture|landing"}
  ],
  "phrases": {
    "signature": {"label": "go", "regex": "\\bgo\\b"},
    "chips": [
      {"label": "c'est fait", "regex": "c['’]est fait"},
      {"label": "fais gaffe", "regex": "\\bfai[st] gaffe"},
      {"label": "ok go", "regex": "\\bok,? go\\b"},
      {"label": "go push", "regex": "\\bgo push"},
      {"label": "on y va", "regex": "\\bon y va\\b"},
      {"label": "toujours pas", "regex": "toujours pas"}
    ]
  },
  "plan": {"name": "Max", "monthly_usd": 200},
  "captions": {
    "record": "Au programme : la refonte du site du resto, du petit matin jusqu'à 22 h passées."
  }
}
```

## Tips that make it feel personal

- **Project names**: write them the way the user says them ("le site du resto", "mon SaaS"), not like the conversation titles ("🍝 RESTO - site v2").
- **Groups**: put specific regexes before broad ones. "site" would swallow "site du resto" if it came first.
- **Signature**: a short, characteristic word or phrase they type all the time beats the most frequent word. "go" over "ok". Check the count is at least 20.
- **Captions**: say what was really going on, using conversation titles from that day (`record_day.titles`) or the first message. One sentence, no numbers you can't source.

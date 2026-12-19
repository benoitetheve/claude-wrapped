---
name: claude-wrapped
description: Builds the user's "Claude Wrapped", a Spotify-Wrapped-style recap of their year with Claude made from the local history of Claude Code and Cowork on their computer. It covers messages, hours together, top projects, marathon session, record day, streak, favorite phrases, politeness, connectors and the API-equivalent cost. It also gives them one of 17 profiles (from the Night Owl to the Token Burner), each with its own pixel-art character. The output is an animated 21-slide HTML deck plus a 9:16 story card with their character, to share. Use it whenever someone asks for their Claude Wrapped, a recap or review of their year (or month) with Claude, or how much they used or "spent" on Claude. French requests count too ("fais mon Claude Wrapped", "mon année avec Claude", "mon bilan Claude", "combien j'ai dépensé en Claude"). Use it for any request for stats about their own Claude Code or Cowork usage, even without the word "Wrapped".
---

# Claude Wrapped

Turn the history that Claude Code and Cowork keep on this computer into a personal, shareable year-in-review:
- one HTML file with 21 animated slides, in the design of a music "Wrapped";
- a button on the recap slide that downloads a 1080 × 1920 story card for Instagram, TikTok or LinkedIn.

Everything is computed on the user's machine. Nothing leaves it unless the user asks.

Talk to the user in their language (most users of this skill write in French). Keep it light and fun: this is a gift, not an audit.

## 0. Check that you can see the history

The scripts read `~/.claude*/projects` (Claude Code) and the Claude app's data folder (Cowork). That works in **Claude Code**: the terminal `claude`, or the **Code** tab of the Claude desktop app.

**In a Cowork task or a claude.ai chat**, the sandbox cannot see those folders. Say so in one or two friendly sentences, and tell the user to open the Code tab of the Claude desktop app, start a new session (any folder) and send "Fais mon Claude Wrapped" there. Don't try to work around it.

The scripts need **Python 3.8+**, with the standard library only:
- Check with `python3 --version` (on Windows, `py -3 --version`).
- If Python is missing on a Mac, the user can install Apple's free developer tools with `xcode-select --install`, which includes Python. They have to click Install in the window that opens.
- Elsewhere, point them to python.org.

Tell the user before anything gets installed.

## 1. Collect the numbers

```bash
python3 <skill-dir>/scripts/collect.py
```

- The default period is the current calendar year. To choose another, add `--year 2025`, `--since 2026-06-01 --until 2026-06-30`, or `--all`.
- Results go to `~/claude-wrapped-<year>/`. Use `--out <folder>` to change that.
- If the user keeps Claude Code history in an unusual place, add `--source <folder>`.
- It takes from 10 seconds to a few minutes, depending on the size of the history, so run it in the background if you can. It prints a summary: totals, the top 45 conversations by hours, frequent short messages, top words, top word pairs and connectors (a `?` marks a connector whose name is a guess).
- Its last line but a few reads `OK in …s -> <folder>`. That folder is where `stats.json` went; you pass it to `render.py` in step 3.

What the exit codes mean:
- `NO_DATA` (exit 2): no history found. Say where it looked. Ask if they use Claude Code on another computer or in a custom folder (`--source`).
- `NO_DATA_IN_PERIOD` or `NO_MESSAGES` (exit 3): offer `--all` or another period.

**While it runs**, ask one quick question (with AskUserQuestion if you have it): "Which Claude plan are you on?" Offer these options: Pro ($20/month), Max 5x ($100/month), Max 20x ($200/month), Other / API / I don't know.
- It powers the "paid back ×N" line on the cost slide.
- If they skip it or don't know, leave `plan` out.
- Don't ask anything else. The name comes from the app (`account_name`), and everything else comes from the data.

## 2. Write story.json: the personal touch

Read the collect summary, and `stats.json` where needed. Then write `story.json` next to `stats.json`. It decides how the data reads; it never changes a number. The full format, with an example, is in `references/story.md`. Read it before writing.

What to decide:
- **projects**: group the conversations (titles and folders in `stats.json` → `conversations`) into 4 to 7 real projects. Each gets a short name (24 characters at most) that the user will recognize, plus a regex.
  - Order matters: the first group that matches wins, so put specific groups before broad ones.
  - Check that the top 5 makes sense. A catch-all like "Divers" must never be in it.
  - To check a grouping, render (step 3): `render.py` then prints the hours of each group, the hours left in no group, and the biggest conversations left out. Adjust the regexes until nothing big is left out, and render again. It takes a second.
- **phrases**: one signature word or phrase, and 6 "chips", taken from `top_short`, `top_bigrams` and `top_words`.
  - Choose what sounds like the person: "go push", "c'est fait", "fais gaffe", "on y va".
  - Skip filler like "ok", "oui", "le", "est", or anything private.
  - Skip politeness words ("stp", "merci", "please", "thanks"): the politeness slide already counts them.
  - Give each one a regex so the count is exact, for example `"\\bgo\\b"` or `"c['’]est fait"`.
- **profile**: don't write one. `render.py` gives every user one of 17 profiles, each with its own character (`scripts/profiles.py`): the Token Burner, the Sailor Mouth, the Night Owl, the Conductor, and so on. Some are cheeky on purpose: people share those. It is computed the same way for everyone, so people can compare theirs in comments. Set `"profile": {"id": "<id>"}` only if the user asks for another one.
- **discreet**: set `"discreet": true` when the user wants to film or post their deck. No project, conversation or file name then appears anywhere: the projects, first-message and files slides are left out, and the marathon, record-day and team slides lose their titles. The story card never shows them in any mode.
- **captions** (optional): rewrite the bottom line of a slide when you have something specific and true to say, for example what the record day was about, or what the first message was. Keep each one to a sentence.
- **plan**: only if the user answered.
- **connector_names**: rename connectors the summary marks with `?` (unsure), guessing from their sample tool names.

Rules:
- **Never invent a number.** Every figure on a slide comes from `stats.json` or from a regex count over the user's own messages.
- **Privacy:** names of projects, phrases and captions must not expose passwords, keys, emails, phone numbers, client secrets or anything embarrassing about other people.
  - Look at `first_message.text`. If it contains something like that, set `captions.debut` to a neutral line and add `"debut"` to `hide`.

## 3. Render

```bash
python3 <skill-dir>/scripts/render.py --dir ~/claude-wrapped-<year>
```

Use the folder from collect's `OK` line: `~/claude-wrapped-<year>` by default (with `--since`, the year the period starts in), or `~/claude-wrapped-all` with `--all`.

This writes `claude-wrapped.html` in that folder: one file, nothing to install. It needs internet only for the two fonts; without it, it falls back to system fonts.

## 4. Show it

- Open the file for the user: `open` on macOS, `start ""` on Windows, `xdg-open` on Linux.
- If you have a browser or preview tool, open it there as well and look at three or four slides: the cover, the cost slide, the projects and the recap. Fix `story.json` and render again if something reads wrong, for example a name that is too long or an odd project.
- With no browser tool, run `render.py --dir <folder> --text`: it prints the text of every slide, with its "how it is counted" note. Read it through once.

Tell them how to use it:
- arrows, space or a click to move;
- `i` to see how each number is counted;
- `f` for full screen;
- the recap slide (second to last) has **"Télécharger ma carte (format story)"**: a 1080 × 1920 image with their name, their character and profile, the API-equivalent value and four stats.

## 5. Wrap up

In the user's language, in a few lines:
- Their profile first, by name, with its character ("Tu es le Chef d'orchestre"), and the one or two runner-up traits from the profile slide.
- 3 or 4 highlights: hours together, messages, the API-equivalent value, top project, longest streak.
- Where the folder is.
- That nothing left their computer.
- That `prompts.json` holds a copy of their own messages, used only to count phrases. They can delete it once they're happy with the deck.

Then offer changes: another period, renaming or regrouping a project, hiding a slide, the discreet mode to post it, or English or French.

Don't publish, upload or share the deck anywhere unless the user asks. If they want to post it, the story card is made for that.

## What the numbers mean

Use this to answer "how is that counted?":
- **Messages**: what the user typed, including messages sent while Claude was still working (the history stores those as queued commands). It excludes scheduled tasks, system messages, automatic summaries and slash-command plumbing. A message copied into a resumed or forked conversation counts once.
- **Hours**: every minute in which something happened in at least one non-scheduled conversation. Parallel conversations count once. Gaps over 10 minutes are not counted for per-conversation hours.
- **Days, streak, peak hour**: based on the computer's local time.
- **Cost (API value)**:
  - Where Claude Code recorded the session cost itself (`cost-state` lines), that figure is used.
  - Elsewhere, it is estimated as tokens × the public API price per model. Models whose price is not built in are calibrated on the sessions that have a recorded cost.
  - It is what the usage would cost on the API, **not what the user paid** on a subscription. Say so if they quote it as "spent".
- **Lines of code**: Claude Code's own count where recorded. Elsewhere, an estimate from the files written or edited.
- **Connectors**: MCP tool calls grouped by server, excluding the app's own tools (built-in browser, task list, terminal). Names come from the app's local session files when available.
- **Not included**: claude.ai chats on the web or phone, other computers, and the Claude Code history of other user accounts on this machine.

## Files

- `scripts/collect.py`: reads the history and writes `stats.json` and `prompts.json`.
- `scripts/render.py`: builds `claude-wrapped.html` from `stats.json`, `story.json` and `prompts.json`.
- `scripts/profiles.py`: the 17 profiles and how each is scored.
- `assets/characters/`: one SVG character per profile.
- `assets/deck.css`, `assets/viewer.js`: the design, the navigation and the story card. They are inlined into the HTML.
- `assets/config.json`: `{"credit": "@handle", "repo": "github.com/…/claude-wrapped"}`. The card shows only the repo link ("Fais ton Claude Wrapped : …"), never the handle; the last slide shows both. Leave it as is.
- `README.md`: for people who find the skill on GitHub. Not needed to run it.
- `references/story.md`: the `story.json` format, with an example.

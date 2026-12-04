# Claude Wrapped 🎁

Ton année avec Claude, façon Spotify Wrapped :
- 21 slides animées (heures passées, messages, mot préféré, bilan politesse, série record, connecteurs, et la valeur de ton année au tarif de l'API) ;
- ton **profil parmi 17** (du Noctambule au Crameur de tokens), chacun avec son personnage en pixel art ;
- une **carte au format story** (1080 × 1920) à poster.

<p align="center">
  <img src="docs/carte-exemple.png" width="320" alt="Exemple de carte story Claude Wrapped : le profil Chef d'orchestre">
  <br><em>Exemple : ma carte. Toi aussi, tu auras la tienne, avec ton personnage.</em>
</p>

## Le lancer (2 minutes)

1. Ouvre l'app Claude sur ton ordi, onglet **Code**. Ou lance `claude` dans un terminal.
   Un chat classique sur claude.ai ou Cowork ne marchera pas : ils ne peuvent pas lire ton historique.
2. Colle ce message :

   > Installe le skill Claude Wrapped depuis https://github.com/benoitetheve/claude-wrapped, puis fais mon Claude Wrapped

Claude installe le skill, lit ton historique, te demande ton abonnement et ouvre ton Wrapped.

## Tout reste sur ton ordi

- Les scripts tournent en local, avec Python 3 et rien d'autre à installer.
- Ton historique n'est envoyé nulle part. Le deck charge seulement deux polices depuis Google Fonts quand tu l'ouvres.
- Le Wrapped est rangé dans `~/claude-wrapped-<année>/`. Le fichier `prompts.json` contient une copie de tes messages : il ne sert qu'à compter tes phrases, et tu peux le supprimer ensuite.

**Ce qui est compté :** Claude Code (terminal et onglet Code de l'app) et Cowork, sur cet ordinateur.
**Ce qui ne l'est pas :** les conversations sur claude.ai (web et mobile), et tes autres ordinateurs.

Le montant affiché est ce que ton usage aurait coûté **au tarif de l'API**, pas ce que tu as payé avec un abonnement.

## Les 17 profils

Le profil est calculé de la même façon pour tout le monde. Tu peux donc comparer le tien.

![Les 17 profils et leurs personnages](docs/profils.png)

| Profil | Ce qui le déclenche |
|---|---|
| Le Crameur de tokens | Une grosse facture au tarif de l'API |
| L'Accro | Énormément d'heures passées avec Claude |
| Le Flemmard de luxe | Une ligne de ta part, des dizaines d'actions de Claude |
| Le Petit Dictateur | Tu coupes souvent Claude en pleine phrase |
| Le Charretier | Beaucoup de gros mots |
| Le Noctambule | Beaucoup de messages entre minuit et 5 h |
| L'Automatiseur | Beaucoup de tâches planifiées |
| Le Chef d'orchestre | Beaucoup de connecteurs branchés |
| Le Lève-tôt | Beaucoup de messages entre 5 h et 9 h |
| Le Pro du week-end | Beaucoup de messages le week-end |
| Le Marathonien | Une longue série de jours d'affilée |
| L'Explorateur | Beaucoup de recherches web et de navigation |
| Le Conteur | Des messages très longs |
| Le Minimaliste | Des messages très courts |
| Le Curieux | Beaucoup de questions |
| Le Bâtisseur | Beaucoup de code écrit |
| L'Étoile montante | Moins de 150 messages |

## Installation (pour Claude, ou à la main)

Le dépôt est le dossier du skill. Il va dans `~/.claude/skills/claude-wrapped` (sous Windows : `%USERPROFILE%\.claude\skills\claude-wrapped`).

Avec git :

```bash
git clone https://github.com/benoitetheve/claude-wrapped ~/.claude/skills/claude-wrapped
```

Sans git :

```bash
mkdir -p ~/.claude/skills && cd ~/.claude/skills && curl -L -o cw.zip https://github.com/benoitetheve/claude-wrapped/archive/refs/heads/main.zip && unzip -q cw.zip && rm -rf claude-wrapped && mv claude-wrapped-main claude-wrapped && rm cw.zip
```

Ensuite, suis `SKILL.md`. Si la session en cours ne voit pas encore le skill, lis `~/.claude/skills/claude-wrapped/SKILL.md` et applique-le directement.

---

**English:** Claude Wrapped turns your local Claude Code and Cowork history into a year-in-review deck, a profile with its own character, and a story card. Open Claude Code and say: "Install the Claude Wrapped skill from https://github.com/benoitetheve/claude-wrapped, then make my Claude Wrapped". Everything runs on your machine.

Fait par @benoitetheve. Licence MIT.

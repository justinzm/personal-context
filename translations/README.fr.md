# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · **Français** · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Mémoire Markdown locale pour Orca, Codex, Claude Code et Antigravity.** Personal Context transforme vos conversations approuvées en notes vérifiables, reliées à la conversation d'origine et rappelables dans toute nouvelle session sur macOS et Windows natif.

![Les conversations approuvées deviennent des notes Markdown locales rappelables dans une nouvelle session](../assets/personal-context-hero.webp)

## Fonctionnalités

- **Retrouver les décisions entre outils.** Retrouvez les choix pris dans Orca, Codex, Claude Code ou Antigravity et remontez jusqu'à la conversation exacte.
- **Maintenir les notes sans doublons.** Enregistrez décisions durables et corrections, dédupliquez automatiquement les traces natives et Orca, et mettez à jour de façon incrémentale.
- **Bilan hebdomadaire et migration portable.** Obtenez un bilan hebdomadaire sourcé avec questions facultatives, et transférez votre coffre entre macOS et Windows via un fichier JSON vérifié par SHA-256.

## Agents pris en charge

Tous les agents partagent le même coffre `~/.personal-context/`, les mêmes autorisations de projet et les règles d'exclusion/suppression :

| Agent | Sources de conversations | Règles et skills |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollouts (`CODEX_HOME`, défaut `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (fusionné automatiquement avec les IDs natifs Codex, Claude Code et Antigravity) | Chargé via l'agent actif |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, défaut `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, hook `SessionStart` optionnel dans `settings.json` |
| **Antigravity** | `conversation_summaries.db` + `transcript_full.jsonl` sous `~/.gemini/antigravity`, `~/.gemini/antigravity-cli` et Orca `agy-sessions/*` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## Démarrage rapide

**Prérequis** · macOS ou Windows natif (PowerShell, sans WSL), Python 3.11+, Git et au moins un agent pris en charge (Codex, Claude Code, Antigravity ou Orca). `rg` (ripgrep) est facultatif (repli automatique en Python pur). La configuration initiale des automatisations de chat Orca peut aussi nécessiter Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Exécutez dans le dépôt cloné (utilisez `python` au lieu de `python3` sous Windows PowerShell) :

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` accepte `--target codex|claude|antigravity|all` (défaut : `codex`) ainsi que `--codex-home`, `--claude-home` et `--antigravity-home`. L'option `--with-hook` enregistre un hook `SessionStart` dans le `settings.json` de Claude Code afin que les sessions autonomes connaissent leur `session_id` courant (les règles et hooks existants sont préservés).

### Choisir le périmètre

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Les projets non classés restent hors périmètre (les discussions Antigravity sans espace de travail sont regroupées sous `antigravity:no-workspace` jusqu'à classification). Pour autoriser une session isolée, utilisez `python3 pc.py allow-session SESSION_ID`. Les exclusions priment toujours.

### Importer l'historique par lots

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Demandez à `personal-context-update` de traiter le lot avec `--staged`, vérifiez les sources et confirmez :

```sh
python3 pc.py stage confirm 'Sources, doublons et oublis vérifiés'
```

Répétez l'opération avec `stage start three-days`, puis `stage start thirty-days`.

## Utilisation dans une nouvelle session

Ouvrez une nouvelle conversation dans Orca, Codex, Claude Code ou Antigravity après installation, posez votre question naturellement ou appelez un skill :

| Skill | Quand l'utiliser |
| --- | --- |
| `personal-context` | Retrouver, mémoriser ou corriger une décision dans la session en cours. |
| `personal-context-update` | Traiter les messages approuvés récents ou rattraper une mise à jour manquée. |
| `personal-context-reflect` | Produire le bilan hebdomadaire et répondre aux questions ou les passer. |

## Planifier les mises à jour et bilans

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Sans Orca, utilisez le planificateur système autonome (`launchd` sur macOS, Planificateur de tâches sur Windows) :

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

La mise à jour quotidienne s'exécute à 21h00 et le bilan hebdomadaire le dimanche à 20h00.

## Stockage, migration et confidentialité

Les notes, l'index et les sauvegardes résident sans liens symboliques dans `~/.personal-context/` (`%USERPROFILE%\.personal-context` sous Windows). Utilisez `--root` pour choisir un autre répertoire hors du dépôt.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Pour migrer entre machines (macOS ↔ Windows), exportez et importez un bundle UTF-8 JSON vérifié par SHA-256 (hors du dossier du projet) :

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

Pour supprimer une mémoire : `python3 pc.py delete MEMORY_ID`. Pour tout désactiver : `python3 pc.py schedule disable` (ou `--backend standalone`) puis `python3 pc.py uninstall --target all`.

## Dépannage

Si une décision enregistrée n'est pas retrouvée, vérifiez l'index, les autorisations du projet et que la session a démarré après l'installation. Signalez les problèmes reproductibles sur [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Licence

[MIT](../LICENSE)

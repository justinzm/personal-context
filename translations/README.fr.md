# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · **Français** · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Une mémoire locale en Markdown pour Orca et Codex.** Personal Context transforme les conversations que vous autorisez en notes consultables, reliées à leur source et réutilisables dans une nouvelle session.

![Les conversations autorisées deviennent des notes Markdown locales, disponibles dans une nouvelle conversation](../assets/personal-context-hero.webp)

## Fonctionnalités

- **Retrouver des décisions.** Consultez les choix précédents et retrouvez la conversation d’origine.
- **Tenir les notes à jour.** Enregistrez les décisions et corrections importantes et intégrez les nouveaux messages sans doublons.
- **Faire le bilan de la semaine.** Obtenez un bilan avec ses sources et des questions facultatives auxquelles répondre dans la même conversation.

## Démarrage rapide

**Prérequis** · macOS, Orca, Codex, Python 3.11 ou supérieur, Git et ripgrep (`rg`). La configuration initiale des automatisations Orca en mode Chat peut aussi nécessiter Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Ouvrez le dossier cloné comme espace de travail dans Orca et exécutez les commandes suivantes. `install` ajoute trois skills et une règle d’appel à la configuration Codex actuelle. Si Orca utilise un autre dossier de configuration, indiquez `install --codex-home /path/to/codex-config`.

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### Choisir le périmètre

Utilisez les identifiants de projet renvoyés par `discover`. Classez le projet personnel que vous souhaitez inclure. Ajoutez un projet professionnel avec `--allow` seulement si vous y êtes autorisé. Excluez une session si nécessaire.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Les projets non classés restent en dehors du périmètre. Pour autoriser une seule session, utilisez `python3 pc.py allow-session SESSION_ID`. Les exclusions de projets et de sessions sont prioritaires.

### Importer l’historique des conversations

Commencez le premier lot avec cinq conversations autorisées.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Dans Orca, demandez à `$personal-context-update` de traiter le lot actuel avec `--staged`. Vérifiez les notes et leurs sources, puis consignez le résultat.

```sh
python3 pc.py stage confirm 'Sources, doublons et omissions vérifiés'
```

Répétez ces étapes avec `stage start three-days`, puis `stage start thirty-days`. La dernière confirmation fixe le point de départ des mises à jour incrémentales. Si vous avez moins de cinq conversations autorisées, attendez d’en avoir suffisamment dans le périmètre actuel.

## Utiliser dans une nouvelle conversation

Après l’installation, démarrez une nouvelle conversation dans Orca. Posez votre question en langage naturel à propos d’une décision passée ou appelez directement un skill. Certains messages du projet et les instructions des skills intégrés sont en chinois.

| Skill | Quand l’utiliser |
| --- | --- |
| `$personal-context` | Retrouver, conserver ou corriger une décision dans la conversation actuelle. |
| `$personal-context-update` | Traiter les nouveaux messages autorisés ou rattraper une mise à jour manquée. |
| `$personal-context-reflect` | Créer un bilan hebdomadaire et répondre aux questions de suivi ou les passer. |

> Quelle solution de stockage avais-je choisie pour ce projet ? Montre-moi la conversation où j’ai pris cette décision.

## Planifier les mises à jour et les bilans

Une fois les lots d’importation confirmés, indiquez votre fuseau horaire IANA. Cet exemple utilise `Asia/Shanghai`.

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

La mise à jour quotidienne est prévue à 21 h et le bilan hebdomadaire le dimanche à 20 h dans le fuseau choisi. Consultez l’historique dans Orca Automations. Les deux skills peuvent aussi être lancés manuellement.

## Stockage et confidentialité

Les notes, l’index et les sauvegardes sont stockés par défaut dans `~/.personal-context/`. Placez `--root` avant la sous-commande pour choisir un dossier extérieur au projet. Les conversations d’origine restent dans Orca et Codex. Le traitement par le modèle utilise votre configuration Codex existante.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Pour supprimer une note, utilisez `python3 pc.py delete MEMORY_ID`. Pour arrêter les tâches de fond et retirer l’intégration des skills, exécutez `python3 pc.py schedule disable`, puis `python3 pc.py uninstall`.

## Résolution des problèmes

Si une décision enregistrée n’apparaît pas, vérifiez l’index, les autorisations de projet et si la conversation a été créée après l’installation. En cas de problème de planification, examinez l’historique des tâches Orca et les hooks en attente de validation. Les problèmes reproductibles peuvent être signalés dans [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Licence

[MIT](../LICENSE)

# Veille DIPFD INSP

Agent de veille quotidienne en ingénierie techno-pédagogique et intelligence artificielle, construit sur Mistral Studio.

## Principe

Chaque matin à **8h30 (Europe/Paris)**, un rapport de **10 items de veille** est généré automatiquement et consultable dans Mistral Studio. Chaque item contient :

1. Un titre
2. Un lien cliquable vers la source
3. Un TL;DR (2 phrases maximum)
4. Pourquoi c'est utile
5. Une idée d'exploitation pratique et adaptable

## Les 4 sections du rapport

1. **IA & pédagogie** — actualité IA (ciblée via le Blog du Modérateur) et interprétabilité des IA (Anthropic, Goodfire, Raphaël Sarfati, communauté française)
2. **Moodle & e-learning** — Moodle, outils numériques éducatifs, plateformes
3. **Pédagogie innovante & scénarisation** — instructional design, pédagogie active, hybridation
4. **Recherche en éducation** — travaux académiques francophones

## Sources privilégiées

La liste complète et maintenue des sources est dans [docs/sources.md](docs/sources.md).

## Architecture

```
Schedule (quotidien 8h30 Europe/Paris)
  → Workflow (orchestration)
    → Agent (Agents SDK) : recherches web + synthèse classée
      → Rapport consultable dans Studio
```

- **Agent** (`agent/`) : construit avec le Agents SDK (`mistralai-agents`), recherches sur le web public uniquement.
- **Workflow** (`workflow/`) : construit avec le Workflows SDK (`mistralai-workflows`), ouvert par le schedule, il lance une session de l'agent et retourne le rapport.
- **Identité** : les exécutions planifiées tournent avec l'identité du déploiement (pas de connecteurs personnels).
- **Phase 2 prévue** : envoi du rapport par email, et suivi YouTube renforcé par API si besoin.

## Statut

🚧 En construction — premier test avant usage professionnel.

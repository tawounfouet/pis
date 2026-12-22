# PIS - Index de travail E1

| Question | Où regarder |
|---|---|
| Pourquoi garder les préfixes `pis-` et `pis_` ? | [ADR-0001 - Structure et nommage des composants](adr/0001-structure-et-nommage.md) |
| Pourquoi un serveur Django ? | [ADR-0002 - Serveur Django pour R1](adr/0002-serveur-django.md) |
| Où est le serveur ? | [server/README.md](../server/README.md) |
| Quel résultat attend-on du noyau ? | `contracts/kernel/v1/cases11.csv` et `info.json` |
| Quels faits Alex fournit-il ? | `contracts/fixtures/attestation/v1/` |
| Quelle version examine-t-on ? | `experiments/protocols/e1.toml` et PIK-11 §7 |
| Qui calcule la réponse ? | `kernel/crates/pis-kernel/` pour le domaine et `experiments/reference_python/` comme témoin indépendant |
| Qui vérifie la liaison ? | `kernel/crates/pis-python/` et `tests/contracts/` |
| Quel chemin applicatif est testé ? | `python/pis_application/timeline/probe.py` et `python/pis_adapters/kernel/native.py` pour le cas MONTH |
| Qui contrôle les dépendances ? | `tests/architecture/check_e1.py` pour le profil statique E1, puis Cargo pour le graphe résolu |
| Comment reproduire la campagne ? | `README.md`, `tools/pis.py` et PIK-12 §§1 à 9 |

## Modifier les cas

Une évolution du contrat se relit avec ses attentes et ses exemples. Conserver le corpus v1 intact pour comparer les versions. Le fichier `generated/vectors11.inc` provient de `project11.py generate`. Le pilote reconstitue un banc plat temporaire avant les essais et compare les octets au fichier suivi. Toute évolution des données ou de la projection implique une revue du protocole.

PIK-02 décrit la cible du monorepo. PIK-08 précise le format du pont. PIK-10 établit les exigences de qualité et PIK-11 le plan de recette. Ces documents restent dans le dossier documentaire du projet. Les essais locaux du ZIP ne dépendent pas de leur présence.

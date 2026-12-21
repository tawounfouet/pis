# ADR-0001 - Structure du monorepo et nommage des composants PIS

**Statut** Acceptée le 21 décembre 2026

**Périmètre** Noyau Rust, liaison PyO3 et application Python du prototype E1

## Décision

Conserver des noms courts pour les dossiers qui organisent le dépôt. Préfixer les paquets et les modules de premier niveau qui identifient un composant PIS hors de son dossier. Chaque dossier sous `kernel/crates/` porte exactement le nom de son paquet Cargo.

| Rôle | Chemin dans le dépôt | Identité utilisée par les outils |
|---|---|---|
| Noyau métier | [kernel/crates/pis-kernel/](../../kernel/crates/pis-kernel/) | Paquet Cargo `pis-kernel`, import Rust `pis_kernel` |
| Liaison PyO3 | [kernel/crates/pis-python/](../../kernel/crates/pis-python/) | Paquet Cargo `pis-python`, distribution Python `pis-native`, module `pis_native` |
| Application et adaptateurs | [python/](../../python/) | Distribution `pis-runtime`, imports `pis_application` et `pis_adapters` |

Les dossiers `kernel/`, `python/`, `contracts/`, `experiments/`, `tests/`, `tools/` et `docs/` gardent leur nom. À l'intérieur d'un composant, le contexte suffit. Par exemple, `pis_adapters.kernel.native` se trouve dans `python/pis_adapters/kernel/native.py`.

## Contexte et options examinées

Dans l'explorateur de fichiers, le nom du dépôt indique déjà qu'il s'agit de PIS. Dans une commande Cargo, un diagnostic de compilation ou un import Python, ce contexte peut disparaître. Avec `cargo test -p pis-kernel`, on retrouve directement le paquet sous `kernel/crates/pis-kernel/`.

Nous avons écarté deux variantes.

- Nommer les dossiers `domain/` et `bindings/` tout en conservant les noms Cargo raccourcirait les chemins. Il faudrait alors connaître la correspondance entre chaque paquet et son dossier.
- Renommer aussi les paquets en `domain` et `bindings` rendrait les diagnostics moins explicites et imposerait de modifier les commandes, les imports Rust et les tests existants.

## Conséquences et vérification

Le [workspace Cargo](../../kernel/Cargo.toml) conserve deux membres et un verrou commun. La [liaison](../../kernel/crates/pis-python/Cargo.toml) dépend du noyau via `../pis-kernel`. Le noyau reste indépendant de Python. La distinction entre `pis-python`, `pis-native` et `pis_native` permet de choisir le bon nom pour Cargo, l'installation et l'import.

Le [contrôle d'architecture E1](../../tests/architecture/check_e1.py) vérifie la liste des membres, l'égalité entre dossier et nom Cargo, les dépendances déclarées et les imports Python directs. Depuis la racine du dépôt, avec CPython 3.12 dans `.venv`, lancer le contrôle suivant.

```sh
uv run --no-project --python .venv/bin/python python -I -B tests/architecture/check_e1.py
```

## Réexamen

Réexaminer cette décision si un composant doit être distribué séparément, si une autre liaison impose un conflit de noms ou si le découpage du noyau change. En cas de renommage, mettre à jour ensemble les manifestes, les imports, les tests, le [pilote E1](../../tools/pis.py) et la documentation.

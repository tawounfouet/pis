# PIS - Noyau E1

Ce dépôt de laboratoire reprend le cas synthétique `PIS-R1-ATTESTATION-01`. Alex corrige le jour d’une attestation. Les calculs du noyau proposent une réponse, sans écrire de révision.

Le serveur Django de la première version est dans [server/](server/README.md). Il écrit les révisions, avec ses propres essais.

## Premier essai

Depuis cette racine, avec CPython 3.12, lancer dans cet ordre les commandes suivantes.

1. `python3.12 -I -B tools/pis.py doctor` inventorie les outils disponibles.
2. `python3.12 -I -B tools/pis.py check` compare les 64 cas de PIK-11, les fichiers de contrat et les vecteurs Rust. La bibliothèque standard suffit.
3. `python3.12 -I -B tools/pis.py stage ../banc-e1` copie le banc autonome dans un répertoire neuf situé hors du dépôt.
4. `python3.12 -I -B tools/pis.py runtime ../roue-e1` construit le paquet Python pur avec les versions de `tools/requirements-build.txt`. Le pilote installe le paquet dans deux environnements temporaires indépendants. La sortie doit être neuve.

Pour préparer les outils de construction sur une machine disposant des roues approuvées, utiliser `python3.12 -m venv .venv-build` puis `.venv-build/bin/python -I -m pip install --no-index --find-links "$WHEELHOUSE" -r tools/requirements-build.txt`. Remplacer ensuite `python3.12` par `.venv-build/bin/python` pour le quatrième essai. Les chemins supposent Bash sous Linux.

## Essai natif

Lire `docs/INDEX.md` puis PIK-12. Exécuter `python3.12 -I -B tools/pis.py doctor --native`. Le profil de départ est décrit dans `kernel/rust-toolchain.toml`. Depuis `kernel/`, produire et revoir le premier `Cargo.lock` avant de lancer `cargo test --locked --release -p pis-kernel`. Conserver ce verrou avec les sources.

Pour exercer une roue approuvée, ajouter `--native-wheel "$WHEEL" --sha256 "$EXPECTED"` à la commande `runtime` avec une nouvelle destination. Les deux variables désignent le chemin de cette roue et son empreinte issue du manifeste de construction revu.

Les contrôles locaux sans roue ne qualifient ni Rust ni PyO3. Le statut initial du passage en E2 est `HOLD`. Aucun serveur ni secret ne sont requis.

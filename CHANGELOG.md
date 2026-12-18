<!-- LTeX: language=fr-FR -->

# Journal des versions

Un cours **épingle une version** de ce dépôt (sous-module `publication/`).

```bash
git -C publication describe --tags --always
```

---

## Non publié

### Modifié

- **Workflow de release** : il appelle l'action commune `ocots/agent-rules/actions/release@v0.2.0` au lieu de sa propre copie ; `notes-de-version` est retiré (sa copie prenait la section `v1.2.1-rc.1` pour `v1.2.1`). La procédure ne change pas.

- **README** : `ocots-conventions` s'appelle désormais `ocourses/conventions` (ocots/agent-rules#2).

- **Workflow de release** : fusionner la PR de version (section `## vX.Y.Z — date`
  et `VERSION` du script) pose le tag et crée la release, après avoir vérifié que
  le script annonce la version ; plus de tag poussé à la main.

- **Nom** : le dépôt s'appelle désormais `ocots/publish-tool` (c'était `ocots/ocots-publication`, et avant `ocourses/ocots-publication` ; les anciennes adresses redirigent). Le README donne la nouvelle adresse. La commande `publier-etudiant` et le dossier `publication/` des cours restent (ocots/agent-rules#2).

### Ajouté

- **Licence** : MIT ([`LICENSE`](LICENSE)).

- **Tests du cycle de publication** (`tests/test_cycle.py`) : `simuler`, `preparer`, `deployer`, `finaliser`, `etat`, `vider` et `initialiser`, lancés comme en ligne de commande, avec un faux `gh` (`tests/faux/gh`) qui tient les PR ; git tourne pour de vrai, vers une origine nue locale.

---

## v1.2.0 — 2026-10-26

- Un dossier contenant des sous-modules git est publié avec leurs fichiers
  (jusqu'ici le gitlink seul était vu, d'où un dossier « vide » refusé). Un
  sous-module non initialisé est refusé avec un message explicite (#3).

---

## v1.1.0 — 2026-10-26

- `publier-etudiant --version` annonce la version ; une constante `VERSION` la
  porte, et un test vérifie qu'elle a sa section dans ce CHANGELOG.
- Workflow `release.yml` : un tag `vX.Y.Z` poussé crée la release GitHub, avec
  pour notes la section du CHANGELOG ; il échoue si la section manque ou si la
  version du script n'est pas celle du tag.

## v1.0.0 — 2026-10-25

Première version partagée, extraite de `scripts/publier-etudiant` de
`mesure-integration-enseignants` (PR #460).

- Entrées `[[fichier]]` et `[[dossier]]` (récursif, `exclure`).
- Qualificatif `miroir = true` : la cible d'un dossier devient identique à sa
  source, les suppressions sont listées dans le rapport et la PR.
- Garde-fous : cibles vides, absolues, hors du dépôt ou dans `.git` refusées,
  source vide refusée, miroir limité à sa cible et aux dossiers sélectionnés en
  entier.
- Le dépôt enseignant est celui du répertoire courant (ou `--config`), plus
  celui qui contient le script.

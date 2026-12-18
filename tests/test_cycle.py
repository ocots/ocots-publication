"""Tests du cycle de publication : simuler, preparer, deployer, finaliser, etat,
vider, initialiser, lancés comme en ligne de commande (main).

GitHub est remplacé par un faux `gh` (tests/faux/gh) en tête du PATH : il tient
les PR dans un fichier JSON et note chaque appel. Le dépôt étudiant pousse vers
une origine nue locale : git tourne pour de vrai.
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from test_publier_etudiant import DOSSIER, Base, git, pe

FAUX = Path(__file__).resolve().parent / "faux"


def sortie_git(depot, *args):
    return subprocess.run(["git", "-C", str(depot), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


class Cycle(Base):
    def setUp(self):
        super().setUp()
        tmp = Path(self._tmp.name)
        self.etat_gh, self.journal_gh = tmp / "gh.json", tmp / "gh.jsonl"
        self.prs({})
        env = {"PATH": f"{FAUX}{os.pathsep}{os.environ['PATH']}",
               "FAUX_GH_ETAT": str(self.etat_gh), "FAUX_GH_JOURNAL": str(self.journal_gh)}
        patcher = unittest.mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cfg = self.config(DOSSIER)

    # -- outils ---------------------------------------------------------------
    def prs(self, prs=None):
        if prs is not None:
            self.etat_gh.write_text(json.dumps({"prs": prs}))
        return json.loads(self.etat_gh.read_text())["prs"]

    def appels_gh(self):
        if not self.journal_gh.exists():
            return []
        return [json.loads(l) for l in self.journal_gh.read_text().splitlines()]

    def lancer(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pe.main(["--config", str(self.ens / "publication.toml"), *argv])
        return rc, out.getvalue(), err.getvalue()

    def assertRefus(self, resultat, fragment):
        rc, _, err = resultat
        self.assertEqual(rc, 1)
        self.assertIn(fragment, err)

    def branches_locales(self):
        return sortie_git(self.etu, "branch", "--list", "publication/*", "--format=%(refname:short)").split()

    def branches_distantes(self):
        return sortie_git(self.etu, "ls-remote", "--heads", "origin", "publication/*").split()[1::2]

    def en_cours(self):
        return pe.branche_en_cours(self.cfg)

    # -- simuler et preparer ----------------------------------------------------
    def test_simuler_n_ecrit_rien(self):
        avant = sortie_git(self.etu, "rev-parse", "origin/main")
        rc, out, _ = self.lancer("simuler")
        self.assertEqual(rc, 0)
        self.assertIn("Simulation (rien n'est écrit)", out)
        self.assertIn("site/index.html", out)
        self.assertIsNone(self.en_cours())
        self.assertEqual(self.branches_locales(), [])
        self.assertEqual(sortie_git(self.etu, "rev-parse", "origin/main"), avant)

    def test_preparer_cree_branche_et_commit(self):
        rc, out, _ = self.lancer("preparer")
        self.assertEqual(rc, 0)
        branche = self.en_cours()
        self.assertTrue(branche.startswith("publication/"))
        self.assertIn(f"Publication préparée sur la branche {branche}", out)
        self.assertEqual(sortie_git(self.cfg.worktree, "status", "--porcelain"), "")
        self.assertIn("site/js/a.js", sortie_git(self.cfg.worktree, "show", "--stat", "HEAD"))

    def test_preparer_deux_fois_refuse(self):
        self.lancer("preparer")
        self.assertRefus(self.lancer("preparer"), "une publication est déjà en cours")

    def test_rien_a_publier_refuse_et_ne_laisse_rien(self):
        self.fusionner(self.cfg)
        self.assertRefus(self.lancer("preparer"), "rien à publier")
        self.assertIsNone(self.en_cours())
        self.assertEqual(self.branches_locales(), [])

    # -- deployer ---------------------------------------------------------------
    def test_deployer_pousse_et_ouvre_la_pr(self):
        self.lancer("preparer")
        branche = self.en_cours()
        rc, out, _ = self.lancer("deployer")
        self.assertEqual(rc, 0)
        self.assertIn("PR ouverte : https://github.com/ocourses/etudiant/pull/1", out)
        self.assertEqual(self.branches_distantes(), [f"refs/heads/{branche}"])
        pr = self.prs()[branche]
        self.assertEqual(pr["base"], "main")
        self.assertEqual(pr["title"], sortie_git(self.cfg.worktree, "log", "-1", "--format=%s"))
        self.assertIn("_Généré par `scripts/publier-etudiant`._", pr["body"])
        self.assertIn("- site/js/a.js", pr["body"])

    def test_deployer_avec_une_pr_deja_ouverte_n_en_cree_pas(self):
        self.lancer("preparer")
        branche = self.en_cours()
        self.prs({branche: {"state": "OPEN", "url": "https://x/pull/9"}})
        rc, out, _ = self.lancer("deployer")
        self.assertEqual(rc, 0)
        self.assertIn("PR déjà ouverte : https://x/pull/9", out)
        self.assertNotIn(["pr", "create"], [a[:2] for a in self.appels_gh()])

    def test_deployer_sans_publication_refuse(self):
        self.assertRefus(self.lancer("deployer"), "aucune publication en cours")
        self.assertEqual(self.appels_gh(), [])

    def test_deployer_worktree_modifie_refuse_sans_pousser(self):
        self.lancer("preparer")
        (self.cfg.worktree / "site" / "index.html").write_text("retouche\n")
        self.assertRefus(self.lancer("deployer"), "modifications non commitées")
        self.assertEqual(self.branches_distantes(), [])
        self.assertEqual(self.appels_gh(), [])

    # -- finaliser ---------------------------------------------------------------
    def deployee(self, etat):
        self.lancer("preparer")
        self.lancer("deployer")
        branche = self.en_cours()
        prs = self.prs()
        prs[branche]["state"] = etat
        self.prs(prs)
        return branche

    def test_finaliser_pr_ouverte_refuse(self):
        self.deployee("OPEN")
        self.assertRefus(self.lancer("finaliser"), "encore ouverte")
        self.assertIsNotNone(self.en_cours())

    def test_finaliser_force_abandonne_une_pr_ouverte(self):
        self.deployee("OPEN")
        rc, out, _ = self.lancer("finaliser", "--force")
        self.assertEqual(rc, 0)
        self.assertIsNone(self.en_cours())
        self.assertEqual(self.branches_locales(), [])
        self.assertEqual(self.branches_distantes(), [])

    def test_finaliser_non_deployee_demande_force(self):
        self.lancer("preparer")
        self.assertRefus(self.lancer("finaliser"), "n'a pas de PR (non déployée)")
        rc, out, _ = self.lancer("finaliser", "--force")
        self.assertEqual(rc, 0)
        self.assertIn("(PR : aucune)", out)
        self.assertIsNone(self.en_cours())

    def test_finaliser_apres_fusion_met_a_jour_la_base(self):
        branche = self.deployee("MERGED")
        git(self.etu, "push", "-q", "origin", f"{branche}:main")  # la fusion, côté GitHub
        rc, out, _ = self.lancer("finaliser")
        self.assertEqual(rc, 0)
        self.assertIn("main du dépôt étudiant mise à jour", out)
        self.assertEqual(sortie_git(self.etu, "rev-parse", "HEAD"),
                         sortie_git(self.etu, "rev-parse", "origin/main"))
        self.assertTrue((self.etu / "site" / "js" / "a.js").exists())
        self.assertEqual((self.branches_locales(), self.branches_distantes()), ([], []))

    def test_finaliser_ne_touche_pas_une_base_modifiee(self):
        branche = self.deployee("MERGED")
        git(self.etu, "push", "-q", "origin", f"{branche}:main")
        (self.etu / "README.md").write_text("travail en cours\n")
        rc, out, _ = self.lancer("finaliser")
        self.assertEqual(rc, 0)
        self.assertNotIn("mise à jour", out)
        self.assertEqual((self.etu / "README.md").read_text(), "travail en cours\n")

    # -- etat ------------------------------------------------------------------
    def test_etat(self):
        rc, out, _ = self.lancer("etat")
        self.assertEqual(rc, 0)
        self.assertIn("Aucune publication en cours", out)
        self.lancer("preparer")
        self.assertIn("non déployée (publier-etudiant deployer)", self.lancer("etat")[1])
        self.lancer("deployer")
        self.assertIn("PR       : OPEN https://github.com/ocourses/etudiant/pull/1",
                      self.lancer("etat")[1])

    # -- vider -----------------------------------------------------------------
    def test_vider_tout(self):
        self.fusionner(self.cfg)
        rc, out, _ = self.lancer("vider")
        self.assertEqual(rc, 0)
        self.assertEqual(sortie_git(self.cfg.worktree, "ls-files"), "")

    def test_vider_selon_un_motif(self):
        self.fusionner(self.cfg)
        rc, _, _ = self.lancer("vider", "site/js/*")
        self.assertEqual(rc, 0)
        self.assertEqual(sortie_git(self.cfg.worktree, "ls-files").split(),
                         ["README.md", "site/.gitignore", "site/index.html"])

    def test_vider_motif_sans_correspondance_refuse_et_ne_laisse_rien(self):
        self.assertRefus(self.lancer("vider", "absent/*"), "motif sans correspondance")
        self.assertIsNone(self.en_cours())
        self.assertEqual(self.branches_locales(), [])

    # -- initialiser -------------------------------------------------------------
    def test_initialiser_refuse_si_la_base_existe(self):
        self.assertRefus(self.lancer("initialiser"), "origin/main existe déjà")

    def test_initialiser_un_depot_vide(self):
        tmp = Path(tempfile.mkdtemp(dir=self._tmp.name))
        origine, clone = tmp / "vide.git", tmp / "vide"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origine)], check=True)
        subprocess.run(["git", "clone", "-q", str(origine), str(clone)],
                       check=True, capture_output=True)
        self.assertRefus(self.lancer("--depot", str(clone), "preparer"), "le dépôt étudiant est vide")
        rc, out, _ = self.lancer("--depot", str(clone), "initialiser")
        self.assertEqual(rc, 0)
        self.assertIn("origin/main créée (commit vide", out)
        self.assertEqual(sortie_git(clone, "ls-tree", "-r", "origin/main"), "")


class RapportMarkdown(unittest.TestCase):
    def test_mise_en_forme(self):
        texte = "Source : ens@abc\n\nAjoutés (2)\n  a.txt\n  b.txt\n"
        self.assertEqual(pe.rapport_markdown(texte),
                         "Source : ens@abc\n\n### Ajoutés (2)\n- a.txt\n- b.txt\n\n"
                         "_Généré par `scripts/publier-etudiant`._\n")


if __name__ == "__main__":
    unittest.main()

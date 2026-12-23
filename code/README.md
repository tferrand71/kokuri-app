# Code source de Kokuri

Toutes les commandes se lancent depuis ce dossier.

```powershell
py -m pip install --user -r requirements.txt
pyw pointage.py          # lancer l'appli
py test_rules.py         # lancer un test (idem pour les autres test_*.py)
```

## Organisation du code

| Fichier | Rôle |
|---|---|
| `pointage.py` | Application : icône, écoute de la session Windows |
| `pointage_core.py` | Règles de pointage, calculs, données |
| `pointage_api.py` | Actions de l'interface, textes et thème |
| `pointage_ui.py` | Fenêtre (Tkinter) |
| `pointage_excel.py` | Export en classeur Excel |
| `pointage_update.py` | Mise à jour automatique, désactivée par défaut |
| `make-conditions-pdf.py` | Génère `CONDITIONS.pdf` |
| `icon.py` | Génère les icônes depuis le logo |
| `make-msi-ui.py`, `msi/` | Fenêtre d'installation |
| `test_*.py` | Tests, sans dépendance supplémentaire |

Le démarrage automatique garde l'identifiant interne `Pointage`, pour que les mises à jour remplacent bien les anciennes versions.

## Branches et publication

| Branche | Rôle |
|---|---|
| `main` | Ce qui est publié, avec un tag par version |
| `develop` | Le travail en cours |
| `feature/…` | Une nouveauté, fusionnée dans `develop` |
| `fix/…` | Une correction, fusionnée dans `develop` |
| `release/2.5` | Version figée : essais et corrections seulement |
| `hotfix/2.4.1` | Correction urgente, depuis `main` |

GitHub lance les tests et fabrique `Kokuri.msi` à chaque envoi. La mise à jour est automatique chez les utilisateurs, donc :

1. Changer `VERSION` dans `pointage_update.py`, `Version` dans `msi/kokuri.wxs` et la version citée dans `CONDITIONS.txt`.
2. Publier `Kokuri.msi` en **pre-release** : l'appli ne la voit pas.
3. L'installer et l'utiliser un jour ou deux.
4. Fusionner dans `main` et `develop`, poser le tag, puis passer la pre-release en version officielle.

Kokuri ne revient jamais en arrière : une version ratée se corrige par un numéro plus élevé. Le fichier publié s'appelle toujours `Kokuri.msi`.

## Fabriquer l'installateur

Il faut WiX 3.14 dans `.outils\wix`, `python-3.12.x-embed-amd64.zip` dans `portable\dl\embed.zip`, et un `.venv` avec `requirements.txt`. Puis :

```powershell
.venv\Scripts\python.exe make-portable.py . Pointage Kokuri
.\make-kokuri-msi.ps1
```

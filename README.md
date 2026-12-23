<div align="center">

<img src="captures/logo.jpg" alt="Logo Kokuri" width="300">

# Kokuri

**Vos heures, sans y penser.**<br>
Le pointage automatique pour Windows.

<img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-3b82f6?style=for-the-badge">
<img alt="Python inclus" src="https://img.shields.io/badge/Python-inclus-3b82f6?style=for-the-badge&logo=python&logoColor=white">
<img alt="Droits_admin inutiles" src="https://img.shields.io/badge/Droits_admin-inutiles-3b82f6?style=for-the-badge">

### [📖 Lire le guide](GUIDE.md)

### [⬇️ Télécharger Kokuri](https://github.com/tferrand71/kokuri-app/releases/latest)

[Fonctions](#-fonctions) · [Aperçu](#%EF%B8%8F-aperçu) · [Installation](#-installation) · [Règles](#-comment-ça-compte) · [Vie privée](#-vie-privée)

<img src="captures/aujourdhui.png" alt="Écran Aujourd'hui de Kokuri" width="420">

</div>

Kokuri note tout seul vos heures de travail : il repère l'ouverture, le verrouillage et la fermeture de votre session Windows. Vous travaillez, il compte.

**Fini le tableau Excel de pointage** qu'il faut tenir à jour et qu'on oublie de remplir : vos heures se notent toutes seules, et s'exportent en CSV si vous en avez besoin.

## ✨ Fonctions

| | | |
|:-:|---|---|
| ⏱️ | **Pointage automatique** | Arrivée, pause, reprise et départ détectés sans rien faire |
| 📊 | **Soldes en direct** | Jour, semaine, mois et solde cumulé |
| 🌴 | **Congés** | Posés d'un coup sur toute une période |
| 🔄 | **Mises à jour** | Installées toutes seules, si vous activez l'option |
| 📅 | **Import de calendrier** | Fichiers `.ics` et CSV |
| 🗂️ | **Archives complètes** | Correction d'un jour, copie sur une période, export CSV |
| 🎨 | **Personnalisable** | Couleur d'accent et messages de notification |
| 💶 | **Gain estimé** | Selon votre salaire brut mensuel, ou le SMIC |
| 🔔 | **Notifications** | À chaque pointage |
| 🔒 | **Vie privée** | Vos pointages restent sur votre PC, sans connexion Internet par défaut |

## 🖼️ Aperçu

<div align="center">

**Archives** : tout l'historique, mois par mois

<img src="captures/archives.png" alt="Écran Archives" width="820">

<table>
<tr><th>Modifier un jour</th><th>Réglages</th></tr>
<tr valign="top">
<td><img src="captures/modifier.png" alt="Modification d'un jour" width="400"></td>
<td><img src="captures/reglages.png" alt="Écran Réglages" width="400"></td>
</tr>
</table>

<sub>Captures réalisées avec des données fictives.</sub>

</div>

## 🚀 Installation

<div align="center"><img src="captures/installateur.png" alt="Fenêtre d'installation de Kokuri" width="560"></div>

1. Téléchargez **`Kokuri.msi`** depuis la [dernière version](https://github.com/tferrand71/kokuri-app/releases/latest).
2. Si Kokuri tourne déjà, quittez-le : clic droit sur son icône près de l'horloge.
3. Lancez le fichier, acceptez les conditions, choisissez le dossier et c'est prêt.

Le dossier proposé est `%LOCALAPPDATA%\Programs\Kokuri`. Une mise à jour conserve vos pointages.

> [!NOTE]
> Le fichier n'est pas signé : Windows peut afficher un avertissement au premier lancement.

**Au quotidien** : double-cliquez sur l'icône près de l'horloge pour ouvrir la fenêtre. La fermer ne quitte pas Kokuri, qui continue de compter.
Dans la fenêtre, ◈ signale une heure détectée automatiquement et ✎ une heure saisie à la main.

## 🧭 Comment ça compte

| Moment | Détection |
|---|---|
| **Arrivée** | Ouverture de session, ou premier déverrouillage du jour |
| **Pause midi** | Premier verrouillage entre 11 h 30 et 13 h 30, à partir de 10 min |
| **Reprise** | Déverrouillage suivant |
| **Autres pauses** | Ignorées par défaut. Dans les Réglages, choisissez une durée (par exemple 30 min) pour les déduire |
| **Départ** | Dernier verrouillage après 16 h 30, ou extinction du PC |

Ces horaires se changent dans les Réglages.

<details>
<summary><b>Base horaire, solde et paie</b></summary>

- **Base** : 39 h par semaine, soit 7 h 48 par jour du lundi au vendredi.
- **Solde cumulé** : solde de départ + (temps travaillé − objectif) de chaque jour au bureau.
- **Jours fériés français** : objectif nul, payés.
- **Cours, formation, congé** : hors solde, payés aux heures du contrat.
- **Gain estimé** : d'après votre salaire brut mensuel s'il est renseigné, sinon 100 % du SMIC (pourcentage réglable), avec majoration au-delà du seuil légal. C'est une estimation, pas un bulletin de paie.
- **Coupure brutale** : la dernière heure connue, notée chaque minute, est reprise au lancement suivant.
- **Mise en veille** : comptée comme un verrouillage.

</details>

## 🔒 Vie privée

- Vos données restent dans `%APPDATA%\Kokuri`, avec une sauvegarde pour chacun des 7 derniers jours d'utilisation.
- Aucune connexion Internet par défaut. Si vous activez la mise à jour automatique, Kokuri interroge GitHub une fois par jour.
- Ni compte, ni publicité, ni mesure d'audience.

Le détail est dans les [conditions d'utilisation et de confidentialité](CONDITIONS.pdf).

## 📄 Licence

Kokuri est un logiciel libre sous licence [GPL-3.0](LICENSE) : vous pouvez l'utiliser, le modifier et le redistribuer sous la même licence. Le code source est dans le dossier [`code`](code), et il est aussi installé avec le logiciel, dans le dossier `sources`. Voir aussi les [conditions](CONDITIONS.pdf).

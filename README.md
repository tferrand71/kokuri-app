<p align="center">
  <img src="images/readme-accueil.webp" width="100%" alt="Kokuri : vos heures, sans y penser. Le pointage automatique pour Windows.">
</p>

<p align="center">
  <a href="https://github.com/tferrand71/kokuri-app/releases/latest"><img src="images/readme-telecharger.webp" width="300" alt="Télécharger Kokuri"></a>
  &nbsp;
  <a href="https://github.com/tferrand71/kokuri-app/wiki"><img src="images/readme-guide.webp" width="300" alt="Lire le mode d'emploi"></a>
</p>

<p align="center">
  Gratuit et libre · Windows 11 · Sans droits administrateur · <a href="https://kokuri.tobias-ferrand.fr/">Voir le site</a>
</p>

Kokuri note vos heures d'arrivée, de pause et de départ quand vous ouvrez, verrouillez ou fermez votre session Windows.

**Fini le tableau Excel de pointage** qu'il faut tenir à jour et qu'on oublie de remplir. Vos heures se notent toutes seules, et s'exportent dans un tableau Excel mis en page si vous en avez besoin.

## Une journée avec Kokuri

<p align="center">
  <img src="images/journee.webp" width="100%" alt="Arrivée à 8 h 02 à l'ouverture de la session, café à 10 h 14 non déduit, pause à 12 h 04 au verrouillage, reprise à 13 h 01 au déverrouillage, départ à 17 h 12 au dernier verrouillage">
</p>

Le seul réflexe à prendre : verrouiller votre PC à midi et le soir, avec <kbd>Windows</kbd> + <kbd>L</kbd>.

## Ce qu'il fait pour vous

<table>
<tr valign="top">
<td width="33%"><img src="images/readme-pointage.webp" alt=""><br><b>Pointage automatique</b><br>Arrivée, pause, reprise et départ, avec une notification à chaque fois.</td>
<td width="33%"><img src="images/readme-soldes.webp" alt=""><br><b>Soldes en direct</b><br>Le jour, la semaine, le mois et vos heures en plus ou en moins.</td>
<td width="33%"><img src="images/readme-conges.webp" alt=""><br><b>Congés et cours</b><br>Des congés posés d'un coup sur toute une période.</td>
</tr>
<tr valign="top">
<td><img src="images/readme-calendrier.webp" alt=""><br><b>Calendrier et Excel</b><br>Importez votre emploi du temps <code>.ics</code>, exportez vos heures dans un tableau Excel prêt à imprimer.</td>
<td><img src="images/readme-salaire.webp" alt=""><br><b>Gain estimé</b><br>Selon votre salaire brut ou le SMIC, avec vos évolutions prévues.</td>
<td><img src="images/readme-vie-privee.webp" alt=""><br><b>Tout reste chez vous</b><br>Ni compte, ni publicité, ni connexion Internet par défaut.</td>
</tr>
</table>

## À quoi ça ressemble

<table>
<tr valign="top">
<td width="50%"><img src="captures/aujourdhui.png" alt="Écran Aujourd'hui : temps travaillé, objectif du jour, pointages et soldes"><br><b>Aujourd'hui</b> : votre journée en un coup d'œil.</td>
<td width="50%"><img src="captures/modifier.png" alt="Fenêtre Modifier avec les quatre heures de la journée"><br><b>Modifier</b> : une heure oubliée se corrige ici.</td>
</tr>
</table>

<p align="center">
  <img src="captures/archives.png" width="100%" alt="Écran Archives : une ligne par jour, avec les pointages, le temps travaillé et le solde"><br>
  <b>Archives</b> : tout l'historique, mois par mois.
</p>

<p align="center">
  <img src="captures/excel.png" width="80%" alt="Export Excel d'un mois : chiffres clés, une ligne par jour et totaux"><br>
  <b>Export Excel</b> : un mois par feuille, prêt à imprimer.<br>
  <sub>Captures réalisées avec des données fictives.</sub>
</p>

## Installer

1. Téléchargez **`Kokuri.msi`** depuis la [dernière version](https://github.com/tferrand71/kokuri-app/releases/latest).
2. Si Kokuri tourne déjà, quittez-le : clic droit sur le réveil près de l'horloge.
3. Ouvrez le fichier, acceptez les conditions et choisissez le dossier.

> [!NOTE]
> Le fichier n'est pas signé : Windows peut afficher un avertissement au premier lancement. Sur un PC d'entreprise, demandez d'abord à votre service informatique.

Une mise à jour conserve vos pointages. Elle peut aussi se faire toute seule, si vous cochez l'option dans les Réglages.

## Comment ça compte

| Moment | Ce que Kokuri retient |
|---|---|
| **Arrivée** | Ouverture de session, ou premier déverrouillage du jour |
| **Pause** | Verrouillage entre 11 h 30 et 13 h 30, d'au moins 10 minutes |
| **Reprise** | Déverrouillage suivant |
| **Départ** | Dernier verrouillage après 16 h 30, ou extinction du PC |

Les autres pauses ne sont pas déduites. Tous ces horaires se changent dans les Réglages.

<details>
<summary><b>Base horaire, solde et paie</b></summary>
<br>

- **Base** : 39 h par semaine au départ, soit 7 h 48 par jour du lundi au vendredi.
- **Solde cumulé** : solde de départ, plus l'écart entre le temps travaillé et l'objectif de chaque jour au bureau.
- **Jours fériés français** : objectif nul, payés.
- **Cours, formation, congé** : hors solde, payés aux heures du contrat.
- **Gain estimé** : d'après votre salaire brut mensuel, sinon le SMIC, avec majoration au-delà du seuil légal. C'est une estimation, pas un bulletin de paie.
- **Coupure brutale** : la dernière heure connue, notée chaque minute, est reprise au lancement suivant.
- **Mise en veille** : comptée comme un verrouillage.

</details>

## Vie privée

Vos données restent sur votre PC, dans `%APPDATA%\Kokuri`, avec une sauvegarde pour chacun des 7 derniers jours d'utilisation. Kokuri ne se connecte à Internet que si vous activez la mise à jour automatique : il interroge alors GitHub une fois par jour, sans rien envoyer de vos pointages.

Le détail est dans les [conditions d'utilisation et de confidentialité](CONDITIONS.pdf).

## Licence

Kokuri est un logiciel libre sous licence [GPL-3.0](LICENSE) : vous pouvez l'utiliser, le modifier et le redistribuer sous la même licence. Le code source est dans le dossier [`code`](code), et il est aussi installé avec le logiciel.

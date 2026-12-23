# Guide de Kokuri

De l'installation aux réglages, dans l'ordre où vous en aurez besoin.

- [Installer Kokuri](#installer)
- [Votre première journée](#journee)
- [Comment Kokuri décide](#regles)
- [Corriger une heure](#corriger)
- [Cours, congés, formation](#statuts)
- [Importer et exporter](#importer)
- [Régler Kokuri](#regler)
- [Mettre à jour, désinstaller](#maj)

<a id="installer"></a>

## Installer Kokuri

1. [Téléchargez `Kokuri.msi`](https://github.com/tferrand71/kokuri-app/releases/latest) et ouvrez-le.
2. Si Windows affiche un avertissement, choisissez « Informations complémentaires », puis « Exécuter quand même ».
3. Acceptez les conditions, puis choisissez le dossier.

![Première fenêtre de l'installation de Kokuri](captures/installateur.png)

L'avertissement apparaît parce que le fichier n'est pas signé. Sur un PC d'entreprise, demandez d'abord à votre service informatique.

<a id="journee"></a>

## Votre première journée

Kokuri vit près de l'horloge Windows, sous la forme d'un petit réveil. S'il n'est pas visible, cliquez sur la flèche des icônes cachées.

- **Double-cliquez sur le réveil** pour ouvrir la fenêtre.
- **Fermez la fenêtre** quand vous voulez : Kokuri continue de compter.
- **Clic droit sur le réveil** pour pointer à la main, changer le statut du jour ou quitter.

Ensuite, travaillez comme d'habitude. Pensez seulement à verrouiller votre PC en partant déjeuner et en partant le soir : <kbd>Windows</kbd> + <kbd>L</kbd>.

> Dans la fenêtre, ◈ marque une heure détectée automatiquement et ✎ une heure saisie à la main.

<a id="regles"></a>

## Comment Kokuri décide

| Élément | Règle |
|---|---|
| **Arrivée** | La première ouverture de session ou le premier déverrouillage de la journée, même si Kokuri démarre un peu après |
| **Pause** | Un verrouillage entre 11 h 30 et 13 h 30, d'au moins 10 minutes |
| **Reprise** | Le déverrouillage qui suit. Plusieurs allers-retours à midi comptent comme une seule pause |
| **Départ** | Le dernier verrouillage après 16 h 30, ou l'arrêt du PC |
| **Autres pauses** | Ignorées, sauf si vous choisissez une durée à partir de laquelle les déduire |

Ces horaires se changent dans les [Réglages](#regler). La mise en veille compte comme un verrouillage.

Si le PC s'éteint brutalement, Kokuri reprend la dernière heure connue, qu'il note chaque minute.

<a id="corriger"></a>

## Corriger une heure

### Aujourd'hui

Cliquez sur <kbd>Modifier…</kbd>, changez l'heure, puis enregistrez. Pour pointer à l'instant même, utilisez <kbd>Pointer</kbd>.

### Un autre jour

Ouvrez les <kbd>Archives</kbd> et cliquez sur la journée. Les lignes jaunes signalent un pointage manquant.

![Fenêtre Modifier avec les quatre heures de la journée](captures/modifier.png)

### Plusieurs jours identiques

1. Ouvrez une journée et cliquez sur <kbd>Copier</kbd>.
2. Dans les archives, cliquez sur <kbd>Coller sur une période…</kbd>
3. Indiquez les dates. Les week-ends sont exclus par défaut.

Une erreur ? Le bouton <kbd>Annuler</kbd> des archives revient en arrière.

<a id="statuts"></a>

## Cours, congés, formation

Le bouton <kbd>Statut</kbd> change le type de la journée, ou de toute la semaine : Bureau, En cours, Formation ou Congé.

Hors bureau, la journée ne compte pas dans vos soldes. Elle reste payée aux heures du contrat dans l'estimation du brut.

Pour des congés, ouvrez les archives et cliquez sur <kbd>Poser des congés…</kbd> : indiquez le premier et le dernier jour. Les week-ends, les jours fériés et les jours déjà pointés sont laissés de côté.

Pour un autre jour, passez par les archives. Si la date n'y figure pas encore, cliquez sur <kbd>Ajouter un jour…</kbd>

<a id="importer"></a>

## Importer et exporter

### Un emploi du temps `.ics`

Dans les archives, cliquez sur <kbd>Importer CSV / .ics…</kbd> Chaque jour qui contient un cours passe en « En cours ». Les jours déjà pointés au bureau ne changent pas, et les événements sur la journée entière sont ignorés.

### Un fichier CSV de Kokuri

Le même bouton relit un export de Kokuri, par exemple après un changement de PC. Vos réglages, eux, ne sont pas dans ce fichier.

### Exporter

Choisissez un mois ou « Tous », cliquez sur <kbd>Exporter ▾</kbd>, puis choisissez le format :

- **Tableau Excel** : une feuille par mois, avec les totaux par semaine et les oublis signalés. « Tous » ajoute une synthèse et un graphique. Chaque mois s'imprime sur une page.
- **Fichier CSV** : pour réimporter vos journées dans Kokuri, par exemple sur un autre PC.

![Export Excel d'un mois : chiffres clés, une ligne par jour, totaux par semaine et du mois](captures/excel.png)

<a id="regler"></a>

## Régler Kokuri

Cliquez sur la roue dentée. Pensez à <kbd>Enregistrer</kbd> avant de quitter l'écran.

| Élément | Règle |
|---|---|
| **Pointage** | La plage de midi, l'heure de départ, la durée minimale d'une pause |
| **Temps de travail** | Votre base hebdomadaire, 39 h au départ, et un solde de départ si vous aviez déjà des heures en plus ou en moins |
| **Rémunération** | Votre salaire brut mensuel, ou le SMIC horaire et le pourcentage perçu. Une évolution s'écrit avec sa date : `01/03/2027 salaire=2600` |
| **Apparence** | La couleur d'accent et le texte des notifications |
| **Mises à jour** | La mise à jour automatique, désactivée au départ |

> **À faire dès le premier jour :** si vous n'êtes pas à 39 h, changez la base hebdomadaire. Tous les soldes en dépendent.

![Écran Réglages : pointage automatique, temps de travail et rémunération](captures/reglages.png)

<a id="maj"></a>

## Mettre à jour, désinstaller

### Automatiquement

Dans les Réglages, cochez « Mettre à jour automatiquement ». Kokuri vérifie une fois par jour, installe la nouvelle version quand sa fenêtre est fermée, puis se relance en moins d'une minute. Vos pointages ne changent pas.

Si l'installation échoue, l'ancienne version revient et Kokuri vous prévient.

### À la main

Quittez Kokuri d'un clic droit sur le réveil, puis ouvrez le nouveau `Kokuri.msi`. Vos pointages sont conservés.

### Désinstaller

Passez par les applications installées, dans les Paramètres de Windows. Vos données restent sur le PC : pour tout effacer, supprimez aussi le dossier `%APPDATA%\Kokuri`.

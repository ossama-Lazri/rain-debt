# Dette de pluie

[![CI](https://github.com/ossama-Lazri/rain-debt/actions/workflows/ci.yml/badge.svg)](https://github.com/ossama-Lazri/rain-debt/actions/workflows/ci.yml)

Le Maroc a annoncé en janvier 2026 [la fin de sept ans de
sécheresse](https://maroc.ma/fr/actualites/le-maroc-sort-dune-secheresse-de-sept-ans-la-faveur-des-dernieres-precipitations).
Quel déficit de pluie s’est accumulé dans 12 zones agricoles depuis septembre 2018 ?
Quelle part la campagne 2025/26 a-t-elle remboursée ? Combien de temps faudrait-il pour
tout rembourser ?

La dette de pluie, c’est la pluie qui a manqué depuis septembre 2018 par rapport à la
normale. Une campagne agricole va du 1er septembre au 31 août. La pluie normale est la
moyenne de 1990/91 à 2019/20.

## Réponse

De septembre 2018 à août 2025, un déficit de pluie s’est accumulé dans les 12 zones : de
105 mm dans la zone Tafilalet à 1 114 mm dans la zone Loukkos. En 2025/26, la pluie a
dépassé la normale dans 11 des 12 zones. Cette campagne a remboursé 26 % de la dette en
médiane, mais les 12 zones ont encore une dette de pluie. Si l’avenir ressemble au
passé, 10 des 12 zones n’ont toujours pas remboursé leur dette après 30 ans dans plus de
la moitié des simulations. Ce sont des scénarios, pas des prévisions.

La médiane partage les zones en deux : la moitié est au-dessus, l’autre moitié en
dessous.

**[Voir tous les résultats sur la page web](https://ossama-lazri.github.io/rain-debt/)**

![Solde cumulé des 12 zones depuis septembre 2018. Toutes ont encore une dette de pluie.](docs/figures/debt_ledger.png)

## Résultats par zone

| Zone | Pluie normale (mm par campagne) | Dette avant 2025/26 (mm) | Mois de pluie normale | Écart à la normale en 2025/26 (mm) | Part remboursée | Reste à rembourser (mm) | Dette remboursée en 30 ans |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Loukkos | 751 | 1 114 | 17,8 | 330 | 30 % | 785 | 37 % |
| Gharb | 455 | 506 | 13,3 | 201 | 40 % | 305 | 52 % |
| Zaër | 451 | 566 | 15,1 | 132 | 23 % | 434 | 44 % |
| Saïss | 480 | 512 | 12,8 | 140 | 27 % | 372 | 48 % |
| Chaouia | 319 | 509 | 19,2 | 126 | 25 % | 383 | 44 % |
| Doukkala | 258 | 581 | 27,1 | 166 | 29 % | 415 | 28 % |
| Abda | 252 | 663 | 31,5 | 146 | 22 % | 517 | 26 % |
| Tadla | 537 | 741 | 16,6 | 257 | 35 % | 484 | 36 % |
| Haouz | 270 | 425 | 18,9 | 167 | 39 % | 258 | 46 % |
| Souss | 254 | 650 | 30,8 | 65 | 10 % | 585 | 20 % |
| Moulouya | 348 | 711 | 24,5 | −46 | −6 % | 757 | moins de 1 % |
| Tafilalet | 116 | 105 | 10,9 | 24 | 23 % | 81 | 71 % |

Une part remboursée négative signifie que la dette a augmenté. La dernière colonne donne
la part des simulations où la dette est remboursée en 30 ans.

Le nombre de zones qui remboursent leur dette en 30 ans dans au moins la moitié des
simulations dépend des hypothèses. Il est de 2 dans le scénario principal, de 3 avec un
tirage limité aux 20 dernières campagnes et de 0 avec 1981/82 à 2010/11 comme période de
référence. Dans les trois cas, les 12 zones ont encore une dette.

C’est aussi le cas si le calcul commence à une autre campagne, de 2014/15 à 2019/20. Le
montant dépend toutefois du début choisi. C’est dans la zone Loukkos que le solde varie
le plus : de −1 121 à −598 mm ([détails](docs/METHODE.md#8-robustesse)).

Les mêmes résultats sont disponibles [dans un fichier
CSV](docs/resultats-dette-de-pluie.csv) qui s’ouvre dans un tableur réglé en français.

## Fonctionnement

| Commande | Rôle |
| --- | --- |
| `fetch` | Télécharger la pluie (ERA5) et la température (NASA POWER) de chaque jour, pour un point par zone |
| `clean` | Contrôler les données et créer les tables quotidiennes et mensuelles |
| `analyse` | Calculer la dette de pluie, les indices de sécheresse, les tendances et les scénarios de remboursement |
| `report` | Créer les figures, la page web et le fichier CSV |
| `all` | Lancer `clean`, `analyse` et `report` à la suite |

Le solde cumulé additionne, depuis septembre 2018, l’écart entre la pluie de chaque
campagne et la pluie normale. S’il est négatif, c’est une dette de pluie. Les formules,
les hypothèses et les références sont dans [docs/METHODE.md](docs/METHODE.md). Chaque
colonne est décrite dans
[docs/DICTIONNAIRE_DES_DONNEES.md](docs/DICTIONNAIRE_DES_DONNEES.md).

## Installation

Python 3.12 ou une version plus récente est nécessaire.

```bash
git clone https://github.com/ossama-Lazri/rain-debt.git
cd rain-debt
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"

python -m raindebt fetch   # environ 4 minutes, avec internet
python -m raindebt all
pytest
```

Les tables traitées sont dans le dépôt. Les commandes `analyse`, `report` et `pytest`
fonctionnent donc aussi sans `fetch`.

## Organisation du projet

```text
src/raindebt/
  config.py      chemins, dates, période de référence et zones
  french.py      nombres, noms, pluriels et traductions
  fetch.py       téléchargements
  clean.py       contrôles, nettoyage et totaux mensuels
  climate.py     tableaux de pluie et évapotranspiration
  debt.py        dette de pluie et indices de sécheresse
  stats.py       tendances, scénarios de remboursement et robustesse
  charts.py      figures
  report.py      textes de la page, assemblage et fichier CSV
  page.py        graphiques et tableaux de la page
  web/           modèle, style et script de la page
tests/           tests sur des données fictives et contrôles de la documentation
data/processed/  tables de résultats
docs/            page web, CSV, police, figures, méthode et dictionnaire
```

## Limites

- ERA5 et NASA POWER donnent des estimations sur une grille, pas des mesures de
  pluviomètres. Les résultats n’ont pas été comparés aux relevés des stations du Maroc.
- La pluie de NASA POWER a été écartée, car elle contient, de 2019/20 à 2024/25, de
  fortes pluies qu’ERA5 ne confirme pas
  ([détails](docs/METHODE.md#1-source-de-la-pluie)).
- Un seul point représente chaque zone.
- La neige de montagne est mal représentée.
- La dette de pluie ne dit rien du niveau des barrages, des rivières ou des nappes
  souterraines.
- Les simulations ne sont pas des prévisions. Elles supposent que les campagnes sont
  indépendantes et que le passé représente l’avenir.

## Données et crédits

**Pluie :** [données météo par Open-Meteo.com](https://open-meteo.com/), sous licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). La source est la réanalyse
ERA5 (Hersbach et al., 2020, <https://doi.org/10.1002/qj.3803>), qui combine un modèle
météo et des observations. Ce projet a additionné et analysé les valeurs quotidiennes.

**Température :** Les données de température proviennent du projet POWER (Prediction of
Worldwide Energy Resource) du centre de recherche Langley (LaRC) de la NASA, l’agence
spatiale des États-Unis. Ce projet est financé par le programme de sciences de la Terre
et de sciences appliquées de la NASA. [NASA POWER](https://power.larc.nasa.gov/), Daily
API v2.10.6.

Les deux sources ont été téléchargées le 26 décembre 2026.

## Licences

Le code est sous [licence MIT](LICENSE) : vous pouvez l’utiliser, le modifier et le
partager, à condition de conserver la mention du droit d’auteur et le texte de la
licence.

La police Archivo est sous [licence SIL Open Font License 1.1](docs/fonts/OFL.txt) :
vous pouvez l’utiliser et la partager librement, mais pas la vendre seule.

Les textes officiels de ces licences sont en anglais. Les données météo gardent les
conditions de leurs fournisseurs.

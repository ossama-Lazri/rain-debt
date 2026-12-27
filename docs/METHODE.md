# Méthode

Une campagne agricole va du 1er septembre au 31 août. Les fichiers de `data/processed`
et les formules la désignent par son année de fin : 2026 signifie 2025/26. Chaque
colonne est décrite dans le [dictionnaire des données](DICTIONNAIRE_DES_DONNEES.md).

## 1. Source de la pluie

**Choix.** La pluie vient d’ERA5 [1], par l’API d’Open-Meteo. ERA5 est une réanalyse :
elle combine un modèle météo et des observations. La température vient de NASA POWER.

**Pourquoi pas la pluie de NASA POWER.** C’était le premier choix, mais cette série
contient des journées qu’ERA5 ne confirme pas. Exemple : 550 mm dans la zone Tafilalet
le 20 septembre 2021, alors qu’ERA5 n’indique aucune pluie. Une forte pluie est un total
de 50 mm ou plus en un jour. Elle est dite « non confirmée » si ERA5 donne moins de 20 %
de ce total sur les trois jours centrés sur la même date.

| Campagnes | Journées NASA POWER à 50 mm ou plus | Non confirmées |
| --- | --- | --- |
| 1981/82 à 2018/19 | 70 | 5 |
| 2019/20 à 2024/25 | 33 | 25 |
| 2025/26 | 1 | 0 |

ERA5 est utilisé sur toute la période : changer de source en cours de route créerait une
rupture artificielle.

**Hypothèses.** ERA5 est considéré comme la meilleure série, car les deux sources
concordent avant 2019/20 et en 2025/26. Les limites des périodes ont été choisies après
avoir vu les erreurs. Le tableau décrit donc le problème, sans être un test indépendant.
Aucune des deux sources n’a été comparée à des pluviomètres.

## 2. Nettoyage

- Les codes de valeur manquante deviennent des valeurs vides. Une pluie manquante n’est
  jamais complétée.
- Une pluie négative est signalée, puis traitée comme manquante.
- Un trou de 1 à 3 jours dans les températures est comblé par interpolation linéaire,
  zone par zone.
- Un mois où moins de 90 % des jours ont une pluie valide n’a pas de total.

Les données actuelles n’ont eu besoin d’aucune de ces corrections, comme le montre
`quality_report.csv`.

## 3. Évapotranspiration de référence (ET0)

L’ET0 estime le besoin en eau : c’est l’eau que perdrait une herbe courte et bien
arrosée, par le sol et par les feuilles.

$$ET_0 = 0{,}0023\,(T_{moy} + 17{,}8)\,\sqrt{\max(T_{max} - T_{min},\,0)}\;\times 0{,}408\,R_a$$

$$T_{moy} = \frac{T_{max} + T_{min}}{2}$$

$ET_0$ est en mm par jour et les températures en °C. $R_a$ est le rayonnement au sommet de l’atmosphère, en MJ m⁻² jour⁻¹. Le facteur 0,408 le convertit en mm par jour :

$$R_a = \frac{24 \times 60}{\pi}\,0{,}0820\,d_r\,[\omega_s \sin\varphi \sin\delta + \cos\varphi \cos\delta \sin\omega_s]$$

$$d_r = 1 + 0{,}033 \cos\frac{2\pi J}{365} \qquad \delta = 0{,}409 \sin\left(\frac{2\pi J}{365} - 1{,}39\right)$$

$$\omega_s = \arccos(-\tan\varphi \tan\delta)$$

$J$ est le numéro du jour dans l’année et $\varphi$ la latitude en radians. L’argument de $\arccos$ est limité à l’intervalle de −1 à 1.

**Pourquoi.** L’équation de Hargreaves-Samani [2] n’a besoin que de la température. Le
document FAO-56 [3] la donne sous le numéro 52. Il donne aussi $R_a$ et ses termes,
équations 21 à 25. Le code reproduit l’exemple 8 de FAO-56 (latitude −20°, $J$ = 246,
$R_a$ = 32,2).

**Hypothèses.** L’écart de température dans la journée remplace les nuages et
l’humidité. Les coefficients ne sont pas ajustés pour le Maroc. L’ET0 paraît trop faible
dans les zones Abda et Loukkos : 845 et 944 mm par campagne, contre 1 235 mm ou plus
ailleurs. L’écart moyen de température dans la journée n’y est que d’environ 5 °C, ce
qui suggère que la maille contient une part de mer. L’ET0 n’entre pas dans le calcul de
la dette de pluie.

## 4. Dette de pluie

Pour la zone $a$ et la campagne $y$, avec la pluie annuelle $P$ :

$$N_a = \frac{1}{30}\sum_{y=1991}^{2020} P_{a,y} \qquad A_{a,y} = P_{a,y} - N_a \qquad B_{a,y} = \sum_{k=2019}^{y} A_{a,k}$$

$$D_a = \max(-B_{a,2025},\,0) \qquad R_a^{remb} = \frac{A_{a,2026}}{D_a}$$

- $N$ est la pluie normale, moyenne de la période de référence (1990/91 à 2019/20). $A$
  est l’écart à la normale, $B$ le solde cumulé et $D$ la dette avant 2025/26.
- La part remboursée est $R_a^{remb}$. Le reste à rembourser est
  $\max(-B_{a,2026},\,0)$.
- La part remboursée est vide s’il n’y a pas de dette. Elle est négative si 2025/26 a
  été plus sèche que la normale. Elle dépasse 1 si 2025/26 a apporté plus que la dette.
- Mois de pluie normale : $D_a / (N_a / 12)$. Volume : 1 mm = 10 m³ par hectare.

**Pourquoi.** Un solde cumulé montre comment les campagnes sèches s’additionnent, et ce
qu’une seule campagne arrosée permet de rembourser.

**Hypothèses.** Un millimètre compte autant quels que soient le mois et la campagne. Le
ruissellement, l’évaporation et l’irrigation ne sont pas pris en compte. Le solde part
de 0 en septembre 2018 : les excédents et les déficits antérieurs sont ignorés. La
section 8 teste d’autres débuts. La période de référence comprend les deux premières
campagnes de la sécheresse (2018/19 et 2019/20).

## 5. Indice de sécheresse

$$p = \frac{r - 0{,}44}{n + 0{,}12} \qquad z = \Phi^{-1}(p)$$

$r$ est le rang de la campagne, de la plus sèche à la plus arrosée, parmi les $n$ = 45 campagnes de la zone. Les campagnes à égalité reçoivent leur rang moyen. $\Phi^{-1}$ est l’inverse de la loi normale centrée réduite. Le même calcul est appliqué à la pluie moins l’ET0.

**Pourquoi.** Les rangs ne demandent aucune hypothèse sur la répartition des pluies. Ils
permettent de comparer des zones sèches et des zones arrosées. Les constantes 0,44 et
0,12 viennent de Gringorten [4].

**Hypothèses.** Les 45 campagnes sont supposées appartenir à un même climat stable.
L’indice ne donne qu’un ordre : la campagne la plus sèche a toujours la même valeur,
quelle que soit la gravité de la sécheresse.

## 6. Tendances

Le test de Mann-Kendall [5, 6] compare toutes les paires de campagnes :

$$S = \sum_{i<j} \mathrm{sgn}(x_j - x_i) \qquad \mathrm{Var}(S) = \frac{n(n-1)(2n+5) - \sum_g t_g(t_g-1)(2t_g+5)}{18}$$

$$Z = \frac{S - \mathrm{sgn}(S)}{\sqrt{\mathrm{Var}(S)}} \qquad p = 2\,\Phi(-|Z|)$$

$t_g$ est la taille de chaque groupe de valeurs égales. Soustraire $\mathrm{sgn}(S)$ est la correction de continuité. La pente de Theil-Sen [7, 8] est la médiane de $(x_j - x_i)/(j - i)$ sur toutes les paires. Elle est multipliée par 10 pour être en mm par décennie.

La valeur p indique si le hasard seul donnerait souvent un résultat aussi marqué. Tester
12 zones augmente le risque de fausse alerte. Les valeurs p sont donc corrigées par la
méthode de Benjamini-Hochberg [9], séparément pour la pluie et pour l’ET0. Pour les
valeurs p triées $p_{(1)} \le \dots \le p_{(m)}$ :

$$p^{adj}_{(i)} = \min\left(1,\ \min_{k \ge i} \frac{m\,p_{(k)}}{k}\right)$$

**Pourquoi.** Ces méthodes ne supposent pas que les données suivent une loi normale, et
une seule campagne extrême change peu le résultat.

**Hypothèses.** Les campagnes sont indépendantes. Une valeur p corrigée de 0,05 ou plus
signifie « pas de tendance clairement établie », et non « aucune tendance ». Un
changement dans les observations utilisées par ERA5 ou NASA POWER peut aussi créer ou
masquer une tendance.

## 7. Scénarios de remboursement

1. Partir du solde de chaque zone à la fin de 2025/26.
2. Tirer au hasard 30 campagnes entre 1981/82 et 2025/26, avec remise : une campagne
   peut sortir plusieurs fois. Toutes les zones reçoivent les mêmes campagnes, ce qui
   conserve le lien entre elles.
3. Ajouter l’un après l’autre les écarts à la normale des campagnes tirées.
4. Noter la première année où le solde atteint 0.
5. Recommencer 10 000 fois, avec une graine aléatoire fixe (42) pour obtenir toujours
   les mêmes résultats.

La probabilité de rembourser en 5, 10, 20 ou 30 ans est la part des simulations où le
solde a atteint 0 dans ce délai. Si moins de la moitié y parvient en 30 ans, la durée
médiane est « plus de 30 ans ».

**Pourquoi.** Tirer des campagnes entières conserve la variabilité réelle des pluies et
le lien entre les zones, sans choisir de loi statistique.

**Hypothèses.**

- Ce sont des scénarios, pas des prévisions. Le passé est supposé représenter l’avenir,
  sans changement climatique supplémentaire.
- Les campagnes sont supposées indépendantes. C’est le plus discutable dans la zone
  Moulouya, où la corrélation entre une campagne et la suivante est de 0,40 (0,22 ou
  moins ailleurs). Les suites de campagnes sèches y sont donc sous-estimées.
- Une dette est remboursée dès que le solde atteint 0 une fois. Une campagne sèche peut
  ensuite créer une nouvelle dette.
- Les campagnes tirées comprennent celles de la sécheresse. Dans 10 des 12 zones, leur
  écart moyen est légèrement négatif (`mean_sampled_anomaly_mm`), ce qui ralentit le
  remboursement.

## 8. Robustesse

Deux choix sont modifiés, l’un après l’autre : tirer seulement dans les 20 dernières
campagnes (2006/07 à 2025/26), et prendre 1981/82 à 2010/11 comme période de référence.
Les résultats sont dans `robustness.csv`.

- **Ce qui ne change pas :** les 12 zones ont encore une dette à la fin de 2025/26.
- **Ce qui change :** le nombre de zones qui remboursent leur dette en 30 ans dans au
  moins la moitié des simulations. Il est de 2 dans le scénario principal, de 3 avec les
  campagnes récentes et de 0 avec l’ancienne période de référence. Une durée médiane de
  remboursement ne doit donc pas être citée seule.

**Début du calcul.** Le solde commence en 2018/19, comme la sécheresse déclarée. Pour
tester ce choix, le solde à la fin de 2025/26 est recalculé depuis chaque campagne de
début $s$, de 2014/15 à 2019/20, avec la même période de référence :

$$B_{a,2026}(s) = \sum_{k=s}^{2026} A_{a,k}$$

$s$ = 2019 donne le résultat principal. Les résultats sont dans `start_year.csv`.

- **Ce qui ne change pas :** les 12 zones ont une dette à la fin de 2025/26, quel que
  soit le début.
- **Ce qui change :** le montant. C’est dans la zone Loukkos que le solde varie le
  plus : de −1 121 mm (début en 2014/15) à −598 mm (début en 2019/20).

Ce test ne concerne que le solde. Les scénarios de remboursement partent toujours du
solde principal.

## 9. Données et crédits

**Pluie.** [Données météo par Open-Meteo.com](https://open-meteo.com/), sous licence [CC
BY 4.0](https://creativecommons.org/licenses/by/4.0/). La source est la réanalyse ERA5
[1]. Ce projet a additionné et analysé les valeurs quotidiennes.

**Température.** [NASA POWER](https://power.larc.nasa.gov/), Daily API v2.10.6. Voici le
remerciement demandé par la NASA, dans sa version officielle anglaise :

> The data was obtained from the National Aeronautics and Space Administration (NASA)
> Langley Research Center (LaRC) Prediction of Worldwide Energy Resource (POWER) Project
> funded through the NASA Earth Science/Applied Science Program.

Les deux sources ont été téléchargées le 26 décembre 2026.

## Références

Les titres sont dans leur langue d’origine.

1. Hersbach, H., et al. (2020). The ERA5 global reanalysis. *Quarterly Journal of the
   Royal Meteorological Society*, 146(730), 1999-2049.
   <https://doi.org/10.1002/qj.3803>
2. Hargreaves, G. H., & Samani, Z. A. (1985). Reference crop evapotranspiration from
   temperature. *Applied Engineering in Agriculture*, 1(2), 96-99.
   <https://doi.org/10.13031/2013.26773>
3. Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). *Crop evapotranspiration:
   Guidelines for computing crop water requirements*. FAO Irrigation and Drainage Paper
   56. Rome: FAO. <https://www.fao.org/4/x0490e/x0490e00.htm>
4. Gringorten, I. I. (1963). A plotting rule for extreme probability paper. *Journal of
   Geophysical Research*, 68(3), 813-814. <https://doi.org/10.1029/JZ068i003p00813>
5. Mann, H. B. (1945). Nonparametric tests against trend. *Econometrica*, 13(3), 245-259.
   <https://doi.org/10.2307/1907187>
6. Kendall, M. G. (1948). *Rank Correlation Methods*. London: Griffin.
7. Theil, H. (1950). A rank-invariant method of linear and polynomial regression
   analysis. *Proceedings of the Royal Netherlands Academy of Sciences*, 53, 386-392,
   521-525 and 1397-1412.
8. Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau.
   *Journal of the American Statistical Association*, 63(324), 1379-1389.
   <https://doi.org/10.1080/01621459.1968.10480934>
9. Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: a
   practical and powerful approach to multiple testing. *Journal of the Royal Statistical
   Society: Series B*, 57(1), 289-300.
   <https://doi.org/10.1111/j.2517-6161.1995.tb02031.x>

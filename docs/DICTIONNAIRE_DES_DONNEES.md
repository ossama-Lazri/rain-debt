# Dictionnaire des données

Tous les fichiers sont dans `data/processed`. Une case vide signifie qu’il n’y a pas de
valeur. Les noms des colonnes et leurs valeurs internes restent en anglais, comme dans
le code.

- `area` est le nom interne de la zone agricole. Zaer et Saiss s’affichent Zaër et
  Saïss. Les coordonnées sont dans `src/raindebt/config.py`.
- `hydro_year` est l’année de fin de la campagne agricole (du 1er septembre au 31
  août) : 2026 signifie 2025/26.
- `hydro_month` va de 1 (septembre) à 12 (août).
- Les parts et les probabilités sont des fractions : 0.30 signifie 30 %.
- La pluie vient d’ERA5, sauf si le nom de la colonne contient `power`. La température
  vient de NASA POWER.
- L’écart est la pluie moins la pluie normale. La pluie normale est la moyenne de
  1990/91 à 2019/20.

Le fichier `docs/resultats-dette-de-pluie.csv` reprend `debt.csv` et `repayment.csv`
avec des en-têtes français, pour un tableur. Les parts y sont en pourcentage.

## daily.csv.gz

Une ligne par zone et par jour : 12 zones × 16 436 jours.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `date` | AAAA-MM-JJ | Jour |
| `rain_mm` | mm par jour | Pluie ERA5, utilisée pour tous les résultats |
| `rain_power_mm` | mm par jour | Pluie NASA POWER, pour comparaison seulement |
| `t_mean` | °C | Température moyenne à 2 m du sol |
| `t_max` | °C | Température maximale à 2 m du sol |
| `t_min` | °C | Température minimale à 2 m du sol |
| `hydro_year` | année | Campagne agricole, par son année de fin |
| `hydro_month` | 1 à 12 | Mois de la campagne |

## monthly.csv

Une ligne par zone, par campagne et par mois : 12 × 45 × 12 = 6 480 lignes.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `hydro_year` | année | Campagne agricole, par son année de fin |
| `hydro_month` | 1 à 12 | Mois de la campagne |
| `rain_mm` | mm par mois | Pluie ERA5 ; vide si moins de 90 % des jours sont valides |
| `t_mean` | °C | Moyenne des températures moyennes du jour |
| `t_max` | °C | Moyenne des températures maximales du jour |
| `t_min` | °C | Moyenne des températures minimales du jour |
| `valid_rain_days` | jours | Jours avec une valeur de pluie ERA5 |
| `days_in_month` | jours | Nombre de jours du mois |
| `rain_power_mm` | mm par mois | Pluie NASA POWER, même règle des 90 %, pour comparaison seulement |

## quality_report.csv

Une ligne par zone. Chaque valeur est un nombre de cas ; 0 signifie qu’aucun problème
n’a été trouvé.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `duplicate_dates_era5` | jours | Dates en double dans le fichier ERA5 |
| `outside_period_era5` | jours | Dates ERA5 hors de la période étudiée |
| `missing_days_era5` | jours | Dates sans ligne ERA5 |
| `duplicate_dates_power` | jours | Dates en double dans le fichier NASA POWER |
| `outside_period_power` | jours | Dates NASA POWER hors de la période étudiée |
| `missing_days_power` | jours | Dates sans ligne NASA POWER |
| `missing_rain` | jours | Jours sans valeur de pluie ERA5 |
| `missing_power_rain` | jours | Jours sans valeur de pluie NASA POWER |
| `missing_temperature` | jours | Jours où il manque au moins une des trois températures |
| `negative_rain` | jours | Jours avec une pluie négative dans l’une des deux sources |
| `extreme_rain` | jours | Jours avec plus de 200 mm de pluie ERA5 |
| `t_min_above_t_max` | jours | Jours où la température minimale dépasse la maximale |
| `power_unsupported_storms` | jours | Journées NASA POWER à 50 mm ou plus, non confirmées par ERA5 |
| `temperatures_filled` | valeurs | Températures complétées par interpolation |
| `incomplete_months` | mois | Mois sans total de pluie ERA5 |

## rain_source_comparison.csv

Une ligne par zone et par période : 12 × 3 lignes.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `period` | texte | Campagnes comparées, par leur année de fin |
| `power_storms` | jours | Journées NASA POWER à 50 mm ou plus |
| `unsupported_storms` | jours | Parmi elles, celles où ERA5 donne moins de 20 % de cette pluie sur trois jours |
| `monthly_correlation` | −1 à 1 | Corrélation entre les totaux mensuels des deux sources |

## annual.csv

Une ligne par zone et par campagne : 12 × 45 = 540 lignes.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `hydro_year` | année | Campagne agricole, par son année de fin |
| `rain_mm` | mm par campagne | Pluie ERA5 |
| `et0_mm` | mm par campagne | Besoin en eau (évapotranspiration de référence, ET0) |
| `rain_minus_et0_mm` | mm par campagne | Pluie moins ET0 |
| `anomaly_mm` | mm par campagne | Écart à la normale |
| `anomaly_percent` | % | Écart divisé par la pluie normale |
| `balance_mm` | mm | Solde cumulé des écarts depuis 2018/19 ; négatif s’il y a une dette ; vide avant |
| `rain_index` | sans unité | Indice de sécheresse de la pluie ; 0 pour la campagne médiane, négatif si plus sec |
| `rain_minus_et0_index` | sans unité | Indice de sécheresse de la pluie moins ET0 |

## debt.csv

Une ligne par zone.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `normal_rain_mm` | mm par campagne | Pluie normale |
| `debt_2025_mm` | mm | Dette de pluie à la fin de 2024/25, donc avant 2025/26 |
| `debt_2025_months_of_normal_rain` | mois | La même dette, en mois de pluie normale |
| `debt_2025_m3_per_ha` | m³ par hectare | La même dette, en volume |
| `anomaly_2026_mm` | mm | Pluie de 2025/26 moins la normale |
| `repaid_share` | fraction | Écart de 2025/26 divisé par la dette ; négatif si la dette a augmenté ; vide sans dette |
| `remaining_debt_2026_mm` | mm | Reste à rembourser à la fin de 2025/26 |

## start_year.csv

Une ligne par zone et par campagne de début : 12 × 6 = 72 lignes. Les lignes où
`start_year` vaut 2019 donnent le résultat principal.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `start_year` | année | Première campagne comptée, de 2015 (2014/15) à 2020 (2019/20) |
| `balance_2026_mm` | mm | Somme des écarts de `start_year` à 2026 ; négatif s’il y a une dette |

## trends.csv

Une ligne par variable et par zone : 2 × 12 lignes, de 1981/82 à 2025/26.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `variable` | texte | `rain` (pluie) ou `ET0` (besoin en eau) |
| `area` | texte | Zone agricole |
| `slope_mm_per_decade` | mm par décennie | Pente de Theil-Sen |
| `s` | sans unité | Statistique de Mann-Kendall |
| `p_value` | 0 à 1 | Valeur p bilatérale |
| `p_adjusted` | 0 à 1 | Valeur p corrigée par la méthode de Benjamini-Hochberg pour les 12 zones |
| `conclusion` | texte | `increasing` (en hausse), `decreasing` (en baisse) ou `no clear evidence of a trend` (pas de tendance clairement établie), avec un seuil de 0,05 |

## repayment.csv

Une ligne par zone, pour le scénario principal.

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `scenario` | texte | `main` (scénario principal) |
| `balance_2026_mm` | mm | Solde de départ ; négatif s’il y a une dette |
| `mean_sampled_anomaly_mm` | mm par campagne | Écart moyen des campagnes qui peuvent être tirées |
| `repaid_within_5_years` | fraction | Part des simulations où le solde atteint 0 en 5 ans |
| `repaid_within_10_years` | fraction | Même part, en 10 ans |
| `repaid_within_20_years` | fraction | Même part, en 20 ans |
| `repaid_within_30_years` | fraction | Même part, en 30 ans |
| `median_years` | années ou texte | Durée médiane de remboursement, ou `more than 30` (plus de 30 ans) |

## robustness.csv

Une ligne par zone et par scénario : 12 × 3 lignes. Les colonnes sont celles de
`repayment.csv`. La colonne `scenario` contient `main` (scénario principal), `recent 20
years sampled` (tirage dans les 20 dernières campagnes) ou `baseline 1982-2011` (période
de référence de 1981/82 à 2010/11).

| Colonne | Unité | Signification |
| --- | --- | --- |
| `area` | texte | Zone agricole |
| `scenario` | texte | Nom du scénario |
| `balance_2026_mm` | mm | Solde de départ, avec la période de référence du scénario |
| `mean_sampled_anomaly_mm` | mm par campagne | Écart moyen des campagnes qui peuvent être tirées |
| `repaid_within_5_years` | fraction | Part des simulations où le solde atteint 0 en 5 ans |
| `repaid_within_10_years` | fraction | Même part, en 10 ans |
| `repaid_within_20_years` | fraction | Même part, en 20 ans |
| `repaid_within_30_years` | fraction | Même part, en 30 ans |
| `median_years` | années ou texte | Durée médiane de remboursement, ou `more than 30` (plus de 30 ans) |

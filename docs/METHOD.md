# Method

Hydrological years run from 1 September to 31 August and are named by their end year:
2025/26 is 2026. Results come from `data/processed`, described in the
[data dictionary](DATA_DICTIONARY.md).

## 1. Rainfall source

**Choice.** Rainfall is ERA5 [1], a reanalysis that combines a weather model with
observations, read through the Open-Meteo API. Temperature is NASA POWER.

**Why not NASA POWER rainfall.** It was the first choice, but it contains days that ERA5
does not support, such as 550 mm in Tafilalet on 20 September 2021, when ERA5 has no
rain. A daily total of 50 mm or more is called unsupported when ERA5 has less than 20%
of it over the three days centred on that date.

| Hydrological years | NASA POWER days of 50 mm or more | Unsupported |
| --- | --- | --- |
| 1982 to 2019 | 70 | 5 |
| 2020 to 2025 | 33 | 25 |
| 2026 | 1 | 0 |

ERA5 is used for the whole period, because changing source partway through would create
an artificial break.

**Assumptions.** ERA5 is treated as the better series because the two sources agree
before 2020 and in 2026. The period limits were chosen after seeing the errors, so the
table describes the problem and is not an independent test. Neither source was compared
with rain gauges.

## 2. Cleaning

- Missing-value markers become empty values. Missing rain is never filled.
- Negative rain is reported and treated as missing.
- Temperature gaps of 1 to 3 days are filled by linear interpolation within each area.
- A month with fewer than 90% valid rain days has no total.

The current data needed none of these corrections, as `quality_report.csv` shows.

## 3. Reference evapotranspiration (ET0)

$$ET_0 = 0.0023\,(T_{mean} + 17.8)\,\sqrt{\max(T_{max} - T_{min},\,0)}\;\times 0.408\,R_a$$

$$T_{mean} = \frac{T_{max} + T_{min}}{2}$$

$ET_0$ is in mm per day and temperatures are in °C. The factor 0.408 converts $R_a$,
the radiation at the top of the atmosphere in MJ m⁻² day⁻¹, to mm per day:

$$R_a = \frac{24 \times 60}{\pi}\,0.0820\,d_r\,[\omega_s \sin\varphi \sin\delta + \cos\varphi \cos\delta \sin\omega_s]$$

$$d_r = 1 + 0.033 \cos\frac{2\pi J}{365} \qquad \delta = 0.409 \sin\left(\frac{2\pi J}{365} - 1.39\right)$$

$$\omega_s = \arccos(-\tan\varphi \tan\delta)$$

$J$ is the day of the year and $\varphi$ the latitude in radians. The argument of
$\arccos$ is limited to the range −1 to 1.

**Why.** The Hargreaves-Samani equation [2] needs only temperature. FAO-56 [3] gives it
as equation 52 and gives $R_a$ and its terms as equations 21 to 25. The code reproduces
FAO-56 example 8 (latitude −20°, $J$ = 246, $R_a$ = 32.2).

**Assumptions.** The daily temperature range stands for cloudiness and humidity, and
the coefficients are not calibrated for Morocco. ET0 looks too low in Abda and Loukkos
(845 and 944 mm a year, against 1,235 mm or more elsewhere): their mean daily
temperature range is only about 5 °C, which suggests that the grid cell includes sea.
ET0 does not enter the rain debt.

## 4. Rain debt

For area $a$ and year $y$, with annual rain $P$:

$$N_a = \frac{1}{30}\sum_{y=1991}^{2020} P_{a,y} \qquad A_{a,y} = P_{a,y} - N_a \qquad B_{a,y} = \sum_{k=2019}^{y} A_{a,k}$$

$$D_a = \max(-B_{a,2025},\,0) \qquad R_a^{repaid} = \frac{A_{a,2026}}{D_a}$$

- $N$ is normal rain, $A$ the anomaly, $B$ the balance and $D$ the debt before 2025/26.
- The debt still owed is $\max(-B_{a,2026},\,0)$.
- The repaid share is empty without debt, negative if 2026 was drier than normal, and
  above 1 if 2026 brought more than the debt.
- Months of normal rain: $D_a / (N_a / 12)$. Volume: 1 mm = 10 m³ per hectare.

**Why.** A running total shows how successive dry years add up and how much one wet year
gives back.

**Assumptions.** One mm counts the same in every month and year. Runoff, evaporation and
irrigation are ignored. The balance starts at 0 in September 2018, so earlier surpluses
and deficits are ignored; section 8 tests other start years. The baseline includes the first two drought years (2019 and
2020).

## 5. Drought index

$$p = \frac{r - 0.44}{n + 0.12} \qquad z = \Phi^{-1}(p)$$

$r$ is the rank of the year from driest to wettest among the $n$ = 45 years of the area,
with average ranks for ties, and $\Phi^{-1}$ is the inverse of the standard normal
distribution. The same calculation is applied to rain minus ET0.

**Why.** Ranks need no assumption about the shape of the rainfall distribution, and make
wet and dry areas comparable. The constants 0.44 and 0.12 are Gringorten's plotting
positions [4].

**Assumptions.** The 45 years are treated as one stable climate. The index shows order
only: the driest year always has the same value, however dry it was.

## 6. Trends

The Mann-Kendall test [5, 6] compares every pair of years:

$$S = \sum_{i<j} \mathrm{sgn}(x_j - x_i) \qquad \mathrm{Var}(S) = \frac{n(n-1)(2n+5) - \sum_g t_g(t_g-1)(2t_g+5)}{18}$$

$$Z = \frac{S - \mathrm{sgn}(S)}{\sqrt{\mathrm{Var}(S)}} \qquad p = 2\,\Phi(-|Z|)$$

$t_g$ is the size of each group of equal values. Subtracting $\mathrm{sgn}(S)$ is the
continuity correction. The Theil-Sen slope [7, 8] is the median of
$(x_j - x_i)/(j - i)$ over all pairs, times 10 to give mm per decade.

Testing 12 areas raises the chance of a false alarm, so p-values are adjusted with the
Benjamini-Hochberg method [9], separately for rain and ET0. For the sorted p-values
$p_{(1)} \le \dots \le p_{(m)}$:

$$p^{adj}_{(i)} = \min\left(1,\ \min_{k \ge i} \frac{m\,p_{(k)}}{k}\right)$$

**Why.** These methods do not assume normal data, and one extreme year has little effect.

**Assumptions.** Years are independent. An adjusted p-value of 0.05 or more means "no
clear evidence of a trend", not "no trend". Changes over time in the observations used
by ERA5 or NASA POWER could also create or hide a trend.

## 7. Repayment scenarios

1. Start from the 2026 balance of each area.
2. Draw 30 years at random, with replacement, from 1982 to 2026. All areas use the same
   drawn years, which keeps the link between them.
3. Add the anomalies of the drawn years one after another.
4. Record the first year in which the balance reaches 0.
5. Repeat 10,000 times with a fixed random seed (42).

The probability of repayment within 5, 10, 20 or 30 years is the share of simulations
that have reached 0 by then. If fewer than half have done so after 30 years, the median
is "more than 30".

**Why.** Resampling whole years keeps the real spread of rainfall and the link between
areas without choosing a statistical distribution.

**Assumptions.**

- These are scenarios, not forecasts. The past is assumed to represent the future,
  without further climate change.
- Years are independent. This is weakest in Moulouya, where the correlation between one
  year and the next is 0.40 (0.22 or less elsewhere). Dry years that follow each other
  are therefore underestimated there.
- Repaid means that the balance reached 0 at least once. A later dry year can create a
  new debt.
- The drawn years include the drought. In 10 of 12 areas their mean anomaly is slightly
  negative (`mean_sampled_anomaly_mm`), which slows repayment.

## 8. Robustness

Two choices are changed one at a time: drawing only from the 20 most recent years (2007
to 2026), and using 1982 to 2011 as the baseline. Results are in `robustness.csv`.

- **Unchanged:** all 12 areas are still in debt in 2026.
- **Changed:** the number of areas that repay within 30 years in at least half of the
  simulations is 2 in the main scenario, 3 with recent years, and 0 with the earlier
  baseline. Median repayment times should therefore not be quoted alone.

**Start year.** The balance starts in 2019 because the declared drought does. To test
this choice, the 2026 balance is recalculated from each start year $s$ from 2015 to 2020,
with the same 1991 to 2020 baseline:

$$B_{a,2026}(s) = \sum_{k=s}^{2026} A_{a,k}$$

$s$ = 2019 gives the main result. Results are in `start_year.csv`.

- **Unchanged:** all 12 areas are in debt in 2026 for every start year.
- **Changed:** the amount. The balance of Loukkos varies most, from −1,121 mm (start in
  2015) to −598 mm (start in 2020).

This check covers the balance only. The repayment scenarios always start from the main
2026 balance.

## References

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

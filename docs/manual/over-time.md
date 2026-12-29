# Over time

## What it does

**Over time** follows the frequency of the current query through time periods. It shows the
frequency per period with a confidence interval, a smoothed trend, the periods that stand out from
the trend (peaks and troughs), and tests of a monotonic trend. Its second part, **Collocate
fluctuation**, follows how the collocates of the query change from period to period.

## When to use it

- To describe the rise or decline of a word, a construction or a topic.
- To find the moments when a word was unusually frequent (*freedom* in 2005).
- To see whether the company a word keeps changes over time.

The corpus needs a document attribute of type *date* or *number* (a year, a date, a page number):
see [Time periods](metadata.md#time-periods). Without one, the page says so.

## Step by step

1. Type a query in the query bar.
2. Open **Over time**, choose the **Time** attribute and the size of the periods.
3. Optionally choose **Bands** to colour the background by an attribute (a president, an author).
4. Click **Go**.

![Frequency of freedom per year, coloured by president](../../app/static/manual/img/over-time.webp)

## Options

| Option | Meaning |
|---|---|
| **Time** | a date or number attribute (the schema's default time attribute first) |
| **by** | for full dates: *year*, *quarter* or *month*. Months and quarters need dates with a month |
| **grouped in** | periods of several years (or units): 1, 2, 5, 10… For a number attribute with decimals (a score from 0 to 1), sizes below 1 are offered too, down to 0.001. Periods start at multiples of the size (1850–1859 for 10 years), or at the *bin origin* set in the metadata settings |
| **Bands** | colours the chart background by the most frequent value of an attribute in each period, or by the ticked subcorpus (*chosen subcorpora…*) that holds most of the period's documents; in the table, an asterisk marks periods where documents have several values (or fall in several subcorpora) |
| **Units** | the unit of observation of the confidence intervals and of Spearman's ρ: *automatic*, *documents*, or a level of the hierarchy ([Nested documents](metadata.md#nested-documents-and-the-unit-of-observation)) |
| **Smoothing** | the share of the periods used for each local fit of the trend: light (0.3), medium (0.5, default), strong (0.75) |
| **Bootstrap CI** | off, 1,000 (default) or 2,000 replicates |
| **Min. document size** | documents smaller than this (in the unit of the top bar) are left out |

Documents without a valid value of the time attribute are left out; the summary line says how many.

## Reading the results

**Chart.** Points: the pooled relative frequency of each period (all its hits / its size). Bars: the
95% confidence interval (see [Intervals](#intervals)). Thick line: the LOWESS trend. ▲ and ▼ mark peaks and troughs.
Hover a point for its figures.

**Table.** For each period: documents (and units), hits, size, relative frequency, its 95%
interval, the trend value, and *peak* or *trough*.

**Figures.**

| Figure | Meaning |
|---|---|
| **Kendall's τ** (periods) | monotonic trend of the per-period frequency (Mann–Kendall test), with p |
| **Theil–Sen slope** | the median of the slopes between all pairs of periods, per year (or per unit of a numeric time attribute), with a 95% interval |
| **Spearman ρ** (documents or units) | text-level trend: the time of each document against its relative frequency |
| **Peaks / troughs** | periods whose 95% interval lies entirely above or below the trend |

For *freedom* by year in the demo corpus (2001–2017, 17 periods; 5 speeches per year, 3 in 2017): peaks in
2002 and 2005; troughs in 2010, 2012 and 2014 (2012 and 2014 have no hit: their intervals are
[0, 235] and [0, 297] per million); Kendall's τ = −0.36 (p = .04); Theil–Sen slope
−99 per million per year [−201, 0]; Spearman ρ over the 83 speeches = −0.45 (p < .001). With
**Bands** by president, the chart shows high values in the Bush years and low ones in the Obama
years: a step rather than a gradual decline, which a monotonic trend test cannot tell apart.

## Statistics

### Intervals

In each period, the units (documents, or the units chosen) are resampled with replacement and the
pooled frequency $\sum h_i^*/\sum z_i^*$ of each replicate is computed (seed 7); the bootstrap
interval is the 2.5th–97.5th percentiles ([Efron & Tibshirani 1993](references.md#efron1993)).
With few hits this interval collapses: when no unit of the period has a hit, every replicate is 0
and the interval is [0, 0], as if a frequency of 0 were known exactly. Each bound is therefore
the wider of the bootstrap bound and the bound of the exact Poisson interval of the period's
$H$ hits in $Z$ tokens ([Garwood 1936](references.md#garwood1936)):

$$\left[\frac{\chi^2_{0.025}(2H)}{2Z},\ \frac{\chi^2_{0.975}(2H+2)}{2Z}\right]$$

(lower bound 0 when $H = 0$; upper bound $3.689/Z$ then). The Poisson interval is the sampling
uncertainty of a count when the tokens are independent; the bootstrap adds the variation between
units, but cannot show it when the hits are too few. A period with a single unit has no interval.

### LOWESS trend

Locally weighted linear regression with tricube weights over the nearest $\lceil f n\rceil$ periods (at least 3;
$f$ = smoothing, $n$ = number of periods), and two robustness iterations with bisquare weights
when there are at least 10 periods ([Cleveland 1979](references.md#cleveland1979)).

### Peaks and troughs

A period is a **peak** if the lower bound of its 95% interval ([Intervals](#intervals)) is above the trend, a **trough** if
the upper bound is below it. Periods with fewer than 5 units are not classified (their intervals
are unreliable). This is a descriptive device, in the spirit of the peaks-and-troughs approach of
[Gabrielatos et al. (2012)](references.md#gabrielatos2012b) and
[Brezina (2018)](references.md#brezina2018), not a test corrected for multiple comparisons.

### Trend tests

- **Mann–Kendall**: Kendall's $\tau_b$ between the periods' positions and their frequencies, and
  its p ([Mann 1945](references.md#mann1945); [Kendall 1938](references.md#kendall1938)).
- **Theil–Sen slope**: the median of $(y_j - y_i)/(x_j - x_i)$ over all pairs of periods, with the
  95% interval of [Sen (1968)](references.md#sen1968) ([Theil 1950](references.md#theil1950)). The
  time $x$ of a period is its start (a year; month and quarter periods are fractions of a year).
- **Spearman's ρ** between the time of each unit (the mean date of its documents) and its relative
  frequency ([Spearman 1904](references.md#spearman1904)).

The trend tests over periods have few observations (17 here) and treat periods as independent;
Spearman's ρ uses more observations but assumes independent documents. Neither tests for a step or
a non-monotonic change.

## Collocate fluctuation

![Change in the collocates of freedom between years](../../app/static/manual/img/fluctuation.webp)

Below the chart, **Collocate fluctuation** takes the same query, periods, subcorpus and **Min.
document size**, and lists
the top collocates of the query in each period, in the spirit of Usage Fluctuation Analysis
([McEnery, Brezina & Baker 2019](references.md#mcenery2019)).

| Option | Meaning |
|---|---|
| **Collocates** | lemmas or word forms |
| **Range** | positions to the left and right (default 5 and 5), within the sentence, punctuation ignored |
| **Top … by** | the number of collocates kept in each period (default 20) and the statistic: logDice, MI, log-likelihood or T-score |
| **Counting** | Sketch Engine or span-based, as in [Collocations](collocations.md#counting-co-occurrences) |
| **Min. co-freq** | minimum co-occurrences of a collocate in a period (default 3) |
| **Min. hits per period** | periods where the query has fewer hits are left out of the comparison (default 10) |

Click **Run**. The results:

- **Chart**: for each pair of *consecutive* periods that both have enough hits, the change
  $1 - \text{Dice}(A, B)$, where $A$ and $B$ are the two sets of top collocates and
  $\text{Dice}(A, B) = 2|A \cap B|/(|A| + |B|)$: 0 = the same collocates, 1 = none in common. The
  line is a LOWESS trend (with at least 3 points). Hover a point for the collocates gained (+) and
  lost (−).
- **Table**: each collocate that appears in the top list of at least one usable period, with its
  profile over those periods (a strip of filled and empty cells) and its class. With $n$ usable
  periods, $k$ the number in which the collocate is present, and its first and last presence:

| Class | Definition |
|---|---|
| **consistent** | present in at least 80% of the periods |
| **initiating** | absent from the first period, present in the last, and present in at least half the periods from its first appearance on |
| **terminating** | present in the first period, absent from the last, and present in at least half the periods up to its last appearance |
| **transient** | present in 25% of the periods or fewer (and not one of the above) |
| **intermittent** | everything else |

These classes follow the idea of UFA's categories but use the definitions above; report them as
such. For *freedom* in the demo corpus, 9 years have at least 10 hits; the consistent collocates
are *and*, *be*, *of* and *to*, a reminder to use logDice or MI with a minimum co-frequency, or to
filter function words, when the aim is content.

## Limits and pitfalls

- **Uneven periods.** A period with few documents has a wide interval and a noisy collocate list.
  Look at the *Docs* column, and group years when periods are thin.
- **Time is confounded with everything else** that changes with it: speaker, genre, topic. Use
  **Bands** and [Compare groups](compare-groups.md) to separate them.
- **Change between periods** in collocate fluctuation depends on the number of hits per period:
  a smaller sample gives a noisier top list and more apparent change.
- Collocate fluctuation compares only **consecutive** periods; a gap (a period with too few hits)
  breaks the series.

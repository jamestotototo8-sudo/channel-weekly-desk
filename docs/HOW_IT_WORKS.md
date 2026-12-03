# How it works

This is written so that it can be explained without reading the code. Every worked example
below is also a test in `tests/`, so the numbers are checked on every run.

## 1. The data and why it decides what can be shown

The public dataset (see DATA.md) gives, for each brand and day:

- per paid channel (Google search, shopping, Performance Max, display, video; Meta Facebook,
  Instagram, other; TikTok): **spend, impressions, clicks**;
- for the whole brand: **purchases, new-customer purchases, revenue, non-paid visits**.

Ad platforms report impressions and clicks themselves, so those can be split by channel.
Purchases come from the shop, and the dataset does not say which ad (if any) led to each one.
So the tool can say "Facebook cost 0.75 USD per click" but not "Facebook cost X per purchase".

## 2. Metric definitions

All ratios are **sum of the top / sum of the bottom** over the period (a week, or all weeks).

| Metric | Formula | Needs | Withheld when |
|---|---|---|---|
| CTR (click-through rate) | clicks / impressions | impressions | no impressions |
| CPC (cost per click) | spend / clicks | clicks | no clicks |
| CPM (cost per 1,000 impressions) | spend / impressions x 1000 | impressions | no impressions |
| Conversion rate | channel conversions / clicks | conversions recorded per channel | conversions only business-wide |
| CPA (cost per acquisition) | spend / channel conversions | conversions recorded per channel | business-wide only, or 0 conversions |
| ROAS (return on ad spend) | channel conversion value / spend | conversion value per channel | business-wide only, or no spend |
| Blended conversion rate | all purchases / (paid clicks + non-paid visits) | business outcomes | no outcome rows |
| Blended CPA | all paid spend / all purchases | business outcomes | no outcome rows, 0 purchases |
| Blended new-customer CAC | all paid spend / new-customer purchases | business outcomes | no outcome rows, 0 new customers |
| Blended ROAS | all revenue / all paid spend | business outcomes | no outcome rows, no spend |

"Withheld" means the cell shows **not computable** and the reason. It never shows 0, because
0 would be read as "the channel produced nothing", which is a different claim.

Revenue in this dataset = merchandise value before discount minus the discount.

### Worked example: why the ratio of sums

One channel, two days (test: `tests/test_metrics.py`):

| day | spend | impressions | clicks | that day's CTR |
|---|---|---|---|---|
| 1 | 100.00 | 10,000 | 200 | 2.0% |
| 2 | 50.00 | 2,000 | 10 | 0.5% |
| total | 150.00 | 12,000 | 210 | |

- Correct CTR = 210 / 12,000 = **1.75%**.
- Average of daily CTRs = (2.0% + 0.5%) / 2 = 1.25%. Day 2 had a sixth of the impressions but
  got half the say.
- CPC = 150 / 210 = 0.714; CPM = 150 / 12,000 x 1000 = **12.50**.

On the real sample the shortcut was off by up to +1,091% for CPM on a low-volume Meta channel
(brand-3340d86d) and by 9.82% for blended CPA on the GBP brand (`bench/results.md`).

### Worked example: blended figures

Paid spend 150, paid clicks 210; the shop recorded 12 purchases (5 from new customers), revenue
900, and 90 visits from non-paid sources:

- blended conversion rate = 12 / (210 + 90) = **4%**
- blended CPA = 150 / 12 = **12.50**
- blended new-customer CAC = 150 / 5 = **30.00**
- blended ROAS = 900 / 150 = **6.0**

Blended figures include purchases that would have happened without any ads, so they flatter
paid media. They are still the honest number when purchases are not attributed. On the real
sample, brand-ac9965a4 over all 116 weeks: 8,888,820.76 USD paid spend (with the held-back Meta
week missing) / 294,893 purchases = 30.14 USD blended CPA, as the dashboard tile shows.

## 3. Pacing: spend against budget

A campaign has a budget, a start and an end date. To say whether it is on track mid-way, the
tool needs an idea of how much *should* have been spent by now. That is the **budget spread**,
and there are four methods (`desk/spread.py`; the page has a selector):

- **Straight line**: every day of the campaign gets the same share.
  budget to date = budget x days elapsed / days in the campaign.
- **Weekday-weighted**: each weekday gets a weight from the channel's own spend in the 8 weeks
  before the campaign starts. weight = (that weekday's average spend / sum of the seven
  weekday averages) x 7, so an average day weighs 1.0.
  budget to date = budget x (weights of the days elapsed / weights of all campaign days).
  With fewer than 4 weeks of history for some weekday, or no spend at all, it falls back to the
  straight line and says so.
- **Same days last year**: each campaign day weighs what the channel spent on the same day 52
  weeks (364 days) earlier, so a Monday is matched with a Monday. A campaign that contains
  Black Friday is matched so that Black Friday lines up with last year's, which sometimes needs
  53 weeks (see the example below).
  budget to date = budget x (last year's spend on the matching days elapsed / last year's spend
  over all matching days). This is the only method that knows about month-end pushes or a
  November ramp-up. If any matching day has no data, or last year spent nothing then, it falls
  back to the straight line and says so. In the demo, campaigns in each brand's first year fall
  back, because the sample starts there.
- **Seasonal**: same days last year for a campaign with any day in November or December, the
  straight line for every other campaign. It came from the back-test below: last year's
  shape helped in the 2023 peak and hurt elsewhere. The 2022 peak, held out, did not confirm it.

Then for every method:

- **pace** = spend to date / budget to date
- flag, with the default fixed band: over 110% "ahead of plan", under 90% "behind plan",
  otherwise "on pace" (the tapered band below changes the 10%);
  "over budget" once spend passes the whole budget; "data missing for k of n days" when some
  elapsed days have no rows.

Example, straight line (`tests/test_pacing.py`): TikTok campaign 1-31 March, budget 3,100
(100 a day). Spend 120 a day for 10 days. Budget to date = 3,100 x 10 / 31 = 1,000; spend
1,200; pace 120%, ahead of plan; 38.7% of the budget used.

### Worked example: when the weekday method is right (`tests/test_spread.py`)

History: four weeks where TikTok spends 100 on each weekday and 200 on Saturday and Sunday.

| | Mon-Fri | Sat-Sun |
|---|---|---|
| average spend | 100 | 200 |
| weight = average / 900 x 7 | 0.7778 | 1.5556 |

(900 = 5 x 100 + 2 x 200; one week's weights add to 7.)

Campaign Monday 4 to Sunday 17 March, budget 1,800. By Friday 8 March it has spent 500,
exactly its usual pattern.

- Straight line: 1,800 x 5 / 14 = 642.86 expected; pace 500 / 642.86 = 77.8% -> **behind plan**.
- Weekday-weighted: the five weekdays weigh 5 x 0.7778 = 3.8889 of the campaign's 14;
  1,800 x 3.8889 / 14 = 500.00 expected; pace 100% -> **on pace**.

The straight line raises a false alarm on every weekend-heavy channel each Friday. The weekday
method is right when the weekly shape is strong and stable; the straight line is right when
spend is roughly even, when there is little history, or when the person reading the number needs
to recompute it by hand.

### Worked example: when last year's shape is right (`tests/test_spread.py`)

Last year, over the 28 days that line up with a campaign Monday 4 to Sunday 31 March 2024, the
channel spent 50 a day for two weeks and 150 a day for two weeks: 700 + 2,100 = 2,800. This year's
budget is 4,000, and after two weeks the campaign has spent 980.

- Same days last year: 700 / 2,800 = 25% of last year's spend fell in the first two weeks, so
  4,000 x 25% = 1,000 expected; pace 980 / 1,000 = 98% -> **on pace**.
- Straight line: 4,000 x 14 / 28 = 2,000 expected; pace 49% -> **behind plan**.

The weekly budgets follow last year: 500, 500, 1,500 and 1,500, still 4,000 in all.
The last-year method is right when the flight repeats a pattern the channel really had a year
ago (a seasonal sale, a month-end push). It is wrong when last year had one-off days, such as a
promotion that is not being repeated or a pause, because it copies those as well.

### Moving dates: Black Friday (`spread.year_ago_shift`)

Black Friday is the day after the fourth Thursday of November: 25 Nov 2022, 24 Nov 2023,
29 Nov 2024. Going back 364 days keeps the weekday, and the date moves one or two days earlier
each year, so most years it lands on last year's Black Friday (24 Nov 2023 - 364 days = 25 Nov
2022). Every five or six years it would miss by a week: 29 Nov 2024 - 364 days = 1 Dec 2023, a
week after the real one. For a campaign that contains Black Friday the tool therefore goes back
however far lines the two up, here 371 days (53 weeks), for the whole campaign, so weekdays still
match. Check by hand (`test_last_year_profile_reads_last_years_black_friday`): a November 2024
campaign, budget 3,900; 53 weeks earlier the channel spent 100 a day and 1,000 on Black Friday
2023, 3,900 in all. Up to Thursday 28 November, 28 x 100 / 3,900 of the budget = 2,800 is
expected; on Black Friday itself the expected spend jumps by 1,000 to 3,800. The price is that a
calendar-month campaign is compared with days a week earlier in the month (27 October to
25 November 2023), so a month-start push is a week out of line. On the committed sample this never
changes anything: its second year is 2023, where 364 days already line up.

### Which one to use: the back-test (`desk/backtest.py`)

The page replays every completed campaign with its budget set to what it really spent (so the
total was "right") and counts, from day 7 on, the days where each method would have flagged
ahead or behind anyway. Those are **false alarms**: they come from the spread shape, not from
over- or under-spending. Error = the gap, in percentage points, between the expected and the
actual share of the total spent to date.

In the hand-checked test above, with the campaign completed at 1,800: the weekday method has
error 0 on every day. The straight line's gap on the k-th weekday of week 2 is
k x (1/14 - 1/18) = k x 1.587 points; over days 7 to 14 the gaps are 0, 1, 2, 3, 4, 5, 2.5, 0
units, mean 17.5 x 1.587 / 8 = **3.47 points**, and no day leaves the +-10% band (the worst,
Friday, is at 90.7%).

A method other than the straight line is recommended for a channel only if it cuts false-alarm
days by at least 5 points of the days judged. On the real sample the weekday and last-year methods never
did (README, Results). The weekday shape there is within about +-10% of an average day, small next
to swings within the month. Last year's shape, judged like for like on the campaigns that have a
year of history, raised more false alarms outside November-December for every brand (for
brand-ac9965a4, 52% against 32%): last year's daily ups and downs are mostly noise that this year
does not repeat.

The seasonal method takes the straight line outside November-December and last year's shape
inside. It was written after seeing the 2023 peak, where last year's shape helped two brands (for
the Apparel brand 8% false alarms against 33%). A rule chosen by looking at some months has to be
judged on other months, so the sample was extended back to October 2021, which adds a second peak,
November-December 2022 against 2021. There the gain did not repeat: last year's shape helped
brand-ac9965a4 (62% against 68%) and hurt the other two (Apparel 39% against 29%). The back-test
still recommends the seasonal method on one channel (Google paid search, brand-ac9965a4), but one
brand out of three is not enough to make it the default. This is the general lesson: a gain found
on the same data that suggested the rule is a hypothesis until other data agrees.
A third to a half of the days judged looked off-pace under every method although every month
ended on budget. The page splits those false alarms by how far into the campaign the check was made
(days 7-13, 14-20, 21-27, 28 on). Pace compares totals to date, and early in a month those totals
are small, so one slow or busy day moves the percentage a lot; by the last week the total to date
is most of the month and the same day barely moves it. On the real sample 50% to 69% of checks in
days 7-13 were false alarms and under 5% from day 28 on. In the hand-checked test (`test_flag_rates_by_hand`),
a 14-day campaign spending 60 a day in week 1 and 140 a day in week 2 (1,400 in all) is flagged on
days 7 to 11 (day 7: 420 / 1,400 = 30% spent against 7/14 = 50% expected, pace 60%) and on pace
from day 12 (1,120 / 1,400 = 80% against 12/14 = 85.7%, pace 93.3%): 5 of 7 checks in days 7-13.

**By channel** (the "Spend vs budget by channel" chart): only live campaigns, active or paused.
A completed month spent its whole (illustrative) budget, so adding two years of them would put
every channel near 100% and hide the month that is still running. The flag uses the band chosen on
the page. Example (`tests/test_pacing.py`): the March campaign above on day 10 is at 120%; the
fixed band says ahead (over 110%), and so does the tapered band, 10 x sqrt(31 / 10) = +-17.6%.
On day 5 the same 120% is inside the tapered band of +-24.9%.

**Weekly budget**: each campaign gives each ISO week the part of its budget expected for the
campaign days in that week. With the straight line that is budget x (campaign days in the week /
campaign days). 1 March 2024 is a Friday, so week 2024-W09 gets 3 days = 300 and is marked
partial; each full week gets 700; 300 + 4 x 700 = 3,100.

**ISO weeks** run Monday to Sunday and are named by the year that owns their Thursday. So
31 Dec 2023 (Sunday) is 2023-W52, 1 Jan 2024 is 2024-W01, and 30 Dec 2024 is already 2025-W01.

### How wide "on pace" is: fixed or tapered band (`pacing.pace_band`)

A campaign is on pace while its pace (spend to date / expected to date) is within a band around
100%. Two rules:

- **Fixed**: +-10% every day.
- **Tapered**: +-10% x sqrt(campaign days / days elapsed). In a 28-day month: day 7 gets
  10 x sqrt(28 / 7) = +-20%, day 14 gets 10 x sqrt(2) = +-14.1%, day 28 gets +-10%.

Why a square root: a total of n days that each wobble independently wobbles, relative to its
size, about 1 / sqrt(n) as much as one day. So early in a month the same everyday wobble moves
the pace a lot, and a band that narrows with the days elapsed asks for the same strength of
evidence on every day.

A band is only half the story; a wide one never raises a false alarm and never catches anything.
So the back-test replays each completed campaign three ways: as it was (ended exactly on budget:
any flag is a false alarm), and as if it had ended 20% over or 20% under budget with the same
daily shape (a flag is a catch). Hand-checked case (`test_flag_rates_by_hand`): 14 days, 60 a day
in week 1 and 140 a day in week 2, 1,400 in all.

| day | spent so far | expected (k/14) | pace | tapered band | pace if 20% over | pace if 20% under |
|---|---|---|---|---|---|---|
| 10 | 840 = 60.0% | 71.4% | 84.0% | 10 x sqrt(14/10) = 11.83 | 100.8% | 67.2% |
| 11 | 980 = 70.0% | 78.6% | 89.1% | 11.28 | 106.9% | 71.3% |
| 12 | 1,120 = 80.0% | 85.7% | 93.3% | 10.80 | 112.0% | 74.7% |

On day 11 the fixed band flags "behind" (89.1 < 90) although the month ends on budget; the
tapered band does not (89.1 > 100 - 11.28 = 88.72). Over days 7-13 the fixed band raises 5 false
alarms and the tapered band 4. Both catch the 20% overspend on days 12 and 13 only (112.0 is above
110 and above 110.80), and the 20% underspend on all 7 days.

On the real sample (README, Results) the tapered band cut false alarms in days 7-13 by 16 to 21
points and caught 11 to 20 points fewer real misses. Fixed is the default: it is the rule a
budget owner expects. Tapered is right when false alarms cost more than a week's delay, for
example when every flag triggers a call with an agency.

## 4. Importing a file

1. **Read**: CSV (comma, semicolon or tab) or the first sheet of an .xlsx. Lines starting with
   `#` above the header are skipped.
2. **Map columns**: header names are matched to known spellings ("Amount spent (USD)" -> spend,
   "Link clicks" -> clicks, "Reporting starts" -> date). The user can override with a mapping
   such as `{"spend": "Kosten"}`. A currency in the spend header, like "(USD)", is used when there
   is no currency column.
3. **Check every row**. A row is rejected, with its line number and reason, for: a missing or
   unreadable date; an unknown channel; missing, negative or non-numeric numbers; more clicks
   than impressions; a currency different from the account's; an unknown account.
4. **Duplicates**: the key is account + date + channel. Same key and same values as a row
   already loaded (or earlier in the file) -> counted as a duplicate and skipped. Same key with
   **different** values -> rejected, and the message names the import that loaded the original,
   so the analyst deletes that import first if the platform restated the numbers.
5. **Reconcile**: money in the file = loaded + rejected + duplicate. If that does not hold, the
   import is wrong. The rejected rows can be downloaded as a CSV with their reasons.

6. **Preview first**: "Preview" runs every step above but writes nothing, and shows the counts,
   the reconciliation and the first 10 rows as they would be loaded, so a wrong column mapping
   is caught before it touches the numbers.
7. **Undo**: every loaded row remembers which import brought it. Undoing an import removes
   exactly those rows (test: load 175.50, then 9.99, undo the second, 175.50 remains). This is
   how a restated day is replaced: undo the old import, load the new file.

Example (`tests/test_importer.py`): a file with spends 100, 10, 20, -5, 7.25, 3, "abc" and 4 loads
one row (100) and rejects the rest; readable money 139.25 = 100 loaded + 39.25 rejected, and
1 cell ("abc") could not be read.

## 5. The campaign plan

- Fields: channel, budget, start and end dates, owner, status, UTM campaign value.
- **One live campaign per account and channel at a time.** The spend data is per channel, not
  per campaign, so two overlapping campaigns on Facebook would both claim the same spend.
- **Status changes**: draft -> planned -> active -> paused <-> active -> completed;
  draft, planned or paused -> cancelled. Completed and cancelled are final.
- **Editing**: before launch (draft, planned) every field but the account can change. Once a
  campaign is live (active, paused) only the budget, end date, owner, name and note can, because
  links carrying its UTM value are already out and its start date has passed. A live budget
  cannot be cut below what has already been spent, and the end date cannot move before the last
  day with spend. Completed and cancelled campaigns are read-only. Every changed field, and every
  status change, is written to a change log with who, when, old value, new value and reason, so
  "why did the March budget change?" has an answer. Example (`tests/test_plan.py`): an active
  campaign that has spent 5 x 100 = 500 refuses a budget of 499.99 and an end date before its
  last spend day, and accepts 500.
- **Demo plan**: one campaign per channel per calendar month. Budget = average daily spend in
  the 28 days before the month x days in the month, rounded to 100 (10 below 1,000). Labelled
  "illustrative" because no real plan was published with the data.

## 6. UTM links

UTM parameters tell web analytics where a visit came from. The builder:

- fills `utm_source` and `utm_medium` from the campaign's channel (Facebook -> facebook /
  paid_social, Google search -> google / cpc, ...);
- requires `utm_campaign` to be one of the account's planned campaigns;
- enforces naming rules: lowercase, no spaces, only a-z 0-9 `_ - .`, and a medium from a fixed list
  ("Spring" and "spring" would otherwise appear as two campaigns in reports);
- keeps the page's own query parameters and the `#fragment` (placed last, where browsers expect it),
  and replaces any old `utm_` values with a warning.

The checker reads an existing link and lists problems, such as capital letters in parameter
names, a parameter used twice, or UTM values placed after the `#`, where analytics tools do not read them.

## 7. The weekly report

For one ISO week and a comparison period, per channel: spend, change, weekly budget, % of budget,
impressions, clicks, CTR and its change, CPC, CPM, and conversion rate, CPA and ROAS (or "not
computable: reason"). Then the blended figures, and one sentence per finding, for example:

- "Total paid spend was 840.00 USD, up 20.0% from 700.00 USD the week before."
- "tiktok spent 120% of its weekly budget (840.00 USD against 700.00 USD)."
- If a channel has missing days, the report says so and does not compare it with budget,
  because missing data would look like under-spend, and it warns that the blended figures look
  better than they are.

**Two comparisons** (selector on the page, `compare=` in the API):

- **The week before**: quick, and what most weekly meetings use. Its weakness: one unusual week
  (a sale, a holiday, a missing export) makes the following week's change look large too.
- **The average of the 4 weeks before**: totals (spend, purchases, revenue) are divided by the
  number of those weeks that have data; ratios (CTR, CPA, ROAS) are ratios of the 4-week sums,
  never an average of 4 weekly ratios. Steadier, so a 20% move means more, but slower to show a
  real turn. Use it when weekly numbers are noisy or a holiday sits in the week before.

Worked example (`tests/test_report.py`): spend of 560, 630, 700 and 770 in the four weeks before,
840 this week. Against the week before: 840 / 770 - 1 = **+9.1%**. Against the 4-week average:
(560 + 630 + 700 + 770) / 4 = 665, and 840 / 665 - 1 = **+26.3%**. Revenue is 2,100 every week, so
blended ROAS over the 4 weeks is 8,400 / 2,660 = 3.16, against 2,100 / 840 = 2.50 now: **-20.8%**.
Spend has been climbing for a month, which the week-on-week figure hides. If only one of the four
weeks has data, the average is that one week and the row says "comparison has data for 7 of 28 days".

The CSV, the .xlsx and the printable page (`/report/print`, `desk/report_html.py`) contain the
same numbers as the page. The printable page shows each campaign's pace with the band it was
judged against, for example "120.0% (+-21.0%)" on day 7 of a 31-day campaign under the tapered band
(10 x sqrt(31 / 7) = 21.0). Text that starts with `=`, `+`, `-` or
`@` gets a leading `'` so a spreadsheet does not run it as a formula (a campaign named
`=HYPERLINK(...)` stays plain text).

## 8. Questions you may be asked

- *Why not show channel ROAS?* The source only records purchases for the whole brand. Splitting
  them by spend share would be a guess dressed up as a number; the tool shows blended ROAS and says why.
- *Why ratio of sums?* It weights each day by its volume. Averaging daily ratios lets a day with
  50 impressions count as much as a day with 1 million.
- *What stops double counting?* The key (account, date, channel) is unique in the database, and
  the importer compares values before loading.
- *Why not just widen the band?* Because it also hides real overspends. The back-test shows both
  sides: the tapered band removes 16 to 21 points of false alarms early in the month and catches
  11 to 20 points fewer real 20% misses.
- *Why not always use the weekday method?* It needs 8 weeks of history, it is harder to check
  by hand, and on this data it made no real difference. The back-test table shows per channel
  whether it would.
- *Why not always use last year?* It needs a full year of history, and it copies last year's
  one-off days. On this data it hurt outside November-December, and inside them it helped
  in one peak and not in the other. The seasonal method uses it only in those two months; it is
  offered, not the default, because the held-out 2022 peak did not confirm the 2023 gain.
- *What would change with real attribution?* If an export has per-channel `conversions` and
  `conversion_value` columns, the same code shows channel conversion rate, CPA and ROAS.

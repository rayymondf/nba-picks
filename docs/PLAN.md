# Plan and work log

A personal app that rates NBA bets and parlays for sportsbooks in Ontario. It must be cheap, light
and honest. Raymond uses it on a Windows PC, in `D:\sports-betting`. Other users are optional and
come last.

This page holds the whole project: where it stands, what Raymond asked for, what needs work, open problems,
and a log of every change. **What gets done today is in `TODAY.md`.** The numbers behind each decision are
in `EXPERIMENTS.md`, and every version of the code is in Git (`git log`). Times are Toronto time.

Last updated: Tuesday, December 29, 2026, 4:12 AM.

## Plan mode: nothing is built without Raymond's yes

Raymond on December 29 at 3:57 AM: "right now everything should be in plan mode". Until he approves the plan below, nobody changes code, rules,
settings or the installed app. Reading, tests on past data and these documents are fine. The app's own work, such as prices, results and its nightly training, goes on.

This was broken once. When he wrote "build on top of it" about the sidebar, Claude took that as a go-ahead and started to code. He had only described
the plan. **A wish, an idea or "yes, that makes sense" about one part is not approval.** Approval is his clear yes to start building.

## Where we are

Version 2.42 runs on the PC since 1:49 AM on December 29. Model 9, rules 11.

| Part | State |
| --- | --- |
| Data | Works. Prices match the Ontario apps of FanDuel, DraftKings, theScore Bet and BET99. The other five are not compared |
| Our forecast | Beats simple averages by 3% to 6%. When it says 55%, it happens about 55% of the time. It does not beat the sportsbooks |
| Our picks | Chosen by other sportsbooks and exchanges (80%) and our forecast (20%). Points, rebounds and assists only, in the last 6 hours before a game |
| **Do the picks make money?** | **Not proven.** Two real nights: 329 picks, 178 won where 191 were expected, +$55 at $10 each. December 27 was still picked with the old rules. Rules 11 have one night: 39 of 79 won, -$46 |
| Both sides | Followed on real nights since December 29, with its own profit. No night is settled yet. Every pair so far needs BET99 |
| Screens | Today, Games, My bet and Results. Model stands under Settings |
| Running it | Prices, results, training and records run by themselves while the black window is open |
| Others using it | Not started, and optional |

On 191 past games rules 9 returned about +4% ± 1.2 on 9,000 bets, before our own 20% is added. That is promising but fragile: +1.0% in the
first half of those games and +6.6% in the second. On the ten games that no rule had seen, rules 10 lost 5.0% ± 6.3 and rules 9 lost 0.5% ± 5.2.
On all 40 unseen games through January 1, replayed, rules 11 stand at +1.6% ± 3.9 and rules 9 at +3.8% ± 2.3.
In three sports together, on games no rule had seen, the same way of picking about broke even: -0.8% ± 2.4.

## What Raymond asked for, waiting for his yes

All from the night of December 29. Nothing in this section is in the app. The same plan with more explanation is the Claude document
"NBA picks: plan for December 29".

| Time | His words | What it means for the app |
| --- | --- | --- |
| 3:24 AM | "at every moment, i wish for the app to recommend me the best available picks at the exact moment im looking at the app" | Best right now, also for Both sides |
| 3:38 AM | "1 to 2 minutes old is fine" | A look every minute while the app is open is enough. No purchase |
| 3:38 AM | "ensure that all the analytics shown transparently reflects the reasoning for the apps score" and nothing held back | More analytics |
| 3:38 AM | "i cant search stephen curry", "a more indepth analysis on the whole parley", "a summarized score and reasoning for it", "revamp the current mybet section" | A new My bet. He likes how the layout looks now, but it can be better |
| 3:53 AM | "I like the current analytics sidebar, please dont change it, i want u to build on top of it" | The sidebar keeps its look and order. New parts only below it |
| 3:56 AM | "can we try to accelerate the growth of out algorithm?", with real, measurable improvements | Improving the algorithm |

**Still to decide by him:** does the score of a parlay stand beside the legs, always in view and as a bar at the bottom on a phone (recommended), or on top as today?

**Order:** My bet and the search, then analytics, then Best right now. Each is installed on its own, after all tests and a click through every screen
on a computer and a phone size. The tests of the algorithm run next to it.

### 1. My bet

1. The search finds every player, also without accents. If he cannot be bet on, it says why and when he plays next. Stephen Curry was missing
   because the Warriors do not play on December 29. Their next game is on December 30.
2. One summary for the whole bet: score and grade, chance to win, the price it should pay, the price it does pay, and the average return.
3. The reasons in plain words, such as "Not a pick. It pays 5.40 and should pay 5.95. The second leg costs the most."
4. Every leg in one row: chance, price, and what the parlay would return without it. The strongest and the weakest are marked.
5. Legs that affect each other are named, with the effect on the chance.
6. Ways to make it better: drop a leg, take another line, or another sportsbook. Each shows the new score first.
7. The same analytics under every leg as on Today.

One limit stays. Sportsbooks set their own price for legs from one game, and the feed does not have it. He types that price. Until then the chance and the
fair price show, but no score.

### 2. Analytics: added below the sidebar, open with a tap

For every bet on Today and My bet, whether it is a pick or not. A part without data says so.

| Part | Now | Added |
| --- | --- | --- |
| How the score was made | Only for picks | For every bet: other sources, our forecast, our chance, price, return, score |
| The rules | Only the failed ones | Every rule with a tick or a cross, and the number of this bet |
| What each source thinks | A chart | How much each one counts |
| The price | Its age | How it moved since we first saw it |
| Who is out | How many minutes and shots are free | The names on both teams, the injury, and since when |
| His night | The expected number | Expected minutes, and how far he usually lands from the forecast |
| This opponent | One factor | His past games against them, and what they allow to players like him |
| Our record | On Results | How this kind of bet did on real nights, with the number of bets |

### 3. Best right now, for Our picks and Both sides

1. While the app is open on a screen, it looks at prices and injuries every minute, day and night. When the page is closed, it goes back to
   today's pace. A look takes about 12 seconds, up to about a minute when the PC is busy.
2. The list updates by itself and says what changed on each bet: new, pays more, pays less, or news. A pick that drops out stays visible with the reason.
3. The 6-hour limit goes. Early picks show as soon as the next day's prices are there, right after the last game, and are confirmed or dropped in the last 6 hours.
4. An early bet gets a lower score: on past games a promise at 1 AM was worth about 40% of one near the game, in the morning about 75%.
5. If nothing is a pick, the closest bets show, clearly marked as not a pick, with what is missing.
6. Both sides works the same way, with an honest note when no pair makes money.
7. Early and confirmed picks are counted apart in Results, so the record of the three days stays clean.

A look costs 2 of the 5,000 requests a day, so every minute for 24 hours is about 2,900. PropLine Hobby is enough. Raymond turned down PropLine Pro. The
early lists made +1.0% ± 2.3 at 1 AM and +2.3% ± 2.3 in the morning on past games, so early picks are less certain, and the app must say that.

### 4. Improving the algorithm

More training hardly helps: a night more is 0.05% ± 0.03 fewer mistakes. What moved the results is how bets are chosen: sportsbooks only -1.5% ± 0.9,
exchanges first +2.4% ± 1.0 on 5,877 past bets.

| Idea | Seen so far | To test |
| --- | --- | --- |
| Rebounds first | Past games +7.6% ± 2.1, points +1.6% ± 1.8, assists -0.3% ± 2.7. Live: 19 of 29 won on December 28 | Rebounds above the other two, or a stricter limit for those |
| Lower our chances a little | 191 wins expected in two days, 178 came. On past games, bets promising 9% or more near the game returned +5.5% ± 5.4 | How much, set on past games |
| Both sides | +1.9% ± 0.3 on 1,107 past pairs with BET99, +0.7% ± 1.1 on 169 without it | Real nights. The quickest to prove, because it does not depend on who wins |

**Corrected at 4:12 AM: betting quickly after injury news is no longer on this list.** Claude had put it first, with +20.5% ± 9.5 on 113 past bets. A second test
on December 28, timed by the prices themselves, had already found -2.8% ± 10.3 on 65 bets and called the first number luck. Fast news still matters, to drop picks that are no longer good.

**The exact rules on trial, fixed January 1, 2027, 10:50 PM, before looking at any game after December 28.** Chosen on 191 past games, seen once on 10 newer ones.
Everything else stays as in rules 11. Nothing in the app changes.

| Name | Rule | 191 past games, return minus today's | 10 newer games, the same |
| --- | --- | --- | --- |
| Today's | 4% for all three stats | +8.5% ± 1.8 itself | -5.0% ± 6.3 itself |
| Rebounds first | Rebounds 4%, points 6%, assists 8% | +2.4 ± 1.1 | +3.3 ± 3.8 |
| Lower chances | Our chance minus 1.5 points, then 4% | +2.8 ± 1.7 | -3.8 ± 9.6 |

The rules of today were made on those 191 games, so +8.5% is too good to expect. Only the new games count as proof.

**Result, 24 new games, December 29 to 31: both ideas failed and are dropped.** Rebounds first -0.2 ± 3.3 and lower chances -5.6 ± 4.5 compared with today's rules, on all 34 new games.
Today's rules made +5.7% ± 4.0 there, and +1.6% ± 3.9 after the next night. Both sides made +2.1% ± 0.4 on 137 pairs and is the only one of the three that is left. See "The three nights the app missed" in `EXPERIMENTS.md`.

**How we measure.** Each idea is tested on past games. Its exact rule is written here before the next game starts. Every night all versions and today's rules are scored
on the same new games, and one table each morning shows bets, return, margin and the difference. The picks do not change before the review. There are only
4 to 9 new games a night, so proving a return of 3% takes about 6 to 8 weeks.

### The draft that was started too early

Parts of steps 1 and 2 were coded before Claude stopped: the rules with ticks, price history, injuries by name, and the wider search. It is unfinished, not tested and
not on the PC or GitHub. It is a Git branch called `draft-sidebar` in Claude's cloud copy, also saved in the project's files as `draft-sidebar.bundle`. After approval it can be used or written again.

## The review on Thursday, December 31

In the morning we look at the results together and decide how to go on. Until then there are no new rules for the picks.

**The questions and the rule for each answer were fixed on December 29, before the results.** Three nights cannot prove a profit. So each question has its answer rule now, and numbers from past games count along.

| Question | The rule | What happens then |
| --- | --- | --- |
| Rules 11 or back to rules 9? | Return of rules 10/11 minus rules 9 on the 191 past games and all new nights together. So far +0.9 ± 2.0 | Below zero: back to rules 9. Otherwise 11 stays |
| May combined stats, such as points + rebounds, become picks? | Three live nights together. Past prices said +7.8% ± 2.3, the first night -9.8% ± 16.7 on 142 bets | Only if past and live together are above zero by two margins, and live alone is not below zero by one. Otherwise they are followed on |
| Add a guard against chances more than 3 points above what the others ask? None of today's picks has one | How often such bets, which are followed, really won on the live nights | Added if they again win at least 5 points less often than we said. Otherwise followed on |
| Which picks stand first? | Return of the picks by score, past and live | No change unless one order wins on both |
| Pick 6 to 12 hours before a game too? | The past games together with any new ones, exchanges at 80%. So far +1.7% ± 1.6 | Only if it is above zero by two margins and not below zero on games no rule has seen |
| Should rebounds stand before points and assists? | Past games +7.6%, +1.6% and -0.3%, together with the live nights | Only if rebounds are ahead by two margins on both, else followed on |
| Is the app too sure of its picks? | Wins expected against wins, all live picks. After two days 191 and 178 of 329 | Chances are lowered if the gap is above two margins, tested on past games first |
| Both sides: the smallest profit shown at first | Pairs under 2% on real nights, next to the +0.8% and +1.7% of the past test | Start the slider at 2% if they earn less than 1% again |
| Both sides: which bet first | Average of both orders on the saved pairs | Change only if the other order is better by two margins |
| Go on, change direction, or stop? | All nights: the picks against the last price, and the profit of both kinds | Raymond decides, with the numbers side by side. Three nights are not a reason to bet more |

**How we judge a prototype:** first against the last price, where it must beat the one in use by three margins. Then
live, side by side. Three nights are too few to prove a profit.

**Where the review stands, January 1, 2027.** The app saved none of the three nights, because the PC was off. The replay of their real prices answers part of it:

| Question | Answer by the rule above |
| --- | --- |
| Rules 11 or 9? | 11 stays for now, by a hair: +0.4 ± 1.6 on 231 games, after January 1. Below zero means back to 9 |
| Combined stats as picks? | No: -5.3% ± 3.8 on the new games |
| Rebounds first? | No: on the new games rebounds were not ahead of points and assists |
| Is the app too sure? | Perhaps: 490 won, 519 expected on 40 games, 1.6 margins. The rule asks for two, and lowering all chances made it worse. Followed on |
| Both sides | Goes on: +2.2% ± 0.2 on 225 new pairs, nearly all with BET99 |
| Everything that needs live nights | Open, until the app has run on three real nights |

## What needs work

Most important first. Jobs move from here to `TODAY.md`.

| Job | Why |
| --- | --- |
| **Which picks should stand first?** | Our score puts high returns on top. On 191 old and 34 new games no order of the list won on both, so nothing changes yet. It needs more nights |
| **Prices of five sportsbooks against their Ontario apps** | BetMGM, BetRivers, Hard Rock, Bally and TonyBet. Hard Rock's lines are real in the feed (395 of 398 at 6:30 PM), but nobody has compared the prices with the Ontario app. Needs Raymond |
| **Both sides at two sportsbooks, for real** | +2% to +3% a pair on past prices with BET99, about nothing without it. Since 2.42 every pair is followed on real nights. To decide with those: the smallest profit worth taking, and which bet comes first. Unknown: how much each app accepts |
| **Look at one pair in the real apps** | Every pair of December 29 has BET99 on one side, so Both sides depends on BET99's prices in the feed. On December 28, 12 of them matched its Ontario page. More looks are needed, with the highest stake it accepts. Needs Raymond |
| Other ways to a higher return at a lower risk | Raymond's goal since December 28. Tested so far: both sides, price boosts and bonus bets are in the app. Lines apart, combinations and live pairs are left out. A new idea is needed before more work here |
| Rebounds go over less often than the last prices say | 2.3 points ± 1.0, and 4.2 ± 1.8 on 34 new games, but only 0.9 ± 1.0 on all 191 older ones. If it holds on live nights, it is a mistake of the sportsbooks that we can use |
| Threes and steals | On past prices +2.8% ± 2.1 and +4.8% ± 3.2 in the last 6 hours. Better than blind bets, but not a proven profit. On 40 new games +1.0% ± 4.3 and -2.3% ± 4.8, so no reason to pick them. Tested again once there are twice as many games |
| When to bet | On past prices, bets 9 hours or more ahead beat the last price by more. Profit does not show it. The app counts picks made before and after the fives are known apart |

## Being tested

| What | Since | Decided when |
| --- | --- | --- |
| The new way to pick against the old way, on the same nights | Dec 28 | First look on December 31 |
| Every pass rule, on live results | Dec 28 | Results counts the bets that each rule alone held back |
| Rules 10 and 11 against rules 9, on the same nights. Rules 11 are rules 10 without leftover prices | Dec 28 | +0.4 ± 1.6 on 231 games. Below zero means back to rules 9, with Raymond's yes |
| Exchanges with most of the say, against a plain average | Dec 28 | 2.7 ± 3.3 better on 40 unseen games, so not proven there. Counted on after every night |
| Do the picks beat the closing price? | Dec 27 | First look on December 31. Proof needs about 300 players on 14 nights, which the app counts by itself |
| How much of our disagreement with sportsbooks is right, for each stat | Dec 27 | Learned a little every night |
| Threes: 9 of 28 won on the first night | Dec 27 | After 100 threes picks |
| Potential assists as a factor for assists | Dec 27 | Second test: +0.061% ± 0.038, not proven. Again at the end of January, with one more stretch of games |
| Winners and spreads from adding up the players | Dec 27 | Promising at +0.25% ± 0.10, to be tested again |

## Later, if it proves useful

**The algorithm**

1. **Test threes, combined stats, steals, blocks and moved lines against real prices**, once the app has
   saved a few weeks of them.
2. **Quarters and halves**, only if the free feed gets prices for them.

**The app**

1. **Parlays in the diary** of placed bets, which holds single bets since version 2.35.
2. **Check BetRivers prices** against the real app, 15 bets (`price-sheet`, then
   `price-score`). A book passes with 90% on the same line and an average payout gap under 1%.
3. **Use by others**, see the end of this page.

Ideas that were tested and left out are in `EXPERIMENTS.md`, so nobody tests them twice.

## Open problems

| Problem | What it means |
| --- | --- |
| The app missed every night from December 29 on | The PC was off or asleep since 4:21 AM. Seen again at 10:40 PM on January 1, with the app closed. It must run in the evening to save picks |
| No proof that the picks make money | Rules 11 have one finished night, 39 of 79 won. On 40 replayed games no rule had seen: +1.6% ± 3.9. They were made on the same past games on which they look good, and broke even on other sports |
| Most picks are unders, 99 of 134 on December 28, every sportsbook counted | Normal for these rules: on past games 70% were unders, and both sides returned about the same. It hardly adds risk: picks on different players do not move together. With about 20 players a night still swings by about 20% of the money staked |
| Nobody knows if the top of the list is better than the rest | On past basketball games, picks that promise 10% or more were worse than we said, in football they were not. Looked at on December 31, with the new nights |
| A chance more than 3 points above what others ask is too high | Such bets won 16 points less often than we said, on 900 past bets. None is a pick now. A rule for it waits for December 31 |
| A wrong price counts in the record of December 27 | LaMelo Ball over 0.5 steals at +7500, one of 250 picks, made with the old rules. It stays, because nothing is changed afterwards |
| Prices of five sportsbooks are not compared with Ontario | BetMGM, BetRivers, Hard Rock Bet, Bally Bet and TonyBet. FanDuel, DraftKings, theScore Bet and BET99 are |
| Once in many crawls, something covered "Games" in the phone menu | It did not come back, and the cause is unknown |
| Before about 1 PM the app shows no picks | Not a fault. Picks start 6 hours before a game. Raymond wants to see the best bets at every moment, see "Best right now" |
| The analytics leave things out | How the score was made shows only for picks, only failed rules are listed, injured players have no names, and the price has no history. Planned above |
| My bet does not find every player | Only players of the shown games are found, and names with accents need the accent. Planned above |
| Two small faults on Results, found by the checking thread at 5:02 AM on December 29 | Both sides says "gone and gone" when both prices of a pair vanished. On a tablet, the calendar of a whole year can open scrolled to the right, which cuts the names of the days (likely `calendar.js`, line 158). For the next approved change |
| Live scores can be up to 2 minutes old | Live predictions are not picks |
| bet365 is not in our feed | PropLine has it from $39 a month. Until then its prices are typed by hand |
| The files on who guarded whom are for personal use only | `MATCHUPS=false` before anyone else uses the app |

## If something is interrupted

- **The PC is switched off or the black window is closed:** nothing is damaged. Files are saved whole or not at
  all. At the next start the app gets what it missed, grades open bets and goes on. A training that was cut off
  continues if it is still night. Prices, live scores and picks of the hours in between are missed.
- **To stop the app:** close the black window, at any moment.
- **Claude Desktop is closed:** Claude stops working on the app. The app itself keeps running.
- **An update is cut off:** the app keeps running the version it has.

## Work log

Newest first.

### Saturday, January 2, 2027

| Time | Kind | What |
| --- | --- | --- |
| 8:55 AM | Test | Threes, steals and blocks on the 40 unseen games: +1.0% ± 4.3, -2.3% ± 4.8 and -7.2% ± 6.2. They stay out of the picks |
| 7:50 AM | Test | January 1 replayed: 68 of 160 won, -18.2% ± 5.4. All 40 unseen games now +1.6% ± 3.9, so the good result of the evening before did not last. Rules 11 and 9 are level. Both sides +2.2% ± 0.2 on 225 pairs |

### Friday, January 1, 2027

| Time | Kind | What |
| --- | --- | --- |
| 11:45 PM | Test | On the 34 unseen games: exchanges with 80% of the say beat a plain average by 6.4 ± 3.2. No order of the list won on both old and new games, so it stays |
| 11:00 PM | Result | The review as far as it can go without live nights, see "The review". Nothing in the app changed |
| 10:55 PM | Test | The 24 games of the three missed nights replayed with real past prices: today's rules +10.1% ± 4.3, and +5.7% ± 4.0 on all 34 unseen games. Rebounds first and lower chances failed and are dropped. Both sides +2.1% ± 0.4 on 137 pairs |
| 10:50 PM | Plan | The exact rules of both ideas written down before looking at the new games |
| 10:41 PM | Problem | The PC is reachable again after three days. The app is closed since 4:21 AM on December 29, so no picks were saved on any night since. Raymond was asked to start it |

### Tuesday, December 29, 2026

| Time | Kind | What |
| --- | --- | --- |
| 4:12 AM | Documents | Asked by Raymond: all documents compared with the app and corrected. This page now has his wishes in his own words, the whole plan, and the rule that nothing is built without his yes. What `MODEL.md`, `README.md` and `ARCHITECTURE.md` say about the app was checked too |
| 4:12 AM | **Correction** | The plan called fast bets after injury news the best idea for the algorithm. Our own second test of December 28 had already turned it down. It is off the list |
| 3:59 AM | Mistake | Claude had started to code the sidebar and the search without approval. Stopped and set aside. Nothing in the app changed |
| 3:58 AM | Plan, waits for Raymond | **The whole plan in one:** additions below the sidebar, My bet with one score for a parlay, Best right now, and four ideas to improve the algorithm faster: react to news in minutes (taken off the list later), rebounds first, slightly lower chances, Both sides. Each is tested on past games, its rule is written down before the next game, and it is scored every night on the same games as today's rules. Raymond asked for plan mode for everything, so building has stopped. A started draft waits on the branch `draft-sidebar` in the working copy |
| 3:54 AM | Decided by Raymond | **The analytics sidebar stays as it is. New parts are only added to it.** The layout of My bet still waits for his choice |
| 3:54 AM | Answered | Do the improvements help? On past games the way of choosing does (sportsbooks only -1.5% ± 0.9, exchanges first +2.4% ± 1.0), training a day longer hardly (0.05% ± 0.03). On ten unseen games nothing is shown yet. A 3% return needs about 6 to 8 weeks of real nights to prove. The morning report shows these numbers side by side |
| 3:50 AM | Checked | Why the picks of December 28 lost $46: mostly luck, no fault found. Two questions added to the review: rebounds first, and whether the app is too sure |
| 3:40 AM | Plan, waits for Raymond | **My bet, analytics and Best right now** as one plan. My bet: one score for a parlay with its reasons, the fair price, the strongest and weakest leg, links between legs, and what removing a leg changes. Search: every player, with the reason and his next game if he cannot be bet on (Stephen Curry was not found, because the Warriors do not play on December 29). Analytics for every bet, not only picks: how the score was made, every rule passed or failed, who is injured, how the price moved, expected minutes, what the exchanges count for, and the record of this kind of bet. Best right now as in the row below, with the closest bets marked as not a pick. A look every minute is about 2,900 of 5,000 requests a day, so the key we have is enough |
| 3:26 AM | Plan, waits for Raymond | **Best right now**, his wish: at every moment the best bets of that moment, for our picks and Both sides. One ranked list day and night, a lower score further from the game instead of the 6-hour wall, a look about every minute while the app is open, what changed on each bet, early and confirmed picks counted apart. It replaces the plan below |
| 3:17 AM | Plan, waits for Raymond | **Early picks that keep updating**, his idea: shown right after the last game, checked at every price update, confirmed or dropped in the last 6 hours, and counted apart. He turned down PropLine Pro: we go on with Hobby and replay every new night |
| 3:09 AM | Checked | "0 picks" at 3 AM is right: 65 bets would pass without the 6-hour rule. All were worked out again and match. The 6-hour rule: a day ahead there is nothing, 6 to 12 hours is undecided. In `EXPERIMENTS.md`, "Is 0 picks at night right?" |
| 2:41 AM | Live look | Both sides in its first hour: 102 pairs at all nine sportsbooks, 101 still paid 10 minutes later. All need BET99, so its prices must be checked in the real app. In `EXPERIMENTS.md` |
| 2:04 AM | Clearer | Four of the explained documents now match version 2.42. The one on the current state was still from version 2.2 and is rewritten. The Model page said prices come once an hour at night, now every 10 minutes |
| 2:03 AM | Plan | The questions of Thursday's review and the rule for each answer are written down before the results are known |
| 2:03 AM | Checked, repaired | The checking thread rebuilt the new parts of 2.42 on its own: all numbers right. Two text faults repaired: cancelled pairs counted as finished in one line, and a double full stop. All 34 pairs of 1:49 AM still paid at 2:00 AM |
| 1:54 AM | Tested | **Which size of pair is worth taking:** on 202 past games, pairs of 4% and more kept the most (+5% to +10%), and those under 1.5% almost nothing (+0.8% ± 0.4). In `EXPERIMENTS.md`, and said on the page |
| 1:49 AM | **New, 2.42** | Raymond approved all six steps and asked that Both sides is followed on real games, with its own profit. Prices come every 10 minutes at night, Both sides also covers the next day, takes "20+" overs with BET99 and has bonus bets, and a bet on a game shows what each source thinks. Every pair is saved, looked at again about 5 minutes later and settled. Results shows the profit of the picks and of Both sides apart |
| 1:26 AM | Checked | "20+" bets as the over side, by a second program: +2.4% locked in with BET99, about break-even at the other three. In `EXPERIMENTS.md` |
| 1:15 AM | **Results** | December 28: 39 of 79 picks won, 43 expected, -$46 at $10 each. Our forecast had 474 of 808 right. Combined stats lost 9.8% ± 16.7 on their first night. Nothing changed after one night. In `EXPERIMENTS.md` |
| 1:10 AM | Plan | **Both sides and the bet details**, asked by Raymond with a plan first. Pairs did exist but the page hid them at night. Six steps wait for his answer, see `TODAY.md`, rows 20 to 25. Nothing is built before it |

### Monday, December 28, 2026

| Time | Kind | What |
| --- | --- | --- |
| 11:32 PM | New, 2.41 | Raymond approved the plan. **My bet in matching pairs**, apps without the line in one row, one "?" for all chances, Today says when the first picks come, and the chart names apps that sell the same bet without counting. Players with exactly 15 games are no longer refused |
| 11:32 PM | Tested | **Every kind of bet with the rules of today.** Combined stats made +7.8% ± 2.3 on 6,524 past bets and passed an independent check. They stay out of the picks until they do well on new nights. First question of the review |
| 11:05 PM | Plan | Raymond asked for every kind of bet to be tested, a balanced My bet page and clearer chances, with a plan first. The plan is in `TODAY.md`, rows 17ak to 17an. Nothing is built before the answer |
| 10:35 PM | New, 2.40 | Asked by Raymond: a "?" beside "Only our picks" lists every rule. A bet we rate but do not pick, such as threes, now says how that kind did in our own test, so nobody thinks we did not look at it |
| 8:08 PM | Repaired | Three faults on screens, found by the checking thread. On a phone, live scores stood against the team names. With more than 60 picks at one sportsbook, the parlays gave an error. In the new chart, a label could stick out of its card. The crawler now looks for the first and the third too |
| 6:43 PM | Tested | **What makes a night risky:** the number of players, not the lean to unders. **Is a high promised return too good to be true?** In basketball it seemed so, in hockey and football together not. Nothing changed |
| 6:34 PM | Clearer | The four Claude documents, MODEL and ARCHITECTURE now use the words and numbers of version 2.39 |
| 6:32 PM | Checked | Hard Rock's extra lines, last look before the games: it still priced 395 of 398 of the lines we read |
| 5:43 PM | Tested | **Why most picks are unders:** 70% were on past games too, and they did as well as overs. Sportsbooks charge a little more for overs. Nothing changed |
| 5:40 PM | New, 2.39 | **One explanation of a bet, charts first**, chosen by Raymond: the answer, a chart with what each source thinks, his games and other lines, our forecast, then the rest folded. The same on My bet. Several picks on one player share a card, the filters fold away, Results has two parts, and Model is under Settings. Polymarket no longer decides a chance alone, which changed 222 bets and no pick |
| 5:12 PM | **Review of the whole app** | Asked by Raymond, who found the explanation of a bet worse than before. He was right: 70% more words than this morning and the charts 590 pixels further down. All 27,880 bets of tonight were checked by program, every screen was read with real prices, and a draft was built, not installed. All six steps were finished in 2.39, except a rule about chances far above what others ask, which waits for the review |
| 4:56 PM | New, 2.38 | **Results has a calendar of days**, as approved by Raymond: picks, wins, losses, money and chances of each day, totals of any month or year, and the picks of the day you press. The charts stand in equal pairs. **My bet now explains a bet like Today does**: the ring, the four main numbers, where the chance comes from, how to find it in the app, and how to take the risk out. Raymond saw that these were missing |
| 4:40 PM | Changed, 2.37, **rules 11** | Raymond asked that every pick of today reflects the current algorithm. The 55 picks saved since 1:30 PM were partly made before the repair of the leftover prices. So the record starts again now, three hours before the first game, and all picks are saved anew. 20 picks were left at 4:41 PM. The earlier ones stay in the database, apart |
| 4:37 PM | Plan | Asked by Raymond: a new Results page with a calendar of days, like the one on GitHub, above "Every pick", and tidier charts. Plan sent for approval |
| 4:35 PM | **Fixed, clearer**, 2.36 | Raymond asked why a 93% bet was no pick. The 93% was wrong: it came from a leftover price at an exchange. Tested on 1.3 million past prices, such prices are now left out. The filters were tested too: the chance is honest, the return and the rules do sort bets. Every reason now has a short title and an explanation, the sources are named, a bet that is no pick is grey, and Both sides and Games are worded more simply |
| 4:15 PM | Build | Version 2.35: "Bets I placed", a diary of real bets with price and stake. The app settles them right after the game, adds up the money, and says when a bet can be covered at another sportsbook with a locked profit |
| 4:10 PM | Test | Covering a pick later, when the price has moved our way: 22% of the picks instead of 12% at a locked profit of 1%, and a smaller deepest fall (16 bets instead of 27). Most picks can never be covered. Not built yet |
| 3:59 PM | **Test, build** | Covering a pick with the other side at another sportsbook: a quarter of the picks could be covered at no cost. That keeps about half of the promised profit without the risk. Version 2.34 shows it in the details of a bet. Which of the two bets comes first hardly matters |
| 3:56 PM | Check | Can an accepted bet be taken back? No sportsbook gives that right. FanDuel's Ontario terms say no, theScore Bet decides case by case, and cash out is never guaranteed. A review says BET99 may cancel an accepted bet before the game without a reason, and FanDuel can settle a clear mistake at the corrected price. So "Both sides" keeps the risk of holding one bet alone |
| 3:58 PM | Build | Version 2.33, from questions of Raymond: "Both sides" now shows, for each bet placed first, the lowest price of the other one that still ends without a loss. Clearer texts on the rules, on the age of a price and on bets that are not proven |
| 3:51 PM | **Test** | Raymond asked if passing every rule makes a difference. On 191 past games: +7.0% ± 2.1 for bets that pass, -3.6% ± 0.2 for all bets. Nearly all of it comes from the 4% return. The 15 minutes and the rest are caution without proof. Too good to trust as profit: the unseen games gave -0.8% ± 2.4. No rule changed, and the app now says this at "Passes every rule" |
| 3:41 PM | Check | BET99's Ontario page, opened once because Raymond asked: it does have unders, in a list called "(O/U)", and 12 of 12 prices matched our feed. The best pair of the moment shrank from +5.7% to +0.7% within six minutes |
| 3:42 PM | **Test** | Profit boosts on 28 past nights: a 30% boost at one of Raymond's three sportsbooks and the other side at another locked in about +6% on the best pair of a normal night, +4% to +5% on the fifth. Checked independently. Built into the page "Both sides" (version 2.32). Open pages now refresh themselves after an update |
| 3:35 PM | **Build** | Version 2.31: a page "Both sides" beside the picks, marked as a test, and clearer numbers. A bet we advise against no longer shows a score, and the page says which chance is ours and which is everyone's together. A second reader found six faults before the install, the main one that pairs from old prices stayed up at night. All repaired |
| 3:18 PM | **Test** | Both sides of a bet at two sportsbooks, without any forecast: about +2% a pair at eight sportsbooks after an independent check, not proven at Raymond's three. BET99's overs in his app match the feed. No under was on those pages |
| 3:00 PM | Test | Learning from hockey and football which good prices are traps: no gain, dropped |
| 2:42 PM | Check | Hard Rock's extra lines are real: it still priced 390 of the 391 we read, in three games. One more look before the games |
| 1:41 PM | Check | The first picks came at 1:30 PM as planned: 6 for Pelicans at Raptors, with chances of 45% to 62% and returns of 4% to 12%. No errors, 3,103 requests left |
| 11:41 AM | Test | Bets that became good because the sportsbook raised its own price, asked again in hockey and football: 3.0 points ± 3.6 worse. Same direction as in basketball, not enough for a rule |
| 11:17 AM | Build | Version 2.30, from the check of 10:55 AM. The message about new picks now looks at the latest 10 of each sportsbook, because one sportsbook could push out all others. A long "?" text no longer covers its own button. The chance slider ends at 65% while only picks are shown, since no pick is above 70% |
| 10:44 AM | **Test** | The hockey test again on 71 football games: +5.8% ± 3.9 on 1,526 bets, most of it from five games. All unseen games together, three sports: rules 10 -0.8% ± 2.4, rules 9 +0.5% ± 1.5. Better than blind bets, but no proven profit |
| 9:49 AM | **Test** | Our way of picking on 204 hockey games nobody had looked at. The exchanges are closest to the truth there too (3.2 ± 0.5 thousandths). But the picks lost: -5.0% ± 3.2 on 937 bets. No rule changes, but a warning about the +4% in basketball |
| 8:42 AM | Test | News again, timed by the prices themselves: 20 cases, no profit. Dropped. And how to choose between rules 9 and 10 is now fixed before tonight's games |
| 9:06 AM | Check | Version 2.29 works in the real app. The nightly exam and all past prices are now kept in the project files, and gave exactly the same numbers from there |
| 9:03 AM | Test | How long good prices last: half are gone after 20 minutes. Now said in the app. Also looked at Curry, whom the feed leaves out of tonight's five: the app holds those bets, as it should |
| 8:56 AM | Build | Version 2.29: every pick shows when it was found, and the app can show a message when there is a new one (off until it is turned on in Settings) |
| 8:55 AM | Research | Went through all ideas for our own forecast. None with evidence behind it is left untested. What helps now is new games, and being quick |
| 8:50 AM | **Check** | The last price as a judge of bets: right on average (0.99 ± 0.11), but an independent check found it cannot choose between rules 9 and 10. Results alone decide on December 31, as fixed before. A small model on top gained too little and was dropped |
| 8:41 AM | Test | Combined bets judged by the exchanges' single prices: +2.3% ± 1.2 against +0.5% ± 1.1, and better on 29 games kept apart. Not proven, so followed every night, not picked. The nightly exam now gives exactly the same numbers each time it runs |
| 8:36 AM | Test | Winners, spreads, totals and team totals against ten exchanges on 197 games: 82 good prices in all. Too few, so they stay out of the picks |
| 8:29 AM | **Exam** | Rules 10 on six games of December 27 that were in no test: 196 bets, -2.4% ± 7.9. Rules 9 on the same games: 359 bets, +5.2% ± 5.5. Too few games to decide, but no support for the new rules |
| 8:27 AM | **Correction** | An independent check of rules 10: reasonable, but asking for 4% gains about 2 to 4 points, not 7. I had counted bets at their last look instead of their first. The 70% limit is the best proven part |
| 8:20 AM | Changed, 2.28, rules 10 | No picks above a 70% chance. When one sportsbook paid well for such a likely bet, it won 6 to 7 points less often than expected on past prices. Followed apart |
| 8:17 AM | Test | Is 4% also better on games that played no part in it? Yes for points, rebounds and assists in November: +8.6% ± 5.3 against +1.3% ± 3.8. No for threes, steals and blocks |
| 8:15 AM | Changed, 2.27, **rules 10** | A pick must promise 4% instead of 2%, and the score counts returns up to 10% instead of 6%. On past games the old score put picks in an order no better than chance. About half as many picks |
| 8:15 AM | Repaired, 2.27 | Players traded to Golden State, New Orleans, New York, San Antonio, Utah or Washington still counted for the old team, because the price feed writes those teams differently. Found by the checking thread |
| 8:15 AM | Faster, 2.27 | Results asks the database one question at a time. In the checking thread's test of a 12-game night: 0.3 seconds instead of 1.3 to 1.7 |
| 8:10 AM | Test | Bets that became good because the sportsbook raised its own price: +1.4% ± 2.1, the rest +6% ± 1.5. Only two margins apart, so no rule. An hour later about half of the profit is gone |
| 8:06 AM | Bug, fixed in 2.26 | The feed keeps sending extra lines that Hard Rock no longer offers. The app now skips them |
| 8:00 AM | **Correction** | An independent check turned down our +5.4%: 4 in 10 of the bets on Hard Rock's extra lines were on such dead lines. Corrected: about +4% ± 1.2, and it leans on the games after December 14 |
| 7:55 AM | Changed, 2.25 | Two prices that cannot belong together, mostly on exchanges, are no longer read. It made the past picks better: +4.0% instead of +2.9%, after the correction above |
| 7:52 AM | Test | The app's exact way of picking on every line of 191 past games: 11,376 bets, +5.4% ± 1.2. **Wrong, see 8:00 AM** |
| 7:41 AM | Repaired, 2.24 | A traded player counted for his old team until his first game for the new one was over. It happened in 14 games this season. Now the line-up list decides |
| 7:41 AM | Faster | All tests now take under a minute instead of ten. They were waiting for each other |
| 7:35 AM | Changed, 2.23, rules 9 | A bet is only picked within 6 hours of the game. Earlier picks did not pay on 191 past games, and not on December 27 either. The 122 picks saved this morning under rules 8 are kept, but no longer count in the record |
| 7:30 AM | Test | The exchanges on December 27, a night not used before: 203 bets, +10.4% ± 4.9, sportsbooks only +0.1% ± 5.0. Learned weights for every sportsbook: no gain |
| 7:24 AM | Test | Same-game parlays: 323 prices at four sportsbooks return -19% on average, the best -2.3%. Not used |
| 7:22 AM | Test | Three ways to read the exchanges better, from papers. None picked better. Two checks show that they know more about single players, and are not only lower for all |
| 7:20 AM | New, 2.23 | A switch on Today shows every line. All texts read as a new user would, and about 25 of them rewritten |
| 7:14 AM | Test | First-quarter bets: 738 on past prices, +1.0% ± 3.1. Not added. Threes: 1,328 bets, +2.8% ± 2.1. Followed, not picked |
| 7:05 AM | Changed, 2.22 | Betting exchanges get most of the say in the last 6 hours before a game, for single stats. Found on 185 games, held on older and newer ones, and on threes, steals and blocks |
| 7:05 AM | Repaired, 2.22 | A starter who comes back after more than three weeks was missing from the forecast, and then his whole team's confirmed five was ignored. It happened 19 times this season. Found by the checking thread, with two small faults on the screens |
| 7:05 AM | Repaired, 2.22 | Bets on six players were skipped at sportsbooks that spell them differently, such as Alexandre Sarr |
| 7:05 AM | Changed, 2.22 | Prices are looked at every 2 minutes in the last 6 hours and every minute in the last one, now that 5,000 requests a day are allowed |
| 7:05 AM | Counted | Every kind of bet at every sportsbook. The app reads all full-game player bets. Missing: bets on quarters and halves, first basket, and player against player |
| 7:00 AM | Test | Six ideas on every price change of 202 games. One won: the exchanges. Slow sportsbooks, first prices and forecasting the price did not |
| 6:41 AM | New | A second thread checks the app for mistakes every 3 hours. Only the main thread changes the app |
| 6:35 AM | Changed | TODAY.md is now a list of jobs without times. Claude starts the next job as soon as one is done, asked by Raymond |
| 6:31 AM | Bought by Raymond | PropLine Hobby, $9 a month: 5,000 requests a day, every past price change for 30 days. The app runs on it |
| 6:26 AM | New, 2.21 | Every price change is kept in a small file for each day. Until now the app threw them away after three days, and the test of slow sportsbooks needs them |
| 6:26 AM | Changed | Claude starts by itself every hour instead of every three, asked by Raymond |
| 6:27 AM | Test | Fourth round: moved lines and "20 or more" bets cost as much as normal lines or more. Dropped |
| 6:23 AM | Test | Third round: early bets beat the last price by more, twice. Unders against overs, and sportsbooks far apart, did not hold. No rule changes |
| 6:20 AM | Test | Kalshi's past prices, 185 games: as accurate as the sportsbooks, not better, but it moves first. Picks it agrees with did better by two margins. No change yet |
| 6:15 AM | Answer | PropLine Hobby, $9: worth one month if its price history goes back 30 days or more. Raymond decides |
| 6:13 AM | Test | Slow sportsbooks after news, on 12 games: 224 bets worth 5.2% ± 1.3 against the last price, against 3.5% for all. Promising, counted again every night |
| 6:10 AM | Answer | Other price feeds: none of the free ones is worth adding to PropLine, and asking more often would find few more bets. If we ever pay, PropLine Hobby for $9 comes first |
| 6:10 AM | Started | Kalshi, a prediction market, gives its past prices for free. Being compared with the sportsbooks on old games |
| 6:03 AM | Changed, 2.20 | A new way to pick, rules 7: the average of the other sportsbooks counts for 80%, our own chance for 20%. Lines close by count too. Only points, rebounds and assists are picks for now |
| 6:03 AM | New, 2.20 | The old way to pick is still followed, so Results shows both on the same nights |
| 6:03 AM | New, 2.20 | Polymarket and Kalshi, from the same free feed, are extra judges |
| 5:45 AM | Test | A race of 15 versions of 7 ideas, asked by Raymond. Reading every line wins by six margins. Late sportsbooks, sharper sportsbooks, recent games and the mistake hunter did not help |
| 5:42 AM | Answer | Paid data: nothing needed yet. If the race stays unclear, one month of PropLine Pro for $19. Raymond decides after a few days |
| 5:25 AM | Decision | Raymond: prices of other sportsbooks may help to choose picks. Training and factor work stops |
| 5:20 AM | Test | Missed minutes: 42% comes from things during the game. A player's last miss says nothing about the next. Not fixable beforehand |
| 5:20 AM | Research | What holds us back, asked by Raymond: minutes nobody knows beforehand, luck, and the sportsbooks' cut of 6.6%. Ours and their chances mixed beat their last price by three margins |
| 5:20 AM | Changed, 2.19 | Rules 6: the realistic return must be at least 2%, not 0%. On past prices, bets under 2% were worth nothing against the last price and those over it +3.1% ± 0.5, in both halves of the test. About 4 in 10 picks fall away |
| 5:20 AM | New, 2.19 | The app follows every bet that a single rule held back. Results shows how they do, so each rule is tested every night |
| 5:20 AM | Test | Every pass rule on 44 days of past prices, asked by Raymond. Only the realistic return is proven to help. Dropping rules or ranking differently: not proven better |
| 4:35 AM | Changed, 2.18 | Went through every screen as a new user. Reasons say "+3%" instead of "+3 points", which looked like points scored. Results shows overs, unders, early and late picks and every sportsbook in one table. One sentence about nightly training was out of date |
| 4:10 AM | New, 2.17 | Better assists: slower averages, and how often tonight's teammates score from a pass. +0.147% ± 0.036 on five past stretches. Other stats unchanged. On 1,993 past lines the sportsbooks' lead goes from 0.0078 to 0.0069 |
| 4:10 AM | New, 2.17 | Results counts overs and unders apart, and picks made before and after the starting fives are known |
| 4:10 AM | Test, left out | Potential assists: +0.061% ± 0.038, not proven. Pairs of passer and scorer: nothing |
| 4:10 AM | Changed | The three shared documents describe the newest version |
| 3:32 AM | Bug, fixed, 2.16 | A player ruled out overnight still counted as playing, because the league's report of his last game called him available. Draymond Green for tonight |
| 3:32 AM | New rule, 2.16 | A pick waits when we and the sportsbooks are more than 20 points apart on who wins that game. With everyone known that happened in 1.6% of 2,867 games, so somebody is probably missing |
| 3:32 AM | Checked | 50 of the 97 picks for tonight are unders in Cavaliers at Celtics. On past games where we forecast far under the season averages, we were right on average. No fault found |
| 3:20 AM | Bug, fixed, 2.15 | The live app counted deep reserves who were not in uniform, about one per team, so regulars got too few minutes and points. On 45 past days the cure is better on all five stretches, +0.16% ± 0.08 |
| 3:20 AM | Result | The points fix of 2.14 was real but small: still 67 of 74 picks for December 28 were unders |
| 2:28 AM | New, 2.14 | The app estimates who starts and weighs both outcomes until the team confirms its five. The bet shows the chance to start |
| 2:28 AM | Bug, fixed | The app leaned to unders for points: 75 of the first 83 different picks for December 28. The shape around our forecast was wrong. Better on all five past stretches, +0.074% ± 0.021 |
| 2:28 AM | Bug, fixed | After an update, bets already picked by the old version kept the old numbers in the record |
| 2:05 AM | New, 2.13 | Right after the last game the app takes in the night's stats, trains and rates the next day. Asked by Raymond. Test on 42 past nights: nothing lost against waiting for the morning |
| 2:05 AM | Changed | Clearer words for two warnings: few minutes, and far from the sportsbooks |
| 1:52 AM | New, 2.12 | Today never shows bets that break a rule as if they were picks. The overnight search is off on the PC too |
| 1:52 AM | Test, wins | An estimate of the starting five, weighing both outcomes: +0.34% ± 0.11 on 49 past days. To be built next |
| 1:52 AM | Test, left out | Four ways to repair the minutes afterwards: no real gain |
| 1:33 AM | Research | Papers, seven projects and 6,750 past lines: we are weakest at assists and at minutes of changing roles. Plan rewritten |
| 1:35 AM | Plan | Three days instead of 14 nights, then a review on December 31. Work runs in four tracks side by side |
| 1:35 AM | Changed | The random overnight search is stopped. The training on each morning's new stats stays |
| 1:23 AM | Safer | The code and its full history are on GitHub, in Raymond's private repository. No keys or data in it |
| 1:25 AM | New, 2.11 | Results lists every pick of a night, with won or lost |
| 1:20 AM | Test, left out | Six new kinds of models next to ours: none better. Better forecasts need new facts, not another model |
| 1:10 AM | Plan | Added: use the night's stats and train right after the last game |
| 1:10 AM | Plan | `TODAY.md` added for the jobs of the day. This page keeps the whole project |
| 12:56 AM | Plan | A plan and a report every morning at 8:24 AM |
| 12:50 AM | Safer | Every file is saved whole or not at all. 25 forced stops in the middle of saving: no damage |
| 12:50 AM | Safer | Updates no longer pause the app, so a cut-off update cannot leave it off |
| 12:41 AM | Problem, fixed | The first start of 2.10 answered slowly for 2 minutes while it removed wrong closing prices |
| 12:41 AM | Bug, fixed | 748 of 779 closing prices of moved lines came from during the game |
| 12:41 AM | Bug, fixed | A price of 76.0 that must be a mistake was recommended |
| 12:41 AM | Bug, fixed | Several bets on one player counted as separate tests |
| 12:34 AM | Result | December 27: 283 of 518 bets won, +5.4% ± 6.6. Sportsbooks were a little more accurate than us |

### Sunday, December 27, 2026

| Version | What |
| --- | --- |
| 2.9 | Live games with predictions that follow the score, "?" help, new My bet, clearer Results. Two bugs from the browser test fixed. Code history in Git |
| 2.8 | Deflections for steals. Picks settled minutes after each game. Live scores and prices at a pace that fits the free requests. A crawler that tests every screen |
| 2.7 | Neural network next to the trees, and stats that start from tonight's minutes: 0.15% to 0.25% better |
| 2.4 to 2.6 | Training for small stats and game results. Winners of the training built in. League-wide scoring surprises |
| 2.1 to 2.3 | Lighter app, more kinds of bets, likely defenders, questionable players |
| 2.0 | Better model for every bet type, tests for each sportsbook, safer service |
| 1.0 | First version: data, model, ratings, screens, record |

## Decisions that stand

1. Our own chance never sees a price. Since December 28, 2026, the prices of other sportsbooks help to choose the picks.
2. Recent games count more than old ones.
3. The only paid source is PropLine, at $9 a month. No scraping of NBA.com, Basketball-Reference or sportsbooks. One
   exception, Raymond's choice for himself only: files on who guarded whom, which NBA.com's terms do
   not allow for gambling. They must go before anyone else uses the app.
4. The app never places bets.
   The goal is a higher return for a lower risk, by whatever way holds up, also without a forecast.
5. Nothing is called proven without enough results. Bad results are reported too.
6. Raymond starts the app by hand. It does not start with the PC.
7. Work goes in sprints, with a report of changes, problems and questions after each.
8. Plan first. Nothing is built or installed before Raymond's clear yes. This goes before his earlier wish for work without waiting, which still holds for tests, results and documents.
9. The analytics sidebar stays as it is. New parts are only added to it.
10. PropLine Hobby is enough. No other purchase is asked for.

## Working on the code

- **`D:\sports-betting` is the app that Raymond uses, not a copy.** A change to a file in `src/nba_picks/service/web` shows in his browser at once. Python
  files count after a restart. So work there only after his yes, and not within 30 minutes before a game or during the morning update around 7:30 AM.
- Restart: change the text in `control.txt` to `run` and a new number. The last one is `run 61`. The app keeps running while files are replaced and
  restarts once, so an update that is cut off never leaves it paused. Never open `.env` or `data\phone-key.txt`.
- Checks before every change is saved: `uv run ruff format . && uv run ruff check . && uv run
  mypy && uv run pytest`.
- Every version goes to GitHub as well: `git push origin main`. The repository stays private. The folder on the PC has the same history, but no link to GitHub yet.
- Only one Claude changes the code at a time. If Raymond works in VS Code or a terminal, the Claude project is paused first. Then the nightly report, the morning report
  and the check every 3 hours stop too. The app does not need them: it gets prices, settles bets and trains by itself.
- Raise `VERSION` in `tracking/log.py` whenever the model or rules change by hand, so records are
  never mixed. A rule that only rejects mistakes in the price feed does not count.
- Test new factors on past seasons first, then once on the season kept for the final test.
- Beware of leaks. Twice, a factor looked wonderful because it knew who had really played.

## If others should use it one day

First remove the matchup files. It also needs written permission for each data source, legal advice, a check that users are 19 or
older, accounts, and a real server.

# Improving your beer
id: improve
topic: design
summary: Experiments, troubleshooting and competitions: turning each batch into the next one.
skill: do-experiment | Run a fair side-by-side test
+ Changes one thing and keeps the rest the same
+ Writes down beforehand what result would change the recipe
+ Has it tasted blind, with coded glasses in random order
+ Draws a conclusion that is no stronger than the result
skill: do-diagnose | Work out what went wrong with a batch
+ Collects readings and facts before naming a cause
+ Compares the batch with a good one and finds what changed
+ Picks the most likely cause, one test for it and one change for the next brew

## improve-experiment | One change at a time
minutes: 8
level: 2
revision: 2
! Change one thing, keep the rest, taste blind, write it down.
! A split batch beats two brew days, because the wort is the same.
You will get better faster from ten planned batches than from fifty different ones.

**A good experiment** has five parts:
- **A question:** does a cooler whirlpool give more aroma?
- **One change:** 170°F instead of 200°F, with bittering adjusted so IBU stays equal.
- **A fair comparison:** the same wort, yeast, package and age.
- **A blind test:** a triangle test, then preference.
- **A decision:** keep it, drop it or test again.

**Split batches** remove most of the noise. One 10-gallon mash fills two 5-gallon fermenters. Change the yeast, dry hop, temperature or a fining. For mash or boil changes you need two brew days, so keep the other readings close and check them.

**Change it enough.** If you move the mash by 1°F, nobody will notice. Try 6°F. Once you know the direction, you can fine-tune.

**Expect "no difference" often.** That is a useful answer: it frees you from a step that does not matter in your brewery.

**Repeat before you believe.** One result from six tasters is a hint. The same result twice is knowledge.

### Using chemistry to plan the test
**Predict first.** A quick estimate tells you if a change is large enough to notice. Four rules of thumb do most of the work:

- **Temperature:** most reactions go two to three times faster for each 18°F
- **pH:** 0.3 is a factor of two in hydrogen ions
- **Aroma:** people need about a 20 to 25% change in one compound to notice it
- **Bitterness:** about 5 IBU at 30, more at 60

**A worked example.** You want to compare a whirlpool at 200°F with one at 170°F. At 200°F alpha acid converts at about 55% of the boiling speed, at 170°F at about 12%. For 1 oz per gallon and 30 minutes, that gap can be 20 IBU or more. If you do not correct it, tasters will find the difference at once, but it will be bitterness and not aroma. Add early hops to the cooler batch until both match, and you test what you meant to test.

**Hidden second changes** are the main trap. Look for them by asking what else the chemistry moves:

| You change | It also changes |
| Mash temperature | FG, ABV, perceived bitterness |
| Yeast strain | FG, pH, haze |
| Dry hop amount | pH, haze, beer lost, sometimes FG |
| Fermentation temperature | Speed, so also the age of the beer |

**Same age, same history.** Staling runs all the time and three times faster in warm storage. Two beers brewed a month apart differ by that alone. Keep a split batch side by side until the day of the test.

**What it means for you.** Write the prediction next to the question, with a number: "ester up by a third, FG equal". A wrong prediction teaches you more than a right one.
> Home: your 10-gallon batches are ideal for split fermentations.
> Pro: use a pilot system for ideas, then confirm at full size. Hop utilization and yeast behavior change with scale.
> Try: Plan an experiment. The app sets up both batches. | /experiments/new
?1 Two batches differ in yeast, mash temperature and dry hop. The second is better. What did you learn?
- That the new yeast is better than the old one
- The mash is better
- The dry hop is better
* That the combination is better, but not why
= With three changes you cannot tell which one mattered.
?2 Which of these can you test in a split batch from one mash?
* Two dry-hop amounts
- Two mash temperatures
- Two mill gaps
- Two mash pH values
= Everything after the kettle can be split. Mash changes need separate mashes.
?3 Your tasters cannot tell a 90-minute boil from a 60-minute one. What is a sensible conclusion?
- The test was useless
* You can probably boil for 60 minutes, and confirm it once more
- 90 minutes is better
- The tasters are poor, so choose others until someone notices
= "No difference" saves time and fuel. A repeat makes it safer to rely on.
?4 Why start with a large change?
- It costs less
* A small one may be too little to taste, so you learn nothing
- It is always better
- With a big change you no longer have to taste the beers blind
= Find out first whether it matters. Then narrow it down.
?5 You compare whirlpools at 200°F and 170°F. What must you even out?
- The color
* The bitterness
- The yeast strain
- The bottle size
= Alpha acid converts several times faster at 200°F, so one beer would be clearly more bitter.
?6 Your dry hop experiment changes the FG as well. What is the likely chemistry?
- Hop oil weighs more than water
- Hops add protein that sinks
* Hop enzymes made more sugar for the yeast
- The hops cooled the beer
= That is hop creep: dextrins are cut, the yeast ferments the sugar and FG falls.

## improve-troubleshoot | Working out what went wrong
minutes: 9
level: 2
revision: 2
! Facts first: what, when, how much, how often.
! The cause usually changed shortly before the problem began.
When a beer disappoints, it is tempting to blame the first thing that comes to mind. A short routine works better.

**1. Describe it exactly.** "FG 1.018 instead of 1.012, tastes sweet, no off-flavor." Not "it did not work".

**2. Compare.** What is different from a batch that went well? New malt lot, new yeast generation, cold snap, another brewer? The best-batch comparison in the app shows this side by side.

**3. List the possible causes** by step: grain, water, mash, boil, yeast, fermentation, package.

**4. Rule out with evidence.** If OG was right, the mill and mash efficiency are fine. If the fast ferment test also stops at 1.018, the wort was the cause, not the yeast.

**5. Fix one thing and check** on the next batch.

**Ask "why" several times.** The beer is sweet. Why? It stopped early. Why? The yeast got cold. Why? The controller probe fell off. Why? It was held on with old tape. Now you have something you can fix for good.

**A useful split:** if it happens in every beer, look at water, cleaning and process. If it happens in one beer, look at the recipe. If it comes and goes, look at what varies: yeast, weather, lots.

### Reading the chemistry in your notes
Two readings together often name the cause, because each fault moves the numbers in its own way:

| What you see | What the chemistry says |
| FG high, pH normal | Dextrins, or yeast that stopped. The fast ferment test tells which |
| FG high, pH high (above 4.6) | Weak fermentation: too few cells, no oxygen or no zinc |
| FG low, pH low (below 4.0) | Bacteria, often with diastatic help |
| FG low, pH normal | Hop creep, a diastatic strain or a cooler mash than you thought |
| OG low, volume right | Crush, mash pH or lautering |
| OG low, volume high | Water balance. The sugar is all there |

**Do the sugar balance.** Points times volume must agree from step to step. If 12 gallons at 1.050 go into the boil (600 points) and 10 gallons come out at 1.055 (550), then 50 points are missing or one reading is wrong. Sugar does not vanish in a boil. Stratified wort and hot samples are the usual suspects.

**Do the alcohol balance.** The same goes for gas and alcohol:

~ 1 gravity point ≈ 0.13% ABV ≈ 0.5 volumes of CO2
A bottle that has gone from 2.5 to 4 volumes has fermented about 3 more points. Check the FG of that bottle against your log. If it fits, you have proof of refermentation. If it does not, look at the priming.

**Time is a clue.** Enzymes and chemistry act steadily. Living things grow slowly at first and then very fast. A fault that is absent for six weeks and strong at eight is alive.

**What it means for you.** Always note pH beside FG. It takes one minute, and in half the rows above it is the number that decides.
> Home: take notes during the brew day, not after. Memory fills gaps with guesses.
> Pro: write down the correction and who owns it. Then look at it again after three batches.
> Try: Compare a batch with your best one on its batch page. | /batches
?1 OG was on target but FG is 8 points high. What can you rule out?
- Yeast health
- Mash temperature
* Mill gap and extraction
- Fermentation temperature
= The sugar was extracted as planned. The problem lies in how fermentable it was or how the yeast worked.
?2 All your beers, whatever the recipe, have a harsh, drying finish. Where do you look first?
- The hop variety in one recipe
* Water and sparging
- One yeast strain
- The labels
= A fault that all beers share comes from something they all share.
?3 What is the point of asking "why" several times?
- To find someone to blame
- To pass time
* To get from the symptom to a cause you can fix for good
- To collect as many possible causes as you can find
= Warming one stalled batch cures the symptom. Fixing the probe prevents the next.
?4 What should you do after you change something to solve a problem?
- Change two more things to be on the safe side
- Nothing
* Check in the next batches whether it worked
- Throw away the notes
= Without the check you have a guess, not a solution.
?5 FG is 5 points lower than usual and the pH is 3.7. What is the most likely cause?
- A mash that was too hot
- Too little zinc
* Bacteria in the beer
- A coarse crush
= Bacteria eat sugars that yeast leaves and make acid, so both numbers fall together.
?6 Bottles hold about 1.5 volumes more CO2 than planned. How much gravity did they lose?
- 0.3 points
* 3 points
- 15 points
- 30 points
= Each point gives about half a volume, so 1.5 volumes is about 3 points.

## improve-compete | Entering competitions
minutes: 8
level: 3
revision: 2
! Enter the beer you have in the style it fits best, not the style you meant.
! Judges read the category first. Fresh, clean and on style beats clever.
A competition gives you what friends do not: trained strangers who do not know that it is your beer.

**Choose the category by tasting.** Read the style description with the beer in front of you. An "American Pale Ale" that tastes like an IPA should be entered as an IPA.

**Time it.** Count back from the judging date. Hoppy beers should be judged two to five weeks after packaging, malty lagers at their peak after lagering. Brew twice if you can and send the better one.

**Package for travel.** Fill from the keg with a counter-pressure or beer gun, slightly over-carbonated, cap on foam, chill and ship early in the week. Check one spare bottle after a week, warm, as the judges may receive it.

**Read scoresheets well.** One low score is an opinion. The same remark from two judges, or in two competitions, is a fact to work on. On the 50-point scale 30 to 37 is very good, 38 to 44 excellent and 45 or more outstanding.

**Use the notes** for one change in the next version, then enter again.

### The chemistry of a traveling beer
**Heat on the road.** Staling runs about three times faster for each 18°F. By the 3-30-300 rule, three days in a 90°F truck cost as much freshness as 300 days in your fridge. Ship on Monday, avoid heat waves and pack the box so that it stays cool for the first day.

**Pressure on the road.** CO2 leaves warm beer more easily, so the pressure in the bottle climbs:

| Beer at 2.5 volumes | Pressure in the bottle |
| 38°F | about 11 psi |
| 68°F | about 28 psi |
| 90°F | about 41 psi |

A sound bottle takes that. A bottle at 4 volumes, or one that is still fermenting, may not. It is a second reason to be sure about FG.

**What fades first.** Thiols and other sulfur aromas react with oxygen and copper within weeks. Banana and pear esters slowly fall apart. Myrcene goes into the liner of the cap. Malt character shifts toward honey. So the beer that arrives is a little less hoppy, a little less fruity and a little sweeter than the one you tasted. Judges taste the second one.

**The bottling wand and the counter-pressure filler** differ mainly in oxygen. A bottle filled from the tap and capped without foam can take up several hundred parts per billion. For an IPA that is the difference between bright and dull in three weeks.

**Fresh foam needs clean glass and protein.** Foam is judged under appearance, and slight over-carbonation makes up for the 0.1 to 0.3 volumes lost while filling.

**What it means for you.** Send a box to yourself, or leave three bottles in the car for two days. Taste them beside cold ones. If you can tell which is which, change the recipe or the packing before you enter.
> Home: become a judge or steward. A day at the table teaches you more than a year of entering.
> Pro: professional contests such as the GABF and World Beer Cup use the Brewers Association guidelines, not the BJCP's. Read the right document.
> Try: Enter a competition scoresheet on the batch page. | /batches
?1 You brewed an amber ale that turned out much hoppier than planned. How do you choose the category?
- By the name of the recipe
- By entering it in the category with the fewest other beers
* By tasting it against the descriptions and choosing the best fit
- By the hop variety
= Judges only know what is in the glass and which category you wrote down.
?2 Two judges in different contests both write "slightly astringent". What does that suggest?
- They know each other
- It is a matter of taste
* A real point to work on
- The bottle was too cold
= Independent agreement is much stronger than one remark.
?3 When is an American IPA normally at its best for judging?
- On the day it is packaged, unfiltered
* A few weeks after packaging, kept cold
- After six months
- After one year in the cellar
= Hop aroma fades quickly, but it needs a little time for hop matter to settle.
?4 On the BJCP scale, what does 40 points mean?
- Problematic
- Fair
- Good
* Excellent
= 38 to 44 is excellent, 45 to 50 outstanding.
?5 Why does the pressure in a bottle rise in a hot truck?
- The glass shrinks
- The alcohol starts to boil and pushes against the crown cap
- New CO2 is always made
* Warm beer holds less CO2, so more goes to the headspace
= The amount of gas is the same, but at 90°F it takes about 41 psi to hold 2.5 volumes, against 11 at 38°F.
?6 Which part of an IPA usually fades first in the bottle?
- Its alcohol
- Its bitterness, which is gone in a week
* Its hop aroma, above all the thiols
- Its dextrins
= Sulfur aromas react with traces of oxygen and copper within weeks.

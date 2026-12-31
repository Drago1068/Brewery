# Oxygen, shelf life and quality control
id: quality
topic: process
summary: Keeping beer fresh, and using a few measurements to make the same beer twice.
skill: do-batch-record | Keep a batch record that can be traced
+ Fills in the record during the work, not afterwards
+ Records the lots of malt, hops and yeast, the tanks used and any change from the plan
+ Starts from one package and traces it back to its ingredients
skill: do-oxygen-check | Measure oxygen in packaged beer
+ Prepares and zeroes the meter the way its manual says
+ Takes samples from the start, the middle and the end of a run
+ Compares the result with the brewery's limit and acts if it is over

## quality-oxygen | Oxygen and staling
minutes: 9
level: 2
revision: 2
! After fermentation, count oxygen in parts per billion.
! Cold storage is the cheapest quality tool there is.
Beer begins to stale the moment it is packaged. Oxygen and warmth set the pace.

**What it does.** Hoppy beers lose aroma first, then turn sweet and dull, and pale hazy ones go brown or purple-grey. Malty beers show paper, cardboard, honey and later sherry. In strong dark beer a little of this can be pleasant.

**How little it takes.** Cold wort at pitching holds 8,000 ppb of oxygen. Finished beer should have under about 50 ppb, and a hazy IPA suffers at levels a stout would not notice. One splashing transfer can add over 1,000.

**Temperature.** A rule of thumb used in the industry is **3-30-300**: beer ages about as much in 3 days at 90°F as in 30 days at 72°F or 300 days at 38°F.

**Where it gets in:** open transfers, dry hopping, cold crash suck-back, poorly purged kegs, leaking pump seals, unpurged hoses, water used to push beer and the headspace.

**Protection:** active yeast is the best scavenger. Some brewers add metabisulfite, ascorbic acid or scavenging caps. None of them makes up for a careless transfer.

### The chemistry of staling
**Oxygen needs a helper.** On its own it reacts slowly with beer. Traces of iron, copper or manganese hand it electrons one by one, and each step makes it more aggressive. The dangerous one is the hydroxyl radical, made in the **Fenton reaction**:

~ Fe²⁺ + H₂O₂ → Fe³⁺ + OH⁻ + •OH
It attacks the first thing it meets. In beer that is usually alcohol, because there is so much of it, and the main products are more radicals and **acetaldehyde**. Iron at 50 parts per billion is enough to matter, and the metal is not used up. It goes round again and again.

**Not all staling needs oxygen.** The cardboard compound, (E)-2-nonenal, is noticed at 0.1 part per billion. Most of it is made earlier, in the mash and the boil, and travels bound to protein or sulfite. In the package it slowly lets go, even without air. So hot-side care, sulfite from the yeast and cold storage all count.

**Other clocks running in the bottle:**

- *Trans* iso-alpha acids break down much faster than *cis*, and bitterness turns coarse
- Isoamyl acetate splits up, so banana and pear fade
- Sugars and amino acids go on browning, giving honey, toffee and sherry
- Hop thiols and terpenes oxidize or stick to the cap liner

**Heat multiplies everything.** The 3-30-300 rule means a factor of ten for 34°F. Put another way, staling goes about three times faster for every 18°F. A week in a 90°F garage is worth almost two years in the fridge by that rule.

**What it means for you.** Look for metal as well as air: scratched fittings, old brass, water with iron. And taste your beer at 4 and 8 weeks, cold and warm, so you know its real shelf life.
> Home: ferment and serve from the same purged keg if you cannot do closed transfers.
> Pro: use deaerated water for all pushes and measure oxygen before and after each step. The step where it jumps is your project.
> Try: Taste an old and a fresh bottle of the same batch and log both. | /batches
src: The chemistry of beer aging, Food Chemistry 2006 | https://talcottlab.tamu.edu/wp-content/uploads/sites/108/2020/03/Review-Beer-Ageing.pdf
?1 By the 3-30-300 rule, how long at 38°F matches 30 days at 72°F?
- 3 days
- 30 days
- 90 days
* 300 days
= The three pairs in the rule are about equal in aging.
?2 A hazy IPA turns grey-brown and tastes dull after three weeks. What is the most likely cause?
- A mash pH that was a little low
* Oxygen picked up after fermentation
- Too much chloride
- Underpitching
= Highly hopped, protein-rich beer shows oxidation quickly, in both color and aroma.
?3 Which is the best natural oxygen scavenger?
- Hops
- Gelatin
* Active yeast
- Sugar
= Fermenting yeast takes up oxygen quickly. That is one reason to dry hop or prime while some activity is left.
?4 What flavor points to oxidation in a pale lager?
* Wet cardboard
- Banana
- Cooked corn
- Clove
= Trans-2-nonenal gives the papery, cardboard note.
?5 Why is a trace of iron so harmful to beer?
- It uses up the CO2
- It feeds the bacteria that make beer taste like cardboard
* It turns oxygen into aggressive radicals and is not used up
- It makes the beer too bitter
= Iron hands electrons to oxygen species, goes back to its first form and starts again.
?6 A beer packaged with almost no oxygen still turns papery in warm storage. Why?
- CO2 slowly becomes paper-like
* The cardboard compound was formed earlier and is set free
- Light passes through the keg
- Yeast left in the keg makes it when the beer gets warm
= Much of the nonenal is made on the hot side and carried in bound form. Warmth releases it.

## quality-control | A simple quality plan
minutes: 9
level: 2
revision: 2
! Decide the limits before you measure.
! A control chart shows drift long before a beer is out of spec.
Quality control answers two questions: is this batch right, and is the process still the same?

**Write a spec.** For each house beer list target and tolerance: OG 1.052 ± 0.002, FG 1.011 ± 0.002, pH 4.4 ± 0.1, CO2 2.5 ± 0.1, color, IBU and a few flavor words.

**Pick control points** where a problem can still be fixed: mash pH and temperature, pre-boil gravity, OG and volume, pitch count and temperature, gravity every day, diacetyl before the crash, oxygen and CO2 before packaging, fill level and seal.

**Say what to do.** Each limit needs an action: "FG more than 0.003 high: hold warm, run a fast ferment test."

**Chart it.** Put each batch's OG on a line with the average and limits at three standard deviations. One point outside means something happened. Seven or more in a row on one side of the average means the process has shifted, even if every beer passed.

**Tolerance and control limits are different things.** Tolerance is what you want. Control limits are what the process does. If the second is wider than the first, fix the process, because inspection will not.

### The chemistry you are measuring
**Color.** Shine blue light of 430 nm through 1 cm of beer. SRM is the absorbed light times 12.7, and EBC times 25. It works because melanoidins absorb blue most. Haze scatters light too, so an unfiltered hazy beer reads darker than it looks.

**Bitterness.** The IBU test reads ultraviolet light at 275 nm after a solvent has pulled the hop acids out:

~ IBU = 50 × absorbance at 275 nm
**Alcohol and extract.** One density reading cannot separate the two. Labs use two methods together, for example density and near-infrared light, or boil the alcohol off. You can do a home version: weigh out a sample, boil it down by half, top it up with distilled water to the original *volume* at the same temperature and read the gravity again. The difference to FG tells you the alcohol.

**pH as an early warning.** Yeast, bacteria, dry hops, water and age all move it. Few numbers tell you so much for so little work. Because the scale is logarithmic, 4.2 to 4.5 is not a small step: it halves the hydrogen ions.

**VDK.** Labs heat the sample first, so that the precursor counts as well. A lager is usually released at under 0.1 ppm, and careful brewers ask for less than 0.05.

**How sure is the number?** Every method has noise. If your hydrometer repeats within 0.001, a difference of 0.001 between two batches says nothing. Find your own noise: measure one sample five times on one day.

**What it means for you.** Set tolerances wider than the noise of the meter and tighter than what a drinker notices. If those two cross, buy a better meter or choose another control point.
> Home: start with three numbers on every batch: mash pH, OG and FG.
> Pro: keep retained samples from every run, warm and cold, and taste them on a schedule.
> Try: Look at planned vs actual across your batches. | /batches
?1 The last eight batches of a beer all came out above the average OG, but inside the spec. What does it mean?
- Nothing, they passed
* The process has shifted and the cause should be found
- The beers passed, so there is nothing to look into yet
- The spec is too wide
= A long run on one side is unlikely by chance. Look for a new malt lot, mill gap or volume change.
?2 What makes a control point useful?
- It is easy to photograph
- It comes at the very end
* It comes while you can still correct the problem
- It gives a very exact number in a laboratory
= A reading after packaging can only tell you what to throw away.
?3 What is the difference between a tolerance and a control limit?
- None
* A tolerance is what you want, a control limit is what the process normally does
- A tolerance is measured by the lab, a control limit is guessed by the brewer
- Control limits are set by law
= If normal variation exceeds the tolerance, the process itself has to improve.
?4 What should stand beside every limit in the plan?
- The name of whoever wrote the plan
- A price
* The action to take when it is missed
- The recipe's history
= Without an agreed action a missed limit turns into a debate on brew day.
?5 Your pH meter repeats within 0.05. Batch A reads 4.32 and batch B 4.35. What can you say?
- B is infected
- A fermented better
* No real difference was shown
- The meter is broken
= The gap is smaller than the noise of the instrument.
?6 Why does a hazy beer often read too dark in the color test?
- Haze contains roasted malt
- Hazy beer holds more alcohol, and alcohol darkens the light
- Its bitterness absorbs red light
* Haze scatters light, and the meter counts it as absorbed
= The instrument sees only that less light arrives. Labs filter the sample first.

## quality-safety | Food safety and records
minutes: 8
level: 2
revision: 2
audience: pro
! If a customer calls about one can, you should find its lot, tank, yeast and malt within the hour.
! Foreign material, chemicals and allergens are the main hazards in beer.
Normal beer is a safe food, but a brewery is still a food plant. A food safety plan looks at each step and asks what could hurt someone.

**Physical:** broken glass, metal shavings, gasket pieces. Control with inspection, magnets, filters and a glass-breakage rule at the filler: stop, clear the area, discard the open bottles nearby and record it.

**Chemical:** leftover cleaner, glycol, lubricant. Control with a rinse check (pH paper on the last rinse), food-grade glycol and lubricants, and labeled containers.

**Biological:** low in normal beer because of alcohol, low pH and hops. This is not true for **non-alcoholic beer**, juice added after fermentation or hop water. Those need a proper process, usually pasteurization, and expert advice.

**Allergens:** wheat, milk sugar, nuts, fruit. Label them and plan the brew order and cleaning.

**HACCP** is the method behind this: list hazards, find the critical control points, set limits, monitor, correct, verify and keep records.

**Traceability** links each package's date code to the brew, tanks, yeast, malt and hop lots. Practice a mock recall once a year and time it.

### The chemistry behind the hazards
**Why normal beer is safe.** Several hurdles work together: alcohol, low pH, hop acids, CO2, little oxygen and little sugar. Each one alone can be crossed. Together they stop everything that makes people ill. Remove two and the sum no longer holds.

**The number 4.6.** Below pH 4.6 the spores of *Clostridium botulinum* cannot grow and make toxin. Food rules around the world use this line. Wort is at about 5.2, with no oxygen after a boil, which is why canned wort for starters must be **pressure canned** and never just boiled and stored on a shelf.

**Caustic left in a tank.** A 2% solution of sodium hydroxide has a pH near 13.7. Each pH unit is a factor of ten, so even a small puddle needs a great deal of water:

~ pH 13.7 → pH 8.7 = 100,000 times less hydroxide
In real water bicarbonate helps, but the lesson stays: drain first, then rinse, then test. The last rinse should match the pH of your tap water.

**Coolant.** Propylene glycol is used in food. Ethylene glycol is turned by the liver into oxalic acid, the same acid as in beer stone, and its crystals destroy the kidneys. The two look the same, so the drum label and the lot record matter.

**Grain toxins.** In wet years the mold *Fusarium* can leave **DON** on barley and wheat. It survives the boil. Maltsters test every lot, and the same mold makes tiny proteins that cause gushing.

**Allergens are proteins.** Heat and fermentation change them but do not reliably remove them. Milk sugar brings traces of milk protein, and fining with isinglass adds fish protein, so both may need a label.

**What it means for you.** Ask what replaces each hurdle you take away. If the alcohol goes, something measurable must take its place: lower pH and a proven heat step.
> Home: label anything with nuts, lactose or wheat before you share it.
> Pro: check the rules that apply to you. In the US, breweries are registered food facilities and must follow good manufacturing practice.
> Try: Record lots when you add a purchase, so a batch can be traced. | /stock/purchase
src: Food safety resources, Brewers Association | https://www.brewersassociation.org/resource-hub/food-safety/
?1 Why does non-alcoholic beer need more care than normal beer?
- It is brewed with more hops, which feed dangerous microbes in it
* Without the alcohol, dangerous microbes can survive or grow in it
- It has no water
- It is always sour
= Alcohol is one of the main barriers in beer. NA beer usually needs pasteurization and tight pH control.
?2 A bottle breaks at the filler. What is the right response?
- Sweep up and carry on at once
- Rinse the filler with water, then finish the run and check it later
* Stop, clear the zone, discard nearby open bottles and record it
- Turn the bottles upside down
= Glass can fly into neighboring open bottles, so those must go too.
?3 What does traceability let you do?
- Calculate IBU
* Find every package that used a certain ingredient lot, and the other way round
- Compare the taste of one batch with that of the batches brewed before it
- Skip cleaning
= In a recall it decides whether you pull ten cases or everything.
?4 What is a quick check that a tank is free of caustic after the rinse?
- Taste the water
- Look for foam or color in the rinse water
* Test the last rinse water with pH paper
- Weigh the tank
= The rinse water should match the pH of the supply water.
?5 Why must starter wort for shelf storage be pressure canned?
- To make it darker
* Its pH is above 4.6, so botulism spores could grow
- The high pressure drives out oxygen that yeast would need
- Its sugar would crystallize
= Boiling does not kill the spores. Above pH 4.6 and without air they can grow and make toxin.
?6 The rinse water falls from pH 13 to pH 10. How much less hydroxide does it hold?
- 3 times
- 30 times
* 1,000 times
- 100,000 times
= Three pH units are 10 × 10 × 10. It is still far too alkaline to stop.

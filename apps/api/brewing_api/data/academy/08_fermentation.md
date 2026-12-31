# Fermentation
id: fermentation
topic: yeast
summary: The stages of fermentation, steering flavor with temperature, lagers and rescuing a stall.
skill: do-ferment-log | Follow a fermentation to the end
+ Records gravity and temperature at regular times without letting air in
+ Raises the temperature for the diacetyl rest at the right gravity
+ Decides that it is finished from steady readings over several days, not from the airlock
+ Notices a slow fermentation and says what to check first
skill: do-diacetyl-test | Run a forced diacetyl test
+ Covers two samples and warms one to 140 to 150°F for 20 minutes
+ Cools it to match the other sample, then smells both
+ Reads the result correctly and decides to wait or to chill

## ferm-stages | What happens and when
minutes: 9
level: 1
revision: 2
! Most of the flavor is decided in the first 72 hours.
! Finished means the same gravity on 2 to 3 days and no butter or green apple.
**Lag (0 to 24 hours).** The yeast takes up oxygen and builds cells. You see little. A long lag points to too little, old or cold yeast.

**Growth and high activity (day 1 to 4).** Cells multiply and foam (kräusen) rises. Yeast makes most of its **esters** (fruit), **fusel alcohols** (hot, solvent), and the starting material for **diacetyl** (butter). It also makes heat: an actively fermenting batch runs 4 to 10°F above the room. Always measure the beer, not the air.

**Slowing down (day 3 to 7).** The sugar runs out and the foam falls. The yeast now takes back diacetyl and **acetaldehyde** (green apple). This clean-up needs warm, active yeast. Cooling or racking too early locks those flavors in.

**Settling.** The yeast drops and the beer clears.

How to know it is done:
- The gravity is the same on two or three days in a row.
- It is close to what the yeast and mash should give.
- It tastes clean.

Bubbles in the airlock prove nothing. They can be dissolved CO2 leaving as the beer warms, or stop because of a leaking lid.

### The chemistry, stage by stage
**The main line.** Inside the cell one glucose is split into two **pyruvate**. Then two short steps finish the job:

~ pyruvate → acetaldehyde + CO₂
~ acetaldehyde + NADH → ethanol + NAD⁺
The yeast does not want the alcohol. It wants NAD⁺ back, a helper molecule it needs to split the next sugar. Alcohol is the way it recycles that helper without oxygen.

**Everything is a leak from this line.** Green apple is acetaldehyde that got out before the second step. Esters use acetyl groups made from pyruvate. Diacetyl starts from two pyruvates on the way to an amino acid. This is why a fast, crowded growth phase is also the time when flavor is made.

**Sugars go in order:** sucrose is split and glucose and fructose go first, then maltose, then maltotriose. Glucose even switches off the machinery for maltose. A wort with a lot of simple sugar can therefore slow down when the yeast has to change over.

**Heat.** Burning a pound of extract this way releases about 280 BTU. In a 5-gallon batch at 1.060 that adds up to over 1,000 BTU, enough to warm the beer about 25 to 30°F if none could escape. Most does escape, which is why you see only 4 to 10°F.

**pH falls** from about 5.2 to 4.3 in two or three days. Yeast takes in amino acids and pumps out hydrogen ions in exchange. It also makes a little organic acid. A fast early drop is one of the best signs of healthy yeast.

**What it means for you.** Measure pH after 24 to 36 hours as well as gravity. If it has fallen by 0.3 or more, fermentation is well under way, even if the foam looks unimpressive.
> Home: tape the probe to the fermenter wall under a piece of foam, or use a thermowell.
> Pro: chart gravity daily against the normal curve for the brand. A brew that leaves the curve on day 2 can still be helped.
> Try: Open Fermentation and see which stage each batch is in. | /fermentation
?1 When is most of the ester and fusel character made?
- In the boil
* In the first few days of fermentation
- In the last week of cold conditioning
- In the keg
= These are by-products of growth, so the early temperature matters most.
?2 The room is 66°F. How warm might an active 5-gallon ale be?
- 56°F
- 62°F
- 66°F
* 72°F
= Fermentation gives off heat. 4 to 10°F above the room is common at the peak.
?3 The airlock has stopped. What should you do before you package?
- Package at once
- Add more hops
* Check that the gravity is stable over 2 to 3 days
- Shake the fermenter until the airlock bubbles again
= An airlock can stop because of a leak. Only a stable gravity shows that fermentation is over.
?4 Why leave the beer on the yeast for a few days after the gravity stops?
- To raise the IBU
* So the yeast can take back diacetyl and acetaldehyde
- To darken the beer
- So the hops can go on adding bitterness to the beer
= Clean-up continues after the sugar is gone, as long as the yeast is warm and active.
?5 What does the yeast gain by turning acetaldehyde into alcohol?
- Oxygen for its membranes
- Zinc
* NAD⁺, which it needs to split more sugar
- Heat, which keeps the cell warm enough to divide
= Fermentation recycles NADH back to NAD⁺ without oxygen, so the cell can carry on.
?6 In which order does yeast normally take up wort sugars?
- Maltotriose, maltose, glucose
- Maltose, glucose, maltotriose
- All at once
* Glucose, maltose, maltotriose
= Simple sugars go first, and glucose switches off the uptake of maltose until it has run low.

## ferm-control | Steering flavor with temperature
minutes: 10
level: 2
revision: 2
! Start low in the range, let it rise when the foam falls.
! Test for diacetyl before you crash, not after.
Temperature is the strongest control you have once the yeast is pitched.

**A dependable ale schedule:** pitch at 64°F, hold at 66 to 67°F for three days, then let it rise to 70 to 72°F to finish. Early coolness limits fusels. Late warmth helps the yeast finish and clean up, and adds almost no esters because growth has stopped.

**When you want character,** use the same tool the other way. Saison yeast likes 75 to 85°F. A wheat beer fermented warmer shows more banana, and cooler shows more clove.

**Diacetyl** begins as a tasteless precursor (alpha-acetolactate) that leaks out of the yeast and slowly turns into butter. Warm yeast takes it back quickly. Cold beer keeps it. That is why a beer can taste clean at the crash and buttery a week later.

**Forced diacetyl test:** pour two samples and cover both. Warm one to about 140 to 150°F for 20 minutes, then cool it to match the other. If the warmed one smells of butter, the beer needs more time warm. If neither does, it is safe to cool.

**Cold crash** to 32 to 38°F only after the test passes. Watch for suck-back: a cooling fermenter pulls in air through the airlock. Connect a CO2 supply or a balloon of CO2.

### The chemistry of diacetyl and esters
**Diacetyl forms outside the cell.** Yeast makes the amino acid **valine** in several steps. One step is slow, and its feedstock, alpha-acetolactate, leaks into the beer. There it changes without any help from yeast:

~ alpha-acetolactate → diacetyl + CO₂   (slow, no enzyme)
~ diacetyl → acetoin → 2,3-butanediol   (fast, inside healthy yeast)
The first line is the bottleneck. It speeds up with heat and with lower pH. The second line needs live yeast. A diacetyl rest gives you both at once. Diacetyl is noticed at about 0.1 ppm in a light lager, while acetoin and butanediol are nearly flavorless.

**Its quiet partner.** Isoleucine has a parallel route that gives 2,3-pentanedione, with honey and toffee notes. Its threshold is near 0.9 to 1 ppm, so it seldom shows. Labs report the two together as **VDK**.

**The forced test is that chemistry in a glass.** Twenty minutes at 140 to 150°F pushes the leftover precursor to diacetyl while the heat has stopped the yeast from removing it.

**Esters** come from an alcohol and an activated acid:

~ isoamyl alcohol + acetyl-CoA → isoamyl acetate + CoA
The enzyme Atf1 decides the pace. More of it, more fusel alcohol to start from and more warmth all give more esters. Oxygen and trub fats turn the gene down. High gravity turns it up, so a 1.080 beer is fruitier than a 1.045 beer from the same yeast.

**Why late warmth is safe.** By day four the growth is over, so few new fusels and esters are made. The same 72°F that would ruin day one only helps clean-up on day five.

**What it means for you.** If diacetyl keeps coming back, look at FAN and valine: high-adjunct worts need more nutrient, not only a longer rest. And do the forced test on every beer you dry hop.
> Home: a fridge and a two-stage controller improve beer more than any brewhouse upgrade.
> Pro: make a passed forced diacetyl test a required step before the crash, signed in the log.
> Try: Set a rising temperature schedule in a recipe's Ferment tab. | /
src: Valine uptake and diacetyl, Applied Microbiology and Biotechnology 2013 | https://link.springer.com/article/10.1007/s00253-013-4955-1
?1 Your ale's foam is falling on day 4 at 66°F. What is the best next step?
- Crash it to 35°F to save aroma
* Let it rise to about 70°F
- Drop it to 60°F
- Move it to a keg
= A little warmth keeps the yeast active for the finish and clean-up, with little extra ester.
?2 In a forced diacetyl test the heated sample smells of butter and the cold one does not. What does that mean?
- The beer is infected
- The diacetyl has been used up, so the beer can be crashed now
* The precursor is still there, so the beer needs more warm time
- The hops are old
= Heat turned the hidden precursor into diacetyl. The same would happen later in the keg.
?3 What pulls oxygen into a fermenter during a cold crash?
- The yeast breathes in air as it gets ready to go dormant
* The beer and headspace shrink as they cool and draw air in
- Rising alcohol
- Falling hops
= Cooling lowers the pressure. Supply CO2 so it draws that in instead.
?4 Which change gives a wheat beer more banana, with other things equal?
- A colder fermentation
- More bittering hops
* A warmer fermentation
- Higher mash pH
= Warmer fermentation raises isoamyl acetate, the banana ester.
?5 Which step limits how fast diacetyl can be cleaned up?
* Precursor turning into diacetyl in the beer
- Yeast reducing diacetyl to acetoin
- CO2 leaving through the airlock
- Hops binding diacetyl
= The change outside the cell is slow and has no enzyme. Warmth speeds it up, then yeast removes diacetyl quickly.
?6 Which amino acid is yeast making when it leaks the diacetyl precursor?
- Leucine
- Proline
* Valine
- Lysine
= Alpha-acetolactate is a step on the way to valine. Wort with enough valine gives less diacetyl.

## ferm-lager | Lagers and pressure
minutes: 9
level: 3
revision: 2
! Lagers need twice the yeast, a cool start and a diacetyl rest.
! A spunding valve sets pressure. It is not a safety valve.
**The traditional way.** Chill to 46 to 48°F, pitch about 1.5 million cells per mL per °P and ferment at 48 to 54°F. When the gravity is about three quarters of the way down, let it rise to 60 to 65°F for two to four days. This **diacetyl rest** cleans up butter and helps the finish. Then cool slowly and lager at 32 to 35°F for three to six weeks. Sulfur fades and the beer turns smooth and bright.

**The quicker way.** With enough healthy yeast, start at 50 to 52°F and raise the temperature a few degrees a day once half the gravity is gone. Many brewers finish in two to three weeks, then lager as long as they can.

**Under pressure.** CO2 pressure slows ester formation, so some brewers ferment lager yeast at 60 to 68°F with 10 to 15 psi and get a clean beer quickly. Results depend on the strain. Above about 15 psi yeast suffers, and body and harvest quality may drop.

**Spunding** means closing the tank with a few points left, so the last sugar carbonates the beer. Each gravity point makes about half a volume of CO2.

Pressure is dangerous. Use only vessels rated for it, with a working **relief valve** that is separate from the spunding valve, and release all pressure before you open anything.

### The chemistry of cold and pressure
**A hybrid yeast.** Lager yeast, *Saccharomyces pastorianus*, is a cross between ale yeast and a cold-loving wild species, *S. eubayanus*. The wild parent gave it membranes that stay fluid in the cold and a strong sulfur metabolism.

**Where sulfur comes from.** Yeast builds the amino acids methionine and cysteine from sulfate:

~ sulfate → sulfite → sulfide → methionine and cysteine
If the last step cannot keep up, **hydrogen sulfide** (rotten egg) escapes. CO2 sweeps most of it out, slowly in a cold quiet tank and quickly in a warm lively one. Low FAN makes it worse. The middle product, **sulfite**, is welcome: it binds staling aldehydes and mops up oxygen. Lager yeast leaves a few ppm, and it is one reason a good lager keeps well.

**Why pressure cleans up flavor.** By Henry's law, more pressure means more dissolved CO2. High CO2 slows the reactions that release CO2, including the step from pyruvate that feeds acetyl-CoA. Less growth and less acetyl-CoA mean fewer esters and fusels. Pressure is a brake, so it also slows the harvest and can stress weak yeast.

**What 32°F does that 40°F does not.** Protein and tannin pairs are held by weak bonds that form only in the cold. The nearer to freezing you lager, the more haze forms now and settles, instead of later in the glass. Beer freezes at about 28°F, so 31 to 33°F is the useful floor.

**Spunding math.** One gravity point is about 2 g of extract per liter. Close to half of that is CO2, about 1 g per liter, and one volume is 1.96 g per liter. So one point gives half a volume.

**What it means for you.** Do not judge a lager by its sulfur in week one. If it is still there after four weeks, warm the beer to 60°F for a day or two, or let a slow stream of CO2 bubble through it.
> Home: 34/70 is forgiving and does well from the low 50s to the 60s°F.
> Pro: do not put pressure on the tank in the first day. Yeast needs to grow first.
> Try: Read the pressure figure for your target carbonation in Tools. | /tools
src: Fermenting under pressure, Brew Your Own | https://byo.com/articles/fermenting-under-pressure/
?1 When should a diacetyl rest start?
- Before pitching
- On day one
* When most of the gravity drop is done but the yeast is still active
- After three weeks of cold lagering, when all the yeast has dropped out
= The yeast must still be working to take up diacetyl.
?2 What does fermenting under 10 to 15 psi mostly change?
- It makes the yeast grow faster, so the beer has more fruit esters
* It lowers ester formation, so warmer fermentation stays cleaner
- It removes the need for yeast
- It adds bitterness
= Dissolved CO2 slows yeast growth and ester production.
?3 Why is a spunding valve not enough protection on its own?
- It only works below 40°F, so it does nothing during a warm fermentation
- It leaks oxygen
* It can clog with hops or yeast, so a separate relief valve is needed
- It is too expensive
= A pressure vessel always needs a relief valve that nothing can block.
?4 You close the tank with 4 gravity points left. About how much CO2 will that add?
- 0.2 volumes
* 2 volumes
- 8 volumes
- 40 volumes
= Each point gives about half a volume: 4 x 0.5 = 2.
?5 Why does CO2 pressure lower the esters?
- It pushes the esters out through the relief valve
- It makes the beer colder
* It slows growth and the reactions that feed ester building
- It destroys the esters already formed
= Dissolved CO2 holds back reactions that release CO2, so there is less acetyl-CoA and less growth.
?6 How does a few ppm of sulfite from lager yeast help the beer?
- It adds a light bitterness that balances the malt
- It carbonates the beer
- It feeds the yeast
* It binds stale aldehydes and takes up oxygen
= Sulfite is one of the most effective natural antioxidants in beer.

## ferm-stall | Rescuing a stalled fermentation
minutes: 8
level: 2
revision: 2
! Prove it is stalled before you treat it.
! Warm and rouse first. Fresh yeast must be active when it goes in.
First make sure there is a problem. Check the gravity with a hydrometer, not only with a refractometer or a floating sensor. Compare it with what the recipe should give: a 156°F mash with a lot of crystal malt may simply be finished at 1.020.

A **fast ferment test** answers it. Take a cup of wort or beer, add plenty of yeast and keep it at 75 to 80°F for two days. The gravity it reaches is the lowest this beer can go. If your batch is there, it is done.

If it is stalled, work through these in order:
- **Warm it** to the top of the yeast's range.
- **Rouse the yeast** by swirling or with a gentle flow of CO2 from below. Never splash.
- **Add active yeast.** Make a small starter of a strong attenuating strain and pitch it at full activity. Yeast dropped straight from the fridge into alcoholic beer mostly gives up.
- **Glucoamylase** as a last resort. It turns the remaining dextrins into sugar, so the beer may end very dry.

Yeast nutrient helps before fermentation. It does little at the end, and more oxygen now only stales the beer.

Then look for the cause: low pitch, no oxygen, a sudden temperature drop, a very high gravity or a hot mash.

### The chemistry of getting stuck
**Alcohol attacks the wall.** Ethanol slips into the cell membrane and makes it leaky. Hydrogen ions flow in, and the cell spends its energy pumping them out. Ergosterol stiffens the membrane against this, but the cell could only make it at the start, when there was oxygen. So a stall on day six is often an oxygen problem from day one.

**Maltose has a door fee.** Glucose drifts into the cell freely. Maltose and maltotriose are pulled in together with a hydrogen ion, through a transporter that needs a working pump. Tired yeast can still take glucose and fails at maltose. That is why adding table sugar to a stall makes it bubble without fixing anything.

**Glucose shuts the door.** While there is a lot of glucose, yeast stops making maltose transporters. A strong beer with 20% simple sugar in the kettle trains the yeast on glucose, and it may refuse the maltose afterwards. Add large sugar doses on day two or three instead.

**What is truly unfermentable.** Dextrins with four or more glucose units, and most browning products from crystal and roasted malt. No amount of warm rousing changes that. **Glucoamylase** does, by clipping one glucose at a time from the end:

~ dextrin + H₂O → shorter dextrin + glucose
It does not know when to stop, and it stays active in the package until heat destroys it.

**Why late oxygen does not help.** After growth the yeast can no longer use it well, and oxygen goes to stale aldehydes and brings diacetyl along.

**What it means for you.** Before a big beer, plan for the end: full pitch, oxygen, nutrient with zinc, a mash at 148 to 150°F and simple sugar in stages. For the rescue, use yeast from an active starter that has already been given some of the beer, so it is used to the alcohol.
> Home: a cold night in a garage is the most common cause. Warm it and wait two days.
> Pro: compare with the brand's normal curve and act on day 2 or 3. By day 6 the options are poorer.
> Try: See how the app marks a stalled batch. | /fermentation
?1 A beer mashed at 157°F with 15% crystal malt stops at 1.019. What should you do first?
- Add glucoamylase
- Add oxygen
* Run a fast ferment test to see whether it is really finished
- Pitch a sachet of dry yeast straight from the fridge into the beer
= That wort is less fermentable, so 1.019 may be the end.
?2 What is the first treatment for a real stall?
- Add more hops
* Warm the beer and rouse the yeast
- Crash it cold
- Splash it to add fresh oxygen
= Often the yeast got cold and settled early. Warmth and movement bring it back.
?3 Why pitch rescue yeast from an active starter?
- To add water
- To cool the beer
- A starter adds the oxygen that the finished beer is missing
* Resting yeast struggles to wake up in alcohol with no oxygen
= Cells that are already fermenting carry on. Dormant ones often do not start.
?4 What is the risk of glucoamylase?
- It adds diacetyl
* The beer can end much drier than planned
- It stops the yeast, so the beer stays sweet
- It darkens the beer
= It breaks down dextrins that gave body, and the yeast ferments them.
?5 A stalled beer bubbles when you add table sugar, then stops at the same gravity. Why?
- The sugar was not sanitized
* The yeast can still take simple sugar but not maltose
- The sugar water diluted the beer, so the gravity only seemed to fall
- The beer needed more hops
= Glucose enters without energy. Maltose needs a transporter that tired yeast cannot run.
?6 When should a large dose of simple sugar go into a strong beer?
- In the mash, together with the grain
- In the boil, always
* After a day or two of fermentation
- Just before packaging
= A lot of glucose at the start switches off the uptake of maltose, which raises the risk of a stall.

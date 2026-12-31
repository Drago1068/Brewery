# Running a brewery safely
id: brewery
topic: process
audience: pro
summary: Hazards, energy, cooling, water and waste for the professional brewhouse. Useful for larger home setups too.
skill: do-co2-safety | Work safely around CO2 and closed tanks
+ Checks the CO2 meter and the ventilation before entering a cellar or cold room
+ Says why nobody enters a tank without a permit, an air test and a standby person
+ Knows what to do if someone collapses: call for help and stay out
skill: do-lockout | Lock out a machine before working on it
+ Finds every source of power, pressure and heat for the machine
+ Shuts each one off, locks and tags it, and releases what is stored
+ Tries to start the machine to prove that it is off
+ Removes only their own lock, and only when everyone is clear

## brewery-safety | The hazards that hurt people
minutes: 9
level: 1
revision: 2
! CO2 gives little warning. Ventilate, measure and never enter a tank alone.
! Lock out the power before you reach into a mill, auger or mash mixer.
Brewing looks friendly and injures people every year, mostly in the same few ways.

**CO2.** One gallon of wort gives off about 20 gallons of CO2 gas. It is heavier than air and collects in cellars, tanks and low corners. The US limit for a working day is 5,000 ppm (0.5%), and 40,000 ppm (4%) is immediately dangerous. High levels can knock you out within a breath or two. Fit alarms at knee to waist height, and never walk in to help someone who has collapsed without air supply. Many deaths in confined spaces are rescuers.

**Confined spaces.** Tanks, silos and grain bins need a permit, an air test, ventilation, a standby person and a rescue plan.

**Burns.** Boilovers, hot liquor hoses and steam. Clamp hoses, wear boots with trousers outside them and never open a manway on a hot, full kettle.

**Pressure.** Kegs and tanks need working relief valves. Release pressure before opening. Never use a damaged or plastic keg beyond its rating.

**Chemicals.** Goggles, gloves, apron, and an eyewash within ten seconds' reach. Store acid and caustic apart.

**Machines.** Lockout and tagout before any reach into moving parts.

**Lifting and slipping.** A full half-barrel keg weighs about 160 lb. Use a lift or two people. Keep floors drained.

### The chemistry of the hazards
**How much gas a tank makes.** Close to half of the fermented extract leaves as CO2. A 10-barrel batch at 12°P gives off about 90 lb. As gas that is roughly 800 cubic feet, enough to fill a room of 10 by 10 by 8 feet. At 1.5 times the weight of air, it lies on the floor like water.

**What CO2 does to you.** It is not only that oxygen is missing. In the blood CO2 turns into acid:

~ CO₂ + H₂O ⇌ H₂CO₃ ⇌ H⁺ + HCO₃⁻
Your brain steers breathing by that acid. At a few percent you breathe hard and get a headache. Near 10% you can pass out within minutes or faster, even with plenty of oxygen in the air. An oxygen meter alone is therefore not enough. Use a CO2 meter.

**Carbon monoxide** from burners is different and has no warning at all. It holds on to hemoglobin over 200 times more strongly than oxygen does, so a small amount blocks the blood for hours.

**Nitrogen** gives no signal either. It does not turn into acid, so the body does not notice that air is missing.

**Why you add caustic to water.** Dissolving sodium hydroxide releases a lot of heat. A little caustic in much water only warms it. A little water on much caustic boils and spits.

**Why bleach and acid must never meet:**

~ HOCl + H⁺ + Cl⁻ → Cl₂ + H₂O
Chlorine gas attacks the lungs at a few ppm. Ammonia with bleach makes chloramine gas, which is just as bad. Peracetic acid and caustic do not belong together either: the mix heats up and gives off oxygen.

**What it means for you.** Read the safety data sheet of each product once, with the bottle in your hand, and write on the shelf what it must not touch.
> Home: propane burners make carbon monoxide. Brew outdoors or with strong ventilation, and never in a closed garage. A fermenting chest freezer full of CO2 deserves respect too.
> Pro: hold a ten-minute safety talk each week and write down near misses.
> Try: Walk through your cellar and list where CO2 could collect. | /brews
src: Carbon dioxide exposure limits, NIOSH Pocket Guide | https://www.cdc.gov/niosh/npg/npgd0103.html
?1 A colleague is lying at the bottom of a tank that held fermenting beer. What do you do first?
- Hold your breath and climb in to pull them out as fast as you can
- Pour water into the tank
* Call for help and do not enter without air supply and a rescue plan
- Close the manway
= The gas that knocked them out will do the same to you.
?2 Where does CO2 from fermenters collect?
- High up, just under the ceiling
* Low down, near floors and in pits
- Only inside pipes
- Near hot lamps
= It is about 1.5 times as heavy as air.
?3 You must free a jam in the grain mill. What comes first?
- Reach in quickly while it is turning
- Turn down the speed
* Switch it off and lock out the power
- Ask someone to watch the switch
= A lock stops anyone from starting it by mistake.
?4 How do you mix caustic safely?
* Add the caustic slowly to water, with goggles and gloves
- Pour hot water over the dry caustic, then stir it well
- Mix it with acid first
- Use boiling water and a lid
= Water on concentrated caustic can boil and spit.
?5 Why is an oxygen meter not enough in a fermentation cellar?
- It works only outdoors
* CO2 itself is harmful before the oxygen gets low
- CO2 is lighter than oxygen and stays above the meter
- Oxygen rises when CO2 rises
= At 5% CO2 the air still has about 20% oxygen. The meter looks fine, but the acid in the blood is already dangerous.
?6 What forms when an acid cleaner meets chlorine bleach?
- Salt water only
- Hydrogen
* Chlorine gas
- Carbon monoxide
= Hydrogen ions turn hypochlorite back into chlorine gas, which burns the lungs.

## brewery-energy | Heat, cooling and glycol
minutes: 10
level: 3
revision: 2
! 1 BTU warms 1 lb of water by 1°F. A gallon weighs 8.34 lb.
! Size the chiller for the worst day: crash cooling plus peak fermentation.
**Heating.** BTU = gallons x 8.34 x rise in °F. To take 10 gallons from 60 to 160°F you need 10 x 8.34 x 100 = 8,340 BTU, plus losses. Boiling off 1 gallon takes about another 8,100 BTU. One kilowatt gives 3,412 BTU per hour.

**Get heat back.** A two-stage heat exchanger warms incoming water with the hot wort. A brew of hot wort can give about its own volume of hot liquor for the next mash. This is the largest saving in most brewhouses.

**Cooling.** 1 ton of refrigeration removes 12,000 BTU per hour. Two loads matter:
- **Fermentation heat:** about 280 BTU per pound of extract fermented. A 10 bbl batch (310 gallons) dropping from 12 to 3°P ferments roughly 200 lb of extract, so about 55,000 BTU over a few days, with a peak on day two.
- **Crash cooling:** 310 gallons x 8.34 x 30°F is about 78,000 BTU. In 24 hours that is 3,200 BTU per hour, or a quarter of a ton for one tank.

**Glycol.** Food-grade **propylene glycol** at 30 to 35% protects to about 0 to 5°F and is run at 25 to 28°F. Too strong flows badly and cools worse. Too weak can freeze in the chiller. Check it with a refractometer twice a year. Never use ethylene glycol: it is toxic.

If a tank cannot hold its temperature, check flow, solenoid and glycol temperature before you blame the chiller.

### The chemistry of heat
**Why fermentation is only warm.** Burn a glucose completely and you get about 2,800 kJ per mole. Turn it into two alcohols and about 2,730 of that is still inside the alcohol. That is why spirits burn. Yeast lives on the few percent left over, and part of that becomes the heat you have to cool:

~ sugar → alcohol + CO₂ + about 280 BTU per pound of extract
If yeast *breathed* the sugar instead, the heat would be more than twenty times as large and your tank would cook itself.

**Why boiling costs so much.** Water molecules hold on to each other. Warming a pound of water from 60 to 212°F takes 152 BTU. Tearing that pound apart into steam takes **970**. So each percent of boil-off costs as much as heating the wort by nearly 10°F. That is the reason modern kettles aim for 4 to 6%.

**Why glycol protects.** Dissolved molecules get in the way when water wants to form ice. The freezing point falls with the number of molecules, not their kind. Alcohol does the same in beer, so a 5% beer freezes near 28°F and a 10% beer near 25°F.

**Why glycol goes bad.** In warm air propylene glycol slowly oxidizes to acids, mostly lactic and acetic. The pH falls and the mix starts to eat copper and steel. Good products contain phosphate to buffer it. Test the pH with the strength. If it has dropped below about 8, ask your supplier about more inhibitor or a change.

**Set the glycol no colder than you need.** Glycol far below 28°F can freeze beer onto the tank wall. The ice layer then insulates, and cooling gets *slower*.

**What it means for you.** Cut 1% of boil-off and measure DMS and hop use before and after. If the beer passes, you save on every brew from then on.
> Home: the same sum tells you how long your element needs. 5,500 W brings 15 gallons from 60 to 160°F in about 40 minutes.
> Pro: stagger crash cooling. Two tanks on the same day decide the size of your chiller.
> Try: Check the strike water volume of a recipe and work out the BTU. | /
?1 How many BTU raise 20 gallons of water by 50°F?
- 1,000
- 4,170
* 8,340
- 16,680
= 20 x 8.34 x 50 = 8,340.
?2 Why use propylene glycol and not ethylene glycol?
- It is cheaper
- It cools better, so a smaller chiller will do
* It is food grade, while ethylene glycol is toxic
- It has a nicer color
= A leak into beer must never be able to poison anyone.
?3 What happens if the glycol mix is much too strong?
- It freezes in the chiller at a warmer temperature
* It gets thick, flows badly and carries less cold
- It becomes toxic
- Nothing changes
= More glycol means lower heat capacity and higher viscosity.
?4 Where is the largest heat saving in most brewhouses?
- Painting the kettle
- Boiling with the lid on so that no steam leaves the kettle
* Recovering heat from wort cooling for the next brew's hot water
- A smaller mash paddle
= Nearly all the heat in the hot wort can be passed on to clean water.
?5 Where does most of the energy in the sugar go during fermentation?
- Into heat
- It leaves with the CO2 gas
* It stays in the alcohol
- Into new yeast
= About 97% remains as chemical energy in the ethanol. Only a small part warms the tank.
?6 Why does evaporating 1 lb of water cost more than heating it to boiling?
- Steam is hotter than boiling water
* The molecules must be pulled apart from each other
- The sugar burns
- The kettle has to expand
= It takes 970 BTU to turn a pound into steam and only 152 to warm it from 60 to 212°F.

## brewery-environment | Water, wastewater and spent grain
minutes: 8
level: 2
revision: 2
! Keep solids and beer out of the drain. That is most of the wastewater load.
! You cannot improve a water ratio that you do not measure.
**Water use.** Small breweries often use 5 to 8 barrels of water per barrel of beer. Good ones get below 4. Cleaning and rinsing use the most. Measure with a meter on each area, stop hoses with a trigger, reuse the last rinse as the next first rinse, and recover cooling water.

**Wastewater strength.** Cities bill by volume and by strength: **BOD** (oxygen that microbes need to break it down), **TSS** (solids) and **pH**. Household wastewater has a BOD of about 200 to 300 mg/L. Beer and wort are around 100,000. A single barrel of dumped beer has about the oxygen demand of the daily wastewater of 150 people.

**Side-stream it.** Collect trub, yeast, hop sludge and first rinses in a tote instead of the drain. Farmers, digesters or composters may take it. This often lowers charges more than any treatment plant.

**pH.** Most cities want 6 to 9 or thereabouts. Collect acid and caustic rinses in one tank so that they neutralize each other. Follow your permit and do it safely.

**Spent grain** holds about 75 to 80% water and spoils within a day or two in summer. Most goes to cattle. Agree on pickup before the brew, and check the rules for animal feed.

**CO2.** Buying less starts with fixing leaks and purging sensibly. Small recovery units now exist for craft sizes.

### The chemistry down the drain
**Why beer is such strong waste.** BOD asks how much oxygen microbes need to finish the job. For alcohol you can work it out:

~ C₂H₅OH + 3 O₂ → 2 CO₂ + 3 H₂O
Each gram of alcohol calls for 2.1 g of oxygen, and each gram of sugar or dextrin for about 1.1 g. A 5% beer has about 40 g of alcohol and 35 g of extract per liter. That adds up to roughly 120 g of oxygen, or 120,000 mg/L. A river holds only 8 to 10 mg/L. One liter of beer can therefore use up the oxygen in more than 10,000 liters of river water. This is what kills fish, not the alcohol itself.

**BOD and COD.** BOD takes five days with live microbes. **COD** does it with a strong oxidizer in two hours and gives a higher number. In brewery water BOD is typically about 60 to 70% of COD, so you can steer daily by COD.

**Neutralizing.** Acid and alkali cancel each other, and salt water is left:

~ H⁺ + OH⁻ → H₂O + heat
Because pH is logarithmic, the last step is touchy: near pH 7 a small splash moves it by several units. Large tanks and slow dosing help. Waste CO2 from fermentation can neutralize caustic too. It turns into soda and cannot push the pH too low.

**Nutrients.** Yeast and trub are full of nitrogen, and acid cleaners leave phosphorus. Both feed algae, so many permits limit them.

**Spent grain sours in a day** because lactic bacteria from the husk find it warm, wet and with sugar left. Cattle can still eat it when mildly sour. Mold is a different matter, so throw moldy grain away.

**What it means for you.** Weigh the yeast and trub you collect for a week. At about 100,000 mg/L or more, each barrel you keep out of the drain is a sum you can take to whoever pays the sewer bill.
> Home: spent grain makes good compost and dog biscuits, as long as there are no hops in it. Hops are poisonous to dogs.
> Pro: put water, energy and CO2 per barrel on the wall each month.
> Try: Note the water used on your next brew day, cleaning included. | /brews
?1 What raises the strength of brewery wastewater most?
- Clean water from cooling the wort
* Beer, yeast and trub in the drain
- Rainwater
- Hand washing
= They have hundreds of times the oxygen demand of household wastewater.
?2 What does BOD measure?
- The amount of cleaning chemicals left in the water
- Its alcohol
* The oxygen microbes use to break down what is in it
- Its temperature
= High BOD overloads treatment plants, so cities charge for it.
?3 What is the cheapest first step to cut wastewater charges?
- Build a treatment plant
- Dilute the wastewater with more clean water
* Collect yeast, trub and first rinses separately
- Discharge at night
= Material that never enters the drain needs no treatment.
?4 Why should you never give dogs spent grain that contains hops?
- It makes them sleepy
* Hops can poison dogs
- It tastes too bitter
- It ferments in the bowl
= Hops can cause a dangerous rise in body temperature in dogs.
?5 Why does spilled beer harm a river?
- Its alcohol poisons the fish directly
- Its CO2 makes the river fizz
* Microbes use up the oxygen in the water to break it down
- Its hops block the light
= Beer needs over 100 g of oxygen per liter, and river water holds only about 0.01 g.
?6 What does CO2 turn leftover caustic into?
- Chlorine
* Soda, sodium carbonate or bicarbonate
- A strong acid that must be neutralized
- Pure sodium
= It is a gentle way to bring the pH down, because the result cannot become strongly acidic.

# The brewing process
id: process
topic: process
summary: How the steps fit together, the readings that matter and the math behind them.

## process-flow | From grain to glass
minutes: 5
level: 1
! Every step either makes sugar, balances it, ferments it or protects the result.
! Before the chiller, the boil protects you. After it, only your sanitation does.
Beer is made in six moves. **Milling** opens the grain. **Mashing** lets malt enzymes turn starch into sugar. **Lautering** separates the sweet wort from the husks. **Boiling** sterilizes the wort, sets the bitterness and drives off unwanted aromas. **Fermentation** turns sugar into alcohol, CO2 and most of the flavor people think of as beer. **Conditioning and packaging** clean it up, carbonate it and protect it.

Brewers split this into a hot side and a cold side. The line between them is the chiller. On the hot side a small slip usually costs efficiency or balance. On the cold side it can cost the batch, because cooled wort is ideal food for every microbe that reaches it, and finished beer goes stale when oxygen gets in.

A useful habit is to ask what each step hands to the next:
- Mash hands over a wort with a certain gravity and fermentability.
- Boil hands over a sterile wort with its bitterness set.
- Chill and pitch hand over a wort at the right temperature, with oxygen and enough yeast.
- Fermentation hands over a beer that has finished and cleaned up after itself.

When a beer goes wrong, work backwards along that chain. The fault often started one step before the place where you noticed it.
> Home: one vessel often does several jobs, so write down when each step starts and ends.
> Pro: the same steps overlap across several brews. The handover readings are what keep shifts consistent.
> Try: Open a brew day and match each tab to one of these steps. | /brews
?1 Where does the hot side end and the cold side begin?
* At the chiller
- At mash out
- At flameout
- When the yeast is pitched
= Once the wort is cooled it is no longer protected by heat, so everything after the chiller must be sanitized.
?2 What is the main job of the mash?
- To sterilize the grain
* To turn starch into sugar with malt enzymes
- To extract bitterness from the husks
- To drive off unwanted aromas before the hops go in
= Enzymes in the malt convert starch to fermentable and unfermentable sugars. Sterilizing and driving off aromas happen in the boil.
?3 A finished beer tastes thin and much drier than planned. Following the chain backwards, which step is worth checking early?
- The carbonation level
- The chill time
* The mash temperature
- The label on the keg
= Fermentability is set in the mash. A cool mash gives a more fermentable wort and a drier beer.
?4 Which slip is most likely to cost you the whole batch?
- Missing the mash temperature by 2°F
- Boiling 5 minutes too long
- Collecting half a gallon less wort than the recipe planned
* Moving cooled wort through a hose that was not sanitized
= Hot-side misses shift the balance. A cold-side contamination can ruin the beer.

## process-measure | Readings you can trust
minutes: 6
level: 1
! Cool, mix and degas the sample before you believe the number.
! Check the meter in plain water: a hydrometer should read 1.000 at its calibration temperature.
Five readings steer a brew day: temperature, pH, volume, gravity and time. Each has a common way of lying to you.

**Gravity.** A hydrometer is right only at its calibration temperature, usually 60°F or 68°F. Hot wort reads low. A refractometer needs only drops, but once alcohol is present its reading has to be corrected. CO2 bubbles lift a hydrometer and make the beer look heavier than it is, so degas fermenting samples.

**pH.** Measure at room temperature. Hot mash reads about 0.2 to 0.3 lower than the same mash cooled. Calibrate with 4.01 and 7.00 buffers on brew day and store the probe wet in storage solution.

**Temperature.** Check the thermometer in ice water (32°F, 0°C) and in boiling water, allowing for altitude. In a mash, stir and check two or three places.

**Volume.** Hot wort takes up about 4% more space than cold wort. 10 gallons at boiling is about 9.6 gallons once chilled.

**Units.** Degrees Plato is grams of sugar in 100 grams of wort. For a quick conversion, divide the gravity points by 4: 1.048 is about 12°P.
> Home: a floating hydrometer such as a Tilt is great for the shape of a fermentation. Confirm OG and FG with a careful hand reading, because foam and hops can push it off.
> Pro: log which instrument took each reading. A drifting meter shows up as a step in the data on the day it was swapped.
> Try: Correct a warm hydrometer reading in Tools. | /tools
?1 Your mash sample reads pH 5.2 at mash temperature. What will it read at room temperature?
- About 4.9
- Exactly 5.2
* About 5.4 to 5.5
- About 6.2, because cooling raises pH a lot
= A hot mash reads roughly 0.2 to 0.3 lower. Targets such as 5.2 to 5.6 are given at room temperature.
?2 A wort of 1.060 is about how many degrees Plato?
- 6
- 12
* 15
- 24
= Divide the gravity points by four: 60 / 4 = 15. The exact figure is about 14.7.
?3 Why must a refractometer reading be corrected during fermentation?
- The yeast absorbs light
* Alcohol bends light differently from sugar
- The beer is too cold to read
- CO2 bubbles raise the sugar level in the sample
= Refractometers are scaled for sugar in water. Alcohol shifts the reading upward, so FG looks higher than it really is.
?4 You have 10.0 gallons of wort at boiling. About how much is it once chilled?
* 9.6 gallons
- 10.4 gallons
- 9.0 gallons
- 10.0 gallons
= Water shrinks about 4% between boiling and room temperature.

## process-math | The brewer's math
minutes: 7
level: 2
! Points x volume stays the same when you dilute or boil down.
! Efficiency is what you got divided by what the grain could give.
Almost all brewhouse math uses one idea: **gravity points times volume is the amount of sugar**, and water does not change it. 12 gallons at 1.050 holds 12 x 50 = 600 points. Boil it down to 10 gallons and the 600 points give 1.060.

**Dilution.** V1 x P1 = V2 x P2. If you have 10 gallons at 1.066 and want 1.060, the final volume is 660 / 60 = 11 gallons, so add 1 gallon.

**Efficiency.** A pound of pale malt can give about 37 points in one gallon. 20 lb could give 740 points. If 10.5 gallons at 1.050 reach the fermenter, you got 525 points, which is 71% brewhouse efficiency. Mash efficiency counts what reaches the kettle. Brewhouse efficiency also counts what is lost to trub and hoses, so it is lower.

**Alcohol.** ABV is about (OG - FG) x 131.25. From 1.060 to 1.012 that is 6.3%. The formula reads a little low for strong beers.

**Attenuation.** (OG - FG) / (OG - 1) is the apparent attenuation: 48 / 60 = 80%.

Set your equipment profile to the efficiency you really get, not the one you would like. Then recipes hit their gravity.
> Home: a repeatable 68% beats an 80% that shows up every third batch.
> Pro: track efficiency by malt lot. A sudden drop often means a mill gap or a new lot, not the brewer.
> Try: Use the dilution calculator in Tools, then check it by hand. | /tools
?1 You collect 12 gallons at 1.045 and boil down to 10 gallons. What is the gravity?
- 1.050
* 1.054
- 1.057
- 1.038
= 12 x 45 = 540 points. 540 / 10 = 54, so 1.054.
?2 You have 5 gallons at 1.072 and want 1.060. How much water do you add?
- 0.6 gallon
* 1.0 gallon
- 1.2 gallons
- 6.0 gallons
= 5 x 72 = 360 points. 360 / 60 = 6 gallons, so add 1 gallon.
?3 A beer goes from 1.050 to 1.010. What is the apparent attenuation?
- 40%
- 75%
* 80%
- 90%
= (50 - 10) / 50 = 80%.
?4 Why is brewhouse efficiency lower than mash efficiency?
- It is measured hot
- It leaves out the sugar that the sparge rinses from the grain
* It also counts wort lost to trub, hoses and the kettle
- It uses a different sugar scale
= Mash efficiency stops at the kettle. Brewhouse efficiency counts only the sugar that reaches the fermenter.

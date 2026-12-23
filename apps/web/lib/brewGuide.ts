/** What to do about a brew-day reading that missed its target: how far off it is, the
 * usual causes, and corrective actions with amounts for this batch. Pure arithmetic on
 * the recipe's numbers, so it works while the connection is down. */
import { formatGravity } from "./gravity";
import { formatTemp, fToC, tempLabel } from "./process";
import type { EntryKey, Units } from "./brewday";

export type GuideKey = EntryKey | "rest_temperature" | "ferment_temperature";
export type Guide = { status: "ok" | "warn" | "off"; summary: string; reasons: string[]; fixes: string[] };

export type GuideContext = {
  /** Target in the stored unit: °C, SG, liters or pH. */
  target: number | null;
  units: Units;
  grainKg: number | null;
  strikeLiters: number | null;
  /** Measured if there is a reading, else planned. */
  preboilLiters: number | null;
  postboilLiters: number | null;
  fermenterLiters: number | null;
  /** Liters boiled off per minute, from the recipe. */
  boilOffPerMinute: number | null;
  /** Readings already taken, to tell dilution from poor extraction. */
  entries: Partial<Record<EntryKey, string>>;
  targets: Partial<Record<EntryKey, number | null>>;
};

const LITERS_PER_GAL = 3.785411784;
const COLD_WATER_C = fToC(60);
/** Points x liters from a kg of dry malt extract (same figure as the starter calculator). */
const DME_POINTS = 384;
/** Typical mash buffering, mEq per kg of grain per pH unit. Real grists run about 30 to 50. */
const MASH_BUFFER = 35;
const LACTIC_88_MEQ_PER_ML = 11.45;
const BAKING_SODA_MEQ_PER_G = 11.9;
const HALF_FIRST = "Add half first, stir well, and measure again after 10 minutes. The amount is an estimate; grain differs in how hard it resists.";

/** [on target within, a bit off within]; beyond the second is "off". Volumes are fractions. */
const BANDS: Record<string, [number, number]> = {
  temperature: [1.12, 2.23], // 2 and 4 °F
  ph: [0.1, 0.2],
  gravity: [0.003, 0.006],
  volume: [0.05, 0.1],
};

function kind(key: GuideKey): keyof typeof BANDS {
  if (key === "mash_ph") return "ph";
  if (key.endsWith("_liters")) return "volume";
  if (key.endsWith("temperature_c") || key.endsWith("_temperature")) return "temperature";
  return "gravity";
}

/** Water at `waterC` that moves a mash from `fromC` to `toC` (the standard infusion equation). */
export function infusionLiters(grainKg: number, mashLiters: number, fromC: number, toC: number, waterC: number): number {
  return ((toC - fromC) * (0.41 * grainKg + mashLiters)) / (waterC - toC);
}

export function guide(key: GuideKey, actual: number, c: GuideContext): Guide | null {
  const { target, units } = c;
  if (target === null || !Number.isFinite(target) || !Number.isFinite(actual)) return null;
  const type = kind(key);
  const difference = actual - target;
  // Rounded so a reading typed exactly at the edge counts as inside it.
  const size = Number((type === "volume" ? Math.abs(difference) / target : Math.abs(difference)).toFixed(4));
  const status = size <= BANDS[type][0] ? "ok" : size <= BANDS[type][1] ? "warn" : "off";
  const low = difference < 0;
  const side = low ? "below" : "above";

  const volume = (liters: number) =>
    units.volumes === "metric" ? `${liters.toFixed(1)} L` : liters < LITERS_PER_GAL ? `${((liters / LITERS_PER_GAL) * 4).toFixed(1)} qt` : `${(liters / LITERS_PER_GAL).toFixed(1)} gal`;
  const weight = (kg: number) => (units.volumes === "metric" ? `${kg.toFixed(2)} kg` : `${(kg / 0.45359237).toFixed(1)} lb`);
  const amount =
    type === "temperature" ? `${(Math.abs(difference) * (units.temps === "metric" ? 1 : 1.8)).toFixed(1)}${tempLabel(units.temps)}`
    : type === "ph" ? Math.abs(difference).toFixed(2)
    : type === "volume" ? volume(Math.abs(difference))
    : `${(Math.abs(difference) * 1000).toFixed(0)} points`;
  const shown =
    type === "temperature" ? formatTemp(target, units.temps) : type === "ph" ? target.toFixed(2) : type === "volume" ? volume(target) : formatGravity(target, units.gravity);
  const summary = status === "ok" ? `On target (${shown})` : `${amount} ${side} the ${shown} target`;
  if (status === "ok") return { status, summary, reasons: [], fixes: [] };

  const result = (reasons: string[], fixes: (string | false | null)[]): Guide => ({ status, summary, reasons, fixes: fixes.filter((f): f is string => Boolean(f)) });

  const boilMinutes = (liters: number) => (c.boilOffPerMinute && c.boilOffPerMinute > 0 ? Math.round(liters / c.boilOffPerMinute) : null);
  const boilLonger = (liters: number) => {
    const minutes = boilMinutes(liters);
    return `boil off ${volume(liters)}${minutes ? `, about ${minutes} min more` : ""}`;
  };
  const points = (sg: number) => (sg - 1) * 1000;

  switch (key) {
    case "strike_temperature_c":
      return low
        ? result(["The burner was shut off early, or the water cooled while it was moved."], [`Keep heating to ${shown} before adding grain.`])
        : result(["The burner ran past the target."], [`Wait or stir until it reads ${shown}, or stir in a little cold water.`, "Going in hot stops the enzymes that make fermentable sugar."]);

    case "rest_temperature":
    case "mash_temperature_c": {
      const water = c.strikeLiters && c.grainKg ? infusionLiters(c.grainKg, c.strikeLiters, actual, target, low ? 100 : COLD_WATER_C) : null;
      // A bigger infusion than this overfills most tuns and thins the mash too much.
      const fits = water !== null && water > 0 && water <= (c.strikeLiters ?? 0) * 0.35;
      const mashOut = target >= 74;
      if (mashOut) {
        return low
          ? result(
              ["Not enough heat or boiling water for the size of the mash."],
              [fits && `Stir in ${volume(water)} of boiling water.`, "Or heat slowly while stirring or recirculating.", "It is safe to carry on: mash out only makes the runoff easier and stops the enzymes."],
            )
          : result(
              ["Heat was left on, or too much boiling water went in."],
              [`Cut the heat and stir. ${actual > fToC(172) ? "Above about 170°F (77°C) the husks can give a harsh, tannic taste, mostly when the pH is over 5.8." : ""}`.trim(), "Start the runoff now instead of holding the full time."],
            );
      }
      return low
        ? result(
            ["Strike water was cooler than planned, or the grain was colder than the recipe assumed.", "The mash tun was not preheated and took some of the heat.", "Dry clumps or cold spots: the reading may not be the whole mash."],
            [
              "Stir well and check two or three spots before correcting.",
              fits ? `Stir in ${volume(water)} of boiling water.` : water !== null && water > 0 && "This is too far for hot water alone. Heat the mash while stirring, or pull and boil a decoction.",
              "If your tun can be heated, heat it slowly while stirring or recirculating instead.",
              "If you leave it, expect a drier beer, and hold the rest 15 to 30 min longer.",
            ],
          )
        : result(
            ["Strike water was hotter than planned, or the grain was warmer than the recipe assumed.", "Heat was left on, or the probe sits near the element.", "Hot spots: the reading may not be the whole mash."],
            [
              "Act quickly: the enzymes that make fermentable sugar fade within minutes above 158°F (70°C).",
              "Stir with the lid off and check two or three spots.",
              fits && `Stir in ${volume(water)} of cold water (about ${formatTemp(COLD_WATER_C, units.temps)}).`,
              "If you leave it, expect a fuller, sweeter beer with a higher FG.",
            ],
          );
    }

    case "mash_ph": {
      const meq = c.grainKg ? MASH_BUFFER * c.grainKg * Math.abs(difference) : null;
      const check = "First make sure the sample was cooled to room temperature and the meter was calibrated today. A hot sample reads about 0.2 to 0.3 lower.";
      return low
        ? result(
            ["Too much acid or acidulated malt.", "A lot of dark or crystal malt with soft water.", "The sample was hot, or the meter needs calibrating."],
            [check, meq !== null && `Stir in about ${(meq / BAKING_SODA_MEQ_PER_G).toFixed(0)} g of baking soda. ${HALF_FIRST}`],
          )
        : result(
            ["Alkaline water (bicarbonate) with a pale grist.", "Acid or calcium salts were missed or not stirred in.", "The sample was taken in the first 10 to 15 minutes, before the pH settled."],
            [check, meq !== null && `Stir in about ${(meq / LACTIC_88_MEQ_PER_ML).toFixed(0)} mL of 88% lactic acid. ${HALF_FIRST}`, target < actual && actual > 5.8 && "Keep the sparge water below 168°F (76°C) and stop the runoff early: a high pH pulls tannin from the husks."],
          );
    }

    case "preboil_gravity":
    case "og": {
      const atBoil = key === "preboil_gravity";
      const liters = atBoil ? c.preboilLiters : c.fermenterLiters ?? c.postboilLiters;
      const volumeKey = atBoil ? "preboil_volume_liters" : "fermenter_volume_liters";
      const measuredVolume = Number(c.entries[volumeKey]);
      const plannedVolume = c.targets[volumeKey];
      const over = measuredVolume && plannedVolume ? measuredVolume / plannedVolume - 1 : null;
      // Same sugar in more or less liquid, or really less sugar? The two have different cures.
      const watery = low && over !== null && over > BANDS.volume[0];
      const short = !low && over !== null && over < -BANDS.volume[0];
      const sampling = atBoil
        ? "The kettle was not stirred: the first runnings sit at the bottom."
        : "The sample was not mixed, or was hot. An EasyDens corrects for temperature only between 41 and 86°F (5 and 30°C).";
      if (low) {
        const wet = liters ? liters * (1 - points(actual) / points(target)) : null;
        // An hour or more of extra boil costs more flavor than it saves; extract is the better cure.
        const extra = wet === null ? null : boilMinutes(wet);
        const spare = extra !== null && extra > 45 ? null : wet;
        const dme = liters ? (points(target) - points(actual)) * liters / DME_POINTS : null;
        return result(
          watery
            ? ["There is more wort than planned, so the sugar is diluted.", sampling]
            : ["Less sugar came out of the grain than planned: a coarse crush, clumps, a fast sparge or a mash pH that was off.", ...(atBoil ? [] : ["The boil was weaker or shorter than the recipe assumes."]), sampling],
          [
            "Stir, cool a fresh sample and measure again.",
            spare !== null && spare > 0 && `To reach the target, ${boilLonger(spare)}${atBoil ? ", before the first hop addition" : ". This means going back to the kettle, so only before the yeast is pitched"}.`,
            dme !== null && `${spare === null ? "To reach the target," : "Or"} ${atBoil ? "stir in" : "boil in a little water, cool and add"} ${weight(dme)} of dry malt extract.`,
            !watery && "If this happens on most batches, lower the brewhouse efficiency in your equipment profile.",
          ],
        );
      }
      const add = liters ? liters * (points(actual) / points(target) - 1) : null;
      return result(
        short
          ? ["There is less wort than planned, so the sugar is concentrated.", sampling]
          : ["The grain gave more sugar than the recipe assumes (higher efficiency).", ...(atBoil ? [] : ["The boil was stronger or longer than planned."]), sampling],
        [
          "Stir, cool a fresh sample and measure again.",
          add !== null && `Add ${volume(add)} of ${atBoil ? "water" : "boiled and cooled water"} to bring it down to the target.`,
          "Or leave it: the beer will be a little stronger and less bitter for its strength.",
        ],
      );
    }

    case "preboil_volume_liters":
      return low
        ? result(
            ["The grain or the tun held back more than planned, or the sparge stopped early.", "A stuck or slow runoff."],
            [`Sparge with ${volume(-difference)} more water, or add it to the kettle.`, "Check the gravity after: topping up lowers it."],
          )
        : result(["More sparge water ran through than planned."], [`Boil longer before the first hops: ${boilLonger(difference)}.`, "Or stop at the flameout time and accept more beer at a lower OG."]);

    case "postboil_volume_liters":
      return low
        ? result(["The boil was harder than the recipe's boil-off rate."], [`If the gravity is high, top up with ${volume(-difference)} of boiled water.`, "Next time turn the heat down, or raise the boil-off rate in your equipment profile."])
        : result(["The boil was gentler than the recipe's boil-off rate, or it started with too much wort."], [`To reach the target, ${boilLonger(difference)}. Late hops will add more bitterness.`, "Or lower the boil-off rate in your equipment profile if this is normal for your kettle."]);

    case "fermenter_volume_liters":
      return low
        ? result(["More wort stayed with the hops and trub, or boiled off."], ["Top up with boiled and cooled water only if the OG is high.", "If this is normal for your kettle, raise the trub loss in your equipment profile."])
        : result(["Less boiled off, or less was left in the kettle."], ["Leave enough room for foam, or use a blow-off tube.", "Check the OG: extra volume usually means a lower one."]);

    case "pitch_temperature_c":
      return low
        ? result(["The wort was chilled too far, or the room is cold."], [`Warm the fermenter to ${shown} before pitching, or soon after.`, "Cold wort gives a slow start."])
        : result(["Chilling stopped early, or the cooling water is warm."], [`Keep chilling to ${shown} before you pitch.`, "If the chiller can't get there, seal it, finish in the fermentation fridge and pitch when it is down. Pitching hot gives fusel alcohol and fruity esters."]);

    case "ferment_temperature":
      return low
        ? result(["The room or fridge is too cold, or fermentation is slowing and making less heat."], ["Raise it slowly, 1 to 2°F (0.5 to 1°C) at a time.", "If the gravity has stopped dropping, gently rouse the yeast too."])
        : result(["Active yeast makes its own heat: the beer can run 5 to 10°F (3 to 6°C) above the room."], ["Cool it now, most of all in the first three days, when off-flavors are made.", "Without a fridge, stand the fermenter in a water bath with ice bottles.", "Measure the beer, not the room."]);

    case "fg":
      return low
        ? result(["A cooler or longer mash made more fermentable wort.", "A more attenuative yeast, or wild yeast or bacteria if it keeps dropping or tastes sour."], ["Check that it has stopped: the same reading 3 days apart.", "Don't bottle until it is stable."])
        : result(
            ["It may not be finished.", "The mash ran hot, or there is a lot of crystal or dark malt.", "Too little healthy yeast, too little oxygen, or a temperature drop."],
            ["Shake or stir out the gas first: bubbles make the reading wrong.", "Take a second reading in 3 days. The same number means it has stopped.", "Warm it by 3 to 5°F (2 to 3°C) and gently rouse the yeast.", "Don't bottle yet: a restart in the bottle can burst it."],
          );

    default:
      return null;
  }
}

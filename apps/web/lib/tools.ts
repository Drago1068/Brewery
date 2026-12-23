/** BeerSmith-style brewing tools. Gravity in SG, temperature in °F. */

/** Refractometer Brix to SG (unfermented wort), after the wort correction factor. */
export function brixToSg(brix: number, wcf = 1.04): number {
  const b = brix / wcf;
  return 1 + b / (258.6 - (b / 258.2) * 227.1);
}

/** Final gravity from original and current Brix during fermentation (Sean Terrill, cubic). */
export function refractometerFg(originalBrix: number, finalBrix: number, wcf = 1.04): number {
  const ob = originalBrix / wcf;
  const fb = finalBrix / wcf;
  return 1 - 0.0044993 * ob + 0.011774 * fb + 0.00027581 * ob ** 2 - 0.0012717 * fb ** 2 - 0.00000728 * ob ** 3 + 0.000063293 * fb ** 3;
}

function density(tempF: number): number {
  return 1.00130346 - 0.000134722124 * tempF + 0.00000204052596 * tempF ** 2 - 0.00000000232820948 * tempF ** 3;
}

/** Hydrometer reading taken at `sampleF`, corrected to the hydrometer's calibration temperature. */
export function hydrometerCorrection(reading: number, sampleF: number, calibrationF = 60): number {
  return reading * (density(sampleF) / density(calibrationF));
}

/** ABV % by the simple formula (BeerSmith default) and the alternate one for strong beers. */
export function abv(og: number, fg: number): { simple: number; alternate: number; attenuation: number } {
  const simple = (og - fg) * 131.25;
  const alternate = ((76.08 * (og - fg)) / (1.775 - og)) * (fg / 0.794);
  const attenuation = og > 1 ? ((og - fg) / (og - 1)) * 100 : 0;
  return { simple, alternate, attenuation };
}

/** Water to add (positive) or boil off (negative) to move `volume` of wort to `targetSg`. */
export function dilution(volume: number, currentSg: number, targetSg: number): { finalVolume: number; change: number } {
  const finalVolume = (volume * (currentSg - 1)) / (targetSg - 1);
  return { finalVolume, change: finalVolume - volume };
}

/** Parse a number typed by the brewer; undefined when blank or not a number. */
export function num(text: string): number | undefined {
  if (!text.trim()) return undefined;
  const value = Number(text.replace(",", "."));
  return Number.isFinite(value) ? value : undefined;
}

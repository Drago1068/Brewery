"""Placement quiz question bank.

Three questions per topic, one at each level: 1 foundations, 2 intermediate,
3 advanced. Every question has exactly one correct option and a short
explanation shown after the quiz. Bump QUIZ_VERSION whenever a question changes
so stored results stay tied to the questions they answered.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

QUIZ_VERSION = "placement-v1"

TOPICS = {
    "water": "Water chemistry",
    "mash": "Mashing and extraction",
    "hops": "Hops and bitterness",
    "yeast": "Yeast and fermentation",
    "sensory": "Off-flavors and sensory",
    "design": "Recipe design and styles",
    "process": "Process, sanitation and oxygen",
    "packaging": "Packaging and carbonation",
}

LEVELS = {1: "Foundations", 2: "Intermediate", 3: "Advanced"}


@dataclass(frozen=True)
class Question:
    id: str
    topic: str
    level: int
    prompt: str
    options: tuple[str, ...]
    answer: int
    explanation: str


QUESTIONS: tuple[Question, ...] = (
    # Water chemistry
    Question(
        "water-1",
        "water",
        1,
        "Which salt is usually added to accentuate a crisp, dry hop bitterness?",
        ("Calcium chloride", "Gypsum (calcium sulfate)", "Baking soda", "Table salt"),
        1,
        "Sulfate sharpens and dries out bitterness; chloride rounds and softens the malt.",
    ),
    Question(
        "water-2",
        "water",
        2,
        "Your mash pH reads 5.8 at room temperature for a pale ale. What is the usual fix?",
        (
            "Add chalk",
            "Add lactic acid or acidulated malt",
            "Raise the mash temperature",
            "Nothing; 5.8 is ideal",
        ),
        1,
        "Pale beers usually want 5.2-5.6 (room temperature). Acid brings pH down; chalk raises it.",
    ),
    Question(
        "water-3",
        "water",
        3,
        "What does residual alkalinity (RA) describe?",
        (
            "Total dissolved solids in the water",
            "How much the water's alkalinity outweighs the pH-lowering effect of its "
            "calcium and magnesium",
            "The sulfate to chloride ratio",
            "The water's pH after boiling",
        ),
        1,
        "RA = alkalinity minus the acidifying effect of calcium and magnesium; high RA suits "
        "dark grists, low RA suits pale ones.",
    ),
    # Mashing
    Question(
        "mash-1",
        "mash",
        1,
        "Mashing at 154-156 F instead of 148-150 F usually gives a beer that is:",
        ("Drier and thinner", "Fuller with a higher final gravity", "Higher in IBU", "Clearer"),
        1,
        "Higher mash temperatures favour alpha-amylase, leaving more unfermentable sugars.",
    ),
    Question(
        "mash-2",
        "mash",
        2,
        "Your measured OG keeps landing about 7 points under the recipe. What is the first "
        "thing to adjust?",
        (
            "Add more hops",
            "Lower the brewhouse efficiency in your equipment profile to what you actually get",
            "Shorten the boil",
            "Pitch more yeast",
        ),
        1,
        "Recipe tools scale grain from the efficiency you give them; set it to your measured "
        "efficiency and recipes hit their numbers.",
    ),
    Question(
        "mash-3",
        "mash",
        3,
        "Which enzyme is most active around 140-149 F and produces mostly maltose?",
        ("Alpha-amylase", "Beta-amylase", "Beta-glucanase", "Protease"),
        1,
        "Beta-amylase trims maltose from chain ends and denatures faster at higher temperatures.",
    ),
    # Hops
    Question(
        "hops-1",
        "hops",
        1,
        "Hops added for 60 minutes of boil mainly contribute:",
        ("Aroma", "Bitterness", "Color", "Body"),
        1,
        "Long boils isomerize alpha acids into bitter iso-alpha acids and drive off aroma oils.",
    ),
    Question(
        "hops-2",
        "hops",
        2,
        "Why does a whirlpool at 200 F add more bitterness than one at 170 F?",
        (
            "Hop oils dissolve better when cooler",
            "Alpha-acid isomerization speeds up sharply with temperature",
            "Hops absorb less wort when hot",
            "It doesn't; temperature has no effect",
        ),
        1,
        "Isomerization roughly halves for every ~10 C drop, so hot stands add real IBUs.",
    ),
    Question(
        "hops-3",
        "hops",
        3,
        "Heavy dry hopping can raise the final gravity and alcohol of a finished beer. Why?",
        (
            "Hop sugars ferment",
            "Hop enzymes break down residual dextrins that the yeast then ferments (hop creep)",
            "Dry hops add oxygen that speeds yeast",
            "Pellets dissolve and add extract",
        ),
        1,
        "Hop creep: amylolytic enzymes in hops create fermentable sugar, so watch for diacetyl "
        "and over-carbonation.",
    ),
    # Yeast
    Question(
        "yeast-1",
        "yeast",
        1,
        "Fermenting an ale well above its recommended temperature most often causes:",
        ("More clarity", "Fusel alcohols and excess esters", "Lower ABV", "More bitterness"),
        1,
        "Warm, fast fermentations stress yeast into hot fusel alcohols and solvent-like esters.",
    ),
    Question(
        "yeast-2",
        "yeast",
        2,
        "What is a diacetyl rest?",
        (
            "Chilling the beer to drop yeast",
            "Raising the temperature near the end of fermentation so yeast reabsorb diacetyl",
            "Adding oxygen after fermentation",
            "Resting the mash at 122 F",
        ),
        1,
        "A few degrees warmer near terminal gravity lets yeast clean up buttery diacetyl.",
    ),
    Question(
        "yeast-3",
        "yeast",
        3,
        "For a 1.070 ale, roughly what pitch rate is recommended?",
        (
            "0.25 million cells per ml per degree Plato",
            "0.75 million cells per ml per degree Plato",
            "2.0 million cells per ml per degree Plato",
            "Pitch rate doesn't depend on gravity",
        ),
        1,
        "About 0.75 M/ml/°P for ales (about 1.5 for lagers); higher gravity needs more yeast.",
    ),
    # Sensory
    Question(
        "sensory-1",
        "sensory",
        1,
        "A beer tastes like buttered popcorn. Which off-flavor is that?",
        ("Acetaldehyde", "Diacetyl", "DMS", "Oxidation"),
        1,
        "Diacetyl reads as butter or butterscotch, often with a slick mouthfeel.",
    ),
    Question(
        "sensory-2",
        "sensory",
        2,
        "A pale lager smells of cooked corn. Which process step is the usual cause?",
        (
            "Too much dry hop",
            "A weak or covered boil, or slow chilling, leaving DMS",
            "Too high a mash pH",
            "Bottling too early",
        ),
        1,
        "DMS comes from SMM in pale malts; a vigorous, uncovered boil and fast chill drive it off.",
    ),
    Question(
        "sensory-3",
        "sensory",
        3,
        "A hazy IPA turns from bright orange to a dull, muddy brown within weeks and tastes "
        "flat. What is most likely?",
        (
            "Yeast autolysis",
            "Oxidation of hop compounds from oxygen picked up after fermentation",
            "Infection by lactobacillus",
            "Too much crystal malt",
        ),
        1,
        "Hop polyphenols oxidize quickly; closed transfers and purged kegs prevent it.",
    ),
    # Recipe design
    Question(
        "design-1",
        "design",
        1,
        "What does the BU:GU ratio describe?",
        (
            "Alcohol to body",
            "Bitterness relative to original gravity (balance)",
            "Color relative to bitterness",
            "Carbonation level",
        ),
        1,
        "IBU divided by gravity points; about 0.5 is balanced, 1.0 and up reads clearly bitter.",
    ),
    Question(
        "design-2",
        "design",
        2,
        "To make a beer finish drier without changing the grain bill much, you could:",
        (
            "Add crystal malt",
            "Mash lower or replace some malt with simple sugar",
            "Use a less attenuative yeast",
            "Shorten the boil",
        ),
        1,
        "Lower mash temperatures and sugar both raise fermentability.",
    ),
    Question(
        "design-3",
        "design",
        3,
        "You change two things between batches and the beer improves. What is the problem?",
        (
            "None",
            "You can't tell which change caused the improvement",
            "The second batch will oxidize",
            "Your efficiency will drop",
        ),
        1,
        "Change one variable at a time (or run a split batch) to learn what actually works.",
    ),
    # Process
    Question(
        "process-1",
        "process",
        1,
        "After the wort is chilled, what is the main sanitation rule?",
        (
            "Only the fermenter needs sanitizing",
            "Everything that touches the cooled wort or beer must be sanitized",
            "Sanitize only if the beer is sour",
            "Rinsing with hot water is enough",
        ),
        1,
        "Hot-side equipment is protected by the boil; cold-side contact is where infections start.",
    ),
    Question(
        "process-2",
        "process",
        2,
        "When should you add oxygen to the beer?",
        (
            "At bottling for freshness",
            "Only to cooled wort just before pitching yeast",
            "During dry hopping",
            "Never at any point",
        ),
        1,
        "Yeast need oxygen at pitch to build healthy membranes; after that, oxygen stales beer.",
    ),
    Question(
        "process-3",
        "process",
        3,
        "Why do many brewers closed-transfer and purge kegs with CO2 for hop-forward beers?",
        (
            "To raise the ABV",
            "To keep dissolved oxygen in the parts-per-billion range",
            "To carbonate faster",
            "To clear the beer",
        ),
        1,
        "Even small oxygen pickup dulls hop aroma within days.",
    ),
    # Packaging
    Question(
        "packaging-1",
        "packaging",
        1,
        "Bottling before fermentation has finished risks:",
        ("Flat beer", "Over-carbonation and bottle bombs", "Higher IBU", "Clearer beer"),
        1,
        "Leftover sugar keeps fermenting in a sealed bottle; confirm a stable final gravity first.",
    ),
    Question(
        "packaging-2",
        "packaging",
        2,
        "When calculating priming sugar, why does fermentation temperature matter?",
        (
            "It changes how much sugar dissolves",
            "Beer already holds CO2 that depends on its warmest temperature after fermentation",
            "Yeast ferment sugar faster when warm",
            "It doesn't matter",
        ),
        1,
        "Residual CO2 depends on temperature; colder beer already holds more, so it needs less "
        "sugar.",
    ),
    Question(
        "packaging-3",
        "packaging",
        3,
        "To force-carbonate to 2.5 volumes at 38 F, about what regulator pressure do you need?",
        ("2-4 psi", "11-12 psi", "25-30 psi", "40 psi"),
        1,
        "Carbonation charts put 2.5 volumes at 38 F at roughly 11-12 psi.",
    ),
)


def _shuffled(question: Question) -> Question:
    """Place the correct option at a fixed, question-specific position."""
    order = list(range(len(question.options)))
    random.Random(question.id).shuffle(order)
    return replace(
        question,
        options=tuple(question.options[i] for i in order),
        answer=order.index(question.answer),
    )


QUESTIONS = tuple(_shuffled(q) for q in QUESTIONS)
BY_ID = {q.id: q for q in QUESTIONS}

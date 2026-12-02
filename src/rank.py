"""Rank exclusively from LLM assessments."""

from collections import Counter


def weighted(scores, weights):
    return sum(scores[key] * weight for key, weight in weights.items()) / sum(
        weights.values())


def discovery_choices(assessments, settings, excluded):
    """Search assignments jointly so a strong paper can fill its best slot."""
    slots = settings["discovery"]
    penalty = settings["diversity_penalty"]
    mix = settings["suitability_weight"]
    beams = [(0, (), frozenset(excluded), Counter())]

    for slot, rules in slots.items():
        weights = rules.get("weights", settings["discovery_weights"])
        candidates = []
        for identifier, assessment in assessments.items():
            suitability = assessment["discovery"][slot]
            scores = assessment["scores"]
            if (identifier in excluded
                    or suitability < rules["min_suitability"]
                    or scores["relevance"] > rules.get("max_relevance", 10)):
                continue

            utility = mix * suitability + (1 - mix) * weighted(
                scores, weights)
            topic = assessment["primary"].strip().casefold()
            candidates.append((utility, identifier, topic))

        expanded = []
        for utility, choices, used, topics in beams:
            expanded.append((utility, choices, used, topics))
            for score, identifier, topic in candidates:
                if identifier in used:
                    continue

                value = utility + score - penalty * topics[topic]
                expanded.append((value, choices + ((identifier, slot),),
                                 used | {identifier}, topics + Counter(
                                     {topic: 1})))

        beams = sorted(expanded, key=lambda row: (-len(row[1]), -row[0],
                                                 row[1]))[:64]

    return list(beams[0][1])


def rank(assessments, settings):
    """Select regular recommendations and assign distinct discovery slots.

    Parameters
    ----------
    assessments : dict
        Validated assessments indexed by canonical arXiv identifier.
    settings : dict
        Ranking weights, thresholds, diversity settings and discovery rubrics.

    Returns
    -------
    choices : list of tuple
        Canonical identifier and recommendation type for each selected paper.
    """
    candidates = []
    for identifier, assessment in assessments.items():
        scores = assessment["scores"]
        if scores["relevance"] >= settings["min_relevance"]:
            score = weighted(scores, settings["regular_weights"])
            topic = assessment["primary"].strip().casefold()
            candidates.append((score, identifier, topic))

    regular = []
    topics = Counter()
    while candidates and len(regular) < settings["regular_limit"]:
        order = []
        for score, identifier, topic in candidates:
            penalty = settings["diversity_penalty"] * topics[topic]
            if score >= settings["exceptional_score"]:
                penalty = 0
            order.append((-(score - penalty), -score, identifier, topic))

        _, negative_score, identifier, topic = min(order)
        candidates.remove((-negative_score, identifier, topic))
        regular.append((identifier, "regular"))
        topics[topic] += 1

    excluded = {identifier for identifier, _ in regular}
    return regular + discovery_choices(assessments, settings, excluded)

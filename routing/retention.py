"""Deterministic clipping attribution used when a replay borrows an on-air tick.

Service-wide policy ``hebu-proportional-retain-v1``:

1. The source tick's signed send contributions are summed into exactly three
   groups: the public background (speaker is ``None``) and one group per roster
   speaker. The source public value is that precise total clamped to
   ``[-100, 100]``.
2. Without clipping every group keeps its original signed value.
3. When the total is clipped, only groups whose sign matches the clipping
   direction (positive groups for an upward clip, negative groups for a
   downward clip) may be reduced toward zero. Opposite-sign groups and groups
   that were zero keep their original values. A group is never reduced past
   zero.
4. The required reduction is the absolute value of the clipped amount. It is
   split across the eligible groups in proportion to their absolute original
   values. Each eligible group first receives ``floor(need * |value| /
   eligible_total)`` units of reduction; the remaining units are handed out one
   by one to the groups with the largest remainder
   ``(need * |value|) % eligible_total``. Ties are broken by the fixed group
   order ``(background, speaker_a, speaker_b)`` and, within that order, the
   first remaining unit goes to the earliest group. All arithmetic is exact
   integer arithmetic; there are no floating point steps.
5. The three retained integers always sum to the source tick's broadcast
   public value.
"""

from dataclasses import dataclass

from onair.facts import MixFacts

CLIP_LIMIT = 100

#: Published identifier of the single service-wide attribution rule.
REPLAY_POLICY = 'hebu-proportional-retain-v1'


@dataclass(frozen=True)
class GroupRetention:
    background: int
    speakers: tuple[tuple[str, int], ...]

    def as_dict(self) -> dict:
        return {'background': self.background, 'speakers': dict(self.speakers)}


def group_source_contributions(facts: MixFacts, speakers: tuple[str, str]) -> dict[str | None, int]:
    groups: dict[str | None, int] = {None: 0, speakers[0]: 0, speakers[1]: 0}
    for send in facts.contributions:
        owner = send.speaker
        if owner not in groups:
            owner = None
        groups[owner] += send.value
    return groups


def _allocate_reduction(need: int, values: list[int]) -> list[int]:
    eligible_total = sum(abs(value) for value in values)
    weighted = [(need * abs(value), index) for index, value in enumerate(values)]
    bases = [weight // eligible_total for weight, _ in weighted]
    remainder = need - sum(bases)
    ranked = sorted(
        range(len(values)),
        key=lambda index: (weighted[index][0] % eligible_total, -index),
        reverse=True,
    )
    reductions = bases[:]
    for step in range(remainder):
        reductions[ranked[step]] += 1
    return reductions


def retain_groups(facts: MixFacts, speakers: tuple[str, str], public: int) -> GroupRetention:
    groups = group_source_contributions(facts, speakers)
    ordered_names: list[str | None] = [None, speakers[0], speakers[1]]
    values = [groups[name] for name in ordered_names]
    total = sum(values)
    # clipped is nonzero only when the precise total was clamped; its sign is
    # the clipping direction (+1 upward, -1 downward).
    if total == public:
        clipped = 0
    elif total > CLIP_LIMIT:
        clipped = 1
    else:
        clipped = -1
    if clipped != 0:
        eligible = [
            index
            for index, value in enumerate(values)
            if value != 0 and (value > 0) == (clipped > 0)
        ]
        if eligible:
            need = abs(total - public)
            reductions = _allocate_reduction(need, [values[index] for index in eligible])
            for index, reduction in zip(eligible, reductions):
                values[index] -= clipped * reduction
    return GroupRetention(
        values[0], tuple((ordered_names[index], values[index]) for index in (1, 2))
    )

from onair.facts import MixFacts, SendContribution, freeze_mix_facts
from onair.inputs import TickInput
from routing.gain import apply_gain
from routing.groups import active_channels
from routing.scenes import RoutingScene


def clamp_sample(value: int) -> int:
    return min(100, max(-100, value))


def mix_tick(scene: RoutingScene, input_tick: TickInput) -> MixFacts:
    return freeze_mix_facts(
        SendContribution(
            channel.name,
            channel.speaker,
            apply_gain(input_tick.samples[channel.name], channel.gain),
        )
        for channel in active_channels(scene.channels)
    )

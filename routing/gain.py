from show.errors import BusinessError


def validate_gain(value: object) -> int:
    if type(value) is not int:
        raise BusinessError(400, 'invalid_gain', 'Each channel needs an integer gain')
    return value


def apply_gain(sample: int, gain: int) -> int:
    return sample * gain

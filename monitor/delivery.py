from sqlite3 import Connection

from monitor.receipts import ListenReceipt, find_receipt, require_same_request, store_receipt
from monitor.seats import get_binding
from onair.facts import MixFacts
from onair.mix import clamp_sample
from onair.reads import get_monitor_facts
from show.errors import BusinessError
from show.lifecycle import require_session
from show.requests import require_fields, validate_tick_number
from show.roster import validate_identifier


def calculate_monitor_sample(facts: MixFacts, speaker: str) -> int:
    own = sum(send.value for send in facts.contributions if send.speaker == speaker)
    return clamp_sample(facts.total - own)


def listen(db: Connection, payload: dict) -> dict:
    require_fields(payload, 'show', 'tick', 'seat', 'request')
    show = validate_identifier(payload['show'], 'show')
    tick = validate_tick_number(payload['tick'])
    seat = validate_identifier(payload['seat'], 'seat')
    request = validate_identifier(payload['request'], 'request')
    require_session(db, show)

    previous = find_receipt(db, show, request)
    if previous is not None:
        require_same_request(previous, tick, seat)
        return previous.payload()

    facts = get_monitor_facts(db, show, tick)
    if facts is None:
        raise BusinessError(404, 'tick_not_published', 'This tick has no formal publication')
    binding = get_binding(db, show, seat)
    if binding is None:
        raise BusinessError(404, 'seat_unbound', 'This monitor seat has no binding')
    receipt = ListenReceipt(
        show, request, tick, seat, binding.speaker, calculate_monitor_sample(facts, binding.speaker)
    )
    store_receipt(db, receipt)
    return receipt.payload()

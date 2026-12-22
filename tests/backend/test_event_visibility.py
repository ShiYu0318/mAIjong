import pytest

from backend.ws.view import visible_event
from engine.actions import Action, ActionType, encode_action


@pytest.mark.parametrize('seat', [None, 0, 2, 3])
def test_concealed_kong_hides_tile_and_encoded_action_from_other_views(seat):
    event = {'type': 'KONG', 'player': 1, 'kind': 'AN_KONG', 'tile': 7,
             'action_id': encode_action(Action(ActionType.KONG, 7))}
    result = visible_event(event, seat)
    assert result['tile'] is None
    assert result['action_id'] is None
    assert event['tile'] == 7 and event['action_id'] is not None


def test_owner_keeps_concealed_kong_action_and_public_kongs_remain_visible():
    event = {'type': 'KONG', 'player': 1, 'kind': 'AN_KONG', 'tile': 7,
             'action_id': encode_action(Action(ActionType.KONG, 7))}
    assert visible_event(event, 1) == event
    event['kind'] = 'MING_KONG'
    assert visible_event(event, 0) == event


def test_other_players_private_events_do_not_expose_action_ids():
    event = {'type': 'DRAW', 'player': 1, 'private': True, 'tile': 7, 'action_id': 7}
    assert visible_event(event, 0)['action_id'] is None
    assert visible_event(event, 1) == event


def test_only_the_player_who_may_claim_a_discard_is_told():
    from backend.ws.view import masked_state
    from engine.game import Phase, acting_players, apply_action, get_legal_actions, new_game

    seen = 0
    for seed in range(12):
        s = new_game(seed=seed)
        while s.phase is not Phase.ENDED:
            acting = acting_players(s)
            for seat in (None, 0, 1, 2, 3):
                shown = masked_state(s, seat)["acting"]
                if s.phase is Phase.DISCARD:
                    assert shown == [s.turn]  # whose turn it is, everyone sees
                else:
                    seen += 1
                    assert shown == ([seat] if seat in acting else [])
            assert masked_state(s, None, reveal_all=True)["acting"] == acting  # replays
            s, events = apply_action(s, acting[0], get_legal_actions(s, acting[0])[-1])
            for ev in events:
                if ev["type"] == "PASS":
                    assert visible_event(ev, ev["player"]) == ev
                    assert visible_event(ev, (ev["player"] + 1) % 4) is None
                    assert visible_event(ev, None) is None
    assert seen

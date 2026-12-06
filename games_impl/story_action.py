from domain.state_condition import StateCondition


def story_action(order, action_id, label, location, text, *, requires=(), excludes=(), move=None,
                 add=(), remove=(), predicate=None, effect=None, consumes_turn=True) -> StateCondition:
    return StateCondition(
        order, action_id, label, location, set(), set(requires), set(excludes),
        move, set(add), set(remove), text, predicate=predicate, effect=effect, consumes_turn=consumes_turn,
    )

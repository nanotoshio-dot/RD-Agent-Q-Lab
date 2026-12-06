import pytest


class MockBackend:
    def __init__(self):
        self.messages = []

    def _add_json_in_prompt(self, new_messages):
        self.messages.append("JSON_ADDED")


def test_json_added_once():
    backend = MockBackend()
    try_n = 3
    json_added = False
    new_messages = ["msg1"]

    for _ in range(try_n):
        if not json_added:
            backend._add_json_in_prompt(new_messages)
            json_added = True

    assert backend.messages.count("JSON_ADDED") == 1


@pytest.mark.offline
def test_an_empty_truncated_answer_is_asked_again_not_continued():
    """A reasoning model that spends max_tokens on hidden reasoning returns no text: ask again, keep no 'None'."""
    from rdagent.oai.backend.base import APIBackend

    replies = [("", "length"), ('{"a": 1}', "stop")]
    seen = []

    class Fake(APIBackend):
        def _create_chat_completion_inner_function(self, messages, response_format=None, **kwargs):
            seen.append([m["content"] for m in messages])
            return replies.pop(0)

    Fake.__abstractmethods__ = frozenset()  # only the continuation loop is exercised
    backend = Fake.__new__(Fake)
    backend.use_chat_cache = backend.dump_chat_cache = False
    out = APIBackend._create_chat_completion_auto_continue(backend, [{"role": "user", "content": "give json"}])
    assert out == '{"a": 1}' and replies == []
    assert seen[1] == ["give json"]  # the empty answer was not sent back as an assistant turn

import json
from unittest.mock import patch

import pytest

from scripts.integration import magnitude_flash_preflight as runner


@pytest.mark.parametrize('tokens_per_repeat', [1, 2])
def test_fit_counts_template_and_corrects_filler_length(tokens_per_repeat):
    def build(repetitions):
        return ' birch' * repetitions, 'ALPHA'

    def count(prompt, output_limit):
        assert output_limit == 64
        return 100 + prompt.count(' birch') * tokens_per_repeat

    prompt, expected, predicted = runner.fit_chat_prompt(build, count, 64000, 65536, 64)

    assert expected == 'ALPHA'
    assert abs(predicted - 64000) <= 16
    assert predicted == count(prompt, 64)


def test_impossible_budget_does_not_call_runtime_tokenizer():
    with pytest.raises(ValueError, match='do not fit'):
        runner.fit_chat_prompt(None, None, 65000, 65536, 1024)


def test_strata_counts_the_same_chat_payload_used_for_inference():
    payload = runner.request_payload('flash', 'return one marker', 64)
    with patch.object(runner, 'command', return_value='{"count":84}') as command:
        assert runner.strata_count_chat('http://127.0.0.1:8080', payload) == 84

    assert command.call_args.args[-1].endswith('/tokenize')
    assert json.loads(command.call_args.kwargs['stdin']) == payload


def test_9b_rejects_inference_usage_that_disagrees_with_preflight():
    def request(prompt, *_):
        _, expected = runner.independent_prompt(0, 1000)
        return {'usage': {'prompt_tokens': 1999}, 'seconds': 1}, expected

    def count(prompt, _):
        return prompt.count(' oak') + 1000

    result = {}
    with patch.object(runner, 'nvme_bytes', return_value=0):
        runner.independent_workload(request, count, 1, 2000, 4096, result)

    trial = result['capacity_trial']
    assert trial['passed'] == 0
    assert trial['chats'][0]['preflight_prompt_tokens'] == 2000
    assert not trial['chats'][0]['token_count_matches']

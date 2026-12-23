import json
from unittest.mock import MagicMock, patch

import httpx
from django.test import TestCase
from google.genai import errors

from mock.ai import evaluation, gemini, results

from .support import (
    ANSWER,
    gemini_evaluation,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)


class EvaluationParsingTests(TestCase):
    def test_json_is_parsed_and_clamped(self):
        raw = json.dumps({'feedback': 'Nice', 'score': 150, 'clarity': 12, 'relevance': 8, 'confidence': 7,
                          'conciseness': 6, 'problem_solving': 5, 'strengths': ['a'], 'improvements': ['b']})
        result = results.parse_evaluation(raw)
        self.assertEqual(result['score'], 100.0)
        self.assertEqual(result['breakdown']['clarity'], 10.0)
        self.assertTrue(result['feedback'].endswith('Score: 100.0%.'))
        self.assertEqual(result['strengths'], ['a'])

    def test_plain_text_fallback(self):
        result = results.parse_evaluation('Feedback: decent. Score: 63.5%')
        self.assertEqual(result['score'], 63.5)

    def test_reply_without_a_score_is_not_graded(self):
        for reply in ('no score here', '', None, '[]'):
            result = results.parse_evaluation(reply)
            self.assertIsNone(result['score'], reply)
            self.assertFalse(result['graded'])

    def test_coherent_check(self):
        self.assertTrue(evaluation.is_incoherent('asdf'))
        self.assertTrue(evaluation.is_incoherent('12345 67890 !!!! ####'))
        self.assertFalse(evaluation.is_incoherent('I use select_related for foreign keys and prefetch_related.'))
        self.assertFalse(evaluation.is_incoherent('Indexes speed up lookups.'))

    def test_incoherent_answers_skip_the_ai(self):
        with patch.object(gemini, 'get_client') as client:
            result = evaluation.evaluate_response('Q?', 'asdf')
            client.assert_not_called()
        self.assertEqual(result['score'], 0.0)


def gemini_error(code, **detail):
    return errors.APIError(code, {'error': {'code': code, 'message': 'Sorry', 'details': [detail] if detail else []}})


class GradingRetryTests(TestCase):
    def grade(self, *replies):
        client = MagicMock()
        client.models.generate_content.side_effect = replies
        with patch.object(gemini, 'get_client', return_value=client), patch.object(gemini.time, 'sleep') as sleep:
            result = evaluation.evaluate_response('How would you design a URL shortener?', ANSWER)
        return result, client.models.generate_content.call_count, [c.args[0] for c in sleep.call_args_list]

    def test_temporary_problems_get_a_second_try(self):
        for error, wait in ((gemini_error(503), 2), (gemini_error(429), 2), (gemini_error(429, retryDelay='6s'), 6),
                            (httpx.ConnectError('no network'), 2)):
            result, calls, waits = self.grade(error, gemini_evaluation())
            self.assertEqual((result['score'], calls, waits), (70.0, 2, [wait]), error)

    def test_only_one_retry(self):
        result, calls, _ = self.grade(gemini_error(503), gemini_error(503), gemini_evaluation())
        self.assertIsNone(result['score'])
        self.assertEqual(calls, 2)

    def test_no_retry_when_it_would_not_help(self):
        for error in (gemini_error(400), gemini_error(403), gemini_error(429, retryDelay='41s'),
                      gemini_error(429, quotaId='GenerateRequestsPerDayPerProjectPerModel-FreeTier', retryDelay='3s'),
                      RuntimeError('no key')):
            result, calls, waits = self.grade(error, gemini_evaluation())
            self.assertIsNone(result['score'])
            self.assertEqual((calls, waits), (1, []), error)

    def test_no_extra_call_when_the_first_works(self):
        self.assertEqual(self.grade(gemini_evaluation(), gemini_evaluation())[1:], (1, []))


class FollowUpEvaluationTests(TestCase):
    def setUp(self):
        self.client_mock = MagicMock()
        patcher = patch.object(gemini, 'get_client', return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.context = {'round_name': 'Core technical', 'round_purpose': 'Core skills.',
                        'competencies': ['technical depth'], 'allow_follow_up': True, 'thread': []}

    def call(self, **overrides):
        return evaluation.evaluate_response('How would you design a URL shortener?', ANSWER,
                                     context={**self.context, **overrides})

    def test_follow_up_is_returned_from_the_same_call(self):
        self.client_mock.models.generate_content.return_value = gemini_evaluation(
            'Why Redis, and what happens to the cache when a link is deleted?')
        result = self.call()
        self.assertEqual(result['follow_up'], 'Why Redis, and what happens to the cache when a link is deleted?')
        self.assertEqual(self.client_mock.models.generate_content.call_count, 1)
        kwargs = self.client_mock.models.generate_content.call_args.kwargs
        self.assertIn('ONE follow-up question', kwargs['contents'])
        self.assertIn('Interview round: Core technical (Core skills.). It tests: technical depth', kwargs['contents'])
        self.assertIn('follow_up', kwargs['config'].response_schema['properties'])

    def test_follow_up_is_dropped_when_not_allowed(self):
        self.client_mock.models.generate_content.return_value = gemini_evaluation('Tell me more?')
        result = self.call(allow_follow_up=False)
        self.assertEqual(result['follow_up'], '')
        self.assertIn('Do not ask a follow-up', self.client_mock.models.generate_content.call_args.kwargs['contents'])

    def test_bad_follow_ups_are_dropped(self):
        asked = ['How would you design a URL shortener?']
        self.assertEqual(results.clean_follow_up('', asked), '')
        self.assertEqual(results.clean_follow_up('why ' * 40, asked), '')
        self.assertEqual(results.clean_follow_up('How would you design the URL shortener?', asked), '')
        self.assertEqual(results.clean_follow_up('  "What would you cache first?" ', asked), 'What would you cache first?')

    def test_earlier_answers_are_sent_as_data(self):
        self.client_mock.models.generate_content.return_value = gemini_evaluation()
        self.call(thread=[{'question': 'How would you design a URL shortener?', 'answer': 'With a hash.'}])
        prompt = self.client_mock.models.generate_content.call_args.kwargs['contents']
        self.assertIn('<<<EARLIER', prompt)
        self.assertIn('Candidate: With a hash.', prompt)

    def test_nonsense_answers_get_no_follow_up_and_no_call(self):
        result = evaluation.evaluate_response('Question?', 'asdf qwer', context=self.context)
        self.assertEqual(result['follow_up'], '')
        self.client_mock.models.generate_content.assert_not_called()

    def test_gemini_failure_gives_no_follow_up(self):
        self.client_mock.models.generate_content.side_effect = RuntimeError('down')
        result = self.call()
        self.assertEqual(result['follow_up'], '')
        self.assertIsNone(result['score'])
        self.assertFalse(result['graded'])

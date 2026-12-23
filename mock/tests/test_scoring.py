import json
from unittest.mock import MagicMock, patch

from django.test import TestCase

from mock.ai import code_review, evaluation, gemini
from mock.coding import catalog
from mock.interviews import plans, scoring
from mock.interviews.scoring import calculate_scores

from .support import (
    AJAX,
    ANSWER,
    SETUP,
    entry,
    fake_evaluation,
    fake_plan,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)


class ScoringTests(TestCase):
    def test_intro_weighs_five_percent_and_questions_share_95(self):
        data = [{'score': 80.0}] + [{'score': 70.0}] * 10
        overall, average = calculate_scores(data)
        self.assertEqual(overall, 70.5)
        self.assertEqual(average, 70.9)

    def test_score_is_read_from_text_when_missing(self):
        data = [{'feedback': 'Feedback: ok. Score: 100%.'}, {'feedback': 'Feedback: ok. Score: 50%.'}]
        overall, _ = calculate_scores(data)
        self.assertEqual(overall, 52.5)

    def test_empty(self):
        self.assertEqual(calculate_scores([]), (0.0, 0.0))


class CodingScoreTests(TestCase):
    def test_mix(self):
        self.assertEqual(scoring.coding_score(4, 8, 50), 50)
        self.assertEqual(scoring.coding_score(8, 8, 50), 80)
        self.assertEqual(scoring.coding_score(0, 8, 100), 40)
        self.assertEqual(scoring.coding_score(None, 8, 65), 65)     # tests did not run
        self.assertEqual(scoring.coding_score(2, 8, None), 25)      # no review
        self.assertIsNone(scoring.coding_score(None, 8, None))

    def test_results_from_the_browser_are_checked(self):
        problem = catalog.PROBLEMS['busy-times']            # 7 tests
        self.assertEqual(code_review.read_test_results('1101111', problem), [True, True, False, True, True, True, True])
        for bad in (None, '', '1', '11111111', '1' * 5000, '99', '-1', '111111a', '111 111', '1111111\n', '٠٠٠٠٠٠٠'):
            self.assertIsNone(code_review.read_test_results(bad, problem), bad)


class FollowUpScoringTests(TestCase):
    def test_follow_ups_are_averaged_into_their_main_question(self):
        data = [{'score': 80.0},                                  # introduction
                {'score': 60.0}, {'score': 100.0, 'is_follow_up': True},   # main A = 80
                {'score': 60.0}]                                  # main B = 60
        overall, average = calculate_scores(data)
        # 0.80 * 5 + 0.80 * 47.5 + 0.60 * 47.5 = 4 + 38 + 28.5
        self.assertEqual(overall, 70.5)
        self.assertEqual(average, 73.3)


class SkillAndStarTests(TestCase):
    def setUp(self):
        self.client_mock = MagicMock()
        patcher = patch.object(gemini, 'get_client', return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def reply(self, **extra):
        self.client_mock.models.generate_content.return_value = MagicMock(text=json.dumps({
            'feedback': 'Good.', 'score': 70, **{c: 7 for c in scoring.CRITERIA},
            'strengths': [], 'improvements': [], 'follow_up': '', **extra}))

    def test_skills_are_clamped_and_unknown_ones_ignored(self):
        self.reply(skills=[{'name': 'Teamwork', 'score': 14, 'reason': 'Helped a colleague'},
                           {'name': 'teamwork', 'score': 1, 'reason': 'duplicate'},
                           {'name': 'cooking', 'score': 9, 'reason': 'not in this round'},
                           {'name': 'ownership', 'score': 'high', 'reason': 'not a number'}, 'junk'])
        result = evaluation.evaluate_response('Q?', ANSWER, context={'competencies': ['ownership', 'teamwork']})
        self.assertEqual(result['skills'], [{'name': 'teamwork', 'score': 10.0, 'reason': 'Helped a colleague'}])

    def test_level_role_and_difficulty_are_in_the_prompt(self):
        self.reply()
        evaluation.evaluate_response('Q?', ANSWER, context={
            'job_role': 'Backend Developer', 'level': 'Junior (1-3 yrs)',
            'level_expectation': plans.LEVEL_EXPECTATIONS['junior'], 'difficulty': 'medium'})
        self.assertEqual(self.client_mock.models.generate_content.call_count, 1)
        prompt = self.client_mock.models.generate_content.call_args.kwargs['contents']
        for text in ('Role: Backend Developer.', 'Junior (1-3 yrs)', plans.LEVEL_EXPECTATIONS['junior'],
                     'Question difficulty: medium'):
            self.assertIn(text, prompt)
        self.assertEqual(set(plans.LEVEL_EXPECTATIONS), set(plans.LEVELS))

    def test_star_is_only_returned_when_asked_for(self):
        star = {'situation': 'clear', 'task': 'PARTIAL', 'action': 'great', 'result': 'missing', 'tip': 'Add numbers.'}
        self.reply(star=star)
        result = evaluation.evaluate_response('Q?', ANSWER, context={'check_star': True})
        self.assertEqual(result['star'], {'situation': 'clear', 'task': 'partial', 'action': 'missing',
                                          'result': 'missing', 'tip': 'Add numbers.'})
        self.assertIsNone(evaluation.evaluate_response('Q?', ANSWER, context={})['star'])
        schema = self.client_mock.models.generate_content.call_args.kwargs['config'].response_schema
        self.assertNotIn('star', schema['properties'])

    def test_star_rounds(self):
        with patch('mock.interviews.views.generate_interview_plan', return_value=(fake_plan('full_loop'), None)), \
                patch('mock.interviews.answers.evaluate_response', return_value=fake_evaluation()) as evaluate:
            self.client.post('/interview_form/', {**SETUP, 'interviewType': 'full_loop'})
            for item in fake_plan('full_loop'):
                evaluate.return_value = fake_evaluation()
                self.client.post('/interview_start/', {'textAnswer': 'I have done this before.'}, **AJAX)
                context = evaluate.call_args.kwargs['context']
                self.assertEqual(context['check_star'], item['round_key'] == 'behavioral', item['round_key'])
                self.assertEqual(context['job_role'], 'Developer')

    def test_star_is_combined_over_follow_ups(self):
        main = {'star': {'situation': 'clear', 'task': 'missing', 'action': 'partial', 'result': 'missing', 'tip': 'A'}}
        follow_up = {'star': {'situation': 'missing', 'task': 'partial', 'action': 'clear', 'result': 'missing', 'tip': 'B'}}
        self.assertEqual(scoring.combine_star([main, follow_up]),
                         {'situation': 'clear', 'task': 'partial', 'action': 'clear', 'result': 'missing', 'tip': 'B'})
        self.assertIsNone(scoring.combine_star([{'star': None}, {}]))

    def test_nonsense_answers_count_as_zero_for_skills_and_star(self):
        result = evaluation.evaluate_response('Q?', 'asdf', context={'competencies': ['ownership'], 'check_star': True})
        self.assertEqual(result['skills'][0]['score'], 0.0)
        self.assertEqual(result['star']['result'], 'missing')
        self.assertTrue(result['graded'])


def verdict_for(*scores, planned=None):
    """Verdict for one-question rounds with these scores."""
    entries = [entry('intro', 0)] + [entry(f'r{i}', s) for i, s in enumerate(scores)] + [entry('closing', 0)]
    plan = [{'round_key': f'r{i}', 'round_name': f'R{i}'} for i in range(planned or len(scores))]
    return scoring.decide_verdict(scoring.round_results(entries, plan))


class ReportScoringTests(TestCase):
    def test_worked_example(self):
        entries = [entry('intro', 80), entry('core', 60, skills=[{'name': 'accuracy', 'score': 6, 'reason': ''}]),
                   entry('core', 100, follow_up=True, skills=[{'name': 'accuracy', 'score': 9, 'reason': ''}]),
                   entry('core', 60), entry('star', 50), entry('closing', 0)]
        report = scoring.build_report(entries)
        # core = mean(mean(60, 100), 60) = 70; star = 50; committee = 60, without intro and closing
        self.assertEqual({r['key']: r['score'] for r in report['rounds']},
                         {'intro': 80, 'core': 70, 'star': 50, 'closing': 0})
        self.assertEqual(report['committee_score'], 60)
        self.assertEqual(report['verdict'], 'borderline')
        self.assertEqual(report['skills'], [{'name': 'accuracy', 'score': 7.5, 'ratings': 2}])
        # 0.05*80 + 0.2375*(80 + 60 + 50 + 0)
        self.assertEqual(report['overall_score'], 49.1)

    def test_ungraded_answers_are_left_out(self):
        entries = [entry('intro', 80), entry('core', 70), entry('core', None)]
        self.assertEqual(calculate_scores(entries), (70.5, 75.0))   # 5% * 80 + 95% * 70
        self.assertEqual(calculate_scores([entry('intro', None), entry('core', 70)]), (70.0, 70.0))
        self.assertEqual(calculate_scores([entry('core', None)]), (0.0, 0.0))
        report = scoring.build_report(entries)
        self.assertEqual(report['rounds'][1]['score'], 70)
        details = scoring.question_details(entries)
        self.assertIsNone(details[1]['questions'][1]['score'])

    def test_verdict_bands_and_edges(self):
        for score, expected in ((100, 'strong_hire'), (85, 'strong_hire'), (84.99, 'hire'), (70, 'hire'),
                                (69.99, 'borderline'), (55, 'borderline'), (54.99, 'no_hire'), (40, 'no_hire'),
                                (39.99, 'strong_no_hire'), (0, 'strong_no_hire')):
            self.assertEqual(verdict_for(score, score)[0], expected, score)

    def test_a_weak_round_limits_the_verdict(self):
        verdict, committee, reason = verdict_for(100, 100, 39)
        self.assertEqual(verdict, 'borderline')
        self.assertIn('R2', reason)
        self.assertEqual(verdict_for(100, 100, 40)[0], 'hire')          # exactly 40 is not weak
        self.assertEqual(verdict_for(45, 60, 30)[0], 'no_hire')         # the cap never raises a verdict

    def test_strong_hire_needs_every_round_at_70(self):
        self.assertEqual(verdict_for(100, 100, 69)[0], 'hire')
        self.assertEqual(verdict_for(100, 100, 70)[0], 'strong_hire')

    def test_not_enough_answers(self):
        self.assertEqual(verdict_for(90, planned=3)[0], 'not_enough')
        self.assertEqual(verdict_for(90, planned=2)[0], 'strong_hire')   # exactly half
        self.assertEqual(verdict_for(90, None, None)[0], 'not_enough')   # not graded
        blank = [entry('core', 90)] + [entry('core', 0, answered=False)] * 2
        self.assertEqual(scoring.build_report(blank)['verdict'], 'not_enough')
        self.assertEqual(scoring.build_report([entry('intro', 90)])['verdict'], 'not_enough')

    def test_entries_from_before_rounds_still_work(self):
        report = scoring.build_report([{'question': 'Q?', 'response': 'A', 'feedback': 'Feedback: ok. Score: 60%.'}])
        self.assertEqual(report['rounds'][0]['name'], 'Interview')
        self.assertEqual(report['overall_score'], 5 * 0.6)

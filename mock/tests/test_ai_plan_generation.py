from unittest.mock import MagicMock, patch

from django.test import TestCase

from mock.ai import gemini, plan_generation
from mock.interviews import plans
from mock.models import UsedQuestion

from .support import (
    make_user,
    plan_reply,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)

TECH_QUESTIONS = [
    ('warmup', 'What did you build in your most recent backend project?'),
    ('core', 'How does Django handle database migrations?'),
    ('core', 'When would you use select_related instead of prefetch_related?'),
    ('core', 'How do you design idempotent REST endpoints?'),
    ('core', 'What is the difference between authentication and authorisation in an API?'),
    ('problem', 'An endpoint got ten times slower after a release. How do you find out why?'),
    ('problem', 'How would you rate-limit a public API used by thousands of clients?'),
]


class PlanGenerationTests(TestCase):
    def test_similar_questions_are_recognised(self):
        self.assertTrue(plan_generation.too_similar('What is a REST API?', ['What is a REST API ?']))
        self.assertFalse(plan_generation.too_similar('How do you test Django views?', ['What is a REST API?']))

    def setUp(self):
        self.client_mock = MagicMock()
        patcher = patch.object(gemini, 'get_client', return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.rounds, _ = plans.plan_rounds('technical', 'senior')

    def generate(self, user=None):
        return plan_generation.generate_interview_plan(self.rounds, 'Developer', 'Backend', 'Senior (6+ yrs)', 'Technical',
                                           'Django', user=user, company_name='Acme')

    def test_one_call_fills_every_round(self):
        user = make_user()
        self.client_mock.models.generate_content.return_value = plan_reply(TECH_QUESTIONS)
        plan, error = self.generate(user)
        self.assertIsNone(error)
        self.assertEqual(self.client_mock.models.generate_content.call_count, 1)
        self.assertEqual([i['round_key'] for i in plan],
                         ['intro', 'warmup', 'core', 'core', 'core', 'core', 'problem', 'problem', 'closing'])
        self.assertEqual(plan[0]['question'], 'Tell me about yourself and your background for this Developer role.')
        self.assertEqual(plan[-1]['question'], 'Do you have any questions for us?')
        self.assertEqual(plan[3]['index_in_round'], 2)
        self.assertEqual(plan[3]['round_size'], 4)
        self.assertEqual(plan[6]['time_limit'], 300)
        self.assertEqual(UsedQuestion.objects.filter(user=user).count(), 7)  # fixed questions aren't stored
        prompt = self.client_mock.models.generate_content.call_args.kwargs['contents']
        self.assertIn('round_key=core | Core technical | 4 question(s) | difficulty: hard', prompt)
        self.assertIn('Target company: Acme', prompt)
        self.assertIn('<<<CANDIDATE DETAILS', prompt)

    def test_missing_questions_are_topped_up_for_their_round_only(self):
        user = make_user()
        UsedQuestion.objects.create(user=user, question=TECH_QUESTIONS[1][1])
        first = TECH_QUESTIONS[:5] + [('core', 'How does Django handle its database migrations?'),  # like an old one
                                      ('problem', 'word ' * 60)]                                    # too long
        self.client_mock.models.generate_content.side_effect = [
            plan_reply(first),
            plan_reply([('core', 'How would you version a public REST API?'),
                        ('core', 'Explain database transactions and isolation levels.'),
                        ('problem', 'How would you debug a memory leak in a Python service?'),
                        ('problem', 'Design a retry strategy for calls to a flaky payment API.')]),
        ]
        plan, error = self.generate(user)
        self.assertIsNone(error)
        self.assertEqual(self.client_mock.models.generate_content.call_count, 2)
        questions = [i['question'] for i in plan]
        self.assertNotIn(TECH_QUESTIONS[1][1], questions)
        self.assertEqual(sum(1 for i in plan if i['round_key'] == 'core'), 4)
        self.assertEqual(sum(1 for i in plan if i['round_key'] == 'problem'), 2)
        second_prompt = self.client_mock.models.generate_content.call_args.kwargs['contents']
        self.assertIn('round_key=core | Core technical | 1 question(s)', second_prompt)
        self.assertNotIn('round_key=warmup', second_prompt)
        self.assertIn('Do NOT repeat', second_prompt)

    def test_total_failure_still_returns_a_complete_plan(self):
        self.client_mock.models.generate_content.side_effect = RuntimeError('quota exceeded')
        plan, error = self.generate()
        self.assertIn('quota exceeded', error)
        self.assertEqual(self.client_mock.models.generate_content.call_count, plan_generation.MAX_GENERATION_CALLS)
        self.assertEqual(len(plan), 9)
        self.assertTrue(all(i['question'] for i in plan))
        self.assertEqual(len({i['question'] for i in plan}), 9)

    def test_system_design_prompt_keeps_one_system(self):
        rounds, _ = plans.plan_rounds('system_design', 'senior')
        self.client_mock.models.generate_content.return_value = plan_reply([])
        plan_generation.generate_interview_plan(rounds, 'Dev', 'Backend', 'Senior', 'System design')
        prompt = self.client_mock.models.generate_content.call_args_list[0].kwargs['contents']
        self.assertIn('ONE system', prompt)

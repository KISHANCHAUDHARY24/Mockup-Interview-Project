from unittest.mock import MagicMock, patch

from django.test import TestCase

from mock.ai import gemini, plan_generation
from mock.coding import catalog
from mock.interviews import plans
from mock.models import InterviewSession

from .support import (
    AJAX,
    SETUP,
    fake_plan,
    make_user,
    plan_reply,
    scripted_evaluation,
    setUpModule,  # noqa: F401  (blocks the real Gemini in this file)
)


class PlanTemplateTests(TestCase):
    def test_every_type_starts_and_ends_with_the_fixed_questions(self):
        expected = {'technical': 9, 'behavioral': 10, 'system_design': 8, 'full_loop': 10}
        for interview_type, total in expected.items():
            rounds, note = plans.plan_rounds(interview_type, 'senior')
            self.assertEqual(note, '')
            self.assertEqual(rounds[0].fixed, 'opening')
            self.assertEqual(rounds[-1].fixed, 'closing')
            self.assertEqual(sum(r.count for r in rounds), total, interview_type)
            self.assertTrue(all(r.time_limit >= 90 for r in rounds))

    def test_round_order_for_full_loop(self):
        rounds, _ = plans.plan_rounds('full_loop', 'mid')
        self.assertEqual([r.key for r in rounds],
                         ['intro', 'warmup', 'core', 'problem', 'behavioral', 'closing'])

    def test_system_design_falls_back_for_junior_levels(self):
        for level in ('fresher', 'junior'):
            rounds, note = plans.plan_rounds('system_design', level)
            self.assertIn('technical interview instead', note)
            self.assertEqual([r.key for r in rounds], ['intro', 'warmup', 'core', 'problem', 'closing'])

    def test_difficulty_follows_level_or_explicit_choice(self):
        core = lambda rounds: next(r for r in rounds if r.key == 'core')
        self.assertEqual(core(plans.plan_rounds('technical', 'fresher')[0]).difficulty, 'easy')
        self.assertEqual(core(plans.plan_rounds('technical', 'senior')[0]).difficulty, 'hard')
        self.assertEqual(core(plans.plan_rounds('technical', 'senior', 'Beginner')[0]).difficulty, 'easy')

    def test_fixed_questions(self):
        rounds, _ = plans.plan_rounds('technical', 'mid')
        self.assertEqual(plans.fixed_question(rounds[0], 'Data Engineer'),
                         'Tell me about yourself and your background for this Data Engineer role.')
        self.assertEqual(plans.fixed_question(rounds[-1], 'x'), 'Do you have any questions for us?')


class InterviewLengthTests(TestCase):
    TOTALS = {'technical': (5, 9, 13), 'behavioral': (5, 10, 14), 'system_design': (5, 8, 12), 'full_loop': (5, 10, 14)}

    def start(self, length=None, interview_type='technical'):
        data = {**SETUP, 'interviewType': interview_type, **({'interviewLength': length} if length else {})}
        plan = fake_plan(interview_type, length=length or 'standard')
        with patch('mock.interviews.views.generate_interview_plan', return_value=(plan, None)) as generate:
            self.client.post('/interview_form/', data)
        return generate.call_args.args[0]

    def finish(self):
        fake = scripted_evaluation(['Follow-up question number %d?' % n for n in range(50)])
        with patch('mock.interviews.answers.evaluate_response', side_effect=fake), \
                patch('mock.interviews.views.generate_committee_summary', return_value=None):
            for _ in range(60):
                if 'redirect' in self.client.post('/interview_start/', {'textAnswer': 'My answer is this.'}, **AJAX).json():
                    return self.client.get('/feedback/')
        self.fail('the interview did not end')

    def test_question_counts(self):
        for interview_type, totals in self.TOTALS.items():
            for length, total in zip(plans.LENGTHS, totals):
                rounds, _ = plans.plan_rounds(interview_type, 'senior', length=length)
                self.assertEqual(sum(r.count for r in rounds), total, (interview_type, length))
                self.assertEqual((rounds[0].key, rounds[-1].key), ('intro', 'closing'))
                self.assertTrue(all(r.count for r in rounds))
        quick, _ = plans.plan_rounds('technical', 'senior', length='quick')
        self.assertEqual([(r.key, r.count) for r in quick], [('intro', 1), ('core', 2), ('problem', 1), ('closing', 1)])

    def test_count_tables_only_name_rounds_that_exist(self):
        for interview_type, lengths in plans.ROUND_COUNTS.items():
            for counts in lengths.values():
                self.assertLessEqual(set(counts), {r.key for r in plans.TEMPLATES[interview_type]})

    def test_system_design_for_juniors_keeps_the_length(self):
        rounds, note = plans.plan_rounds('system_design', 'junior', length='extended')
        self.assertTrue(note)
        self.assertEqual(sum(r.count for r in rounds), 13)

    def test_fallback_questions_are_enough_and_different(self):
        with patch.object(gemini, 'get_client', side_effect=RuntimeError('down')):
            for interview_type in plans.TEMPLATES:
                rounds, _ = plans.plan_rounds(interview_type, 'senior', length='extended')
                plan, _ = plan_generation.generate_interview_plan(rounds, 'Developer', 'Backend', 'Senior', interview_type)
                questions = [i['question'] for i in plan]
                self.assertEqual(len(set(questions)), sum(r.count for r in rounds))
                self.assertFalse([q for q in questions if q.startswith('Describe a situation from your work')])
                for n, question in enumerate(questions):
                    self.assertFalse(plan_generation.too_similar(question, questions[:n]), question)

    def test_form_shows_the_choices_and_keeps_the_answer(self):
        page = self.client.get('/interview_form/')
        self.assertContains(page, 'value="standard" required checked')
        self.assertEqual(page.context['length_data']['lengths']['extended']['types']['technical'],
                         {'plain': {'questions': 13, 'minutes': 43, 'coding': False},
                          'coding': {'questions': 12, 'minutes': 53, 'coding': True}})
        bad = self.client.post('/interview_form/', {**SETUP, 'jobRole': '', 'interviewLength': 'extended'})
        self.assertContains(bad, 'value="extended" required checked', status_code=400)

    def test_chosen_length_reaches_the_interview_and_the_setup_check(self):
        self.client.force_login(make_user())     # more than one interview needs an account
        for length, total, minutes in (('quick', 5, 14), ('extended', 13, 43), (None, 9, 27)):
            rounds = self.start(length)      # the backend track has a coding round, except in a quick interview
            self.assertEqual(sum(r.count for r in rounds), total if length == 'quick' else total - 1)
            first = self.client.get('/interview_start/', **AJAX).json()
            self.assertEqual((first['length'], first['total'], first['max_minutes']),
                             (plans.LENGTHS[length or 'standard'], total, minutes))
        self.start('quick')
        self.assertNotIn('Warm-up', self.client.get('/interview_start/', **AJAX).json()['round_names'])

    def test_follow_up_limit_and_report(self):
        user = make_user()
        self.client.force_login(user)
        for length, limit in plans.MAX_FOLLOW_UPS.items():
            self.start(length)
            page = self.finish()
            self.assertEqual(sum(e['is_follow_up'] for e in self.client.session['feedback_data']), limit)
            self.assertContains(page, f'{plans.LENGTHS[length]} interview')
            saved = InterviewSession.objects.filter(user=user).latest('id')
            self.assertEqual(saved.report['length'], plans.LENGTHS[length])
            self.assertIn(f'Interview length: {plans.LENGTHS[length]}', saved.feedback_text)
        self.assertEqual([s['length'] for s in self.client.get('/profile/').context['sessions']],
                         ['Extended', 'Standard', 'Quick'])

    def test_interviews_from_before_the_choice_count_as_standard(self):
        user = make_user()
        self.client.force_login(user)
        self.start()
        session = self.client.session
        session['interview_data'] = {k: v for k, v in session['interview_data'].items() if k != 'length'}
        session.save()
        self.assertEqual(self.client.get('/interview_start/', **AJAX).json()['length'], 'Standard')
        self.finish()
        self.assertEqual(sum(e['is_follow_up'] for e in self.client.session['feedback_data']), 5)
        session = self.client.session
        session['report'] = {k: v for k, v in session['report'].items() if k != 'length'}
        session.save()
        self.assertContains(self.client.get('/feedback/'), 'Standard interview')
        InterviewSession.objects.update(report={})
        self.assertEqual(self.client.get('/profile/').context['sessions'][0]['length'], 'Standard')


class CodingPlanTests(TestCase):
    TOTALS = {('technical', 'quick'): 5, ('technical', 'standard'): 8, ('technical', 'extended'): 12,
              ('full_loop', 'quick'): 5, ('full_loop', 'standard'): 9, ('full_loop', 'extended'): 13,
              ('behavioral', 'standard'): 10, ('behavioral', 'extended'): 14,
              ('system_design', 'standard'): 8, ('system_design', 'extended'): 12}

    def test_counts_and_place(self):
        for track in plans.CODING_TRACKS:
            for (interview_type, length), total in self.TOTALS.items():
                rounds, _ = plans.plan_rounds(interview_type, 'senior', length=length, role_track=track)
                keys = [r.key for r in rounds]
                self.assertEqual(sum(r.count for r in rounds), total, (interview_type, length))
                has_coding = interview_type in ('technical', 'full_loop') and length != 'quick'
                self.assertEqual('coding' in keys, has_coding)
                if has_coding:
                    self.assertEqual(keys[keys.index('coding') - 1], 'problem')
                    self.assertEqual(rounds[keys.index('coding')].time_limit, 1200)

    def test_devops_has_no_coding_round(self):
        for interview_type, length in self.TOTALS:
            with_track, _ = plans.plan_rounds(interview_type, 'senior', length=length, role_track='devops')
            self.assertEqual(with_track, plans.plan_rounds(interview_type, 'senior', length=length)[0])

    def test_problem_comes_without_gemini_and_is_not_repeated(self):
        user = make_user()
        rounds, _ = plans.plan_rounds('technical', 'junior', role_track='qa')
        client = MagicMock()
        client.models.generate_content.return_value = plan_reply([])
        seen = set()
        with patch.object(gemini, 'get_client', return_value=client):
            for _ in range(6):
                plan, _ = plan_generation.generate_interview_plan(rounds, 'Tester', 'QA', 'Junior', 'Technical', user=user, track_key='qa')
                self.assertEqual([i['round_key'] for i in plan].count('coding'), 1)
                item = next(i for i in plan if i['round_key'] == 'coding')
                self.assertEqual(catalog.PROBLEMS[item['coding']['problem']].difficulty, item['difficulty'])
                seen.add(item['coding']['problem'])
        self.assertEqual(len(seen), 6)
        for call in client.models.generate_content.call_args_list:
            self.assertNotIn('coding', call.kwargs['contents'].lower())

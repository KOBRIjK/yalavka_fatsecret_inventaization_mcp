import unittest
from unittest.mock import Mock

from fatsecret_connector.client import FatSecretClient
from fatsecret_connector.tools.weight import WeightTools


class WeightTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(spec=FatSecretClient)
        self.weight = WeightTools(self.client)

    def test_history_returns_month_without_inventing_missing_days(self):
        for result in ({'month': {'day': []}}, {'month': {'day': [
                {'date_int': '1', 'weight_kg': '75.500'}]}}):
            with self.subTest(result=result):
                self.client.api.reset_mock()
                self.client.api.return_value = result
                self.assertEqual(self.weight.get_weights('1970-01-02'), result)
                self.client.api.assert_called_once_with('weight/month/v2', {'date': 1})

    def test_invalid_dates_never_call_api(self):
        for date in ('', 'today', '2026-02-30', '20261204', '2026-W49-5',
                     '2026-12-4', ' 2026-12-04', '2026-12-04T00:00:00'):
            with self.subTest(date=date):
                with self.assertRaises(ValueError):
                    self.weight.get_weights(date)
                with self.assertRaises(ValueError):
                    self.weight.update_weight(date, 75.5)
        self.client.api.assert_not_called()

    def test_invalid_measurements_never_call_api(self):
        for name in ('current_weight_kg', 'goal_weight_kg', 'current_height_cm'):
            for value in (0, -1, float('nan'), float('inf'), -float('inf'), True, '75'):
                with self.subTest(name=name, value=value):
                    args = {'current_weight_kg': 75.5, name: value}
                    with self.assertRaises(ValueError):
                        self.weight.update_weight('2026-12-04', **args)
        with self.assertRaises(ValueError):
            self.weight.update_weight('2026-12-04', None)
        self.client.api.assert_not_called()

    def test_weight_is_sent_once_without_unrequested_profile_changes(self):
        self.client.api.return_value = {'success': {'value': '1'}}
        self.assertEqual(self.weight.update_weight('1970-01-02', 75.5),
                         {'success': {'value': '1'}})
        self.client.api.assert_called_once_with(
            'weight/v1', {'date': 1, 'current_weight_kg': '75.5'}, write=True)

    def test_first_weigh_in_includes_user_supplied_measurements_and_comment(self):
        self.weight.update_weight('1970-01-02', 75.5, comment='Утром',
                                  goal_weight_kg=70, current_height_cm=180)
        self.client.api.assert_called_once_with('weight/v1', {
            'date': 1, 'current_weight_kg': '75.5', 'goal_weight_kg': '70',
            'current_height_cm': '180', 'comment': 'Утром',
        }, write=True)

    def test_empty_comment_is_preserved_when_explicitly_supplied(self):
        self.weight.update_weight('1970-01-02', 75.5, comment='')
        self.assertEqual(self.client.api.call_args.args[1]['comment'], '')

    def test_failure_does_not_retry_or_substitute_date(self):
        for message in ('outcome may be unknown', 'API error 205', 'API error 206'):
            with self.subTest(message=message):
                self.client.api.reset_mock()
                self.client.api.side_effect = RuntimeError(message)
                with self.assertRaisesRegex(RuntimeError, message):
                    self.weight.update_weight('1970-01-02', 75.5)
                self.client.api.assert_called_once_with(
                    'weight/v1', {'date': 1, 'current_weight_kg': '75.5'}, write=True)

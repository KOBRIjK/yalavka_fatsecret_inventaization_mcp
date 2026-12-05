import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fatsecret_connector.config import load_settings


class ConfigTests(unittest.TestCase):
    def test_weight_defaults_loaded_from_postgres(self):
        states = {'fatsecret_credentials': {}, 'fatsecret_weight_defaults': {
            'goal_weight_kg': 72, 'current_height_cm': 172,
        }}
        with patch.dict(os.environ, {'EDA_DATABASE_URL': 'configured'}, clear=True), \
                patch('eda_state.load_state', side_effect=states.get) as load:
            settings = load_settings()
        self.assertEqual(settings.weight_defaults.goal_weight_kg, 72)
        self.assertEqual(settings.weight_defaults.current_height_cm, 172)
        load.assert_any_call('fatsecret_weight_defaults')
        self.assertNotIn('172', repr(settings))
        self.assertNotIn('172', repr(settings.weight_defaults))

    def test_missing_weight_defaults_remain_unset(self):
        for stored in (None, {}, {'goal_weight_kg': None, 'current_height_cm': None}):
            with self.subTest(stored=stored), \
                    patch.dict(os.environ, {'EDA_DATABASE_URL': 'configured'}, clear=True), \
                    patch('eda_state.load_state', side_effect=[{}, stored]):
                settings = load_settings()
                self.assertIsNone(settings.weight_defaults.goal_weight_kg)
                self.assertIsNone(settings.weight_defaults.current_height_cm)

    def test_invalid_stored_defaults_fail_without_exposing_values(self):
        cases = [[], '', {'unexpected': 'private-setting'}]
        for field in ('goal_weight_kg', 'current_height_cm'):
            cases.extend({field: value} for value in (
                0, -1, True, float('nan'), float('inf'), 'private-setting'))
        for stored in cases:
            with self.subTest(stored=stored), \
                    patch.dict(os.environ, {'EDA_DATABASE_URL': 'configured'}, clear=True), \
                    patch('eda_state.load_state', side_effect=[{}, stored]):
                with self.assertRaisesRegex(RuntimeError, 'Invalid FatSecret weight defaults') as error:
                    load_settings()
                self.assertNotIn('private-setting', str(error.exception))

    def test_explicit_directory_and_environment_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / '.env').write_text(
                'FATSECRET_CONSUMER_KEY=file-key\nFATSECRET_CONSUMER_SECRET=file-secret\n',
                encoding='utf-8')
            with patch.dict(os.environ, {'FATSECRET_CONSUMER_KEY': 'env-key'}, clear=True):
                settings = load_settings(root)
                self.assertEqual(settings.consumer_key, 'env-key')
                self.assertEqual(settings.consumer_secret, 'file-secret')
                self.assertNotIn('FATSECRET_CONSUMER_SECRET', os.environ)
            self.assertEqual(settings.token_file, root / '.tokens.json')
            self.assertNotIn('env-key', repr(settings))
            self.assertNotIn('file-secret', repr(settings))

    def test_config_directory_environment_variable(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {'FATSECRET_CONFIG_DIR': directory}, clear=True):
                settings = load_settings()
            self.assertEqual(settings.token_file, Path(directory).resolve() / '.tokens.json')
            self.assertEqual(settings.consumer_key, '')

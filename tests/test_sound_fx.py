"""Kiểm thử tổng hợp âm thanh phím cơ / tiếng vẹt và lưu cài đặt âm thanh."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))

import sound_fx
from core import MacroManager


class SoundFxTests(unittest.TestCase):
    def tearDown(self):
        sound_fx.set_enabled(True)

    def test_all_sound_types_produce_valid_wav_headers(self):
        for name in ('key_down', 'key_up', 'tick', 'start_record', 'stop_record',
                     'start_play', 'stop_play', 'emergency_stop'):
            wav = sound_fx.build_sound(name)
            self.assertEqual(wav[:4], b'RIFF', name)
            self.assertEqual(wav[8:12], b'WAVE', name)
            self.assertGreater(len(wav), 200, name)
        self.assertEqual(sound_fx.build_sound('unknown_sound'), b'')

    def test_mute_flag_blocks_winsound_and_persists_in_library(self):
        with patch('sound_fx.winsound.PlaySound') as play_mock:
            sound_fx.set_enabled(False)
            sound_fx.play('key_down')
            play_mock.assert_not_called()
            sound_fx.set_enabled(True)
            sound_fx.play('key_down')
            play_mock.assert_called_once()

        with tempfile.TemporaryDirectory() as tmp:
            lib = Path(tmp) / 'lib.json'
            m1 = MacroManager(library_path=str(lib))
            m1.sounds_enabled = False
            m1.save_library()
            m2 = MacroManager(library_path=str(lib))
            self.assertFalse(m2.sounds_enabled)
            self.assertFalse(sound_fx.is_enabled())


if __name__ == '__main__':
    unittest.main()

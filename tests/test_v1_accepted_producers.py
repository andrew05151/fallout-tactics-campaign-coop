"""Release V1: saves of the versions people played stay loadable in every later build."""
import unittest

from tools import campaign_checkpoint as checkpoint
from tools import campaign_roster_format as fmt

PLAYED = {
    'Alpha 5 rc16': '0a8e9ccfacd6cf8c041b69d915363df588585b8e47bbb24d48d469d4fdeebf46',
    'Skill-Check Hotfix 1': '3267ef085aa00ab2d3fd3d5f4e0aeaab1360b953d4e489b0e1ebc7087b5f2905',
    'Release V1 candidate review3 (int30)': 'bca23a905ffc216033016ac8960be8cf605fe7e3aa00e016c54c5fad28fc671c',
    'Release V1 candidate review4 (int32)': '3a4a8adbfe3eadbcfe7b54f493e2523d7bfe420b58612e3471e30f6c928398e5',
    'Release V1 (review5)': 'd73ec9764e5b54b64608235982093308b1170d067ce9e8a404e80d1063ff3708',
    'Release V1.1 (review1)': '9ff846aa5fe7acc8394b6fc2b107b205dd595546cc8516fb1d87643890cfceab',
    'Co-op 1.2 candidate review2 (human playtest)': '97121f103ad6e3eac42f11d41ec3e146f2e98fe6e4a54c41462a7f9d5b50ee1f',
    'Co-op 1.2 candidate review3 (second human playtest)': '6a73ed51dee5c837985a04baf1719633cf73b35c4d73a446fa1b6baa6865afa5',
    'Co-op 1.2 Junction City hotfix (handed out 2026-12-28)': '26a63c1afe62c16e0e0ac29f301cdc12888703e7bb8911087e1206b2fcf1e6a5',
    'Co-op 1.2 (review5)': '1b12d3970eeef51224b1baab23877b179a98370eeb47bb92cdbcc37b431adf40',
    'Co-op 1.3 (review1)': '16ad9c820dc67b16a4711450e206eb8dc6ca4f2a36447ba1adc69143ef0cbd2e',
}


class AcceptedProducers(unittest.TestCase):
    def test_every_played_version_stays_an_accepted_producer(self):
        for name, sha in PLAYED.items():
            with self.subTest(name):
                self.assertIn(sha, fmt.ALPHA31_HOTFIX3_PRIOR_IMAGES)            # by name, so a moved pin cannot drop it
                for images in (checkpoint.NORMAL_ALPHA_CARRIAGE_IMAGES, checkpoint.NATIVE_MAP_AUTOSAVE_IMAGES,
                               fmt.COLD_MAP_IMAGES, fmt.DIFFICULTY_IMAGES):
                    self.assertIn(sha, images)

    def test_withdrawn_candidates_are_not_accepted(self):
        for sha in ('e6b6d7cf', 'e890645e', '823dba7b'):                        # review1, review2, int29: never given to players
            self.assertFalse([image for image in checkpoint.NORMAL_ALPHA_CARRIAGE_IMAGES if image.startswith(sha)])


if __name__ == '__main__':
    unittest.main()

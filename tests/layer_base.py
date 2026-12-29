"""Composed product images up to a named layer (for tests of one layer against exactly its predecessors), and the
whole-image qemu helper from the 2026-11-30 expansion investigation."""
from functools import lru_cache
from hashlib import sha256
import importlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'tests') not in sys.path:
    sys.path.append(str(ROOT / 'tests'))
import imgemu                                    # noqa: E402,F401

from tools import build_alpha31_package                           # noqa: E402
from tools import campaign_alpha3_composition as composition      # noqa: E402
from tools import campaign_alpha31_hotfix as hotfix               # noqa: E402
from tools import campaign_release_v1 as release_v1               # noqa: E402

ORIGINAL_EXE = ROOT / 'game/app/BOS.exe'            # your own copy of the game


def name(layer):
    return layer.__name__.rsplit('.', 1)[-1]


@lru_cache(maxsize=None)
def unfixed(count):
    """The first ``count`` product layers on the authored image (before the fixed-base marking)."""
    if count == 0:
        if not ORIGINAL_EXE.is_file():
            raise AssertionError('The original game in game/app is required (not skipped)')
        return composition.authored_candidate(build_alpha31_package.alpha3_program(ORIGINAL_EXE.read_bytes()))
    return hotfix.LAYERS[count - 1]._append(unfixed(count - 1))


def index(module):
    return [name(layer) for layer in hotfix.LAYERS].index(module)


def accepted_layers():
    """The accepted Track A product that Hotfix 4 started from.  Older tests locate their layer by position from its end."""
    return hotfix.LAYERS[:index('campaign_conversation_pause_release')]


def before(module):
    """The image as the layer ``module`` finds it."""
    return hotfix.fixed_base(unfixed(index(module)))


def through(module):
    """The image with every layer up to and including ``module``."""
    return hotfix.fixed_base(unfixed(index(module) + 1))


# The M16-M20 preparation layers, appended after the last accepted layer (``campaign_skill_check_crit``): tests that pin "the layers that
# follow X" or "X is the last layer" add these.  (``hook_spans()`` lists their spans last, in this order.)
M1620_LAYERS = ('campaign_story_m1620_departure', 'campaign_story_m1620_identity', 'campaign_story_m1620_lobby', 'campaign_story_m1620_speech',
                'campaign_story_m1620_width', 'campaign_bunker_epsilon', 'campaign_curtain_m1620_guest',
                'campaign_victory_screen', 'campaign_film_width', 'campaign_direct_departure', 'campaign_silent_ending', 'campaign_film_banks',
                'campaign_finale_gate')
# The final campaign content preparation layers (branch prep/final-campaign-content), appended after the M16-M20 ones.
FINAL_CONTENT_LAYERS = ('campaign_special_party_count', 'campaign_special_force_speech', 'campaign_special_selected_count')
# Every layer after ``campaign_skill_check_crit``, in order (``hook_spans()`` lists their spans last, in this order).
LATER_LAYERS = M1620_LAYERS + FINAL_CONTENT_LAYERS + release_v1.NAMES      # Release V1: the registry in tools/campaign_release_v1


def later_span_count():
    return sum(len(layer.HOOK_SPANS) for layer in hotfix.LAYERS[-len(LATER_LAYERS):])


def release_v1_images(module, prior=()):
    """(before, after) images of one Release V1 layer, registered or not.  An unregistered layer is appended after every registered one;
    ``prior`` names unregistered layers it needs in front of it (in order)."""
    if module in release_v1.NAMES:
        return before(module), through(module)
    raw = unfixed(len(hotfix.LAYERS))
    for item in prior:
        if item not in release_v1.NAMES:
            raw = importlib.import_module('tools.' + item)._append(raw)
    return hotfix.fixed_base(raw), hotfix.fixed_base(importlib.import_module('tools.' + module)._append(raw))

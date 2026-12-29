"""Fresh campaign assets with original non-squad equipment initialization.

Saved native Worlds already own their equipment state and are never passed to
this adapter. The original maps and the preserved MP22 reference remain inputs.
"""
from tools import mission_original_ai_equipment as equipment
from tools import mission_unified_m1 as m1


def normal_m1(mp22, original):
    raw, report = m1.build_bytes(mp22)
    # Retain the typed-reference/designer-override safety audit. Fresh .mis
    # current-equipment edits did not survive native initialization; the exact
    # native Init helper now owns disposal and override selection instead.
    _, audited = equipment.build_bytes(raw, original)
    return raw, dict(mission=report, equipment_audit=audited,
                     static_equipment_applied=False,native_initialization_required=True)


def _story_originals():
    """SHA-256 of the registered story-mission originals (M4-M9 preparation); empty where that module is absent."""
    try:
        from tools import mission_story_continuation as story
    except ImportError:
        return set()
    return {entry.sha256 for entry in story.STORY.values()}


def continuation_base(raw, original):
    digest = equipment.m.sha256(original)
    if digest not in {pin[0] for pin in equipment.SOURCES.values()} and digest in _story_originals():
        # Story missions beyond M3: the lobby base only supplies terrain/MPH (the saved World owns every actor and
        # item), so the M1-M3 pinned equipment-override audit does not apply; nothing in the base is changed.
        return raw,dict(equipment_audit=None,equipment_audit_unpinned_original=True,
                        static_equipment_applied=False,native_initialization_required=True)
    _, audited=equipment.build_bytes(raw, original)
    return raw,dict(equipment_audit=audited,static_equipment_applied=False,
                   native_initialization_required=True)

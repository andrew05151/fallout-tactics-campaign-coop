"""Leaf helpers for the plain-data rows of the M16-M20 mission files (``mission_m16_canyon_city.py`` ... ``mission_m20_vault0.py``).

A mission file imports ONLY this module (never an engine, ``mission_story_quests`` or a layer), so the engines, the story quest
tables and the speech layer can import the mission files without an import cycle.  The helpers build the same raw property
values the two authoring engines compare byte for byte (``mission_m1015_fixes``, ``mission_authoring_fixes``).
"""
import struct


def text(value):
    """A length-prefixed latin-1 string (the stored form of a string property)."""
    return struct.pack('<I', len(value)) + value.encode('latin1')


END = ('esbin', 11, bytes(4))          # the trailing ``esbin`` property every authored action ends with
TYPE = 20                              # the stored kind of a ``type`` selector


def tagged(tag):
    return text('ItemsTagged') + text(tag)


def change(trigger, operation, key, old, new, group='actions'):
    """CHANGES row of ``mission_m1015_fixes``: the value of one property of one operation of one trigger."""
    return (trigger, group, operation, key, old, new)


class Shared(str):
    """A trigger name that several triggers of one map carry (Buena Vista's two ``ADD_DEBRIEF_TOPIC_01``).  Used as the trigger of a
    ``CHANGES`` row of the ``'m1015'`` engine: the trigger whose operation holds the shipped (or the corrected) value is the one
    changed; exactly one operation among them may hold either, any other trigger of that name is left alone."""
    __slots__ = ()

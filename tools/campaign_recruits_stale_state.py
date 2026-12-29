"""Alpha 3.1 hotfix: clear the natural Recruits capture state when the runtime episode resets.

The natural Recruits lifecycle keeps its capture record ``M`` (``view.DATA+1024``: state word and the captured
window/story identity at +0..+32) in a zero-reserve of the view page.  It is never cleared: a completed window leaves
``M==4`` with the captured epoch/admission pair at ``M+24/M+28``, and ``capture_body`` refuses a new window only when
the current pair equals that stale pair.  After a Co-op Load the story counters restart at the same pair (epoch 0,
admission 1), so the first recruiter conversation is refused, the native request is suppressed, ``apply_open`` takes its
``poison`` path and parks on ``Sleep`` forever: a genuine game-thread hang (Host log 210831Z after 21:16:52: world
counter frozen, ``driver_calls`` stopped, recorder alive).

The global runtime reset (call at ``0x16063b8``) clears the other runtime pages but not ``M``.  This layer re-points that
call at a stub that first zeroes only ``M+0..M+32`` (state and captured identity) and then continues to the original
callee.  Counters at ``M+36`` and above, the roster, reserves, ownership and every campaign data structure are untouched.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_recruits_natural as natural

SITE = 0x16063b8                      # call of the runtime-episode reset (reset_story_episode)
CAPTURE_STATE = natural.DATA          # natural M
CLEARED_WORDS = 9                     # M+0 .. M+32


def source(previous):
    clear = ''.join(f' mov dword ptr [{CAPTURE_STATE + 4 * i:#x}],0\n' for i in range(CLEARED_WORDS))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global reset
reset:
 pushfd
{clear} popfd
 jmp {previous:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'reset')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Recruits stale-state page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels['reset']


def plan(raw):
    previous = hotfix.jump_target(raw, SITE)
    machine, reset = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, reset))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)

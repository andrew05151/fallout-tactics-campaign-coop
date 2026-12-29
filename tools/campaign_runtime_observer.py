"""Bounded current-ID observation shared by the owned campaign supervisor.

Reuses the verified observer: no process opening, native calls or game writes.
Player lists and registry generations identify soldiers; captions are unused.
"""
import struct
from tools import campaign_inventory_reader as inventory
from tools import campaign_runtime_bunker as runtime
from tools import campaign_runtime_freeport as freeport


def snapshot(mem, *, raw_objects=False, rockfalls=False, encounter=False):
    d=0xa45000;t=d+768;b=d+600
    result={'story':{name:mem.u32(d+offset)for name,offset in (
        ('state',0),('world',4),('game',8),('initiator',12),('npc',16),
        ('pause',88),('local_is_initiator',172),('phase',176),('request',180),
        ('native_closed',184),('close_granted',188),('observer_done',100),('peer_phase',196),('cleanup',208),
        ('context_lost',104),('terminal_retired',216),('epoch',256),('admissions',260),
        ('last_peer_wire',264),('ignored_phases',272),('recovery_result',1296))},
        'merchant':{name:mem.u32(b+4*i)for i,name in enumerate((
            'state','owner_admissions','open_calls','blocked_actions',
            'merchant_window','offer_window','failure','native_done_calls'))},
        'trade':{name:mem.u32(t+4*i)for i,name in enumerate((
            'applying','pending','applied_seq','ack_seq','ack_hash','post_hash',
            'last_sent','error','sent_actions','applied_actions','acks','rejected','deferred'))},
        'sharing':{name:mem.u32(runtime.DATA+1024+4*i)for i,name in enumerate((
            'calls','actor','target','bypasses'))}}
    result['trade']['guards']={name:mem.u32(t+offset)for name,offset in (
        ('quantity',280),('receive',284),('source',288),('hash',292),('scope',316))}
    # Transmit block (header, ..., pre-state hash at word 8) and the receiver's scratch copy of the
    # last packet payload (pre-state hash at word 8): together they show which side's state drifted.
    result['trade']['tx']=list(struct.unpack('<9I',mem.read(t+96,36)))
    result['trade']['rx']=list(struct.unpack('<9I',mem.read(t+160,36)))
    # Alpha 3.2 layers 37 and 38: why a shared dialogue's service was refused or its game ended.
    result['agreement']={name:mem.u32(0x1551e00+offset)for name,offset in (
        ('host_serial',28),('host_state',32),('host_tries',40),('agreed_counter',44),('guest_catching',48),
        ('guest_target',52),('guest_serial',56),('guest_state',64),('sends',72),('agreed',76),('refusals',80),
        ('rejected_packets',84),('catchups',88),('stale_records_dropped',92),('stale_admissions',176))}
    result['dialogue_admission']={name:mem.u32(0xa45000+offset)for name,offset in (('epoch',256),('admissions',260))}
    result['recruits_loss']={name:mem.u32(0x1551d00+offset)for name,offset in (
        ('reason',40),('ends',44),('episode_resets',48),('members_walked',52),('partner_active',56))}
    result['freeport_story']=freeport.snapshot(mem)
    # World-map encounter roll inputs (callback 0x6bcaa0 compares the roll with the manager word at +0x1c).
    manager=mem.u32(0x8bdd2c)
    if manager:
        result['map_roll']=dict(threshold=mem.u32(manager+0x1c),x_bits=mem.u32(manager+0xa5),y_bits=mem.u32(manager+0xa9))
    # World-map travel check gate (Opus 5.5 static analysis of 0x6bad60): `if next >= now return; next += 100 ms`, `next` a double
    # at 0x8bdd50 that starts at 0 and is never reset, `now` = milliseconds since the process started. A `next` far below the
    # process uptime means the check runs EVERY frame until the backlog is consumed; `next` close to the uptime means the intended
    # 10 Hz. Compare the logged double with the session's elapsed time offline. Also the main-loop Sleep word (0x8bdda4).
    result['map_gate']=dict(next_low=mem.u32(0x8bdd50),next_high=mem.u32(0x8bdd54),loop_sleep=mem.u32(0x8bdda4))
    if rockfalls and mem.u32(0xd02000)==3:
        from tools import campaign_runtime_rockfalls as m3
        result['rockfalls_story']=freeport.snapshot(mem,data=m3.DATA,context=3,admitted_data=m3.entry.DATA)
    world=mem.u32(0x8bc564)
    if not world:return result
    result['world_counter']=mem.u32(world+0x2eb)
    # These reads are asynchronous. Even an unchanged counter does not prove
    # the same instruction phase or the same consumed network input packet.
    simulation={name:mem.u32(world+offset)for name,offset in (
        ('network_seed',0x2f3),('world_rng',0x729),('effects_setting',0x7b1),
        ('simulation_seconds_bits',0x2f7),('timer_bits',0x2fb))}
    simulation.update(counter_before=result['world_counter'],
        rng_selector=mem.read(0x8bdd8b,1)[0],
        effects_byte=mem.read(0x8bdd7b,1)[0],cosmetic_rng=mem.u32(0x8be384),
        phase='asynchronous process read; consumed packet and instruction phase unobserved')
    if raw_objects:simulation['world_bytes']=mem.read(world,0x800).hex()
    result['simulation']=simulation
    start,end=mem.u32(world+0x743),mem.u32(world+0x747)
    if not 0x10000<=start<end<=start+8192*8 or (end-start)%8:
        return dict(result,world_gap='No bounded current native registry')
    players=mem.u32(world+0x733)
    if mem.u32(world+0x737)-players!=39*349:
        return dict(result,world_gap='No admitted 39-controller World')
    def actor(ident):
        slot,gen=ident>>16,ident&65535
        if not 0<slot<(end-start)//8:raise ValueError('Actor outside current registry')
        pointer,_,actual=struct.unpack('<IHH',mem.read(start+8*slot,8))
        if not pointer or gen!=actual or mem.u32(pointer)!=0x80c1d0 or mem.u32(pointer+0x146)!=ident:
            raise ValueError('Current Actor identity/generation differs')
        row=dict(full_id=ident,owner=mem.u32(pointer+0x163),
                 hp=mem.unpack('<i',pointer+0x281),xp=mem.unpack('<i',pointer+0xc76),
                 xp_reward=mem.unpack('<i',pointer+0xfe9),level_field=mem.unpack('<i',pointer+0x1ac),
                 position=list(struct.unpack('<3f',mem.read(pointer+0x9a,12))))
        if raw_objects:row['actor_bytes']=mem.read(pointer,0x1100).hex()
        bag=mem.u32(pointer+0x1006)
        if bag:
            try:row['inventory']=inventory.inventory(mem,world,bag)
            except(ValueError,OSError)as e:row['inventory_gap']=str(e)
        return row
    def player_roster(owner, maximum):
        rows=[]
        player=players+owner*349;count=mem.u32(player+0x4f)
        if count>maximum:raise ValueError('Bounded observed native roster required')
        head=mem.u32(player+0x4b);node=mem.u32(head);prior=head
        for _ in range(count):
            nxt,prev,ident=struct.unpack('<III',mem.read(node,12))
            if node==head or prev!=prior:raise ValueError('Observed roster links differ')
            row=actor(ident)
            if row['owner']!=owner:raise ValueError('Observed roster owner differs')
            rows.append(row);prior,node=node,nxt
        if node!=head or mem.u32(head+4)!=prior:raise ValueError('Observed roster tail differs')
        return rows

    result['party']=player_roster(1,6)+player_roster(38,6)
    try:result['npcs']=player_roster(3,16)
    except (ValueError,OSError) as error:
        if not encounter:raise
        # Generated encounter controllers can retire NPC slots while the two
        # actual party lists still resolve. Preserve the diagnostic separately.
        result['npc_observation_gap']=str(error)
    simulation.update(counter_after=mem.u32(world+0x2eb),world_after=mem.u32(0x8bc564))
    simulation['counter_stable']=(simulation['counter_before']==simulation['counter_after']
                                  and simulation['world_after']==world)
    return result



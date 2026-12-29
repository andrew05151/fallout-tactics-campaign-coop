"""Retain one authenticated encounter return before releasing the next departure."""
from dataclasses import dataclass
from pathlib import Path

from tools import campaign_checkpoint as checkpoint
from tools import campaign_encounter_return_map as returned
from tools import campaign_freeport_departure as departure
from tools import campaign_load_host as host
from tools import campaign_map_autosave as native
from tools import campaign_map_checkpoint as world_map


@dataclass(frozen=True)
class Pending:
    scope: tuple
    frame: bytes
    prepared: object
    exported: dict
    receipt: dict
    producer: dict
    admitted: bytes | None
    admitted_sha256: str | None


class Capture:
    def __init__(self, app, source, root):
        self.app=Path(app)
        self.source=Path(source)
        self.root=Path(root)
        self.pending=None

    def has_request(self,scope):
        return self.pending is not None and self.pending.scope==scope

    def start(self,scope,request,episode,observed,prepared,exported,installed,producer):
        """Keep the old CAM and World bytes before granting the write request."""
        frame=native.request_frame(request,episode,observed)
        receipt=observed['receipt']
        returned.survivors(prepared,exported,receipt,verified_base=True)
        active=prepared.active_cache
        admitted=admitted_sha256=None
        if active!='random.sav':
            relative='user/alpha02-continuation/'+active
            expected=installed.get(relative)
            admitted,_=checkpoint.read(self.app/'core'/relative)
            admitted_sha256=checkpoint.sha(admitted)
            if expected!=dict(bytes=len(admitted),sha256=admitted_sha256):
                raise ValueError('Exact installed authored World required before map capture')

        archive=self.root/'map-return-original'
        identities={}
        for name,raw in exported.items():
            digest=checkpoint.sha(raw)
            departure._publish_immutable(archive,digest+'.bin',raw,checkpoint.m.LIMIT)
            identities[name]=digest
        departure.publish_record(archive,'export-'+checkpoint.sha(frame)+'.json',
            checkpoint.encoded(dict(frame=frame.hex(),members=identities)))
        host._replace(self.app,native.REQUEST_PATH,frame)
        self.pending=Pending(scope,frame,prepared,exported,receipt,producer,admitted,admitted_sha256)
        return dict(status='requested-native-map-writer',sequence=request.sequence)

    def finish(self,observed,request,episode):
        """Acknowledge only after retention, or after a safe landscape refusal."""
        pending=self.pending
        if not observed or observed['frame']!=pending.frame.hex():
            return dict(status='waiting-for-native-map-writer',sequence=request.sequence)

        exported=pending.exported
        prepared=pending.prepared
        active=prepared.active_cache
        authored=active!='random.sav'
        raw=None
        refusal=None if observed['success'] else str(observed['error'])
        if observed['success']:
            raw,_=checkpoint.read(self.app/native.output_path(pending.frame),world_map.MAX_PACKAGE)
            if len(raw)!=observed['size']:
                raise ValueError('Native map writer receipt size differs')
            if not authored:
                # A landscape return needs no retained cache replacement, so a native map write that does not
                # conserve the returned state must never strand the party on the world map (every destination
                # would be refused as not ready): fall back to the same warm departure a refused writer uses.
                try:
                    world_map.validate_returned(raw,exported,returned_cache=active)
                except (ValueError,LookupError) as error:
                    refusal='validation: '+str(error)[:160]
        if refusal is not None:
            # The original export was archived before requesting the writer.
            # Landscape travel has no authored cache to normalize or replace.
            if authored:
                self.pending=None
                return dict(status='native-map-writer-refused',reason=refusal)
            committed=returned.record(prepared,exported,pending.receipt,pending.producer,
                                      verified_base=True)
            back=departure.publish(self.root,committed,authored_files=exported)
            status='native-map-writer-refused-safe-warm-departure'
            detail=dict(reason=refusal)
        else:
            if authored:
                raw,exported=world_map.normalize_returned(raw,exported,prepared,pending.admitted,
                                                         admitted_sha256=pending.admitted_sha256,
                                                         casualties=returned.casualties(pending.receipt))
            committed=returned.record(prepared,exported,pending.receipt,pending.producer,
                                      verified_base=True)
            saved=world_map.retain(self.root,raw,exported,committed,returned_cache=active)
            if authored:
                current,_=checkpoint.read(self.source/active)
                if current not in (pending.exported[active],exported[active]):
                    raise ValueError('Live authored World changed before verified replacement')
                if current!=exported[active]:
                    host._replace(self.app,'core/user/$$current$$/'+active,exported[active])
                if checkpoint.read(self.source/active)[0]!=exported[active]:
                    raise ValueError('Verified authored map cache readback differs')
            back=dict(departure_id='depart-'+checkpoint.sha(checkpoint.encoded(committed))+'.json')
            status='retained-native-map-checkpoint'
            detail=dict(checkpoint_id=saved.name,package_sha256=checkpoint.sha(raw))
            if len(raw)>6*1024*1024:
                detail['warning']=f'Save package is {len(raw)} bytes; the limit is {world_map.MAX_PACKAGE}'
            if authored:
                # An authored visit changes persistent campaign history, so the verified map checkpoint must be
                # loadable after a restart: expose it create-only in the Host's chooser (verified natively by
                # Co-op Loading exactly this file in a fresh pair). A publication problem never blocks the return.
                try:
                    from tools.campaign_m1_auto_worker import publish_save
                    detail['published_save']=publish_save(
                        self.app,'FOTCoopAuto-Map-'+checkpoint.sha(raw)+'.sav',raw).name
                except Exception as error:
                    detail['publish_error']=str(error)[:120]
        ack=departure.acknowledgment(committed,request.native_pid,episode,request.utc)
        host._replace(self.app,departure.ACK_PATH,ack)
        self.pending=None
        return dict(status=status,**detail,**back)

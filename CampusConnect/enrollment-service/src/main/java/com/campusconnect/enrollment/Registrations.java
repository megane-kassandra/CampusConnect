package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

@Service
class Registrations {
    private final EnrollmentStore store;
    private final Applications applications;
    private final StudentClient student;
    private final Idempotency keys;
    private final TransactionTemplate writes;

    Registrations(EnrollmentStore store,Applications applications,StudentClient student,Idempotency keys,
                  PlatformTransactionManager transactions) {
        this.store=store; this.applications=applications; this.student=student; this.keys=keys;
        writes=new TransactionTemplate(transactions);
    }

    Finalized finalize(Actor actor,UUID id,String header,String rawKey) {
        actor.requireAdmin();
        String key=keys.key(rawKey);
        String action="finalize-application";
        String hash=keys.hash(id);
        var replay=keys.previous(actor,action,key,hash,Finalized.class);
        if (replay.isPresent()) return replay.get();
        Application initial=applications.owned(actor,id,false);
        // Une autre requête peut avoir terminé pendant la première lecture.
        replay=keys.previous(actor,action,key,hash,Finalized.class);
        if (replay.isPresent()) return replay.get();
        Campaign campaign=checkReady(initial,header);
        StudentContext observed=student.context(initial.studentId(),campaign.offer().yearId());
        Identity holder=student.identity(initial.studentId());
        verify(initial,campaign.offer(),observed,holder);
        return writes.execute(tx->keys.execute(actor,action,key,hash,Finalized.class,() -> {
            Application current=applications.owned(actor,id,true);
            Campaign checked=checkReady(current,header);
            verify(current,checked.offer(),observed,holder);
            if (current.type()==ApplicationType.REENROLLMENT && !store.previousEnrollment(current.studentId(),checked.offer()))
                throw rule("REQUIREMENT_MISSING","Une inscription antérieure active dans la même filière est requise.");
            UUID enrollmentId=UUID.randomUUID();
            String reference=store.reference(true,checked.offer().yearCode());
            if (!store.addEnrollment(enrollmentId,reference,current,checked.offer(),observed.recordVersion(),holder))
                throw conflict("DUPLICATE_ENROLLMENT","Une inscription active existe déjà pour cet étudiant et cette année.");
            store.updateApplication(Applications.advance(current,ApplicationState.FINALISE,current.data(),
                    current.submittedAt(),current.ownerId(),current.studentId()));
            store.audit(id,actor,"ENROLLMENT_FINALIZED",Map.of("enrollmentId",enrollmentId,
                    "reference",reference,"studentRecordVersion",observed.recordVersion()));
            return new Finalized(enrollmentId,reference);
        },Finalized::enrollmentId));
    }

    private Campaign checkReady(Application a,String header) {
        match(header,a.version());
        Applications.requireState(a,ApplicationState.APPROUVE);
        if (a.studentId()==null || a.ownerId()==null)
            throw rule("REQUIREMENT_MISSING","Liez le dossier à la fiche Student avant de finaliser.");
        var checks=store.controls(a.id()).stream().filter(c->c.status()==CheckState.VERIFIED).map(Control::type).toList();
        if (!checks.containsAll(store.policy(a.campaignId(),a.policyVersion()).requiredChecks()))
            throw rule("REQUIREMENT_MISSING","Des formalités obligatoires restent à vérifier.");
        return store.campaign(a.campaignId(),false);
    }

    private static void verify(Application a,Offer offer,StudentContext context,Identity holder) {
        if (!a.studentId().equals(context.studentId()) || !a.ownerId().equals(context.authUserId())
                || !a.ownerId().equals(holder.authUserId()) || !offer.yearId().equals(context.yearId())
                || !offer.offeringId().equals(context.offeringId()))
            throw rule("OFFERING_MISMATCH","Le rattachement Student ne correspond pas au dossier et à son offre.");
        if (!"VALIDATED".equals(context.status()) || context.recordVersion()<1)
            throw rule("REQUIREMENT_MISSING","Le rattachement annuel Student doit être validé.");
    }

    Enrollment owned(Actor actor,UUID id,boolean lock) {
        Enrollment e=store.enrollment(id,lock);
        actor.requireOwner(e.ownerId());
        return e;
    }

    EnrollmentView get(Actor actor,UUID id) {
        Enrollment e=owned(actor,id,false);
        Application a=store.application(e.applicationId(),false);
        var catalog=store.catalog(a.campaignId(),null).orElse(new Catalog(0,List.of()));
        return new EnrollmentView(e.id(),e.reference(),e.applicationId(),e.studentId(),e.offer(),e.status(),e.studentVersion(),
                e.finalizedAt(),store.selections(e.id()),catalog,a.data().retakeSubjectIds());
    }
}

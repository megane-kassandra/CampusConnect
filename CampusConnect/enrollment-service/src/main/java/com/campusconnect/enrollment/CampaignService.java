package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.net.URI;
import java.time.Clock;
import java.time.Instant;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
class CampaignService {
    private final EnrollmentStore store;
    private final StudentClient students;
    private final Idempotency keys;
    private final Clock clock;

    CampaignService(EnrollmentStore store,StudentClient students,Idempotency keys,Clock clock) {
        this.store=store; this.students=students; this.keys=keys; this.clock=clock;
    }

    @Transactional(readOnly=true)
    public Page<Campaign> list(UUID year, UUID offer, ApplicationType type, CampaignState state, boolean drafts,
                               String faculty, String program, String yearCode, int page, int size) {
        return store.campaigns(year,offer,type,state,drafts,faculty,program,yearCode,page,size);
    }

    Campaign get(UUID id,Actor actor) {
        Campaign c=store.campaign(id,false);
        if (c.status()==CampaignState.BROUILLON && (actor==null || !actor.admin())) throw missing();
        return c;
    }

    @Transactional
    public Campaign create(Actor actor,NewCampaign input,String rawKey) {
        actor.requireAdmin();
        String key=keys.key(rawKey);
        String hash=keys.hash(input);
        return keys.execute(actor,"create-campaign",key,hash,Campaign.class,() -> {
            if (input.yearId()==null || input.offeringId()==null) throw ApiFailure.invalid("L’année et l’offre sont obligatoires.");
            Offer offer=students.offer(input.offeringId());
            verifyOffer(offer,input.yearId());
            window(input.opensAt(),input.closesAt());
            Campaign c=new Campaign(UUID.randomUUID(),code(input.code()),CampaignState.BROUILLON,input.opensAt(),
                    input.closesAt(),1,1,offer,settings(input.settings()),policy(input.policy()));
            if (!store.addCampaign(c)) throw conflict("DUPLICATE_CAMPAIGN","Ce code existe déjà pour cette année et cette offre.");
            store.addPolicy(c.id(),1,c.policy());
            store.audit(c.id(),actor,"CAMPAIGN_CREATED",Map.of("code",c.code()));
            return c;
        },Campaign::id);
    }

    @Transactional
    public Campaign patch(Actor actor,UUID id,String header,CampaignChange input) {
        actor.requireAdmin();
        Campaign old=store.campaign(id,true);
        match(header,old.version());
        Instant open=input.opensAt()==null?old.opensAt():input.opensAt();
        Instant close=input.closesAt()==null?old.closesAt():input.closesAt();
        Settings updated=input.settings()==null?old.settings():settings(input.settings());
        Policy policy=input.policy()==null?old.policy():policy(input.policy());
        if (old.status()==CampaignState.FERMEE) throw wrong();
        Map<String,?> audit=Map.of();
        if (old.status()==CampaignState.PUBLIEE) {
            if (input.settings()!=null || input.policy()!=null || !open.equals(old.opensAt())
                    || !close.isAfter(old.closesAt()) || !close.isAfter(clock.instant())) throw wrong();
            audit=Map.of("reason",bounded(input.reason(),3,500,"motif"),
                    "reference",bounded(input.reference(),1,300,"communiqué de prorogation"),
                    "previousDeadline",old.closesAt(),"deadline",close);
        }
        window(open,close);
        int policyVersion=old.policyVersion();
        if (!policy.equals(old.policy())) store.addPolicy(id,++policyVersion,policy);
        Campaign next=new Campaign(id,old.code(),old.status(),open,close,old.version()+1,policyVersion,old.offer(),updated,policy);
        store.updateCampaign(next);
        store.audit(id,actor,old.status()==CampaignState.PUBLIEE?"CAMPAIGN_EXTENDED":"CAMPAIGN_UPDATED",audit);
        return next;
    }

    @Transactional
    public Campaign transition(Actor actor,UUID id,String ifMatch,Reason input,boolean publish) {
        actor.requireAdmin();
        Campaign old=store.campaign(id,true);
        match(ifMatch,old.version());
        if (publish && old.status()!=CampaignState.BROUILLON || !publish && old.status()!=CampaignState.PUBLIEE) throw wrong();
        Offer offer=old.offer();
        if (publish) {
            if (!old.closesAt().isAfter(clock.instant())) throw wrong();
            offer=students.offer(offer.offeringId());
            verifyOffer(offer,old.offer().yearId());
        }
        String reason=bounded(input==null?null:input.reason(),3,500,"motif");
        String reference=bounded(input==null?null:input.reference(),0,300,"référence");
        var next=new Campaign(id,old.code(),publish?CampaignState.PUBLIEE:CampaignState.FERMEE,
                old.opensAt(),old.closesAt(),old.version()+1,old.policyVersion(),offer,old.settings(),old.policy());
        store.updateCampaign(next);
        store.audit(id,actor,publish?"CAMPAIGN_PUBLISHED":"CAMPAIGN_CLOSED",Map.of("reason",reason,"reference",reference));
        return next;
    }

    private static void verifyOffer(Offer offer,UUID year) {
        if (!offer.active() || !year.equals(offer.yearId()))
            throw rule("OFFERING_MISMATCH","L’offre doit être active et appartenir à l’année choisie.");
    }

    private static void window(Instant open,Instant close) {
        if (open==null || close==null || !close.isAfter(open)) throw ApiFailure.invalid("Fenêtre de dépôt invalide.");
    }

    private static Settings settings(Settings value) {
        if (value==null) throw ApiFailure.invalid("Paramètres de campagne requis.");
        var types=unique(value.types(),2,"parcours");
        if (types.isEmpty()) throw ApiFailure.invalid("Choisissez au moins un parcours.");
        String link=bounded(value.communique(),0,400,"communiqué");
        if (!link.isEmpty()) {
            try {
                URI uri=URI.create(link);
                if (!List.of("https","http").contains(uri.getScheme()) || uri.getHost()==null || uri.getUserInfo()!=null)
                    throw ApiFailure.invalid("Lien du communiqué invalide.");
            } catch (IllegalArgumentException ex) { throw ApiFailure.invalid("Lien du communiqué invalide."); }
        }
        if (value.feesXaf()!=null && (value.feesXaf()<0 || value.feesXaf()>1000000000L))
            throw ApiFailure.invalid("Montant annoncé invalide.");
        return new Settings(link,bounded(value.description(),0,3000,"description"),value.feesXaf(),types);
    }

    private static Policy policy(Policy value) {
        if (value==null) throw ApiFailure.invalid("Politique de campagne requise.");
        List<String> fields=unique(value.requiredFields(),30,"champs");
        List<String> documents=unique(value.documentTypes(),30,"types de pièce");
        List<String> required=unique(value.requiredDocuments(),30,"pièces obligatoires");
        List<String> checks=unique(value.requiredChecks(),20,"contrôles");
        List.of(fields,documents,required,checks).forEach(list->list.forEach(Domain::code));
        if (!new HashSet<>(documents).containsAll(required)) throw ApiFailure.invalid("Une pièce obligatoire doit être déclarée.");
        return new Policy(fields,documents,required,checks,value.allowLateCorrections());
    }

    private static ApiFailure wrong() {
        return conflict("INVALID_TRANSITION","Cette modification n’est pas autorisée dans l’état actuel de la campagne.");
    }
}

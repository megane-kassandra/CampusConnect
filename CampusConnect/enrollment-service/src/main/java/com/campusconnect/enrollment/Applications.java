package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import static com.campusconnect.enrollment.Domain.ApplicationState.*;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

@Service
class Applications {
    private static final ZoneId DOUALA=ZoneId.of("Africa/Douala");
    private final EnrollmentStore store;
    private final StudentClient students;
    private final Idempotency keys;
    private final Clock clock;

    Applications(EnrollmentStore store,StudentClient students,Idempotency keys,Clock clock) {
        this.store=store; this.students=students; this.keys=keys; this.clock=clock;
    }

    @Transactional(readOnly=true)
    public Page<ApplicationSummary> list(Actor actor,UUID campaign,ApplicationState status,Instant from,Instant to,
                                         String q,int page,int size) {
        if (from!=null && to!=null && !to.isAfter(from)) throw ApiFailure.invalid("Intervalle de dates invalide.");
        if (q!=null && !q.isBlank()) q="%"+bounded(q,0,120,"recherche").toLowerCase(Locale.ROOT)
                .replace("!","!!").replace("%","!%").replace("_","!_")+"%";
        else q=null;
        return store.applications(actor,campaign,status,from,to,q,page,size);
    }

    @Transactional(readOnly=true)
    public ApplicationView view(Actor actor,UUID id) {
        return view(actor,owned(actor,id,false));
    }

    @Transactional
    public CreatedApplication create(Actor actor,NewApplication input,String rawKey) {
        String key=keys.key(rawKey);
        String hash=keys.hash(input);
        return keys.execute(actor,"create-application",key,hash,CreatedApplication.class,() -> {
            if (input.campaignId()==null || input.type()==null) throw ApiFailure.invalid("Campagne et parcours obligatoires.");
            Campaign c=store.campaign(input.campaignId(),true);
            if (!c.open(clock.instant())) throw closed();
            if (!c.settings().types().contains(input.type())) throw rule("REQUIREMENT_MISSING","Ce parcours ne figure pas dans la campagne.");
            Applicant applicant=null;
            String candidateKey=null;
            if (actor.admin()) {
                if (input.applicant()==null) throw ApiFailure.invalid("Identité du candidat au guichet obligatoire.");
                applicant=applicant(input.applicant());
                candidateKey=(applicant.firstName()+" "+applicant.lastName()).toLowerCase(Locale.ROOT).replaceAll("\\s+"," ");
            } else if (input.applicant()!=null) {
                throw ApiFailure.invalid("Votre candidature est rattachée à votre compte.");
            }
            UUID id=UUID.randomUUID();
            String reference=store.reference(false,c.offer().yearCode());
            Application a=new Application(id,reference,c.id(),input.type(),BROUILLON,actor.admin()?null:actor.id(),null,
                    c.policyVersion(),1,null,clock.instant(),new ApplicationData(applicant,fields(input.fields(),c.policy()),null,List.of()));
            if (!store.addApplication(a,candidateKey)) throw conflict("DUPLICATE_APPLICATION","Un dossier actif existe déjà.");
            store.audit(id,actor,"APPLICATION_CREATED",Map.of("source",actor.admin()?"GUICHET":"PORTAIL"));
            return new CreatedApplication(id,reference,BROUILLON,1);
        },CreatedApplication::id);
    }

    @Transactional
    public ApplicationView patch(Actor actor,UUID id,String header,ApplicationPatch input) {
        Application old=versioned(actor,id,header);
        editable(old);
        Map<String,String> delta=fields(input.fields(),store.policy(old.campaignId(),old.policyVersion()));
        Map<String,String> amended=new LinkedHashMap<>(old.data().fields());
        delta.forEach((key,value)-> {
            if (!value.equals(amended.getOrDefault(key,""))) editableTarget(old,"field:"+key);
            amended.put(key,value);
        });
        ApplicationData data=new ApplicationData(old.data().applicant(),amended,old.data().correction(),old.data().retakeSubjectIds());
        var next=advance(old,old.status(),data,old.submittedAt(),old.ownerId(),old.studentId());
        return save(actor,next,"APPLICATION_UPDATED",Map.of());
    }

    @Transactional
    public ApplicationView upload(Actor actor,UUID id,String header,String type,MultipartFile file) {
        Application a=versioned(actor,id,header);
        editable(a);
        code(type);
        editableTarget(a,"document:"+type);
        if (!store.policy(a.campaignId(),a.policyVersion()).documentTypes().contains(type))
            throw rule("DOCUMENT_NOT_ACCEPTED","Ce type de pièce ne figure pas dans la politique de la campagne.");
        UUID doc=UUID.randomUUID();
        FileContent checked=DocumentContent.read(file);
        store.upload(id,doc,type,checked);
        store.releaseDocument(doc);
        return save(actor,advance(a,a.status(),a.data(),a.submittedAt(),a.ownerId(),a.studentId()),
                "DOCUMENT_UPLOADED",Map.of("type",type,"documentId",doc));
    }

    @Transactional
    public FileContent content(Actor actor,UUID id,UUID doc) {
        owned(actor,id,false);
        FileContent file=store.document(id,doc);
        if (actor.admin()) store.audit(id,actor,"DOCUMENT_VIEWED",Map.of("documentId",doc));
        return file;
    }

    @Transactional
    public ApplicationView submit(Actor actor,UUID id,String header) {
        Application a=versioned(actor,id,header);
        editable(a);
        Campaign c=store.campaign(a.campaignId(),true);
        Policy policy=store.policy(c.id(),a.policyVersion());
        Instant now=clock.instant();
        boolean correction=a.status()==A_CORRIGER;
        if (!c.open(now) && !(correction && policy.allowLateCorrections()
                && (!now.isBefore(c.closesAt()) || c.status()==CampaignState.FERMEE))) throw closed();
        Map<String,UUID> documents=documents(id);
        if (!documents.keySet().containsAll(policy.requiredDocuments())
                || policy.requiredFields().stream().anyMatch(key->a.data().fields().getOrDefault(key,"").isBlank()))
            throw rule("REQUIREMENT_MISSING","Complétez les champs et pièces obligatoires.");
        if (correction) verifyCorrection(a,documents);
        var next=advance(a,SOUMIS,a.data(),now,a.ownerId(),a.studentId());
        store.updateApplication(next);
        store.revision(next,documents);
        store.audit(id,actor,correction?"APPLICATION_RESUBMITTED":"APPLICATION_SUBMITTED",Map.of("policyVersion",a.policyVersion()));
        return view(actor,next);
    }

    @Transactional
    public ApplicationView review(Actor actor,UUID id,String header) {
        actor.requireAdmin();
        Application a=versioned(actor,id,header);
        requireState(a,SOUMIS);
        return save(actor,advance(a,EN_INSTRUCTION,a.data(),a.submittedAt(),a.ownerId(),a.studentId()),
                "REVIEW_STARTED",Map.of());
    }

    @Transactional
    public ApplicationView decision(Actor actor,UUID id,String header,DecisionInput input) {
        actor.requireAdmin();
        Application a=versioned(actor,id,header);
        requireState(a,EN_INSTRUCTION);
        if (input.decision()==null) throw ApiFailure.invalid("Décision obligatoire.");
        String reason=bounded(input.reason(),0,500,"motif");
        String reference=bounded(input.reference(),0,300,"référence");
        if (reason.isBlank() && reference.isBlank()) throw ApiFailure.invalid("Motif ou référence de décision obligatoire.");
        Correction changes=null;
        ApplicationState state;
        var retakes=a.data().retakeSubjectIds();
        switch (input.decision()) {
            case REQUEST_CHANGES -> {
                if (reason.isBlank() || input.deadline()==null || !clock.instant().isBefore(input.deadline()))
                    throw ApiFailure.invalid("Un motif et une échéance future sont obligatoires.");
                var targets=unique(input.targets(),60,"corrections");
                if (targets.isEmpty()) throw ApiFailure.invalid("Indiquez les éléments à corriger.");
                var policy=store.policy(a.campaignId(),a.policyVersion());
                if (targets.stream().anyMatch(target->!validTarget(target,policy)))
                    throw ApiFailure.invalid("Un élément demandé ne figure pas dans la politique.");
                if (!policy.allowLateCorrections() && input.deadline().isAfter(store.campaign(a.campaignId(),false).closesAt()))
                    throw rule("REQUIREMENT_MISSING","La politique n’autorise pas une correction après la clôture.");
                changes=new Correction(targets,input.deadline(),reason,reference,a.version(),documents(id),a.data().fields());
                state=A_CORRIGER;
            }
            case APPROVE -> {
                retakes=input.retakeSubjectIds()==null?List.of():unique(input.retakeSubjectIds(),100,"UE à reprendre");
                retakes.forEach(Domain::code);
                if (!retakes.isEmpty()) {
                    Catalog catalog=store.catalog(a.campaignId(),null)
                            .orElseThrow(()->ApiFailure.invalid("Importez le catalogue avant de décider des reprises."));
                    var permitted=catalog.terms().stream().flatMap(term->term.subjects().stream())
                            .filter(subject->subject.category()==Category.RETAKE).map(Subject::id).toList();
                    if (!permitted.containsAll(retakes)) throw ApiFailure.invalid("Une UE à reprendre ne figure pas au catalogue.");
                }
                state=APPROUVE;
            }
            case REJECT -> state=REFUSE;
            default -> throw ApiFailure.invalid("Décision inconnue.");
        }
        var data=new ApplicationData(a.data().applicant(),a.data().fields(),changes,retakes);
        return save(actor,advance(a,state,data,a.submittedAt(),a.ownerId(),a.studentId()),
                "DECISION_"+input.decision(),Map.of("reason",reason,"reference",reference));
    }

    @Transactional
    public ApplicationView withdraw(Actor actor,UUID id,String header,Reason input) {
        Application a=versioned(actor,id,header);
        requireState(a,BROUILLON,SOUMIS,A_CORRIGER);
        return save(actor,advance(a,RETIRE,a.data(),a.submittedAt(),a.ownerId(),a.studentId()),
                "APPLICATION_WITHDRAWN",Map.of("reason",bounded(input.reason(),3,500,"motif")));
    }

    @Transactional
    public ApplicationView link(Actor actor,UUID id,String header,LinkInput input) {
        actor.requireAdmin();
        Application a=versioned(actor,id,header);
        requireState(a,BROUILLON,SOUMIS,EN_INSTRUCTION,A_CORRIGER,APPROUVE);
        if (input.studentId()==null) throw ApiFailure.invalid("Identifiant Student obligatoire.");
        Identity identity=students.identity(input.studentId());
        if (a.ownerId()!=null && !a.ownerId().equals(identity.authUserId())
                || a.studentId()!=null && !a.studentId().equals(identity.studentId()))
            throw rule("IDENTITY_MISMATCH","Le compte Student ne correspond pas au propriétaire du dossier.");
        if (a.ownerId()==null && a.data().applicant()!=null
                && !(sameName(a.data().applicant().firstName(),identity.firstName())
                     && sameName(a.data().applicant().lastName(),identity.lastName())))
            throw rule("IDENTITY_MISMATCH","Le nom du dossier guichet diffère de la fiche Student.");
        if (identity.studentId().equals(a.studentId())) return view(actor,a);
        try {
            return save(actor,advance(a,a.status(),a.data(),a.submittedAt(),identity.authUserId(),identity.studentId()),
                    "STUDENT_LINKED",Map.of("studentId",identity.studentId()));
        } catch (DuplicateKeyException error) {
            throw conflict("DUPLICATE_APPLICATION","Un dossier actif existe pour ce compte. Une vérification est nécessaire.");
        }
    }

    @Transactional
    public ApplicationView check(Actor actor,UUID id,String header,String type,CheckInput input) {
        actor.requireAdmin();
        Application a=versioned(actor,id,header);
        requireState(a,EN_INSTRUCTION,APPROUVE);
        if (!store.policy(a.campaignId(),a.policyVersion()).requiredChecks().contains(type))
            throw ApiFailure.invalid("Formalité hors de la politique du dossier.");
        if (input.status()==null) throw ApiFailure.invalid("Statut de la formalité obligatoire.");
        boolean verified=input.status()==CheckState.VERIFIED;
        String reference=bounded(input.reference(),verified?1:0,160,"référence de preuve");
        if (verified && (input.verifiedOn()==null || input.verifiedOn().isAfter(LocalDate.ofInstant(clock.instant(),DOUALA))))
            throw ApiFailure.invalid("Date de vérification obligatoire et non future.");
        String reason=bounded(input.reason(),input.status()==CheckState.REJECTED?3:0,500,"motif");
        Control control=new Control(type,input.status(),reference,input.verifiedOn(),reason);
        try { store.upsertControl(id,control,actor.id()); }
        catch (DuplicateKeyException error) { throw conflict("DUPLICATE_PAYMENT","Cette référence de paiement a déjà été vérifiée."); }
        return save(actor,advance(a,a.status(),a.data(),a.submittedAt(),a.ownerId(),a.studentId()),
                "CONTROL_UPDATED",Map.of("type",type,"status",input.status(),"reason",reason,"reference",reference));
    }

    List<Revision> revisions(Actor actor,UUID id) {
        actor.requireAdmin();
        owned(actor,id,false);
        return store.revisions(id);
    }

    List<Event> audit(Actor actor,UUID id) {
        actor.requireAdmin();
        owned(actor,id,false);
        return store.events(id);
    }

    Application owned(Actor actor,UUID id,boolean lock) {
        Application a=store.application(id,lock);
        actor.requireOwner(a.ownerId());
        return a;
    }

    private Application versioned(Actor actor,UUID id,String header) {
        Application a=owned(actor,id,true);
        match(header,a.version());
        return a;
    }

    private void editable(Application a) {
        requireState(a,BROUILLON,A_CORRIGER);
        if (a.status()==A_CORRIGER && !clock.instant().isBefore(a.data().correction().deadline()))
            throw rule("CORRECTION_EXPIRED","L’échéance de correction est dépassée.");
    }

    private static void editableTarget(Application a,String target) {
        if (a.status()==A_CORRIGER && !a.data().correction().targets().contains(target))
            throw rule("TARGET_NOT_EDITABLE","Cet élément ne fait pas partie de la demande de correction.");
    }

    private static boolean validTarget(String target,Policy policy) {
        return target.startsWith("field:") && policy.requiredFields().contains(target.substring(6))
                || target.startsWith("document:") && policy.documentTypes().contains(target.substring(9));
    }

    private static void verifyCorrection(Application a,Map<String,UUID> documents) {
        Correction correction=a.data().correction();
        for (String target:correction.targets()) {
            if (target.startsWith("field:")) {
                String key=target.substring(6);
                if (a.data().fields().getOrDefault(key,"").equals(correction.previousFields().getOrDefault(key,"")))
                    throw rule("REQUIREMENT_MISSING","Champ à corriger : "+key+".");
            } else {
                String key=target.substring(9);
                if (java.util.Objects.equals(documents.get(key),correction.previousDocuments().get(key)))
                    throw rule("REQUIREMENT_MISSING","Pièce à remplacer : "+key+".");
            }
        }
    }

    private Map<String,UUID> documents(UUID id) {
        var documents=new LinkedHashMap<String,UUID>();
        store.pieces(id,false).forEach(piece->documents.put(piece.type(),piece.id()));
        return documents;
    }

    private static boolean sameName(String first,String second) {
        return second!=null && normalize(first).equals(normalize(second));
    }

    private static String normalize(String value) {
        return java.text.Normalizer.normalize(value,java.text.Normalizer.Form.NFD).replaceAll("\\p{M}","")
                .strip().replaceAll("\\s+"," ").toLowerCase(Locale.ROOT);
    }

    private static Applicant applicant(Applicant input) {
        String name=bounded(input.firstName(),1,100,"prénom");
        String surname=bounded(input.lastName(),1,100,"nom");
        String email=bounded(input.email(),0,254,"adresse électronique");
        if (!email.isEmpty() && !email.matches("[^\\s@]+@[^\\s@]+\\.[^\\s@]+")) throw ApiFailure.invalid("Adresse électronique invalide.");
        return new Applicant(name,surname,email);
    }

    private static Map<String,String> fields(Map<String,String> input,Policy policy) {
        if (input==null) return Map.of();
        if (input.size()>30 || !policy.requiredFields().containsAll(input.keySet()))
            throw ApiFailure.invalid("Un champ n’est pas défini par la campagne.");
        Map<String,String> cleaned=new LinkedHashMap<>();
        input.forEach((key,value)->cleaned.put(key,bounded(value,0,300,"champ "+key)));
        return cleaned;
    }

    static void requireState(Application a,ApplicationState... allowed) {
        if (!List.of(allowed).contains(a.status())) throw conflict("INVALID_TRANSITION","Cette action est indisponible pour le statut actuel.");
    }

    private static ApiFailure closed() {
        return rule("CAMPAIGN_CLOSED","La fenêtre de dépôt est fermée.");
    }

    static Application advance(Application a,ApplicationState state,ApplicationData data,Instant submitted,UUID owner,UUID student) {
        return new Application(a.id(),a.reference(),a.campaignId(),a.type(),state,owner,student,a.policyVersion(),
                a.version()+1,submitted,a.createdAt(),data);
    }

    private ApplicationView save(Actor actor,Application a,String action,Map<String,?> details) {
        store.updateApplication(a);
        store.audit(a.id(),actor,action,details);
        return view(actor,a);
    }

    private ApplicationView view(Actor actor,Application a) {
        Campaign c=store.campaign(a.campaignId(),false);
        Policy p=store.policy(a.campaignId(),a.policyVersion());
        Map<String,Control> recorded=new LinkedHashMap<>();
        store.controls(a.id()).forEach(control->recorded.put(control.type(),control));
        var checks=p.requiredChecks().stream().map(type->recorded.getOrDefault(type,
                new Control(type,CheckState.PENDING,null,null,null))).toList();
        var history=store.events(a.id()).stream().filter(e->e.action().startsWith("DECISION_")
                || e.action().equals("APPLICATION_SUBMITTED") || e.action().equals("APPLICATION_RESUBMITTED")
                || e.action().equals("ENROLLMENT_FINALIZED") || e.action().equals("APPLICATION_WITHDRAWN")
                || e.action().equals("REVIEW_STARTED"))
                .map(e->new StatusEvent(e.action(),e.occurredAt(),
                        e.action().startsWith("DECISION_") || e.action().equals("REVIEW_STARTED")
                            || e.action().equals("ENROLLMENT_FINALIZED") ? "Scolarité" : "Dossier",
                        e.details().path("reason").asString(""),e.details().path("reference").asString(""))).toList();
        var correction=a.data().correction();
        var enrollment=store.byApplication(a.id()).map(Enrollment::id).orElse(null);
        return new ApplicationView(a.id(),a.reference(),a.campaignId(),a.type(),a.status(),a.studentId(),
                actor.admin()?a.ownerId():null,a.version(),a.policyVersion(),a.submittedAt(),a.createdAt(),
                next(a,checks),enrollment,c,p,actor.admin()?a.data().applicant():null,a.data().fields(),
                correction==null?null:new CorrectionView(correction.targets(),correction.deadline(),correction.reason(),correction.reference()),
                store.pieces(a.id(),actor.admin()),checks,history);
    }

    private static String next(Application a,List<Control> checks) {
        return switch (a.status()) {
            case BROUILLON -> "SUBMIT_APPLICATION";
            case A_CORRIGER -> "CORRECT_APPLICATION";
            case SOUMIS,EN_INSTRUCTION -> "WAIT_FOR_REVIEW";
            case REFUSE,RETIRE -> "CLOSED";
            case FINALISE -> "CHOOSE_SUBJECTS";
            case APPROUVE -> a.studentId()==null?"STUDENT_LINK":
                    checks.stream().filter(check->check.status()!=CheckState.VERIFIED).findFirst()
                        .map(check->check.type()+"_VERIFICATION").orElse("FINALIZATION");
        };
    }
}

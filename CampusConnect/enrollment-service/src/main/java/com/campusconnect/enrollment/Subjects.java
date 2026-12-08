package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.function.Function;
import java.util.stream.Collectors;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
class Subjects {
    private final EnrollmentStore store;
    private final Registrations registrations;

    Subjects(EnrollmentStore store,Registrations registrations) {
        this.store=store; this.registrations=registrations;
    }

    @Transactional
    public Catalog importCatalog(Actor actor,UUID campaignId,String etag,CatalogInput input) {
        actor.requireAdmin();
        var c=store.campaign(campaignId,true);
        match(etag,c.version());
        var terms=unique(input.terms(),20,"semestres");
        if (terms.isEmpty() || terms.stream().map(Term::termId).distinct().count()!=terms.size())
            throw ApiFailure.invalid("Définissez des semestres distincts.");
        Set<String> allIds=new HashSet<>();
        for (Term term:terms) {
            code(term.termId());
            if (term.minimumCredits()<0 || term.maximumCredits()>300 || term.maximumCredits()<term.minimumCredits())
                throw ApiFailure.invalid("Bornes de crédits invalides.");
            var subjects=unique(term.subjects(),150,"UE");
            if (subjects.isEmpty()) throw ApiFailure.invalid("Le catalogue du semestre est vide.");
            Set<String> local=subjects.stream().map(Subject::id).collect(Collectors.toSet());
            for (Subject subject:subjects) {
                if (!allIds.add(code(subject.id()))) throw ApiFailure.invalid("Code d’UE dupliqué.");
                bounded(subject.title(),1,160,"libellé UE");
                if (subject.credits()<1 || subject.credits()>60 || subject.category()==null)
                    throw ApiFailure.invalid("Crédits ou catégorie d’UE invalides.");
                var exclusions=subject.excludes()==null?List.<String>of():unique(subject.excludes(),60,"incompatibilités");
                if (exclusions.contains(subject.id()) || !local.containsAll(exclusions))
                    throw ApiFailure.invalid("Incompatibilité hors semestre ou avec la même UE.");
            }
        }
        int version=store.catalog(campaignId,null).map(Catalog::version).orElse(0)+1;
        var catalog=new Catalog(version,terms);
        store.saveCatalog(campaignId,catalog);
        store.updateCampaign(new Campaign(c.id(),c.code(),c.status(),c.opensAt(),c.closesAt(),c.version()+1,
                c.policyVersion(),c.offer(),c.settings(),c.policy()));
        store.audit(c.id(),actor,"CATALOG_IMPORTED",Map.of("catalogVersion",version));
        return catalog;
    }

    Catalog currentCatalog(Actor actor,UUID campaign) {
        actor.requireAdmin();
        store.campaign(campaign,false);
        return store.catalog(campaign,null).orElse(new Catalog(0,List.of()));
    }

    @Transactional
    public Mutation<Selection> draft(Actor actor,UUID id,String term,String match,String none,SelectionInput input) {
        Enrollment e=registrations.owned(actor,id,true);
        active(e);
        var previous=store.selection(id,code(term)).orElse(null);
        int version;
        if (previous==null) {
            if (!"*".equals(none) || match!=null) throw error(428,"PRECONDITION_REQUIRED","Ajoutez If-None-Match: * à la création.");
            version=1;
        } else {
            if (none!=null) throw error(412,"VERSION_CONFLICT","Une sélection existe déjà.");
            match(match,previous.version());
            if (!"DRAFT".equals(previous.state())) throw conflict("INVALID_TRANSITION","Cette sélection est déjà confirmée.");
            version=previous.version()+1;
        }
        Application a=store.application(e.applicationId(),false);
        Catalog latest=store.catalog(a.campaignId(),null).orElseThrow(Subjects::violation);
        if (input.catalogVersion()!=latest.version() && (previous==null || input.catalogVersion()!=previous.catalogVersion()))
            throw rule("SUBJECT_RULE_VIOLATION","Cette version de catalogue n’est plus disponible pour ce brouillon.");
        var ids=subjectIds(input.subjectIds());
        var chosen=validate(a,term,input.catalogVersion(),ids,false);
        Selection next=new Selection(id,term,input.catalogVersion(),version,"DRAFT",ids,chosen);
        store.saveSelection(next);
        store.audit(e.applicationId(),actor,"SUBJECTS_DRAFT",Map.of("term",term,"ids",ids));
        return new Mutation<>(next,previous==null?201:200,version,null);
    }

    @Transactional
    public Selection confirm(Actor actor,UUID id,String term,String header) {
        Enrollment e=registrations.owned(actor,id,true);
        active(e);
        Selection old=store.selection(id,code(term)).orElseThrow(Domain::missing);
        match(header,old.version());
        if (!"DRAFT".equals(old.state())) throw conflict("INVALID_TRANSITION","Cette sélection est déjà confirmée.");
        Application a=store.application(e.applicationId(),false);
        List<Subject> chosen=validate(a,term,old.catalogVersion(),old.subjectIds(),true);
        Selection result=new Selection(id,term,old.catalogVersion(),old.version()+1,"CONFIRMED",old.subjectIds(),chosen);
        store.saveSelection(result);
        store.audit(e.applicationId(),actor,"SUBJECTS_CONFIRMED",Map.of("term",term,"ids",result.subjectIds(),
                "credits",chosen.stream().mapToInt(Subject::credits).sum()));
        return result;
    }

    Selection get(Actor actor,UUID id,String term) {
        registrations.owned(actor,id,false);
        return store.selection(id,code(term)).orElseThrow(Domain::missing);
    }

    private List<Subject> validate(Application a,String term,int catalogVersion,List<String> ids,boolean confirm) {
        Catalog catalog=store.catalog(a.campaignId(),catalogVersion).orElseThrow(Subjects::violation);
        Term selected=catalog.terms().stream().filter(row->row.termId().equals(term)).findFirst().orElseThrow(Subjects::violation);
        Map<String,Subject> allowed=selected.subjects().stream().collect(Collectors.toMap(Subject::id,Function.identity()));
        if (!allowed.keySet().containsAll(ids)) throw violation();
        var chosen=ids.stream().map(allowed::get).toList();
        for (Subject subject:chosen) {
            if (subject.category()==Category.RETAKE && !a.data().retakeSubjectIds().contains(subject.id())
                    || subject.excludes()!=null && subject.excludes().stream().anyMatch(ids::contains)) throw violation();
        }
        int credits=chosen.stream().mapToInt(Subject::credits).sum();
        if (credits>selected.maximumCredits()) throw rule("SUBJECT_RULE_VIOLATION","Le plafond de crédits est dépassé.");
        if (confirm && (credits<selected.minimumCredits() || selected.subjects().stream().anyMatch(
                subject->subject.category()==Category.REQUIRED && !ids.contains(subject.id()))))
            throw rule("SUBJECT_RULE_VIOLATION","Complétez les UE obligatoires et le minimum de crédits.");
        return chosen;
    }

    private static List<String> subjectIds(List<String> values) {
        if (values==null || values.size()>150 || values.stream().anyMatch(java.util.Objects::isNull)
                || new HashSet<>(values).size()!=values.size()) throw violation();
        values.forEach(Domain::code);
        return List.copyOf(values);
    }

    private static ApiFailure violation() {
        return rule("SUBJECT_RULE_VIOLATION","Le choix contient une UE en double, hors catalogue, incompatible ou non autorisée.");
    }

    static void active(Enrollment enrollment) {
        if (!"ACTIVE".equals(enrollment.status())) throw conflict("INVALID_TRANSITION","L’inscription n’est pas active.");
    }
}

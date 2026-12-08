package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Repository
class EnrollmentStore {
    private static final String CAMPAIGN = """
            SELECT c.*, p.policy FROM campaigns c JOIN campaign_policies p
            ON p.campaign_id=c.id AND p.version=c.policy_version
            """;
    private final JdbcClient db;
    private final JsonMapper json;

    EnrollmentStore(JdbcClient db, JsonMapper json) {
        this.db = db;
        this.json = json;
    }

    Campaign campaign(UUID id, boolean lock) {
        return db.sql(CAMPAIGN + " WHERE c.id=:id" + (lock ? " FOR UPDATE OF c" : "")).param("id", id)
                .query(this::campaign).optional().orElseThrow(Domain::missing);
    }

    Page<Campaign> campaigns(UUID year, UUID offer, ApplicationType type, CampaignState status, boolean drafts,
                             String faculty, String program, String yearCode, int page, int size) {
        String filter = """
                WHERE (:drafts OR c.state<>'BROUILLON') AND (CAST(:year AS uuid) IS NULL OR c.year_id=:year)
                AND (CAST(:offer AS uuid) IS NULL OR c.offering_id=:offer)
                AND (CAST(:status AS text) IS NULL OR c.state=:status)
                AND (CAST(:type AS text) IS NULL OR jsonb_exists(c.settings->'types', :type))
                AND (CAST(:faculty AS text) IS NULL OR c.offer->>'facultyCode'=:faculty)
                AND (CAST(:program AS text) IS NULL OR c.offer->>'programCode'=:program)
                AND (CAST(:yearCode AS text) IS NULL OR c.offer->>'yearCode'=:yearCode)
                """;
        DbParameters parameters = new DbParameters().put("year", year).put("offer", offer).put("type", type)
                .put("status", status).put("drafts", drafts).put("faculty", faculty).put("program", program).put("yearCode",yearCode);
        long total = db.sql("SELECT count(*) FROM (" + CAMPAIGN + filter + ") filtered")
                .params(parameters.values).query(Long.class).single();
        List<Campaign> items = db.sql(CAMPAIGN + filter + " ORDER BY c.opens_at DESC,c.id LIMIT :size OFFSET :offset")
                .params(parameters.values).param("size", size).param("offset", (long) page * size).query(this::campaign).list();
        return new Page<>(items, page, size, total);
    }

    boolean addCampaign(Campaign c) {
        return db.sql("""
                INSERT INTO campaigns (id, year_id, offering_id, code, state, opens_at, closes_at,
                    version, policy_version, offer, settings)
                VALUES (:id,:year,:offerId,:code,:state,:opens,:closes,1,1,CAST(:offer AS jsonb),CAST(:settings AS jsonb))
                ON CONFLICT (year_id,offering_id,code) DO NOTHING
                """).param("id", c.id()).param("year", c.offer().yearId()).param("offerId", c.offer().offeringId())
                .param("code", c.code()).param("state", c.status().name()).param("opens", utc(c.opensAt()))
                .param("closes", utc(c.closesAt())).param("offer", encode(c.offer())).param("settings", encode(c.settings()))
                .update() == 1;
    }

    void updateCampaign(Campaign c) {
        db.sql("""
                UPDATE campaigns SET state=:state,opens_at=:opens,closes_at=:closes,version=:version,
                    policy_version=:policyVersion,offer=CAST(:offer AS jsonb),settings=CAST(:settings AS jsonb) WHERE id=:id
                """).param("id", c.id()).param("state", c.status().name()).param("opens", utc(c.opensAt()))
                .param("closes", utc(c.closesAt())).param("version", c.version()).param("policyVersion", c.policyVersion())
                .param("offer", encode(c.offer())).param("settings", encode(c.settings())).update();
    }

    void addPolicy(UUID campaign, int version, Policy policy) {
        db.sql("INSERT INTO campaign_policies VALUES (:campaign,:version,CAST(:policy AS jsonb))")
                .param("campaign", campaign).param("version", version).param("policy", encode(policy)).update();
    }

    Policy policy(UUID campaign, int version) {
        return db.sql("SELECT policy FROM campaign_policies WHERE campaign_id=:id AND version=:version")
                .param("id", campaign).param("version", version).query((r,i) -> decode(r,"policy",Policy.class)).single();
    }

    Application application(UUID id, boolean lock) {
        return db.sql("SELECT * FROM applications WHERE id=:id" + (lock ? " FOR UPDATE" : "")).param("id", id)
                .query(this::application).optional().orElseThrow(Domain::missing);
    }

    Page<ApplicationSummary> applications(Actor actor, UUID campaign, ApplicationState state, Instant from, Instant to,
                                          String search, int page, int size) {
        String filter = """
                FROM applications WHERE (:admin OR owner_id=:actor)
                AND (CAST(:campaign AS uuid) IS NULL OR campaign_id=:campaign)
                AND (CAST(:state AS text) IS NULL OR state=:state)
                AND (CAST(:from AS timestamptz) IS NULL OR created_at>=:from)
                AND (CAST(:to AS timestamptz) IS NULL OR created_at<:to)
                AND (CAST(:search AS text) IS NULL OR lower(reference) LIKE :search ESCAPE '!'
                  OR lower(concat(data->'applicant'->>'firstName',' ',data->'applicant'->>'lastName')) LIKE :search ESCAPE '!'
                  OR lower(data->'applicant'->>'email') LIKE :search ESCAPE '!')
                """;
        DbParameters params = new DbParameters().put("admin", actor.admin()).put("actor", actor.id()).put("campaign", campaign)
                .put("state", state).put("from", utc(from)).put("to", utc(to)).put("search", search);
        long total = db.sql("SELECT count(*) " + filter).params(params.values).query(Long.class).single();
        List<ApplicationSummary> items = db.sql("""
                SELECT id,reference,campaign_id,type,state,version,created_at,
                    trim(concat(data->'applicant'->>'firstName',' ',data->'applicant'->>'lastName')) AS name
                """ + filter + " ORDER BY created_at DESC,id LIMIT :size OFFSET :offset").params(params.values)
                .param("size", size).param("offset", (long) page * size).query((r,i) ->
                    new ApplicationSummary(uuid(r,"id"),r.getString("reference"),uuid(r,"campaign_id"),
                        ApplicationType.valueOf(r.getString("type")),ApplicationState.valueOf(r.getString("state")),
                        r.getInt("version"),instant(r,"created_at"),r.getString("name"))).list();
        return new Page<>(items,page,size,total);
    }

    boolean addApplication(Application a, String applicantKey) {
        return db.sql("""
                INSERT INTO applications (id,reference,campaign_id,type,state,owner_id,student_id,applicant_key,
                    policy_version,version,data)
                VALUES (:id,:reference,:campaign,:type,:state,:owner,:student,:applicantKey,:policy,1,CAST(:data AS jsonb))
                ON CONFLICT DO NOTHING
                """).param("id",a.id()).param("reference",a.reference()).param("campaign",a.campaignId())
                .param("type",a.type().name()).param("state",a.status().name()).param("owner",a.ownerId())
                .param("student",a.studentId()).param("applicantKey",applicantKey).param("policy",a.policyVersion())
                .param("data",encode(a.data())).update()==1;
    }

    void updateApplication(Application a) {
        db.sql("""
                UPDATE applications SET owner_id=:owner,student_id=:student,state=:state,version=:version,
                    submitted_at=:submitted,data=CAST(:data AS jsonb) WHERE id=:id
                """).param("id",a.id()).param("owner",a.ownerId()).param("student",a.studentId())
                .param("state",a.status().name()).param("version",a.version()).param("submitted",utc(a.submittedAt()))
                .param("data",encode(a.data())).update();
    }

    String reference(boolean enrollment, String year) {
        String query = enrollment ? "SELECT nextval('enrollment_reference')" : "SELECT nextval('application_reference')";
        return (enrollment ? "ENR-" : "INS-") + year.substring(0,4)
                + "-" + String.format(java.util.Locale.ROOT,"%04d",db.sql(query).query(Long.class).single());
    }

    void revision(Application a, Map<String,UUID> documents) {
        db.sql("""
                INSERT INTO application_revisions VALUES (:id,:version,:submitted,CAST(:snapshot AS jsonb))
                """).param("id",a.id()).param("version",a.version()).param("submitted",utc(a.submittedAt()))
                .param("snapshot",encode(Map.of("fields",a.data().fields(),"documents",documents,
                        "policyVersion",a.policyVersion()))).update();
    }

    List<Revision> revisions(UUID app) {
        return db.sql("SELECT * FROM application_revisions WHERE application_id=:id ORDER BY version DESC")
                .param("id",app).query((r,i)->new Revision(r.getInt("version"),instant(r,"submitted_at"),
                    json.readTree(r.getString("snapshot")))).list();
    }

    List<Piece> pieces(UUID app, boolean all) {
        List<Piece> versions=db.sql("""
                SELECT id,type,version,media_type,original_name,state,uploaded_at
                FROM documents WHERE application_id=:app AND state='VALIDATED'
                ORDER BY type,version DESC
                """).param("app",app).query((r,i)->new Piece(uuid(r,"id"),r.getString("type"),r.getInt("version"),
                        r.getString("media_type"),r.getString("original_name"),r.getString("state"),instant(r,"uploaded_at"))).list();
        if (all) return versions;
        var seen=new java.util.HashSet<String>();
        return versions.stream().filter(piece->seen.add(piece.type())).toList();
    }

    void upload(UUID app, UUID id, String type, FileContent content) {
        db.sql("""
                INSERT INTO documents (id,application_id,type,version,media_type,original_name,state,content)
                VALUES (:id,:app,:type,(SELECT coalesce(max(version),0)+1 FROM documents WHERE application_id=:app AND type=:type),
                    :media,:name,'QUARANTINE',:bytes)
                """).param("id",id).param("app",app).param("type",type).param("media",content.mediaType())
                .param("name",content.originalName()).param("bytes",content.bytes()).update();
    }

    void releaseDocument(UUID id) {
        db.sql("UPDATE documents SET state='VALIDATED' WHERE id=:id").param("id",id).update();
    }

    FileContent document(UUID app, UUID id) {
        return db.sql("""
                SELECT media_type, original_name, content FROM documents
                WHERE id=:id AND application_id=:app AND state='VALIDATED'
                """).param("id",id).param("app",app).query((r,i) ->
                    new FileContent(r.getString("media_type"),r.getString("original_name"),r.getBytes("content")))
                .optional().orElseThrow(Domain::missing);
    }

    List<Control> controls(UUID app) {
        return db.sql("SELECT * FROM application_checks WHERE application_id=:id ORDER BY type")
                .param("id",app).query((r,i)->new Control(r.getString("type"),CheckState.valueOf(r.getString("state")),
                    r.getString("evidence"),r.getObject("verification_date",LocalDate.class),r.getString("reason"))).list();
    }

    void upsertControl(UUID app, Control control, UUID actor) {
        db.sql("""
                INSERT INTO application_checks VALUES (:app,:type,:state,:evidence,:verifiedOn,:reason,:actor)
                ON CONFLICT (application_id,type) DO UPDATE SET state=excluded.state,evidence=excluded.evidence,
                verification_date=excluded.verification_date,reason=excluded.reason,actor=excluded.actor
                """).param("app",app).param("type",control.type()).param("state",control.status().name())
                .param("evidence",control.reference()).param("verifiedOn",control.verifiedOn()).param("reason",control.reason())
                .param("actor",actor).update();
    }

    Optional<Enrollment> byApplication(UUID app) {
        return db.sql("SELECT * FROM enrollments WHERE application_id=:id").param("id",app).query(this::enrollment).optional();
    }

    Enrollment enrollment(UUID id, boolean lock) {
        return db.sql("SELECT * FROM enrollments WHERE id=:id" + (lock ? " FOR UPDATE" : "")).param("id",id)
                .query(this::enrollment).optional().orElseThrow(Domain::missing);
    }

    boolean previousEnrollment(UUID student, Offer offer) {
        return db.sql("""
                SELECT EXISTS(SELECT 1 FROM enrollments WHERE student_id=:student AND program_key=:program
                    AND start_date<:date AND status='ACTIVE')
                """).param("student",student).param("program",offer.programKey()).param("date",offer.startsOn())
                .query(Boolean.class).single();
    }

    boolean addEnrollment(UUID id, String reference, Application a, Offer offer, int studentVersion, Identity holder) {
        return db.sql("""
                INSERT INTO enrollments (id,reference,application_id,student_id,owner_id,year_id,offering_id,
                    start_date,program_key,status,student_version,offer,holder)
                VALUES (:id,:reference,:app,:student,:owner,:year,:offering,:start,:program,'ACTIVE',:version,CAST(:offer AS jsonb),CAST(:holder AS jsonb))
                ON CONFLICT DO NOTHING
                """).param("id",id).param("reference",reference).param("app",a.id()).param("student",a.studentId())
                .param("owner",a.ownerId()).param("year",offer.yearId()).param("offering",offer.offeringId())
                .param("start",offer.startsOn()).param("program",offer.programKey()).param("version",studentVersion)
                .param("offer",encode(offer)).param("holder",encode(holder)).update()==1;
    }

    Optional<Catalog> catalog(UUID campaign, Integer version) {
        return db.sql("""
                SELECT data FROM subject_catalogs WHERE campaign_id=:id
                AND (CAST(:version AS integer) IS NULL OR version=:version) ORDER BY version DESC LIMIT 1
                """).param("id",campaign).param("version",version).query((r,i)->decode(r,"data",Catalog.class)).optional();
    }

    void saveCatalog(UUID campaign, Catalog catalog) {
        db.sql("INSERT INTO subject_catalogs VALUES (:id,:version,CAST(:data AS jsonb))")
                .param("id",campaign).param("version",catalog.version()).param("data",encode(catalog)).update();
    }

    List<Selection> selections(UUID id) {
        return db.sql("SELECT * FROM subject_selections WHERE enrollment_id=:id ORDER BY term_id")
                .param("id",id).query(this::selection).list();
    }

    Optional<Selection> selection(UUID id,String term) {
        return db.sql("SELECT * FROM subject_selections WHERE enrollment_id=:id AND term_id=:term")
                .param("id",id).param("term",term).query(this::selection).optional();
    }

    void saveSelection(Selection s) {
        db.sql("""
                INSERT INTO subject_selections VALUES (:id,:term,:catalog,:version,:state,CAST(:subjects AS jsonb),CAST(:snapshot AS jsonb))
                ON CONFLICT (enrollment_id,term_id) DO UPDATE SET catalog_version=excluded.catalog_version,
                    version=excluded.version,state=excluded.state,subject_ids=excluded.subject_ids,snapshot=excluded.snapshot
                """).param("id",s.enrollmentId()).param("term",s.termId()).param("catalog",s.catalogVersion())
                .param("version",s.version()).param("state",s.state()).param("subjects",encode(s.subjectIds()))
                .param("snapshot",encode(s.subjects())).update();
    }

    void audit(UUID target, Actor actor, String action, Map<String,?> details) {
        db.sql("""
                INSERT INTO audit_events (resource_id,actor_id,action,details,request_id)
                VALUES (:id,:actor,:action,CAST(:details AS jsonb),:request)
                """).param("id",target).param("actor",actor.id()).param("action",action)
                .param("details",encode(details)).param("request",RequestContext.id()).update();
    }

    List<Event> events(UUID target) {
        return db.sql("SELECT * FROM audit_events WHERE resource_id=:id ORDER BY id DESC")
                .param("id",target).query((r,i)->new Event(r.getString("action"),instant(r,"occurred_at"),
                    json.readTree(r.getString("details")),uuid(r,"actor_id"),r.getString("request_id"))).list();
    }

    boolean reserve(Actor actor,String action,String key,String fingerprint) {
        return db.sql("""
                INSERT INTO idempotency_requests (actor_id,action,key,fingerprint) VALUES (:actor,:action,:key,:hash)
                ON CONFLICT DO NOTHING
                """).param("actor",actor.id()).param("action",action).param("key",key).param("hash",fingerprint).update()==1;
    }

    Optional<Replay> replay(Actor actor,String action,String key) {
        return db.sql("SELECT * FROM idempotency_requests WHERE actor_id=:actor AND action=:action AND key=:key")
                .param("actor",actor.id()).param("action",action).param("key",key)
                .query((r,i)->new Replay(r.getString("fingerprint"),uuid(r,"resource_id"),json.readTree(r.getString("response"))))
                .optional();
    }

    void remember(Actor actor,String action,String key,UUID resource, Object response) {
        db.sql("""
                UPDATE idempotency_requests SET resource_id=:resource,response=CAST(:response AS jsonb)
                WHERE actor_id=:actor AND action=:action AND key=:key
                """).param("resource",resource).param("response",encode(response)).param("actor",actor.id())
                .param("action",action).param("key",key).update();
    }

    String encode(Object value) { return json.writeValueAsString(value); }
    <T> T fromNode(JsonNode node, Class<T> type) { return json.treeToValue(node,type); }

    private Campaign campaign(ResultSet r,int i) throws SQLException {
        return new Campaign(uuid(r,"id"),r.getString("code"),CampaignState.valueOf(r.getString("state")),
                instant(r,"opens_at"),instant(r,"closes_at"),r.getInt("version"),r.getInt("policy_version"),
                decode(r,"offer",Offer.class),decode(r,"settings",Settings.class),decode(r,"policy",Policy.class));
    }

    private Application application(ResultSet r,int i) throws SQLException {
        return new Application(uuid(r,"id"),r.getString("reference"),uuid(r,"campaign_id"),
                ApplicationType.valueOf(r.getString("type")),ApplicationState.valueOf(r.getString("state")),
                uuid(r,"owner_id"),uuid(r,"student_id"),r.getInt("policy_version"),r.getInt("version"),
                instant(r,"submitted_at"),instant(r,"created_at"),decode(r,"data",ApplicationData.class));
    }

    private Enrollment enrollment(ResultSet r,int i) throws SQLException {
        return new Enrollment(uuid(r,"id"),r.getString("reference"),uuid(r,"application_id"),uuid(r,"student_id"),
                uuid(r,"owner_id"),decode(r,"offer",Offer.class),r.getString("status"),r.getInt("student_version"),instant(r,"finalized_at"),decode(r,"holder",Identity.class));
    }

    private Selection selection(ResultSet r,int i) throws SQLException {
        List<String> ids = new ArrayList<>();
        json.readTree(r.getString("subject_ids")).forEach(n->ids.add(n.asString()));
        List<Subject> subjects = new ArrayList<>();
        json.readTree(r.getString("snapshot")).forEach(n->subjects.add(fromNode(n,Subject.class)));
        return new Selection(uuid(r,"enrollment_id"),r.getString("term_id"),r.getInt("catalog_version"),
                r.getInt("version"),r.getString("state"),ids,subjects);
    }

    private <T> T decode(ResultSet r,String field,Class<T> cls) throws SQLException {
        return json.readValue(r.getString(field),cls);
    }
    private static UUID uuid(ResultSet r,String col) throws SQLException { return r.getObject(col,UUID.class); }
    private static Instant instant(ResultSet r,String col) throws SQLException {
        OffsetDateTime value=r.getObject(col,OffsetDateTime.class);
        return value==null?null:value.toInstant();
    }
    private static OffsetDateTime utc(Instant time) { return time==null?null:time.atOffset(ZoneOffset.UTC); }

    private static final class DbParameters {
        final Map<String,Object> values=new HashMap<>();
        DbParameters put(String key,Object value) { values.put(key,value instanceof Enum<?> e ? e.name() : value); return this; }
    }
}

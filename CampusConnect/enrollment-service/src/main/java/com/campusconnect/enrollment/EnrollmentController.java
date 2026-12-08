package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping(EnrollmentController.PREFIX)
class EnrollmentController {
    static final String PREFIX="/api/enrollments/v1";
    private static final String APP="/applications/{id}";
    private static final String CAMP="/campaigns/{id}";
    private static final String REG="/enrollments/{id}";
    private static final String SUBJECTS=REG+"/terms/{termId}/subjects";
    private static final String MATCH=HttpHeaders.IF_MATCH;
    private static final String KEY="Idempotency-Key";
    private final CampaignService campaigns;
    private final Applications applications;
    private final Registrations registrations;
    private final Subjects subjects;

    EnrollmentController(CampaignService campaigns,Applications applications,Registrations registrations,Subjects subjects) {
        this.campaigns=campaigns; this.applications=applications; this.registrations=registrations; this.subjects=subjects;
    }

    @GetMapping("/campaigns")
    Page<Campaign> campaigns(@AuthenticationPrincipal Jwt jwt,@RequestParam(required=false) UUID yearId,
                             @RequestParam(required=false) UUID offeringId,@RequestParam(required=false) ApplicationType type,
                             @RequestParam(required=false) CampaignState status,@RequestParam(defaultValue="false") boolean includeDrafts,
                             @RequestParam(required=false) String facultyCode,@RequestParam(required=false) String programCode,
                             @RequestParam(required=false) String yearCode,
                             @RequestParam(defaultValue="0") @Min(0) int page,
                             @RequestParam(defaultValue="20") @Min(1) @Max(100) int size) {
        if (includeDrafts) {
            if (jwt==null) throw error(401,"UNAUTHORIZED","Authentification requise.");
            Actor.from(jwt).requireAdmin();
        }
        if (facultyCode!=null) code(facultyCode);
        if (programCode!=null) code(programCode);
        if (yearCode!=null && !yearCode.matches("[0-9]{4}-[0-9]{4}")) throw ApiFailure.invalid("Année académique invalide.");
        return campaigns.list(yearId,offeringId,type,status,includeDrafts,facultyCode,programCode,yearCode,page,size);
    }

    @GetMapping(CAMP)
    ResponseEntity<Campaign> campaign(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        Campaign c=campaigns.get(id,jwt==null?null:Actor.from(jwt));
        return versioned(200,c.version(),c,null);
    }

    @PostMapping("/campaigns")
    ResponseEntity<Campaign> newCampaign(@AuthenticationPrincipal Jwt jwt,
            @RequestHeader(value=KEY,required=false) String key,@RequestBody NewCampaign input) {
        Campaign c=campaigns.create(Actor.from(jwt),input,key);
        return versioned(201,c.version(),c,PREFIX+"/campaigns/"+c.id());
    }

    @PatchMapping(CAMP)
    ResponseEntity<Campaign> changeCampaign(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody CampaignChange input) {
        Campaign c=campaigns.patch(Actor.from(jwt),id,match,input);
        return versioned(200,c.version(),c,null);
    }

    @PostMapping(CAMP+"/publish")
    ResponseEntity<Campaign> publish(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody Reason input) {
        Campaign c=campaigns.transition(Actor.from(jwt),id,match,input,true);
        return versioned(200,c.version(),c,null);
    }

    @PostMapping(CAMP+"/close")
    ResponseEntity<Campaign> close(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody Reason input) {
        Campaign c=campaigns.transition(Actor.from(jwt),id,match,input,false);
        return versioned(200,c.version(),c,null);
    }

    @GetMapping(CAMP+"/catalog")
    Catalog catalog(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        return subjects.currentCatalog(Actor.from(jwt),id);
    }

    @PutMapping(CAMP+"/catalog")
    Catalog catalog(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
                    @RequestHeader(value=MATCH,required=false) String match,@RequestBody CatalogInput input) {
        return subjects.importCatalog(Actor.from(jwt),id,match,input);
    }

    @GetMapping("/applications")
    Page<ApplicationSummary> applications(@AuthenticationPrincipal Jwt jwt,@RequestParam(required=false) UUID campaignId,
            @RequestParam(required=false) ApplicationState status,@RequestParam(required=false) Instant from,
            @RequestParam(required=false) Instant to,@RequestParam(required=false) String q,
            @RequestParam(defaultValue="0") @Min(0) int page,@RequestParam(defaultValue="20") @Min(1) @Max(100) int size) {
        return applications.list(Actor.from(jwt),campaignId,status,from,to,q,page,size);
    }

    @PostMapping("/applications")
    ResponseEntity<CreatedApplication> create(@AuthenticationPrincipal Jwt jwt,
            @RequestHeader(value=KEY,required=false) String key,@RequestBody NewApplication input) {
        CreatedApplication a=applications.create(Actor.from(jwt),input,key);
        return versioned(201,a.version(),a,PREFIX+"/applications/"+a.id());
    }

    @GetMapping(APP)
    ResponseEntity<ApplicationView> application(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        return applicationResponse(applications.view(Actor.from(jwt),id),200);
    }

    @PatchMapping(APP)
    ResponseEntity<ApplicationView> patch(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody ApplicationPatch input) {
        return applicationResponse(applications.patch(Actor.from(jwt),id,match,input),200);
    }

    @PostMapping(value=APP+"/documents",consumes=MediaType.MULTIPART_FORM_DATA_VALUE)
    ResponseEntity<ApplicationView> upload(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestParam String type,
            @RequestParam MultipartFile file) {
        return applicationResponse(applications.upload(Actor.from(jwt),id,match,type,file),201);
    }

    @GetMapping(APP+"/documents/{docId}/content")
    ResponseEntity<byte[]> document(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,@PathVariable UUID docId) {
        var file=applications.content(Actor.from(jwt),id,docId);
        return download(file.bytes(),MediaType.parseMediaType(file.mediaType()),file.originalName());
    }

    @PostMapping(APP+"/submit")
    ResponseEntity<ApplicationView> submit(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match) {
        return applicationResponse(applications.submit(Actor.from(jwt),id,match),200);
    }

    @PostMapping(APP+"/withdraw")
    ResponseEntity<ApplicationView> withdraw(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody Reason input) {
        return applicationResponse(applications.withdraw(Actor.from(jwt),id,match,input),200);
    }

    @PostMapping(APP+"/review")
    ResponseEntity<ApplicationView> review(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match) {
        return applicationResponse(applications.review(Actor.from(jwt),id,match),200);
    }

    @PostMapping(APP+"/decision")
    ResponseEntity<ApplicationView> decide(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody DecisionInput input) {
        return applicationResponse(applications.decision(Actor.from(jwt),id,match,input),200);
    }

    @PutMapping(APP+"/student-link")
    ResponseEntity<ApplicationView> link(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody LinkInput input) {
        return applicationResponse(applications.link(Actor.from(jwt),id,match,input),200);
    }

    @PutMapping(APP+"/checks/{type}")
    ResponseEntity<ApplicationView> check(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,@PathVariable String type,
            @RequestHeader(value=MATCH,required=false) String match,@RequestBody CheckInput input) {
        return applicationResponse(applications.check(Actor.from(jwt),id,match,type,input),200);
    }

    @GetMapping(APP+"/revisions")
    List<Revision> revisions(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        return applications.revisions(Actor.from(jwt),id);
    }

    @GetMapping(APP+"/audit")
    List<Event> audit(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        return applications.audit(Actor.from(jwt),id);
    }

    @PostMapping(APP+"/finalize")
    ResponseEntity<Finalized> finalize(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,
            @RequestHeader(value=MATCH,required=false) String match,@RequestHeader(value=KEY,required=false) String key) {
        Finalized f=registrations.finalize(Actor.from(jwt),id,match,key);
        return ResponseEntity.created(URI.create(PREFIX+"/enrollments/"+f.enrollmentId())).body(f);
    }

    @GetMapping(REG)
    EnrollmentView enrollment(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        return registrations.get(Actor.from(jwt),id);
    }

    @PutMapping(SUBJECTS)
    ResponseEntity<Selection> draft(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,@PathVariable String termId,
            @RequestHeader(value=MATCH,required=false) String match,
            @RequestHeader(value=HttpHeaders.IF_NONE_MATCH,required=false) String none,@RequestBody SelectionInput input) {
        Mutation<Selection> result=subjects.draft(Actor.from(jwt),id,termId,match,none,input);
        return versioned(result.httpStatus(),result.version(),result.body(),null);
    }

    @GetMapping(SUBJECTS)
    ResponseEntity<Selection> selection(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,@PathVariable String termId) {
        Selection result=subjects.get(Actor.from(jwt),id,termId);
        return versioned(200,result.version(),result,null);
    }

    @PostMapping(SUBJECTS+"/confirm")
    ResponseEntity<Selection> confirm(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,@PathVariable String termId,
            @RequestHeader(value=MATCH,required=false) String match) {
        Selection result=subjects.confirm(Actor.from(jwt),id,termId,match);
        return versioned(200,result.version(),result,null);
    }

    @GetMapping(REG+"/certificate")
    ResponseEntity<byte[]> certificate(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id) {
        Enrollment e=registrations.owned(Actor.from(jwt),id,false);
        return download(Certificates.enrollment(e),MediaType.APPLICATION_PDF,e.reference()+".pdf");
    }

    @GetMapping(SUBJECTS+"/certificate")
    ResponseEntity<byte[]> subjectsCertificate(@AuthenticationPrincipal Jwt jwt,@PathVariable UUID id,@PathVariable String termId) {
        Actor actor=Actor.from(jwt);
        Enrollment e=registrations.owned(actor,id,false);
        byte[] pdf=Certificates.subjects(e,subjects.get(actor,id,termId));
        return download(pdf,MediaType.APPLICATION_PDF,e.reference()+"-UE-"+termId+".pdf");
    }

    private static ResponseEntity<ApplicationView> applicationResponse(ApplicationView view,int status) {
        return versioned(status,view.version(),view,null);
    }

    private static <T> ResponseEntity<T> versioned(int status,int version,T body,String location) {
        var response=ResponseEntity.status(status).eTag(etag(version));
        if (location!=null) response.location(URI.create(location));
        return response.body(body);
    }

    private static ResponseEntity<byte[]> download(byte[] bytes,MediaType type,String name) {
        return ResponseEntity.ok().contentType(type).contentLength(bytes.length)
                .header(HttpHeaders.CONTENT_DISPOSITION,ContentDisposition.attachment().filename(name,StandardCharsets.UTF_8).build().toString())
                .header("X-Content-Type-Options","nosniff").body(bytes);
    }
}

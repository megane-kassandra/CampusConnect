package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.PDPageContentStream;
import org.apache.pdfbox.pdmodel.common.PDRectangle;
import org.apache.pdfbox.pdmodel.font.PDType1Font;
import org.apache.pdfbox.pdmodel.font.Standard14Fonts;

final class Certificates {
    private static final DateTimeFormatter DATE=DateTimeFormatter.ofPattern("dd/MM/yyyy").withZone(ZoneId.of("Africa/Douala"));
    private Certificates() {}

    static byte[] enrollment(Enrollment e) {
        Subjects.active(e);
        return render("Fiche d'inscription universitaire",lines(e));
    }

    static byte[] subjects(Enrollment e, Selection selection) {
        Subjects.active(e);
        if (!"CONFIRMED".equals(selection.state()))
            throw conflict("INVALID_TRANSITION","Confirmez les UE avant de télécharger la fiche.");
        var rows=lines(e);
        rows.add("Semestre : "+selection.termId()+" — Catalogue v"+selection.catalogVersion());
        rows.add("");
        selection.subjects().forEach(subject->rows.add(subject.id()+" — "+subject.title()+" — "+subject.credits()+" crédits — "+subject.category()));
        rows.add("Total : "+selection.subjects().stream().mapToInt(Subject::credits).sum()+" crédits");
        return render("Fiche de choix des UE",rows);
    }

    private static List<String> lines(Enrollment e) {
        return new ArrayList<>(List.of("Référence : "+e.reference(),
                "Étudiant : "+e.holder().firstName()+" "+e.holder().lastName(),
                "Matricule : "+e.holder().matricule(),
                "Année : "+e.offer().yearCode(),
                "Établissement : "+e.offer().facultyLabel(),
                "Filière : "+e.offer().programLabel(),
                "Niveau : "+e.offer().levelLabel(),
                "Finalisée le : "+DATE.format(e.finalizedAt())));
    }

    private static byte[] render(String heading,List<String> lines) {
        try (PDDocument doc=new PDDocument(); var bytes=new ByteArrayOutputStream()) {
            var font=new PDType1Font(Standard14Fonts.FontName.HELVETICA);
            var bold=new PDType1Font(Standard14Fonts.FontName.HELVETICA_BOLD);
            var printed=new ArrayList<String>();
            for (String line:lines) {
                String remaining=printable(line,font);
                while (remaining.length()>86) {
                    int split=remaining.lastIndexOf(' ',86);
                    if (split<1) split=86;
                    printed.add(remaining.substring(0,split));
                    remaining=remaining.substring(split).stripLeading();
                }
                printed.add(remaining);
            }
            for (int offset=0;offset<printed.size();offset+=35) {
                PDPage page=new PDPage(PDRectangle.A4);
                doc.addPage(page);
                try (var content=new PDPageContentStream(doc,page)) {
                    content.beginText();
                    content.setFont(bold,20);
                    content.newLineAtOffset(45,790);
                    content.showText("CampusConnect");
                    content.newLineAtOffset(0,-29);
                    content.setFont(bold,15);
                    content.showText(heading);
                    content.setFont(font,11);
                    for (String row:printed.subList(offset,Math.min(offset+35,printed.size()))) {
                        content.newLineAtOffset(0,-19);
                        content.showText(row);
                    }
                    content.endText();
                }
            }
            doc.save(bytes);
            return bytes.toByteArray();
        } catch (IOException error) { throw new IllegalStateException("Génération du PDF indisponible.",error); }
    }

    private static String printable(String value,PDType1Font font) {
        var result=new StringBuilder();
        value.codePoints().forEach(point->{
            String c=new String(Character.toChars(point));
            try { font.getStringWidth(c); result.append(c); }
            catch (IOException | IllegalArgumentException error) { result.append('?'); }
        });
        return result.toString();
    }
}

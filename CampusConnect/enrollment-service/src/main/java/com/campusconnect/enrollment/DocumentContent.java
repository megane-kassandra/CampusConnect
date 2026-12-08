package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Set;
import javax.imageio.ImageIO;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.cos.COSArray;
import org.apache.pdfbox.cos.COSBase;
import org.apache.pdfbox.cos.COSDictionary;
import org.apache.pdfbox.cos.COSName;
import org.apache.pdfbox.cos.COSObject;
import org.springframework.web.multipart.MultipartFile;

final class DocumentContent {
    private static final Set<String> ACTIVE_KEYS=Set.of("JavaScript","JS","Launch","OpenAction","AA","EmbeddedFiles",
            "RichMedia","XFA","AcroForm","SubmitForm");

    private DocumentContent() {}

    static FileContent read(MultipartFile upload) {
        if (upload.isEmpty()) throw ApiFailure.invalid("La pièce est vide.");
        if (upload.getSize()>5242880) throw error(413,"DOCUMENT_TOO_LARGE","La pièce dépasse 5 Mio.");
        try {
            byte[] bytes=upload.getBytes();
            if (bytes.length>5242880) throw error(413,"DOCUMENT_TOO_LARGE","La pièce dépasse 5 Mio.");
            String name=upload.getOriginalFilename();
            if (name==null) name="justificatif";
            name=name.replace('\\','/');
            name=name.substring(name.lastIndexOf('/')+1).replaceAll("[\\p{Cntrl}]", "_").strip();
            String safeName=name.isBlank()?"justificatif":name.substring(0,Math.min(name.length(),180));
            String media=bytes.length>=5 && new String(bytes,0,5,java.nio.charset.StandardCharsets.US_ASCII).equals("%PDF-")
                    ? pdf(bytes) : image(bytes);
            return new FileContent(media,safeName,bytes);
        } catch (IOException | RuntimeException error) {
            if (error instanceof ApiFailure failure) throw failure;
            throw rejected();
        }
    }

    private static String pdf(byte[] bytes) throws IOException {
        try (var pdf=Loader.loadPDF(bytes)) {
            if (pdf.isEncrypted() || pdf.getNumberOfPages()<1 || pdf.getNumberOfPages()>30) throw rejected();
            var objects=new ArrayDeque<COSBase>();
            var visited=Collections.newSetFromMap(new IdentityHashMap<COSBase,Boolean>());
            objects.add(pdf.getDocumentCatalog().getCOSObject());
            while (!objects.isEmpty()) {
                var object=objects.removeFirst();
                if (!visited.add(object)) continue;
                if (visited.size()>60000) throw rejected();
                if (object instanceof COSObject indirect && indirect.getObject()!=null) objects.add(indirect.getObject());
                if (object instanceof COSDictionary map) {
                    for (var entry:map.entrySet()) {
                        if (ACTIVE_KEYS.contains(entry.getKey().getName())) throw rejected();
                        if (entry.getKey().equals(COSName.S) && entry.getValue() instanceof COSName action
                                && ACTIVE_KEYS.contains(action.getName())) throw rejected();
                        if (entry.getValue()!=null) objects.add(entry.getValue());
                    }
                }
                if (object instanceof COSArray array) for (COSBase child:array) if (child!=null) objects.add(child);
            }
            return "application/pdf";
        }
    }

    private static String image(byte[] bytes) throws IOException {
        try (var stream=ImageIO.createImageInputStream(new ByteArrayInputStream(bytes))) {
            var readers=ImageIO.getImageReaders(stream);
            if (!readers.hasNext()) throw rejected();
            var reader=readers.next();
            try {
                reader.setInput(stream,true,true);
                String kind=reader.getFormatName().toLowerCase(java.util.Locale.ROOT);
                if (!Set.of("png","jpeg").contains(kind) || (long)reader.getWidth(0)*reader.getHeight(0)>12000000
                        || reader.read(0)==null) throw rejected();
                return "image/"+kind;
            } finally { reader.dispose(); }
        }
    }

    private static ApiFailure rejected() {
        return error(422,"DOCUMENT_NOT_ACCEPTED","Déposez un PDF passif, un PNG ou un JPEG lisible et de taille autorisée.");
    }
}

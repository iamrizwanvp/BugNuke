// Extract locally so the author can redact the excerpt before sending it.
export async function requirementText(file: File): Promise<string> {
  if (!/\.(txt|md|pdf|docx)$/i.test(file.name) || file.size > 5 * 1024 * 1024)
    throw new Error("Choose a TXT, Markdown, PDF or DOCX file up to 5 MB.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  let text: string;
  try {
    const decoder = new TextDecoder("utf-8", {fatal:true});
    if (/\.pdf$/i.test(file.name)) {
      const {getDocumentProxy, extractText} = await import("unpdf");
      const pdf = await getDocumentProxy(bytes);
      try {
        if (pdf.numPages > 100) throw new Error();
        text = (await extractText(pdf, {mergePages:true})).text;
      } finally {
        await pdf.loadingTask.destroy();
      }
    } else if (/\.docx$/i.test(file.name)) {
      const {unzipSync} = await import("fflate");
      const part = "word/document.xml";
      const xml = unzipSync(bytes, {filter: entry =>
        entry.name === part && entry.originalSize <= 4 * 1024 * 1024})[part];
      const body = decoder.decode(xml);
      if (/<!DOCTYPE/i.test(body)) throw new Error();
      const document = new DOMParser().parseFromString(body, "application/xml");
      if (document.querySelector("parsererror")) throw new Error();
      text = Array.from(document.getElementsByTagNameNS("*","p"), p =>
        Array.from(p.getElementsByTagNameNS("*","t"), el => el.textContent).join("")
      ).join("\n");
    } else {
      text = decoder.decode(bytes);
    }
  } catch {
    throw new Error("Couldn’t read this document. Paste an excerpt or choose an unlocked text document.");
  }
  if (!text.trim() || text.includes("\0"))
    throw new Error("No readable text found. Paste the relevant requirements instead.");
  return text.trim();
}

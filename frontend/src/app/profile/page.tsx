"use client";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardTitle } from "@/components/ui/card";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { PageHeader } from "@/components/ui/page-header";
import { ErrorState } from "@/components/ui/state";

function toBase64(bytes: Uint8Array): string {
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
  return btoa(bin);
}

export default function Profile() {
  const { data, error, reload } = useApi(api.profile);
  const [busy, setBusy] = useState(false);
  const [uploadError, setUploadError] = useState<ApiError | null>(null);
  const [saved, setSaved] = useState<string | null>(null);

  async function onFile(file: File) {
    setBusy(true);
    setUploadError(null);
    setSaved(null);
    try {
      await api.uploadResume(file.name, toBase64(new Uint8Array(await file.arrayBuffer())));
      setSaved(file.name);
      await reload();
    } catch (e) {
      setUploadError(e instanceof ApiError ? e : new ApiError("Unexpected error"));
    } finally {
      setBusy(false);
    }
  }

  const p = data?.profile;
  return (
    <>
      <PageHeader title="Profile" description="Your CV and what the local model read from it." />
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <Card>
          <CardTitle>Your CV</CardTitle>
          <p className="mb-3 text-sm text-muted-foreground">
            Upload your CV once. It stays here and is used for every match score and tailored resume until you upload a different one.
            The local model reads it on this machine; nothing is sent anywhere. Use a Word (.docx) file so tailored resumes keep your formatting.
          </p>
          {error && <ErrorState title="Your profile could not be loaded" message={error} />}
          {data?.file && (
            <p className="mb-3 text-sm">
              Current CV: <strong>{data.file.name ?? "text only"}</strong>
              {data.file.uploaded_at && <span className="text-muted-foreground"> (uploaded {new Date(data.file.uploaded_at).toLocaleString("en-GB")})</span>}{" "}
              <Badge tone={data.file.has_word_template ? "ok" : "warn"}>{data.file.has_word_template ? "Word template kept" : "No Word template"}</Badge>
            </p>
          )}
          {data && !data.has_resume && <p className="mb-3 text-sm text-muted-foreground">No CV yet. Upload one below: match scores and tailored documents need it, and jobs show "Not scored" until then.</p>}
          {data?.note && <p className="mb-3 text-sm text-warning">{data.note}</p>}
          <label className="mb-1 block text-xs text-muted-foreground" htmlFor="cv-file">{data?.has_resume ? "Replace your CV (.docx or .txt)" : "Upload your CV (.docx or .txt)"}</label>
          <input id="cv-file" type="file" accept=".docx,.txt,.md" disabled={busy} className="min-h-9 w-full max-w-md cursor-pointer rounded-lg border border-border-strong bg-background text-sm text-muted-foreground file:mr-3 file:min-h-9 file:cursor-pointer file:border-0 file:border-r file:border-border-strong file:bg-muted file:px-3.5 file:text-sm file:font-medium file:text-foreground hover:file:bg-border disabled:opacity-60" onChange={(e) => e.target.files?.[0] && onFile(e.target.files[0])} />
          {busy && <p role="status" className="mt-3 text-sm text-muted-foreground">Reading your CV with the local model... (about a minute on a 6 GB GPU)</p>}
          {saved && !busy && <p role="status" className="mt-3 text-sm text-success">Saved {saved}. Your previous CV file, if any, is kept in the resume folder under "previous".</p>}
          {uploadError && (
            <p role="alert" className="mt-3 text-sm text-danger">
              {uploadError.message} {uploadError.retryable && "Your current CV was not changed. You can retry."}
            </p>
          )}
        </Card>

        {p && (
          <Card>
            <CardTitle>What the model read from it</CardTitle>
            <p className="mb-3 text-xs text-muted-foreground">Check this is right. Match scores use it, and tailoring never adds anything that is not in your CV.</p>
            <dl className="space-y-2 text-sm">
              <div><dt className="text-muted-foreground">Name</dt><dd>{p.full_name ?? "Not found"}</dd></div>
              <div><dt className="text-muted-foreground">Seniority / years</dt><dd>{p.seniority}{p.years_experience !== null ? ` / ${p.years_experience} years` : ""}</dd></div>
              <div><dt className="text-muted-foreground">Summary</dt><dd>{p.summary}</dd></div>
              <div><dt className="text-muted-foreground">Core skills</dt><dd>{p.core_skills.join(", ")}</dd></div>
              <div><dt className="text-muted-foreground">Domains</dt><dd>{p.domains.join(", ") || "None found"}</dd></div>
              <div><dt className="text-muted-foreground">Past roles</dt><dd>{p.past_roles.join("; ") || "None found"}</dd></div>
            </dl>
          </Card>
        )}
      </div>
    </>
  );
}

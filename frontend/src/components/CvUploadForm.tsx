import { useState, type ChangeEvent, type FormEvent } from "react";
import { ShieldCheck, Upload } from "lucide-react";
import { ErrorMessage } from "./ErrorMessage";
import { Button } from "./ui/button";

// The server checks the same limit. This check gives an answer before the upload starts.
const MAX_CV_FILE_BYTES = 5 * 1024 * 1024;

interface CvUploadFormProps {
  isUploading: boolean;
  error: Error | null;
  onUpload: (cvFile: File, consentToCloudflare: boolean) => void;
}

export function CvUploadForm({
  isUploading,
  error,
  onUpload,
}: CvUploadFormProps) {
  const [cvFile, setCvFile] = useState<File | null>(null);
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  const [hasConsent, setHasConsent] = useState(false);
  const canUpload = cvFile !== null && hasConsent && !isUploading;

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const chosenFile = event.target.files?.[0] ?? null;
    setCvFile(null);
    setFileProblem(null);
    if (chosenFile === null) return;
    const fileName = chosenFile.name.toLowerCase();
    if (!fileName.endsWith(".pdf") && !fileName.endsWith(".docx")) {
      setFileProblem("Choose a PDF or DOCX file.");
    } else if (chosenFile.size > MAX_CV_FILE_BYTES) {
      setFileProblem("The file is larger than 5 MB.");
    } else {
      setCvFile(chosenFile);
    }
  }

  function startUpload() {
    if (cvFile !== null && hasConsent) onUpload(cvFile, hasConsent);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    startUpload();
  }

  return (
    <form className="cv-upload" onSubmit={handleSubmit}>
      <div className="cv-panel-heading">
        <h2>Start with your CV.</h2>
        <p>
          Upload your CV, the AI reads it and builds a draft profile of your
          skills. You check the draft before it is saved.
        </p>
      </div>

      <div className="cv-notice">
        <h3>
          What happens to your CV?
        </h3>
        <ul>
          <li>
            Your CV is read by the local API. E-mail addresses, phone numbers
            and links are replaced with placeholders. Names and postal addresses
            are not removed.
          </li>
          <li>
            The masked text is sent to Cloudflare Workers AI to
            find your skills, languages and experience.
          </li>
          <li>
            The file and its text are not saved. Only the profile you review is
            saved in your DynamoDB table. It is deleted automatically after 30
            days, or when you delete it.
          </li>
        </ul>
      </div>

      <label className="cv-field" htmlFor="cv-file">
        CV file (PDF or DOCX, up to 5 MB)
      </label>
      <input
        id="cv-file"
        className="cv-file-input"
        type="file"
        accept=".pdf,.docx"
        onChange={handleFileChange}
        disabled={isUploading}
      />
      {fileProblem !== null && (
        <p className="cv-problem" role="alert">
          {fileProblem}
        </p>
      )}

      <label className="checkbox-row cv-consent">
        <input
          type="checkbox"
          checked={hasConsent}
          onChange={(event) => setHasConsent(event.target.checked)}
          disabled={isUploading}
        />
        I agree to send the masked text of my CV to Cloudflare Workers AI.
      </label>

      {error !== null && (
        <ErrorMessage
          title="Your CV couldn't be analyzed"
          error={error}
          onRetry={startUpload}
        />
      )}

      <div className="cv-actions">
        <Button
          type="submit"
          variant="default"
          loading={isUploading}
          disabled={!canUpload}
          leftIcon={<Upload size={16} aria-hidden="true" />}
        >
          {isUploading ? "Analyzing your CV…" : "Analyze my CV"}
        </Button>
        {isUploading && (
          <span className="cv-fineprint" role="status">
            This can take up to a minute. Please keep this page open.
          </span>
        )}
      </div>
    </form>
  );
}

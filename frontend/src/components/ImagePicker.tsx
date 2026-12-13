import { DragEvent, useEffect, useRef, useState } from "react";

interface Props {
  file: File | null;
  onChange: (f: File | null) => void;
}

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;

export default function ImagePicker({ file, onChange }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const accept = (f: File | undefined) => {
    if (!f) return;
    if (!ACCEPTED.includes(f.type)) return setError("Format accepté : JPEG, PNG ou WebP");
    if (f.size > MAX_BYTES) return setError("Image trop lourde (10 Mo max)");
    setError(null);
    onChange(f);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    accept(e.dataTransfer.files[0]);
  };

  return (
    <div
      className={`dropzone ${over ? "dropzone-over" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
    >
      {preview ? (
        <div className="dropzone-preview">
          <img src={preview} alt="Photo envoyée" />
          <div>
            <p className="dropzone-name">{file?.name}</p>
            <button type="button" className="link-button" onClick={() => onChange(null)}>
              Changer de photo
            </button>
          </div>
        </div>
      ) : (
        <button type="button" className="dropzone-empty" onClick={() => input.current?.click()}>
          <strong>Glissez une photo ici</strong>
          <span>ou cliquez pour choisir un fichier (JPEG, PNG, WebP)</span>
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept={ACCEPTED.join(",")}
        hidden
        onChange={(e) => accept(e.target.files?.[0])}
      />
      {error && <p className="form-error">{error}</p>}
    </div>
  );
}

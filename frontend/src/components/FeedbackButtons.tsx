import { useState } from "react";
import { api } from "../api";

interface Props {
  productId: number;
  searchId: number;
}

// « Pertinent / pas pertinent » : alimente la base des retours utilisateurs.
export default function FeedbackButtons({ productId, searchId }: Props) {
  const [value, setValue] = useState<boolean | null>(null);
  const [error, setError] = useState(false);

  const send = async (relevant: boolean) => {
    const previous = value;
    setValue(relevant);
    setError(false);
    try {
      await api.feedback(productId, relevant, searchId);
    } catch {
      setValue(previous);
      setError(true);
    }
  };

  return (
    <div className="feedback" role="group" aria-label="Ce résultat est-il pertinent ?">
      <span className="feedback-label">{error ? "Échec, réessayer" : "Pertinent ?"}</span>
      <button
        type="button"
        className={`chip ${value === true ? "chip-yes" : ""}`}
        aria-pressed={value === true}
        onClick={() => send(true)}
      >
        Oui
      </button>
      <button
        type="button"
        className={`chip ${value === false ? "chip-no" : ""}`}
        aria-pressed={value === false}
        onClick={() => send(false)}
      >
        Non
      </button>
    </div>
  );
}

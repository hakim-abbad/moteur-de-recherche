import { Facets, Filters } from "../api";

interface Props {
  facets: Facets | null;
  value: Filters;
  onChange: (f: Filters) => void;
}

const GENDER_FR: Record<string, string> = {
  Men: "Homme",
  Women: "Femme",
  Boys: "Garçon",
  Girls: "Fille",
  Unisex: "Unisexe",
};

export default function FiltersPanel({ facets, value, onChange }: Props) {
  const set = (patch: Partial<Filters>) => onChange({ ...value, ...patch });
  const num = (s: string) => (s === "" ? undefined : Number(s));
  const active = Object.values(value).some((v) => v !== undefined && v !== "");

  return (
    <aside className="filters" aria-label="Filtres">
      <div className="filters-head">
        <h2>Filtres</h2>
        {active && (
          <button type="button" className="link-button" onClick={() => onChange({})}>
            Effacer
          </button>
        )}
      </div>

      <label>
        Catégorie
        <select value={value.category ?? ""} onChange={(e) => set({ category: e.target.value || undefined })}>
          <option value="">Toutes</option>
          {facets?.categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>

      <label>
        Type d'article
        <select
          value={value.article_type ?? ""}
          onChange={(e) => set({ article_type: e.target.value || undefined })}
        >
          <option value="">Tous</option>
          {facets?.article_types.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>

      <label>
        Genre
        <select value={value.gender ?? ""} onChange={(e) => set({ gender: e.target.value || undefined })}>
          <option value="">Tous</option>
          {facets?.genders.map((g) => (
            <option key={g} value={g}>
              {GENDER_FR[g] ?? g}
            </option>
          ))}
        </select>
      </label>

      <label>
        Couleur
        <select value={value.colour ?? ""} onChange={(e) => set({ colour: e.target.value || undefined })}>
          <option value="">Toutes</option>
          {facets?.colours.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </label>

      <fieldset className="price">
        <legend>Prix (MAD)</legend>
        <input
          type="number"
          inputMode="numeric"
          min={0}
          placeholder={facets ? String(Math.floor(facets.price_min)) : "min"}
          value={value.price_min ?? ""}
          onChange={(e) => set({ price_min: num(e.target.value) })}
          aria-label="Prix minimum"
        />
        <span aria-hidden>–</span>
        <input
          type="number"
          inputMode="numeric"
          min={0}
          placeholder={facets ? String(Math.ceil(facets.price_max)) : "max"}
          value={value.price_max ?? ""}
          onChange={(e) => set({ price_max: num(e.target.value) })}
          aria-label="Prix maximum"
        />
      </fieldset>
    </aside>
  );
}

import { useEffect, useRef, useState } from "react";
import { clock } from "./types";

type Element = {
  idShort?: string;
  modelType: string;
  value?: unknown;
};
type Shell = { submodels: { idShort: string; submodelElements: Element[] }[] };
type Repair = { start: number; minutes: number; announced: number };

const children = (e?: Element) => (Array.isArray(e?.value) ? (e.value as Element[]) : []);
const child = (items: Element[], name: string) => items.find((e) => e.idShort === name);

/** The value of a text element. Texts in several languages are shown in English. */
function text(e?: Element): string {
  if (e?.modelType !== "MultiLanguageProperty") return typeof e?.value === "string" ? e.value : "";
  const texts = e.value as { language: string; text: string }[];
  return (texts.find((t) => t.language === "en") ?? texts[0])?.text ?? "";
}

export function Passport({ machine, onClose }: { machine: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [shell, setShell] = useState<Shell | null>(null);
  const [repairs, setRepairs] = useState<Repair[]>([]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    dialog.current?.showModal();
    const load = async (path: string) => {
      const response = await fetch(`/api/machines/${machine}/${path}`);
      if (!response.ok) throw new Error(path);
      return response.json();
    };
    load("passport").then(setShell).catch(() => setFailed(true));
    load("history").then(setRepairs).catch(() => setRepairs([]));
  }, [machine]);

  const submodel = (name: string) => shell?.submodels.find((s) => s.idShort === name)?.submodelElements ?? [];
  const nameplate = submodel("Nameplate");
  const status = submodel("LiveStatus");
  const down = text(child(status, "DownSince"));
  const skills = children(child(submodel("CapabilityDescription"), "CapabilitySet")).map((container) => {
    const parts = children(container);
    const properties = children(child(parts, "PropertySet"));
    const value = (name: string) => text(children(child(properties, `${name}Container`))[0]);
    return {
      name: parts.find((p) => p.modelType === "Capability")?.idShort,
      factor: Number(value("TimeFactor")),
      setup: Number(value("SetupMinutes")),
    };
  });

  return (
    <dialog ref={dialog} onClose={onClose} aria-labelledby="passport-title">
      <h2 id="passport-title">Passport of {machine}</h2>
      {failed && <p>The passport could not be loaded.</p>}
      {!failed && !shell && <p>Loading.</p>}
      {shell && (
        <>
          <dl>
            <dt>Product</dt>
            <dd>{text(child(nameplate, "ManufacturerProductDesignation"))}</dd>
            <dt>Maker</dt>
            <dd>{text(child(nameplate, "ManufacturerName"))}</dd>
            <dt>Serial number</dt>
            <dd>{text(child(nameplate, "SerialNumber"))}</dd>
            <dt>Status</dt>
            <dd>
              {text(child(status, "State"))}
              {down && ` since ${clock(Number(down))}`}
            </dd>
          </dl>
          <h3>Offered capabilities</h3>
          <ul>
            {skills.map((s) => (
              <li key={s.name}>
                {s.name}, {s.factor === 1 ? "standard speed" : `takes ${Math.round((s.factor - 1) * 100)}% longer`},{" "}
                {s.setup} min setup
              </li>
            ))}
          </ul>
          <h3>Past repairs</h3>
          {repairs.length === 0 ? (
            <p>None recorded yet.</p>
          ) : (
            <ul>
              {repairs.slice(-5).map((r, i) => (
                <li key={i}>
                  {clock(r.start)}: took {Math.round(r.minutes)} min, announced {Math.round(r.announced)} min
                </li>
              ))}
            </ul>
          )}
          <p className="note">
            This is an Asset Administration Shell with the official templates of the Industrial Digital Twin
            Association. The maker and serial number are invented.{" "}
            <a href={`/api/machines/${machine}/passport`} target="_blank" rel="noreferrer">
              Open as JSON
            </a>
          </p>
        </>
      )}
      <button onClick={() => dialog.current?.close()}>Close</button>
    </dialog>
  );
}

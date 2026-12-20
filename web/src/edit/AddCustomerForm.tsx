import { useId, useState } from "react";
import { api, type CustomerChanges } from "../api/client";
import { useLoaded } from "../feature/useLoaded";
import { strings } from "../strings";
import type { CustomerDraft, useAddCustomer } from "./useAddCustomer";

type LngLat = [number, number];

const text = strings.customers;
const label = (key: string) => strings.feature.fields[key] ?? key;

/** The typed-in attributes of the new Customer (its Pipe and meter come from the map). */
interface Typed {
  nomor_sambungan: string;
  customer_status: string;
  name: string;
  address: string;
  golongan_tarif: string;
}

const EMPTY: Typed = {
  nomor_sambungan: "",
  customer_status: "Active",
  name: "",
  address: "",
  golongan_tarif: "",
};

function Field({
  name,
  value,
  onChange,
  options,
}: {
  name: keyof Typed;
  value: string;
  onChange: (value: string) => void;
  options?: readonly string[] | undefined;
}) {
  const id = useId();
  const change = (event: { target: { value: string } }) => {
    onChange(event.target.value);
  };
  return (
    <div className="form-row">
      <label htmlFor={id}>{label(name)}</label>
      {options ? (
        <select id={id} value={value} onChange={change}>
          {options.map((option) => (
            <option key={option}>{option}</option>
          ))}
        </select>
      ) : (
        <input id={id} value={value} required={name === "nomor_sambungan"} onChange={change} />
      )}
    </div>
  );
}

/** What a save sends: the typed attributes (an empty optional one left out) and the Pipe. */
function attributesOf(typed: Typed, pipeId: number): CustomerChanges {
  const attributes: CustomerChanges = {
    nomor_sambungan: typed.nomor_sambungan,
    customer_status: typed.customer_status,
    pipe_id: pipeId,
  };
  for (const key of ["name", "address", "golongan_tarif"] as const) {
    const value = typed[key].trim();
    if (value !== "") attributes[key] = value;
  }
  return attributes;
}

/** The new Customer's Pipe and Pick on map. */
function PipeRow({ draft, onPick }: { draft: CustomerDraft; onPick: () => void }) {
  return (
    <>
      <div className="form-row">
        <span>{text.pipe}</span>
        <output data-testid="new-customer-pipe">{draft.pipe?.asset_code ?? text.noPipe}</output>
        <button type="button" aria-pressed={draft.picking} onClick={onPick}>
          {text.pickOnMap}
        </button>
      </div>
      {draft.picking && <p className="hint">{text.picking}</p>}
    </>
  );
}

interface Props {
  adding: ReturnType<typeof useAddCustomer>;
  /** Save the new Customer; resolves to whether it was added. */
  onSave: (attributes: CustomerChanges, point: LngLat) => Promise<boolean>;
}

/**
 * Add Customer's form in the sidebar (ui.md § Edit Mode): the Pipe, pre-filled with the nearest
 * eligible one and changed by **Pick on map**, the required Nomor Sambungan typed by hand, and
 * the Customer Status, Name, Address and Golongan Tarif. A rejected save keeps the input.
 */
export function AddCustomerForm({ adding, onSave }: Props) {
  const [typed, setTyped] = useState(EMPTY);
  const values = useLoaded(
    "coded-values",
    async () => (await api.GET("/api/coded-values")).data ?? null,
  );
  const loaded = values.state === "done" ? values.value.customer_status : undefined;
  const statuses = loaded ?? [EMPTY.customer_status];
  const { draft } = adding;
  if (!draft) return <p className="hint">{text.clickAtMeter}</p>;
  const field = (name: keyof Typed, options?: readonly string[]) => (
    <Field
      name={name}
      value={typed[name]}
      options={options}
      onChange={(value) => {
        setTyped({ ...typed, [name]: value });
      }}
    />
  );
  const { pipe } = draft;
  return (
    <form
      className="feature-form editing"
      aria-label={text.newCustomer}
      onSubmit={(event) => {
        event.preventDefault();
        if (!pipe) return;
        void onSave(attributesOf(typed, pipe.id), draft.point).then((added) => {
          if (!added) return;
          setTyped(EMPTY);
          adding.clear();
        });
      }}
    >
      <h3>{text.newCustomer}</h3>
      <PipeRow draft={draft} onPick={adding.pick} />
      {field("nomor_sambungan")}
      {field("customer_status", statuses)}
      {field("name")}
      {field("address")}
      {field("golongan_tarif")}
      <div className="form-actions">
        <button type="submit" disabled={!pipe || typed.nomor_sambungan.trim() === ""}>
          {strings.edit.save}
        </button>
      </div>
    </form>
  );
}

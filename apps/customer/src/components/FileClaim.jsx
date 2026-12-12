import { useMemo, useState } from 'react'
import { createClaim, fetchGarages, verifyPolicy } from '../api.js'
import { inr, date, words } from '../format.js'
import { CLAIM_TYPES, DOC_LABELS, PART_TYPES, REQUIRED_DOCS } from '../status.js'
import Loading from './Loading.jsx'
import ErrorNote from './ErrorNote.jsx'
import Icon from './Icon.jsx'

const STEPS = ['Policy', 'Incident', 'Garage', 'Documents', 'Estimate', 'Review']

const EMPTY_FORM = {
  policy_number: '',
  vehicle_registration: '',
  policy: null,
  claim_type: '',
  incident_date: '',
  description: '',
  damaged_parts_text: '',
  garage_id: null,
  documents: [],
  estimate_lines: [],
  defer_to_garage: true,
}

/**
 * The guided claim journey (§3.1): six small steps, everything preserved,
 * plain words, no wrong turns. Ends with the tracking ID confirmation.
 */
export default function FileClaim({ onTracked, onPolicyDashboard, initialPolicy = '', initialType = '' }) {
  const [step, setStep] = useState(0)
  const [form, setForm] = useState({ ...EMPTY_FORM, policy_number: initialPolicy, claim_type: initialType })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [confirmed, setConfirmed] = useState(null)

  const update = (patch) => setForm((f) => ({ ...f, ...patch }))
  const go = (next) => {
    setError(null)
    setStep(next)
  }

  if (confirmed) {
    return <Confirmation result={confirmed} onTrack={() => onTracked(confirmed.claim_id)} onRestart={() => { setConfirmed(null); setForm(EMPTY_FORM); go(0) }} />
  }

  return (
    <div className="wizard">
      <p className="progress">
        <span className="progress-caption">
          Step {step + 1} of {STEPS.length} · {STEPS[step]}
        </span>
        <span className="progress-track" aria-hidden="true">
          <span
            className="progress-fill"
            style={{ width: `${Math.round((step / (STEPS.length - 1)) * 100)}%` }}
          />
        </span>
      </p>
      <ol className="steps" aria-label="Claim steps">
        {STEPS.map((label, i) => (
          <li
            key={label}
            className={i === step ? 'is-current' : i < step ? 'is-done' : ''}
            aria-current={i === step ? 'step' : undefined}
          >
            <span className="step-num">{i < step ? '✓' : i + 1}</span>
            <span className="step-label">{label}</span>
          </li>
        ))}
      </ol>

      {error ? <ErrorNote message={error} /> : null}

      <div className="wizard-body" key={step}>
        {step === 0 && (
          <PolicyStep
            form={form}
            update={update}
            busy={busy}
            setBusy={setBusy}
            onNext={() => go(1)}
            setError={setError}
            onPolicyDashboard={onPolicyDashboard}
          />
        )}
        {step === 1 && <IncidentStep form={form} update={update} onNext={() => go(2)} onBack={() => go(0)} />}
        {step === 2 && <GarageStep form={form} update={update} onNext={() => go(3)} onBack={() => go(1)} />}
        {step === 3 && <DocumentsStep form={form} update={update} onNext={() => go(4)} onBack={() => go(2)} />}
        {step === 4 && <EstimateStep form={form} update={update} onNext={() => go(5)} onBack={() => go(3)} />}
        {step === 5 && (
          <ReviewStep
            form={form}
            onBack={() => go(4)}
            busy={busy}
            onConfirm={async () => {
              setBusy(true)
              setError(null)
              try {
                const result = await createClaim({
                  policy_number: form.policy_number,
                  vehicle_registration: form.vehicle_registration,
                  claim_type: form.claim_type,
                  incident_date: form.incident_date,
                  description: form.description,
                  garage_id: form.garage_id,
                  documents: form.documents,
                  damaged_parts: String(form.damaged_parts_text || '')
                    .split(/[,;\n]/)
                    .map((p) => p.trim())
                    .filter(Boolean)
                    .slice(0, 12),
                  estimate_lines: form.defer_to_garage ? [] : form.estimate_lines,
                })
                setConfirmed(result)
              } catch (err) {
                setError(err.message)
              } finally {
                setBusy(false)
              }
            }}
          />
        )}
      </div>
    </div>
  )
}

/* --- step 1: policy ------------------------------------------------------- */

function PolicyStep({ form, update, busy, setBusy, onNext, setError, onPolicyDashboard }) {
  const [checked, setChecked] = useState(null)

  async function verify(event) {
    event.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const policy = await verifyPolicy(form.policy_number.trim(), form.vehicle_registration.trim())
      setChecked(policy)
      update({ policy, policy_number: form.policy_number.trim(), vehicle_registration: form.vehicle_registration.trim() })
    } catch (err) {
      setChecked(null)
      update({ policy: null })
      if (err.status === 404) {
        setError("We couldn't match that policy number and registration. Please double-check both — they're printed on your policy document.")
      } else {
        setError(err.message)
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <section>
      <h2>Let's find your policy</h2>
      <p className="step-hint">Two details from your policy document — we'll pull up your cover.</p>
      <form onSubmit={verify} className="stack">
        <label className="field">
          <span>Policy number</span>
          <input
            className="control"
            placeholder="e.g. MP-1002"
            value={form.policy_number}
            onChange={(e) => update({ policy_number: e.target.value, policy: null, })}
            required
          />
        </label>
        <label className="field">
          <span>Vehicle registration</span>
          <input
            className="control"
            placeholder="e.g. PB10CD5678"
            value={form.vehicle_registration}
            onChange={(e) => update({ vehicle_registration: e.target.value, policy: null })}
            required
          />
        </label>
        <div className="step-actions">
          <button type="submit" className="btn btn-primary" disabled={busy || !form.policy_number.trim() || !form.vehicle_registration.trim()}>
            {busy ? 'Checking…' : 'Find my policy'}
          </button>
        </div>
      </form>

      {busy ? <Loading label="Checking your policy…" /> : null}

      {checked && !busy ? (
        <div className="policy-found" role="status">
          <p className="policy-found-title">Found it — you're covered.</p>
          <p className="policy-found-car">{checked.make} {checked.model} · <span className="mono">{checked.vehicle_registration}</span></p>
          <p className="policy-found-meta">
            Cover {date(checked.start_date)} – {date(checked.end_date)} · IDV {inr(checked.idv_inr)}
            {checked.zero_dep_addon ? ' · Zero-dep add-on' : ''}
          </p>
          <button type="button" className="btn btn-primary" onClick={onNext}>
            Continue
          </button>
          {onPolicyDashboard ? (
            <button type="button" className="btn btn-ghost" onClick={() => onPolicyDashboard(checked)}>
              See everything on this policy <Icon name="arrow" size={15} />
            </button>
          ) : null}
        </div>
      ) : null}
    </section>
  )
}

/* --- step 2: incident ------------------------------------------------------ */

function IncidentStep({ form, update, onNext, onBack }) {
  const today = useMemo(() => new Date().toISOString().slice(0, 10), [])

  function proceed(event) {
    event.preventDefault()
    if (!form.claim_type || !form.incident_date || !form.description.trim()) return
    onNext()
  }

  return (
    <section>
      <h2>What happened?</h2>
      <p className="step-hint">Plain words are fine — this is exactly what our team reads.</p>
      <form onSubmit={proceed} className="stack">
        <fieldset className="field">
          <legend>Type of claim</legend>
          <div className="type-grid">
            {CLAIM_TYPES.map((t) => (
              <label key={t.value} className={`type-card${form.claim_type === t.value ? ' is-picked' : ''}`}>
                <input
                  type="radio"
                  name="claim_type"
                  value={t.value}
                  checked={form.claim_type === t.value}
                  onChange={() => update({ claim_type: t.value })}
                />
                <span className="type-title">{t.title}</span>
                <span className="type-hint">{t.hint}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <label className="field">
          <span>Date of incident</span>
          <input
            type="date"
            className="control"
            max={today}
            value={form.incident_date}
            onChange={(e) => update({ incident_date: e.target.value })}
            required
          />
          <small className="field-help">If it happened today, that's fine.</small>
        </label>

        <label className="field">
          <span>Describe what happened</span>
          <textarea
            className="control"
            rows={4}
            placeholder="Where were you, what was damaged, were there any injuries…"
            value={form.description}
            onChange={(e) => update({ description: e.target.value })}
            required
          />
        </label>

        <label className="field">
          <span>Damaged components <small className="field-help">optional — names only, e.g. rear bumper, tail lamp</small></span>
          <input
            className="control"
            placeholder="e.g. rear bumper, left tail lamp"
            value={form.damaged_parts_text || ''}
            onChange={(e) => update({ damaged_parts_text: e.target.value })}
          />
        </label>

        <div className="step-actions">
          <button type="button" className="btn btn-ghost" onClick={onBack}>Back</button>
          <button type="submit" className="btn btn-primary" disabled={!form.claim_type || !form.incident_date || !form.description.trim()}>
            Continue
          </button>
        </div>
      </form>
    </section>
  )
}

/* --- step 3: garage --------------------------------------------------------- */

function GarageStep({ form, update, onNext, onBack }) {
  const [garages, setGarages] = useState(null)
  const [error, setError] = useState(null)
  const [onlyNetwork, setOnlyNetwork] = useState(false)

  if (garages === null && !error) {
    fetchGarages()
      .then(setGarages)
      .catch((err) => setError(err.message))
  }

  const visible = (garages || []).filter((g) => (onlyNetwork ? g.network : true))

  return (
    <section>
      <h2>Where will your car be repaired?</h2>
      <p className="step-hint">
        Network garages mean cashless — you don't pay upfront. Any other garage works too; you pay
        first and we reimburse you.
      </p>
      {error ? <ErrorNote message={error} onRetry={() => { setError(null); setGarages(null) }} /> : null}
      {!garages && !error ? <Loading label="Finding garages near you…" /> : null}

      {garages ? (
        <>
          <label className="check-line">
            <input type="checkbox" checked={onlyNetwork} onChange={(e) => setOnlyNetwork(e.target.checked)} />
            <span>Show only cashless (network) garages</span>
          </label>
          <div className="garage-list" role="radiogroup" aria-label="Choose a garage">
            {visible.map((g) => (
              <label key={g.id} className={`garage-card${form.garage_id === g.id ? ' is-picked' : ''}`}>
                <input
                  type="radio"
                  name="garage"
                  checked={form.garage_id === g.id}
                  onChange={() => update({ garage_id: g.id, garage: g })}
                />
                <span className="garage-name">{g.name}</span>
                <span className="garage-city">{g.city}</span>
                <span className={g.network ? 'net net-yes' : 'net net-no'}>
                  {g.network ? 'Cashless · network' : 'Pay & reimburse'}
                </span>
              </label>
            ))}
          </div>
          {visible.length === 0 ? <p className="step-hint">No network garages listed — untick the filter to see all.</p> : null}
          <div className="step-actions">
            <button type="button" className="btn btn-ghost" onClick={onBack}>Back</button>
            <button type="button" className="btn btn-primary" onClick={onNext} disabled={form.garage_id == null}>
              Continue
            </button>
          </div>
        </>
      ) : null}
    </section>
  )
}

/* --- step 4: documents -------------------------------------------------------- */

function DocumentsStep({ form, update, onNext, onBack }) {
  const required = REQUIRED_DOCS[form.claim_type] || []

  function toggle(doc) {
    update({
      documents: form.documents.includes(doc)
        ? form.documents.filter((d) => d !== doc)
        : [...form.documents, doc],
    })
  }

  return (
    <section>
      <h2>Which documents do you already have?</h2>
      <p className="step-hint">
        Tick what's in hand — nothing is rejected at this step. Anything you don't have, we'll track
        with you later.
      </p>
      <div className="doc-choices">
        {required.map((doc) => (
          <label key={doc} className={`doc-choice${form.documents.includes(doc) ? ' is-picked' : ''}`}>
            <input type="checkbox" checked={form.documents.includes(doc)} onChange={() => toggle(doc)} />
            <span>{DOC_LABELS[doc] || words(doc)}</span>
          </label>
        ))}
      </div>
      <p className="reassure">
        {form.documents.length === required.length
          ? 'That’s everything we need — well done.'
          : `${required.length - form.documents.length} of ${required.length} still to gather. That's okay — continue for now.`}
      </p>
      <div className="step-actions">
        <button type="button" className="btn btn-ghost" onClick={onBack}>Back</button>
        <button type="button" className="btn btn-primary" onClick={onNext}>Continue</button>
      </div>
    </section>
  )
}

/* --- step 5: estimate ------------------------------------------------------------ */

function EstimateStep({ form, update, onNext, onBack }) {
  const [draft, setDraft] = useState({ part: '', part_type: 'plastic', amount: '' })

  function addLine(event) {
    event.preventDefault()
    const amount = Number(draft.amount)
    if (!draft.part.trim() || !Number.isFinite(amount) || amount <= 0) return
    update({
      estimate_lines: [
        ...form.estimate_lines,
        { part: draft.part.trim(), part_type: draft.part_type, amount_inr: Math.round(amount) },
      ],
      defer_to_garage: false,
    })
    setDraft({ part: '', part_type: 'plastic', amount: '' })
  }

  const total = form.estimate_lines.reduce((sum, l) => sum + l.amount_inr, 0)

  return (
    <section>
      <h2>Do you know the repair cost?</h2>
      <p className="step-hint">
        Most people don't yet — that's normal. Your garage can add the estimate later, and it
        doesn't hold up your claim.
      </p>

      <label className="check-line check-big">
        <input
          type="checkbox"
          checked={form.defer_to_garage}
          onChange={(e) => update({ defer_to_garage: e.target.checked })}
        />
        <span>My garage will provide the estimate</span>
      </label>

      {!form.defer_to_garage ? (
        <>
          <form onSubmit={addLine} className="line-form">
            <input
              className="control"
              placeholder="Part — e.g. front bumper"
              value={draft.part}
              onChange={(e) => setDraft({ ...draft, part: e.target.value })}
            />
            <select
              className="control"
              value={draft.part_type}
              onChange={(e) => setDraft({ ...draft, part_type: e.target.value })}
              aria-label="Part type"
            >
              {PART_TYPES.map((t) => (
                <option key={t} value={t}>{words(t)}</option>
              ))}
            </select>
            <input
              className="control"
              type="number"
              min="1"
              placeholder="Amount ₹"
              value={draft.amount}
              onChange={(e) => setDraft({ ...draft, amount: e.target.value })}
            />
            <button type="submit" className="btn btn-secondary" disabled={!draft.part.trim() || !draft.amount}>
              Add
            </button>
          </form>

          {form.estimate_lines.length > 0 ? (
            <table className="lines">
              <tbody>
                {form.estimate_lines.map((line, i) => (
                  <tr key={`${line.part}-${i}`}>
                    <td>{line.part}</td>
                    <td className="muted">{words(line.part_type)}</td>
                    <td className="num mono">{inr(line.amount_inr)}</td>
                    <td className="num">
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() =>
                          update({ estimate_lines: form.estimate_lines.filter((_, j) => j !== i) })
                        }
                        aria-label={`Remove ${line.part}`}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
                <tr className="total-row">
                  <td colSpan={2}>Total (before depreciation)</td>
                  <td className="num mono">{inr(total)}</td>
                  <td />
                </tr>
              </tbody>
            </table>
          ) : null}
        </>
      ) : null}

      <div className="step-actions">
        <button type="button" className="btn btn-ghost" onClick={onBack}>Back</button>
        <button type="button" className="btn btn-primary" onClick={onNext}>Continue</button>
      </div>
    </section>
  )
}

/* --- step 6: review ----------------------------------------------------------------- */

function ReviewStep({ form, onBack, onConfirm, busy }) {
  return (
    <section>
      <h2>One last look</h2>
      <p className="step-hint">If anything looks off, go back — nothing is sent until you confirm.</p>

      <dl className="review-facts">
        <div><dt>Policy</dt><dd className="mono">{form.policy_number}</dd></div>
        <div><dt>Vehicle</dt><dd>{form.policy ? `${form.policy.make} ${form.policy.model}` : '—'}</dd></div>
        <div><dt>Claim type</dt><dd className="cap">{form.claim_type}</dd></div>
        <div><dt>Incident date</dt><dd>{date(form.incident_date)}</dd></div>
        <div><dt>Description</dt><dd>{form.description}</dd></div>
        <div><dt>Garage</dt><dd>{form.garage ? `${form.garage.name}, ${form.garage.city}` : '—'}</dd></div>
        <div>
          <dt>Documents you have</dt>
          <dd>{form.documents.length ? form.documents.map((d) => DOC_LABELS[d] || d).join(', ') : 'None yet — we will help you gather them'}</dd>
        </div>
        <div>
          <dt>Repair estimate</dt>
          <dd>
            {form.defer_to_garage
              ? 'Your garage will provide it'
              : form.estimate_lines.length
                ? `${form.estimate_lines.length} line(s), total ${inr(form.estimate_lines.reduce((s, l) => s + l.amount_inr, 0))} (before depreciation)`
                : 'No lines added — your garage can add them'}
          </dd>
        </div>
      </dl>

      <div className="step-actions">
        <button type="button" className="btn btn-ghost" onClick={onBack}>Back</button>
        <button type="button" className="btn btn-primary btn-submit" onClick={onConfirm} disabled={busy}>
          {busy ? 'Submitting…' : 'Submit my claim'}
        </button>
      </div>
    </section>
  )
}

/* --- confirmation ---------------------------------------------------------------- */

function Confirmation({ result, onTrack, onRestart }) {
  return (
    <div className="confirmation" role="status">
      <p className="confirm-mark" aria-hidden="true">✓</p>
      <h2>Your claim is in.</h2>
      <p className="confirm-sub">
        Keep this number — it's how you and our team find your claim:
      </p>
      <p className="confirm-id mono">{result.claim_id}</p>
      <ul className="confirm-next">
        <li>Our team checks your documents first — you'll see any requests in tracking.</li>
        <li>Then a claims officer reviews the case; you're updated at every step.</li>
        <li>You can check progress any time with the number above.</li>
      </ul>
      <div className="step-actions confirm-actions">
        <button type="button" className="btn btn-primary" onClick={onTrack}>Track this claim</button>
        <button type="button" className="btn btn-ghost" onClick={onRestart}>File another claim</button>
      </div>
    </div>
  )
}

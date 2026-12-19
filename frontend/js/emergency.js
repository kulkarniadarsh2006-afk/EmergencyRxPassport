/**
 * EmergencyRx Passport — Emergency Medical Profile, Multi-Agent View, Reports & PDF Export
 */

async function loadEmergencyProfileForPatient(patientId) {
  try {
    const data = await apiRequest(`/api/emergency/profile/${patientId}`);
    AppState.activeEmergencyContext = {
      is_sandbox_fixture: false,
      identification_log: null,
      profile: data.profile,
      multi_agent_output: data.multi_agent_output,
    };
    navigateTo("emergency");
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderEmergencyProfileMarkup(ctx) {
  const profile = ctx.profile;
  const p = profile.patient;
  const mh = profile.medical_history || {};
  const allergies = profile.allergies || [];
  const meds = profile.medications || [];
  const currentMeds = meds.filter((m) => m.status === "Current");
  const prevMeds = meds.filter((m) => m.status === "Previous");
  const surgeries = profile.surgeries || [];
  const contacts = profile.emergency_contacts || [];
  const agents = ctx.multi_agent_output || {};
  const summary = agents.summary_agent || {};
  const alerts = summary.prioritized_alerts || [];

  return `
    <div class="card mb-20" style="border-top: 4px solid var(--cyan-600);">
      ${
        ctx.is_sandbox_fixture
          ? `<div class="alert-banner amber mb-20"><strong>${escapeHtml(profile.sandbox_banner)}</strong></div>`
          : `<div class="alert-banner blue mb-20">
              <div>
                <strong>EMERGENCY MEDICAL PROFILE:</strong> Displaying registered records with source and verification tags.
                ${ctx.identification_log ? `Matched via <code>${escapeHtml(ctx.identification_log.log_uid)}</code> (${escapeHtml(ctx.identification_log.scanner_mode)}).` : ""}
              </div>
              <span class="badge badge-blue">Non-Diagnostic Summary</span>
            </div>`
      }

      <!-- 1 & 2: Patient Identity & Blood Group -->
      <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:16px; padding-bottom:16px; border-bottom:1px solid var(--border-soft);">
        <div>
          <div style="font-size:0.78rem; text-transform:uppercase; font-weight:700; color:var(--text-muted);">1. Patient Identity</div>
          <h2 style="font-size:1.45rem; color:var(--navy-900); margin:2px 0;">${escapeHtml(p.full_name)}</h2>
          <div style="font-size:0.86rem; color:var(--text-secondary);">
            ID: <code>${escapeHtml(p.patient_uid)}</code> &bull;
            Age: ${p.age !== null && p.age !== undefined ? `${escapeHtml(p.age)} yrs` : "Unknown"} &bull;
            DOB: ${escapeHtml(p.date_of_birth || "Unknown")} &bull;
            Gender: ${escapeHtml(p.gender || "Unspecified")}
          </div>
          <div style="font-size:0.8rem; color:var(--text-muted); margin-top:4px;">
            8. Last Medical Record Update: <strong>${escapeHtml(formatDate(p.updated_at))}</strong>
            &bull; Source: ${escapeHtml(p.data_source || "Unknown")}
          </div>
        </div>

        <div style="text-align:right;">
          <div style="font-size:0.78rem; text-transform:uppercase; font-weight:700; color:var(--text-muted); margin-bottom:4px;">2. Blood Group</div>
          <div style="font-size:1.3rem;">${bloodBadge(p.blood_group, p.blood_group_verified)}</div>
          <div style="margin-top:6px;">${statusBadge(p.record_status)}</div>
          ${
            !ctx.is_sandbox_fixture
              ? `<div style="margin-top:8px;">
                  <button type="button" class="btn btn-danger btn-sm" onclick="openBloodFinderForPatient(${p.id})">Emergency Blood Finder</button>
                </div>`
              : ""
          }
        </div>
      </div>

      <!-- Paramedic Field Symptom & History/Allergy Cross-Check -->
      <div class="card mb-20" style="background:var(--bg-subtle); border:1px solid var(--border-medium);">
        <div class="card-header" style="margin-bottom:10px;">
          <div>
            <h3 class="card-title">Paramedic Field Observation &amp; Allergy/History Cross-Check</h3>
            <p class="card-subtitle">
              Enter observed patient symptoms (e.g. <code>Chest Pain</code>) to check for critical allergy, medication, or condition warnings before field intervention.
            </p>
          </div>
          <span class="badge badge-blue" id="mlEngineBadge">${escapeHtml((agents.symptom_cross_check && agents.symptom_cross_check.engine_mode) || "Clinical Safety Check Active")}</span>
        </div>

        <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
          <button type="button" class="btn btn-outline btn-sm symptom-chip-btn" data-sym="Chest Pain">Chest Pain</button>
          <button type="button" class="btn btn-outline btn-sm symptom-chip-btn" data-sym="Unconscious">Unconscious</button>
          <button type="button" class="btn btn-outline btn-sm symptom-chip-btn" data-sym="Shortness of Breath">Shortness of Breath</button>
          <button type="button" class="btn btn-outline btn-sm symptom-chip-btn" data-sym="Active Bleeding">Active Bleeding</button>
          <button type="button" class="btn btn-outline btn-sm symptom-chip-btn" data-sym="Fever / Sepsis">Fever / Sepsis</button>
          <button type="button" class="btn btn-outline btn-sm symptom-chip-btn" data-sym="Allergic Reaction">Allergic Reaction</button>
        </div>

        <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:flex-end;">
          <div class="form-group" style="margin:0; flex:1; min-width:240px;">
            <label class="form-label" for="crossCheckSymptomInput">Observed Symptom(s)</label>
            <input class="form-control" id="crossCheckSymptomInput" type="text" value="${escapeHtml(((agents.symptom_cross_check && agents.symptom_cross_check.observed_symptoms) || []).join(", "))}" placeholder="e.g. Chest Pain, Active Bleeding" />
          </div>
          <button type="button" class="btn btn-primary" id="runCrossCheckBtn">Check History &amp; Allergy Warnings</button>
        </div>

        <div id="crossCheckMlScoresMount" style="margin-top:10px;">
          ${renderMlPredictionsHtml((agents.symptom_cross_check && agents.symptom_cross_check.ml_predictions) || [])}
        </div>
        <div id="crossCheckWarningsMount" style="display:grid; gap:8px; margin-top:12px;">
          ${renderCrossCheckWarningsHtml((agents.symptom_cross_check && agents.symptom_cross_check.warnings) || [])}
        </div>
        <div id="crossCheckCulpritMount" style="margin-top:14px;">
          ${renderCulpritAnalysisHtml((agents.symptom_cross_check && agents.symptom_cross_check.culprit_analysis) || null)}
        </div>

        <!-- On-Spot Trauma & Emergency Drug Attribution Tool -->
        <details style="margin-top:14px; border-top:1px solid var(--border-soft); padding-top:12px;">
          <summary style="cursor:pointer; font-weight:700; font-size:0.88rem; color:var(--navy-900);">
            Trauma &amp; On-Spot Drug Culprit Checker (164-Drug Clinical Reference)
          </summary>
          <div style="margin-top:12px; display:grid; gap:10px;">
            <div style="font-size:0.8rem; color:var(--text-secondary);">
              Compare multiple trauma or pre-hospital drugs against a condition to identify which drug(s) likely cause or aggravate it and which other drugs are not involved.
            </div>
            <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:flex-end;">
              <div class="form-group" style="margin:0; flex:2; min-width:220px;">
                <label class="form-label" for="traumaDrugsInput">Drugs to Compare (comma-separated)</label>
                <input class="form-control" id="traumaDrugsInput" type="text" value="Ibuprofen, Atropine, Tranexamic acid, Paracetamol, Warfarin" placeholder="e.g. Ibuprofen, Atropine, Morphine, Midazolam" />
              </div>
              <div class="form-group" style="margin:0; flex:1; min-width:180px;">
                <label class="form-label" for="traumaAllergiesInput">Allergies to Check (optional)</label>
                <input class="form-control" id="traumaAllergiesInput" type="text" value="" placeholder="e.g. Iodinated Contrast, Cefazolin" />
              </div>
              <div class="form-group" style="margin:0; flex:1; min-width:180px;">
                <label class="form-label" for="traumaConditionInput">Observed Condition / Reaction</label>
                <input class="form-control" id="traumaConditionInput" type="text" value="Active Bleeding" placeholder="e.g. Active Bleeding, Bronchospasm, Anaphylaxis" />
              </div>
              <button type="button" class="btn btn-outline" id="runTraumaCulpritBtn">Analyze Drug Involvement</button>
            </div>
            <div id="traumaCulpritMount"></div>
          </div>
        </details>
      </div>

      <!-- Prioritized Color-Coded Medical Alerts -->
      <div class="form-section-title">Prioritized Medical Alerts (Red / Amber / Blue / Grey)</div>
      <div style="display:grid; gap:8px; margin-bottom:18px;">
        ${alerts
          .map(
            (al) => `
          <div class="alert-banner ${escapeHtml(al.level)}">
            <div>
              <strong>[${escapeHtml(String(al.level).toUpperCase())}] ${escapeHtml(al.category)}:</strong>
              ${escapeHtml(al.message)}
            </div>
            <span style="font-size:0.75rem; white-space:nowrap;">
              ${escapeHtml(al.source)} &bull; ${escapeHtml(al.verification_status)}
            </span>
          </div>
        `
          )
          .join("")}
      </div>

      <!-- 3 & 4: Drug Allergies & Current Medications -->
      <div class="grid-2 mb-20">
        <div class="card" style="padding:16px; background:rgba(255,255,255,0.04);">
          <h3 class="card-title" style="margin-bottom:10px;">3. Recorded Drug Allergies</h3>
          ${
            allergies.length
              ? allergies
                  .map(
                    (a) => `
                <div style="padding:10px 12px; background:#ffffff; border:1px solid var(--border-soft); border-radius:10px; margin-bottom:8px;">
                  <div style="display:flex; justify-content:space-between; align-items:center;">
                    <strong>${escapeHtml(a.allergen)}</strong>
                    <span class="badge ${a.severity === "Critical" ? "badge-red" : "badge-amber"}">${escapeHtml(a.severity)}</span>
                  </div>
                  <div style="font-size:0.82rem; color:var(--text-secondary); margin-top:4px;">
                    Reaction: ${escapeHtml(a.reaction || "Not specified")}<br/>
                    Source: ${escapeHtml(a.source)} (${escapeHtml(a.verification_status)})
                  </div>
                </div>
              `
                  )
                  .join("")
              : `<span class="badge badge-grey">No drug allergies recorded (Unknown / None reported)</span>`
          }
        </div>

        <div class="card" style="padding:16px; background:rgba(255,255,255,0.04);">
          <h3 class="card-title" style="margin-bottom:10px;">4. Current &amp; Previous Medications</h3>
          ${
            meds.length
              ? `
              ${currentMeds
                .map(
                  (m) => `
                <div style="padding:10px 12px; background:#ffffff; border:1px solid var(--border-soft); border-radius:10px; margin-bottom:8px;">
                  <div style="display:flex; justify-content:space-between;">
                    <strong>${escapeHtml(m.medication_name)}</strong>
                    <span class="badge badge-amber">Current</span>
                  </div>
                  <div style="font-size:0.82rem; color:var(--text-secondary); margin-top:4px;">
                    Dosage: ${escapeHtml(m.dosage || "Unknown")} &bull; Frequency: ${escapeHtml(m.frequency || "Unknown")}<br/>
                    Source: ${escapeHtml(m.source)} (${escapeHtml(m.verification_status)})
                  </div>
                </div>
              `
                )
                .join("")}
              ${prevMeds
                .map(
                  (m) => `
                <div style="padding:10px 12px; background:#ffffff; border:1px solid var(--border-soft); border-radius:10px; margin-bottom:8px; opacity:0.85;">
                  <div style="display:flex; justify-content:space-between;">
                    <strong>${escapeHtml(m.medication_name)}</strong>
                    <span class="badge badge-grey">Previous</span>
                  </div>
                  <div style="font-size:0.82rem; color:var(--text-secondary); margin-top:4px;">
                    Dosage: ${escapeHtml(m.dosage || "Unknown")} &bull; Source: ${escapeHtml(m.source)}
                  </div>
                </div>
              `
                )
                .join("")}
            `
              : `<span class="badge badge-grey">No medications recorded</span>`
          }
        </div>
      </div>

      <!-- 5, 6, 7: Conditions, Surgeries & Emergency Contacts -->
      <div class="grid-3 mb-20">
        <div class="card" style="padding:16px;">
          <h3 class="card-title" style="margin-bottom:8px;">5. Existing &amp; Chronic Conditions</h3>
          <p style="font-size:0.85rem; color:var(--text-secondary);">
            <strong>Existing:</strong> ${escapeHtml(mh.existing_conditions || "None recorded")}<br/>
            <strong>Chronic:</strong> ${escapeHtml(mh.chronic_diseases || "None recorded")}<br/>
            <strong>Relevant History:</strong> ${escapeHtml(mh.relevant_history || "None recorded")}<br/>
            <span style="font-size:0.78rem; color:var(--text-muted);">Source: ${escapeHtml(mh.source || "Unknown")} (${escapeHtml(mh.verification_status || "Unknown")})</span>
          </p>
        </div>

        <div class="card" style="padding:16px;">
          <h3 class="card-title" style="margin-bottom:8px;">6. Previous Surgeries</h3>
          ${
            surgeries.length
              ? surgeries
                  .map(
                    (s) => `<div style="font-size:0.85rem; margin-bottom:6px;">
                      <strong>${escapeHtml(s.procedure_name)}</strong> (${escapeHtml(s.surgery_date || "Date unknown")})<br/>
                      <span style="color:var(--text-muted);">${escapeHtml(s.notes || "No notes")} &bull; ${escapeHtml(s.verification_status)}</span>
                    </div>`
                  )
                  .join("")
              : `<span class="badge badge-grey">No previous surgeries recorded</span>`
          }
        </div>

        <div class="card" style="padding:16px;">
          <h3 class="card-title" style="margin-bottom:8px;">7. Emergency Contacts</h3>
          ${
            contacts.length
              ? contacts
                  .map(
                    (c) => `<div style="font-size:0.85rem; margin-bottom:8px;">
                      <strong>${escapeHtml(c.contact_name)}</strong> ${c.is_primary ? `<span class="badge badge-blue">Primary</span>` : ""}<br/>
                      ${escapeHtml(c.relationship || "Contact")} &bull; <strong>${escapeHtml(c.phone)}</strong>
                    </div>`
                  )
                  .join("")
              : `<span class="badge badge-grey">No emergency contact recorded</span>`
          }
        </div>
      </div>

      <!-- AI Multi-Agent Pipeline Execution Panel -->
      <div class="form-section-title">AI Multi-Agent System Output (6 Deterministic Agents — Non-Diagnostic)</div>
      <div class="grid-3 mb-20">
        ${(agents.agents_executed || [])
          .map(
            (name, idx) => `
          <div class="card" style="padding:12px; background:rgba(255,255,255,0.04);">
            <div style="font-size:0.75rem; color:var(--cyan-600); font-weight:700;">AGENT ${idx + 1}</div>
            <div style="font-weight:700; font-size:0.88rem; color:var(--navy-900);">${escapeHtml(name)}</div>
            <span class="badge badge-green" style="margin-top:6px;">Completed</span>
          </div>
        `
          )
          .join("")}
      </div>
      <p style="font-size:0.8rem; color:var(--text-muted); margin-bottom:16px;">
        ${escapeHtml(summary.clinical_disclaimer || "")}
      </p>

      ${
        !ctx.is_sandbox_fixture
          ? `
        <div style="display:flex; gap:12px; align-items:flex-end; flex-wrap:wrap; padding-top:14px; border-top:1px solid var(--border-soft);">
          <div class="form-group" style="margin:0; min-width:250px; flex:1;">
            <label class="form-label" for="reportTargetHospital">Receiving Hospital (Optional Handover)</label>
            <select class="form-control" id="reportTargetHospital">
              <option value="">-- Generate Report Without Hospital Dispatch --</option>
            </select>
          </div>
          <button class="btn btn-primary" id="generateEmergencyReportBtn">Generate Emergency Report &amp; Handover</button>
        </div>
      `
          : ""
      }
    </div>
  `;
}

function renderMlPredictionsHtml(predictions) {
  if (!predictions || predictions.length === 0) return "";
  return `
    <div style="display:flex; gap:8px; flex-wrap:wrap;">
      ${predictions
        .map((p) => {
          const conf = (p.confidence_pct !== undefined ? p.confidence_pct : 0).toFixed(1);
          const lvl = p.effective_level || "none";
          const clsBadge =
            lvl === "red"
              ? "badge-red"
              : lvl === "amber"
              ? "badge-amber"
              : "badge-green";
          const label =
            lvl === "red"
              ? "HIGH RISK ALERT"
              : lvl === "amber"
              ? "REVIEW ADVISED"
              : "NO CONTRAINDICATION DETECTED";
          return `<span class="badge ${clsBadge}">
            ${escapeHtml(p.symptom)}: ${label} &bull; Confidence ${conf}%
          </span>`;
        })
        .join("")}
    </div>
  `;
}

function renderCulpritAnalysisHtml(analysis) {
  if (!analysis) return "";
  const involved = analysis.involved_drugs || [];
  const notInvolved = analysis.not_involved_drugs || [];
  const interactions = analysis.drug_interactions || [];
  if (!involved.length && !notInvolved.length && !interactions.length) return "";

  return `
    <div style="padding:12px 14px; background:#ffffff; border:1px solid var(--border-soft); border-radius:10px; display:grid; gap:10px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
        <strong style="font-size:0.86rem; color:var(--navy-900);">Drug-Condition Involvement Breakdown</strong>
        <span style="font-size:0.75rem; color:var(--text-muted);">Evaluated for: ${escapeHtml((analysis.conditions_evaluated || []).join(", "))}</span>
      </div>

      ${
        interactions.length
          ? `<div style="display:grid; gap:6px;">
              ${interactions
                .map(
                  (ddi) => `
                <div class="alert-banner red" style="margin:0; padding:8px 12px;">
                  <div>
                    <strong>[INTERACTION] ${escapeHtml(ddi.title)}:</strong> ${escapeHtml(ddi.drugs)} &mdash; ${escapeHtml(ddi.safety_note)}
                  </div>
                </div>
              `
                )
                .join("")}
            </div>`
          : ""
      }

      ${
        involved.length
          ? `<div>
              <div style="font-size:0.76rem; font-weight:700; color:#b91c1c; text-transform:uppercase; margin-bottom:6px;">
                Potentially Involved / Caution Drugs (${involved.length})
              </div>
              <div style="display:grid; gap:6px;">
                ${involved
                  .map((d) => {
                    const isAllergy = d.prediction === "allergic_hypersensitivity";
                    const badgeCls = isAllergy ? "badge-red" : "badge-amber";
                    return `
                    <div style="padding:8px 10px; border-radius:8px; border:1px solid ${isAllergy ? "#fecaca" : "#fde68a"}; background:${isAllergy ? "#fef2f2" : "#fffbeb"};">
                      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
                        <span style="font-weight:700; font-size:0.84rem; color:var(--navy-900);">
                          ${escapeHtml(d.canonical_drug)} <span style="font-weight:500; color:var(--text-secondary);">(${escapeHtml(d.drug_class)})</span>
                        </span>
                        <span class="badge ${badgeCls}">${escapeHtml(d.status_label)} &bull; ${Number(d.confidence_pct || 0).toFixed(1)}%</span>
                      </div>
                      <div style="font-size:0.78rem; color:var(--text-secondary); margin-top:4px;">
                        ${escapeHtml(d.reason)}
                        ${d.uses ? `<br/><strong>Primary Uses:</strong> ${escapeHtml(d.uses)}` : ""}
                      </div>
                    </div>
                  `;
                  })
                  .join("")}
              </div>
            </div>`
          : `<div style="font-size:0.8rem; color:#047857; font-weight:600;">No recorded drugs flagged as likely culprits for this presentation.</div>`
      }

      ${
        notInvolved.length
          ? `<div>
              <div style="font-size:0.76rem; font-weight:700; color:var(--text-muted); text-transform:uppercase; margin-bottom:6px;">
                Not Typically Involved for This Condition (${notInvolved.length})
              </div>
              <div style="display:flex; gap:6px; flex-wrap:wrap;">
                ${notInvolved
                  .map(
                    (d) => `
                  <span class="badge badge-green" title="${escapeHtml(d.reason)}">
                    ${escapeHtml(d.canonical_drug)} &bull; ${Number(d.confidence_pct || 0).toFixed(1)}% Not Involved
                  </span>
                `
                  )
                  .join("")}
              </div>
            </div>`
          : ""
      }

      <div style="font-size:0.72rem; color:var(--text-muted);">${escapeHtml(analysis.disclaimer || "")}</div>
    </div>
  `;
}

function renderCrossCheckWarningsHtml(warnings) {
  if (!warnings || warnings.length === 0) {
    return `<div style="font-size:0.82rem; color:var(--text-muted);">No symptom-triggered allergy or history warnings active. Enter an observed symptom above and click Check.</div>`;
  }
  return warnings
    .map(
      (w) => `
    <div class="alert-banner ${escapeHtml(w.level)}">
      <div>
        <strong>[${escapeHtml(String(w.level).toUpperCase())}] ${escapeHtml(w.title)}:</strong>
        ${escapeHtml(w.message)}
        <div style="font-size:0.75rem; opacity:0.85; margin-top:4px;">
          Matched: <code>${escapeHtml(w.matched_symptom)}</code> &times; <code>${escapeHtml(w.matched_record_item)}</code> (${escapeHtml(w.record_category)})
          &bull; ${escapeHtml(w.disclaimer || "")}
        </div>
      </div>
      <span style="font-size:0.75rem; white-space:nowrap;">
        ${escapeHtml(w.source)} &bull; ${escapeHtml(w.verification_status)}
      </span>
    </div>
  `
    )
    .join("");
}

async function bindEmergencyProfileActions(ctx) {
  document.querySelectorAll(".symptom-chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const symInput = document.getElementById("crossCheckSymptomInput");
      if (!symInput) return;
      const val = btn.getAttribute("data-sym");
      const current = symInput.value.split(",").map((s) => s.trim()).filter(Boolean);
      if (!current.includes(val)) current.push(val);
      symInput.value = current.join(", ");
    });
  });

  const checkBtn = document.getElementById("runCrossCheckBtn");
  if (checkBtn && !ctx.is_sandbox_fixture) {
    checkBtn.addEventListener("click", async () => {
      const symInput = document.getElementById("crossCheckSymptomInput");
      const mount = document.getElementById("crossCheckWarningsMount");
      const badge = document.getElementById("mlEngineBadge");
      const syms = symInput.value.split(",").map((s) => s.trim()).filter(Boolean);
      checkBtn.disabled = true;
      checkBtn.textContent = "Checking...";
      try {
        const res = await apiRequest("/api/emergency/cross-check", {
          method: "POST",
          body: JSON.stringify({
            patient_id: ctx.profile.patient.id,
            observed_symptoms: syms,
            notes: "",
          }),
        });
        if (badge) badge.textContent = res.engine_mode || "Clinical Safety Check Active";
        const mlMount = document.getElementById("crossCheckMlScoresMount");
        if (mlMount) mlMount.innerHTML = renderMlPredictionsHtml(res.ml_predictions || []);
        if (mount) mount.innerHTML = renderCrossCheckWarningsHtml(res.warnings || []);
        const culpritMount = document.getElementById("crossCheckCulpritMount");
        if (culpritMount) culpritMount.innerHTML = renderCulpritAnalysisHtml(res.culprit_analysis || null);
        if ((res.warnings || []).some((w) => w.level === "red")) {
          showToast("CRITICAL WARNING: Recorded allergy or contraindication detected!", true);
        } else {
          showToast("Symptom cross-check completed.");
        }
      } catch (err) {
        showToast(err.message, true);
      } finally {
        checkBtn.disabled = false;
        checkBtn.textContent = "Check History & Allergy Warnings";
      }
    });
  }

  const traumaBtn = document.getElementById("runTraumaCulpritBtn");
  if (traumaBtn) {
    traumaBtn.addEventListener("click", async () => {
      const drugsEl = document.getElementById("traumaDrugsInput");
      const algEl = document.getElementById("traumaAllergiesInput");
      const condEl = document.getElementById("traumaConditionInput");
      const mount = document.getElementById("traumaCulpritMount");
      const drugs = (drugsEl ? drugsEl.value : "").split(",").map((s) => s.trim()).filter(Boolean);
      const allergyDrugs = (algEl ? algEl.value : "").split(",").map((s) => s.trim()).filter(Boolean);
      const conds = (condEl ? condEl.value : "").split(",").map((s) => s.trim()).filter(Boolean);
      if ((!drugs.length && !allergyDrugs.length) || !conds.length) {
        showToast("Enter at least one drug or allergy and one observed condition.", true);
        return;
      }
      traumaBtn.disabled = true;
      traumaBtn.textContent = "Analyzing...";
      try {
        const res = await apiRequest("/api/emergency/drug-culprit-check", {
          method: "POST",
          body: JSON.stringify({
            drugs,
            allergy_drugs: allergyDrugs,
            observed_conditions: conds,
          }),
        });
        if (mount) mount.innerHTML = renderCulpritAnalysisHtml(res);
      } catch (err) {
        showToast(err.message, true);
      } finally {
        traumaBtn.disabled = false;
        traumaBtn.textContent = "Analyze Drug Involvement";
      }
    });
  }

  if (ctx.is_sandbox_fixture) return;
  const selectEl = document.getElementById("reportTargetHospital");
  const genBtn = document.getElementById("generateEmergencyReportBtn");
  if (!selectEl || !genBtn) return;

  try {
    const hospData = await apiRequest("/api/hospitals");
    (hospData.hospitals || []).forEach((h) => {
      const opt = document.createElement("option");
      opt.value = h.id;
      opt.textContent = `${h.name} (${h.location}) — ${h.status}`;
      selectEl.appendChild(opt);
    });
  } catch (_) {}

  genBtn.addEventListener("click", async () => {
    genBtn.disabled = true;
    genBtn.textContent = "Generating Report...";
    try {
      const hospVal = selectEl.value;
      const report = await apiRequest("/api/emergency/reports", {
        method: "POST",
        body: JSON.stringify({
          patient_id: ctx.profile.patient.id,
          identification_log_id: ctx.identification_log ? ctx.identification_log.id : null,
          target_hospital_id: hospVal ? parseInt(hospVal, 10) : null,
        }),
      });
      showToast(`Generated emergency report ${report.report_uid}`);
      openReportPreviewModal(report.id);
      if (AppState.currentView === "emergency") {
        renderEmergencyRecordsView();
      }
    } catch (err) {
      showToast(err.message, true);
    } finally {
      genBtn.disabled = false;
      genBtn.textContent = "Generate Emergency Report & Handover";
    }
  });
}

async function renderEmergencyRecordsView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `
    <div id="activeEmergencyMount"></div>
    <div class="card mb-20">
      <div class="card-header">
        <div>
          <h2 class="card-title">Generated Emergency Reports</h2>
          <p class="card-subtitle">Preview structured multi-agent emergency handover reports and export official PDFs.</p>
        </div>
        <button class="btn btn-cyan btn-sm" onclick="navigateTo('biometric')">Run Biometric Identification</button>
      </div>
      <div id="reportsListMount">Loading reports...</div>
    </div>

    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">Emergency Identification Attempt Logs</h2>
          <p class="card-subtitle">Audit trail of simulated biometric capture and matching events.</p>
        </div>
      </div>
      <div id="identLogsMount">Loading logs...</div>
    </div>
  `;

  if (AppState.activeEmergencyContext) {
    document.getElementById("activeEmergencyMount").innerHTML =
      renderEmergencyProfileMarkup(AppState.activeEmergencyContext);
    bindEmergencyProfileActions(AppState.activeEmergencyContext);
  }

  try {
    const [reportsRes, logsRes] = await Promise.all([
      apiRequest("/api/emergency/reports"),
      apiRequest("/api/biometric/logs"),
    ]);

    const reports = reportsRes.reports || [];
    const reportsMount = document.getElementById("reportsListMount");
    if (reports.length === 0) {
      reportsMount.innerHTML = `
        <div class="empty-state">
          <h4>No emergency reports generated yet.</h4>
          <p>Identify a patient via Biometric Identification or open a patient's Emergency Profile to generate a handover report.</p>
        </div>
      `;
    } else {
      reportsMount.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Report ID</th>
                <th>Patient</th>
                <th>Generated By</th>
                <th>Receiving Hospital</th>
                <th>Handover Status</th>
                <th>Timestamp</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${reports
                .map((r) => {
                  const pat = (r.payload && r.payload.patient_profile && r.payload.patient_profile.patient) || {};
                  return `
                    <tr>
                      <td><code>${escapeHtml(r.report_uid)}</code></td>
                      <td><strong>${escapeHtml(pat.full_name || `Patient #${r.patient_id}`)}</strong><br/><small>${escapeHtml(pat.patient_uid || "")}</small></td>
                      <td>${escapeHtml(r.generated_by_name)}</td>
                      <td>${r.target_hospital ? escapeHtml(r.target_hospital.name) : `<span class="badge badge-grey">Unassigned</span>`}</td>
                      <td>${statusBadge(r.handover_status)}</td>
                      <td>${escapeHtml(formatDate(r.created_at))}</td>
                      <td>
                        <div style="display:flex; gap:6px;">
                          <button class="btn btn-outline btn-sm" onclick="openReportPreviewModal(${r.id})">Preview</button>
                          <button class="btn btn-primary btn-sm" onclick="downloadReportPdf(${r.id}, '${escapeHtml(r.report_uid)}')">PDF</button>
                        </div>
                      </td>
                    </tr>
                  `;
                })
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    const logs = logsRes.logs || [];
    const logsMount = document.getElementById("identLogsMount");
    if (logs.length === 0) {
      logsMount.innerHTML = `
        <div class="empty-state">
          <h4>No emergency identification attempts recorded yet.</h4>
          <p>Identification events will appear here after running simulated biometric scans.</p>
        </div>
      `;
    } else {
      logsMount.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Log ID</th>
                <th>Matched Patient</th>
                <th>Scanner Mode</th>
                <th>Status</th>
                <th>Confidence</th>
                <th>Operator</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              ${logs
                .map(
                  (l) => `
                <tr>
                  <td><code>${escapeHtml(l.log_uid)}</code></td>
                  <td>${escapeHtml(l.patient_name)} ${l.patient_uid ? `(${escapeHtml(l.patient_uid)})` : ""}</td>
                  <td><span class="badge badge-blue">${escapeHtml(l.scanner_mode)}</span></td>
                  <td>${statusBadge(l.status)}</td>
                  <td>${l.confidence_score !== null && l.confidence_score !== undefined ? `${escapeHtml(l.confidence_score)}%` : "N/A"}</td>
                  <td>${escapeHtml(l.operator_name)}</td>
                  <td>${escapeHtml(formatDate(l.created_at))}</td>
                </tr>
              `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

async function openReportPreviewModal(reportId) {
  try {
    const r = await apiRequest(`/api/emergency/reports/${reportId}`);
    const payload = r.payload || {};
    const profile = payload.patient_profile || {};
    const pat = profile.patient || {};
    const summary = (payload.multi_agent_output && payload.multi_agent_output.summary_agent) || {};
    const coord = (payload.multi_agent_output && payload.multi_agent_output.coordination_agent) || {};

    const bodyHtml = `
      <div class="alert-banner blue mb-20">
        <div><strong>${escapeHtml(r.report_uid)}</strong> &bull; Generated ${escapeHtml(formatDate(r.created_at))} by ${escapeHtml(r.generated_by_name)}</div>
        ${statusBadge(r.handover_status)}
      </div>
      <p style="font-size:0.88rem; margin-bottom:12px;">
        <strong>Patient:</strong> ${escapeHtml(pat.full_name)} (<code>${escapeHtml(pat.patient_uid)}</code>)<br/>
        <strong>Blood Group:</strong> ${escapeHtml(pat.blood_group)} (${pat.blood_group_verified ? "Verified" : "Unverified/Reported"})<br/>
        <strong>Receiving Hospital:</strong> ${r.target_hospital ? `${escapeHtml(r.target_hospital.name)} — ED: ${escapeHtml(r.target_hospital.emergency_dept_contact)}` : "Not yet assigned"}
      </p>
      <div class="form-label">Prioritized Alerts (${(summary.prioritized_alerts || []).length})</div>
      <div style="display:grid; gap:6px; margin-top:6px; margin-bottom:14px;">
        ${(summary.prioritized_alerts || [])
          .map(
            (a) => `<div class="alert-banner ${escapeHtml(a.level)}" style="padding:8px 12px;">
              <span><strong>${escapeHtml(a.category)}:</strong> ${escapeHtml(a.message)}</span>
              <small>${escapeHtml(a.verification_status)}</small>
            </div>`
          )
          .join("")}
      </div>
      <div class="card" style="padding:12px; background:rgba(255,255,255,0.04); font-size:0.83rem;">
        <strong>Hospital Coordination Note:</strong> ${escapeHtml(coord.handover_note || "")}
      </div>
    `;

    const footerHtml = `
      <button class="btn btn-cyan" onclick="downloadReportPdf(${r.id}, '${escapeHtml(r.report_uid)}')">Download PDF Report</button>
      <button class="btn btn-primary" onclick="closeModal()">Close</button>
    `;
    openModal(`Emergency Report Preview — ${r.report_uid}`, bodyHtml, footerHtml);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function downloadReportPdf(reportId, reportUid) {
  try {
    const res = await fetch(`/api/emergency/reports/${reportId}/pdf`, {
      headers: { Authorization: `Bearer ${AppState.token}` },
    });
    if (!res.ok) throw new Error("Failed to export PDF report.");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${reportUid || `report-${reportId}`}.pdf`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast(`Exported ${reportUid}.pdf`);
  } catch (err) {
    showToast(err.message, true);
  }
}

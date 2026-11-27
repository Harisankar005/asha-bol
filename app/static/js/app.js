/**
 * ASHA Bol - Frontend Application Controller
 * Handles Consent, Voice Recording, Extraction, Review & Confirmation
 */

document.addEventListener('DOMContentLoaded', () => {
  // Elements: Header & Status
  const serviceBadge = document.getElementById('service-badge');
  const networkBadge = document.getElementById('network-badge');
  const speechEngineLabel = document.getElementById('speech-engine-label');
  const extractionEngineLabel = document.getElementById('extraction-engine-label');
  const offlineAlert = document.getElementById('offline-alert');
  const permissionAlert = document.getElementById('permission-alert');
  const browserWarning = document.getElementById('browser-warning');
  const toastMessage = document.getElementById('toast-message');

  // Elements: Navigation
  const tabs = document.querySelectorAll('.nav-tab');
  const tabPanes = document.querySelectorAll('.tab-pane');
  const visitsCount = document.getElementById('visits-count');
  const flaggedCount = document.getElementById('flagged-count');

  // Elements: Consent Step
  const consentScreen = document.getElementById('consent-screen');
  const recordingScreen = document.getElementById('recording-screen');
  const consentCheckbox = document.getElementById('consent-checkbox');
  const acceptConsentBtn = document.getElementById('accept-consent-btn');
  const resetConsentBtn = document.getElementById('reset-consent-btn');

  // Elements: Recording Step
  const languageSelect = document.getElementById('language-select');
  const micBtn = document.getElementById('mic-btn');
  const micStatusLabel = document.getElementById('mic-status-label');
  const transcriptInput = document.getElementById('transcript-input');
  const clearBtn = document.getElementById('clear-btn');
  const parseBtn = document.getElementById('parse-btn');
  const sampleButtons = document.querySelectorAll('.btn-chip');

  // Elements: Review & Confirm Step
  const reviewCard = document.getElementById('review-card');
  const parserTypeBadge = document.getElementById('parser-type-badge');
  const privacyBadge = document.getElementById('privacy-badge');
  const dangerBanner = document.getElementById('danger-banner');
  const dangerList = document.getElementById('danger-list');
  const cancelReviewBtn = document.getElementById('cancel-review-btn');
  const confirmSaveBtn = document.getElementById('confirm-save-btn');

  // Form Fields
  const fieldName = document.getElementById('field-name');
  const fieldType = document.getElementById('field-type');
  const fieldVisitType = document.getElementById('field-visit-type');
  const fieldPregnancyMonths = document.getElementById('field-pregnancy-months');
  const fieldBpSystolic = document.getElementById('field-bp-systolic');
  const fieldBpDiastolic = document.getElementById('field-bp-diastolic');
  const fieldHemoglobin = document.getElementById('field-hemoglobin');
  const fieldNextVisit = document.getElementById('field-next-visit');
  const fieldSymptoms = document.getElementById('field-symptoms');
  const fieldActions = document.getElementById('field-actions');
  const fieldRawTranscript = document.getElementById('field-raw-transcript');

  // Elements: Visits List & Flagged
  const visitsTbody = document.getElementById('visits-tbody');
  const refreshVisitsBtn = document.getElementById('refresh-visits-btn');
  const flaggedCardsContainer = document.getElementById('flagged-cards-container');
  const flaggedBadgeCount = document.getElementById('flagged-badge-count');
  const seedDataBtn = document.getElementById('seed-data-btn');

  // App State
  let speechAdapter = null;
  let serverHealth = null;
  let consentGiven = false;
  let currentExtractedData = null;

  // -------------------------------------------------------------
  // 1. Toast Notifications
  // -------------------------------------------------------------
  function showToast(message, type = 'success') {
    toastMessage.textContent = message;
    toastMessage.className = `toast toast-${type}`;
    toastMessage.classList.remove('hidden');
    setTimeout(() => {
      toastMessage.classList.add('hidden');
    }, 4000);
  }

  // -------------------------------------------------------------
  // 2. Health & Services Capabilities Check
  // -------------------------------------------------------------
  async function checkHealth() {
    try {
      const res = await fetch('/api/health');
      if (!res.ok) throw new Error('Health check failed');
      const data = await res.json();
      serverHealth = data;

      if (data.services.gemini_configured) {
        serviceBadge.className = 'badge badge-success';
        serviceBadge.textContent = `Gemini AI (${data.services.gemini_model || 'gemini-2.5-flash'})`;
        extractionEngineLabel.textContent = `Google Gemini (${data.services.gemini_model || 'gemini-2.5-flash'}) with JSON Schema`;
      } else {
        serviceBadge.className = 'badge badge-warning';
        serviceBadge.textContent = 'Gemini key not set, using basic parser';
        extractionEngineLabel.textContent = 'Deterministic Rule-Based Parser (Fallback)';
      }
    } catch (err) {
      console.warn('Backend connection error:', err);
      serviceBadge.className = 'badge badge-danger';
      serviceBadge.textContent = 'Server Offline';
      extractionEngineLabel.textContent = 'Offline';
    }
  }

  // -------------------------------------------------------------
  // 3. Network Connectivity State
  // -------------------------------------------------------------
  function updateNetworkStatus() {
    if (navigator.onLine) {
      networkBadge.className = 'badge badge-success';
      networkBadge.textContent = 'Online';
      offlineAlert.classList.add('hidden');
    } else {
      networkBadge.className = 'badge badge-warning';
      networkBadge.textContent = 'Offline';
      offlineAlert.classList.remove('hidden');
    }
  }
  window.addEventListener('online', updateNetworkStatus);
  window.addEventListener('offline', updateNetworkStatus);

  // -------------------------------------------------------------
  // 4. Tab Navigation
  // -------------------------------------------------------------
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const targetTabId = tab.getAttribute('data-tab');
      tabs.forEach(t => t.classList.remove('active'));
      tabPanes.forEach(p => p.classList.remove('active'));

      tab.classList.add('active');
      const targetPane = document.getElementById(targetTabId);
      if (targetPane) targetPane.classList.add('active');

      if (targetTabId === 'visits-tab' || targetTabId === 'flagged-tab') {
        loadVisits();
      }
    });
  });

  // -------------------------------------------------------------
  // 5. Consent Step Logic
  // -------------------------------------------------------------
  consentCheckbox.addEventListener('change', () => {
    acceptConsentBtn.disabled = !consentCheckbox.checked;
  });

  acceptConsentBtn.addEventListener('click', () => {
    if (!consentCheckbox.checked) return;
    consentGiven = true;
    consentScreen.classList.add('hidden');
    recordingScreen.classList.remove('hidden');
    showToast('Beneficiary verbal consent verified and recorded.');
  });

  resetConsentBtn.addEventListener('click', () => {
    consentGiven = false;
    consentCheckbox.checked = false;
    acceptConsentBtn.disabled = true;
    recordingScreen.classList.add('hidden');
    reviewCard.classList.add('hidden');
    consentScreen.classList.remove('hidden');
  });

  // -------------------------------------------------------------
  // 6. Speech Recognition Setup (Web Speech API)
  // -------------------------------------------------------------
  if (!SpeechRecognitionAdapter.isSupported()) {
    browserWarning.classList.remove('hidden');
    micStatusLabel.textContent = 'Mic not supported (Use Chrome/Edge or text box)';
    micBtn.disabled = true;
    micBtn.style.opacity = '0.6';
    micBtn.style.cursor = 'not-allowed';
    speechEngineLabel.textContent = 'Not supported in this browser (Chrome/Edge required)';
  } else {
    speechAdapter = new SpeechRecognitionAdapter({
      language: languageSelect.value,
      onStart: () => {
        micBtn.classList.add('recording');
        micStatusLabel.textContent = 'Listening... Speak your visit note';
        permissionAlert.classList.add('hidden');
      },
      onEnd: () => {
        micBtn.classList.remove('recording');
        micStatusLabel.textContent = 'Click to Start Speaking';
      },
      onResult: ({ full }) => {
        transcriptInput.value = full;
      },
      onError: (err) => {
        micBtn.classList.remove('recording');
        micStatusLabel.textContent = 'Click to Retry';
        if (err === 'not-allowed' || err === 'permission-denied') {
          permissionAlert.classList.remove('hidden');
        } else if (err !== 'no-speech') {
          console.warn('Speech recognition warning/error:', err);
        }
      }
    });

    languageSelect.addEventListener('change', () => {
      if (speechAdapter) {
        speechAdapter.setLanguage(languageSelect.value);
      }
    });

    micBtn.addEventListener('click', () => {
      if (!speechAdapter) return;
      if (speechAdapter.isListening) {
        speechAdapter.stop();
      } else {
        speechAdapter.setTranscript(transcriptInput.value);
        speechAdapter.start();
      }
    });
  }

  // -------------------------------------------------------------
  // 7. Quick Test Utterance Chips
  // -------------------------------------------------------------
  sampleButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const sampleText = btn.getAttribute('data-sample');
      const sampleLang = btn.getAttribute('data-lang');
      if (sampleLang && languageSelect) {
        languageSelect.value = sampleLang;
        if (speechAdapter) speechAdapter.setLanguage(sampleLang);
      }
      transcriptInput.value = sampleText;
      if (speechAdapter) speechAdapter.setTranscript(sampleText);
    });
  });

  clearBtn.addEventListener('click', () => {
    transcriptInput.value = '';
    if (speechAdapter) speechAdapter.resetTranscript();
    reviewCard.classList.add('hidden');
  });

  // -------------------------------------------------------------
  // 8. Extraction Step (POST /api/extract)
  // -------------------------------------------------------------
  parseBtn.addEventListener('click', async () => {
    const text = transcriptInput.value.trim();
    if (!text) {
      alert('Please speak or type a visit note before extracting.');
      return;
    }

    if (speechAdapter && speechAdapter.isListening) {
      speechAdapter.stop();
    }

    parseBtn.disabled = true;
    parseBtn.innerHTML = '<span>⏳ Extracting & Checking Danger Signs...</span>';

    try {
      const res = await fetch('/api/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          transcript: text,
          language: languageSelect.value
        })
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Extraction failed');
      }

      const result = await res.json();
      currentExtractedData = result;
      populateReviewForm(result);
      reviewCard.classList.remove('hidden');
      reviewCard.scrollIntoView({ behavior: 'smooth' });
    } catch (err) {
      alert(`Error during extraction: ${err.message}`);
    } finally {
      parseBtn.disabled = false;
      parseBtn.innerHTML = '<span>⚡ Extract & Check Danger Signs</span>';
    }
  });

  function populateReviewForm(result) {
    const ext = result.extracted;
    fieldName.value = ext.beneficiary_name || '';
    fieldType.value = ext.beneficiary_type || 'other';
    fieldVisitType.value = ext.visit_type || '';
    fieldPregnancyMonths.value = ext.pregnancy_months || '';
    fieldBpSystolic.value = ext.bp_systolic || '';
    fieldBpDiastolic.value = ext.bp_diastolic || '';
    fieldHemoglobin.value = ext.hemoglobin || '';
    fieldNextVisit.value = ext.next_visit_date || '';
    fieldSymptoms.value = (ext.symptoms || []).join(', ');
    fieldActions.value = (ext.actions_taken || []).join(', ');
    fieldRawTranscript.textContent = ext.raw_transcript || transcriptInput.value;

    // Parser engine badge
    if (result.engine === 'gemini') {
      parserTypeBadge.className = 'badge badge-success';
      parserTypeBadge.textContent = 'Engine: Google Gemini (Structured)';
      privacyBadge.classList.remove('hidden');
    } else {
      parserTypeBadge.className = 'badge badge-warning';
      parserTypeBadge.textContent = 'Engine: Deterministic Fallback';
      privacyBadge.classList.add('hidden');
    }

    // Danger Signs Banner
    dangerList.innerHTML = '';
    if (result.danger_flags && result.danger_flags.length > 0) {
      dangerBanner.classList.remove('hidden');
      result.danger_reasons.forEach(reason => {
        const li = document.createElement('li');
        li.textContent = reason;
        dangerList.appendChild(li);
      });
    } else {
      dangerBanner.classList.add('hidden');
    }
  }

  cancelReviewBtn.addEventListener('click', () => {
    reviewCard.classList.add('hidden');
    transcriptInput.scrollIntoView({ behavior: 'smooth' });
  });

  // -------------------------------------------------------------
  // 9. Confirm & Save Step (POST /api/visits)
  // -------------------------------------------------------------
  confirmSaveBtn.addEventListener('click', async () => {
    const name = fieldName.value.trim();
    if (!name) {
      alert('Beneficiary Name is missing. Please enter the beneficiary name before confirming.');
      fieldName.focus();
      return;
    }

    if (!consentGiven) {
      alert('Verbal consent has not been confirmed. Please complete the consent step.');
      return;
    }

    // Parse symptoms & actions from comma-separated inputs
    const symptoms = fieldSymptoms.value.split(',').map(s => s.trim()).filter(Boolean);
    const actions = fieldActions.value.split(',').map(a => a.trim()).filter(Boolean);

    const visitPayload = {
      beneficiary_name: name,
      beneficiary_type: fieldType.value,
      visit_type: fieldVisitType.value.trim() || 'Routine Community Visit',
      pregnancy_months: fieldPregnancyMonths.value ? parseInt(fieldPregnancyMonths.value, 10) : null,
      bp_systolic: fieldBpSystolic.value ? parseInt(fieldBpSystolic.value, 10) : null,
      bp_diastolic: fieldBpDiastolic.value ? parseInt(fieldBpDiastolic.value, 10) : null,
      hemoglobin: fieldHemoglobin.value ? parseFloat(fieldHemoglobin.value) : null,
      symptoms: symptoms,
      actions_taken: actions,
      next_visit_date: fieldNextVisit.value || null,
      raw_transcript: transcriptInput.value.trim(),
      language: languageSelect.value,
      danger_flags: currentExtractedData ? currentExtractedData.danger_flags : [],
      danger_reasons: currentExtractedData ? currentExtractedData.danger_reasons : [],
      consent_given: true,
      confirmed: true
    };

    confirmSaveBtn.disabled = true;
    confirmSaveBtn.innerHTML = '<span>Saving...</span>';

    try {
      const res = await fetch('/api/visits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(visitPayload)
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to save visit');
      }

      const saveRes = await res.json();
      showToast(`✅ Visit for ${name} confirmed and saved successfully!`);

      // Reset record form & transcript
      transcriptInput.value = '';
      if (speechAdapter) speechAdapter.resetTranscript();
      reviewCard.classList.add('hidden');

      // Switch to Visits list tab to show the saved record
      const visitsTabBtn = document.querySelector('.nav-tab[data-tab="visits-tab"]');
      if (visitsTabBtn) visitsTabBtn.click();
    } catch (err) {
      alert(`Save failed: ${err.message}`);
    } finally {
      confirmSaveBtn.disabled = false;
      confirmSaveBtn.innerHTML = '<span>✅ Confirm & Save Visit Record</span>';
    }
  });

  // -------------------------------------------------------------
  // 10. Load Saved Visits & Flagged Cases
  // -------------------------------------------------------------
  async function loadVisits() {
    try {
      const res = await fetch('/api/visits');
      if (!res.ok) {
        if (res.status === 403) {
          visitsTbody.innerHTML = `<tr><td colspan="7" class="text-center">Access restricted: Admin token required or DEMO_MODE must be enabled.</td></tr>`;
          return;
        }
        throw new Error('Failed to load visits');
      }

      const visits = await res.json();
      renderVisitsTable(visits);
      renderFlaggedCases(visits);
    } catch (err) {
      console.warn('Could not load visits:', err);
    }
  }

  function renderVisitsTable(visits) {
    visitsCount.textContent = visits.length;
    if (visits.length === 0) {
      visitsTbody.innerHTML = `<tr><td colspan="7" class="text-center">No visits recorded yet. Record a visit above.</td></tr>`;
      return;
    }

    visitsTbody.innerHTML = '';
    visits.forEach(v => {
      const tr = document.createElement('tr');
      const dateStr = v.created_at ? new Date(v.created_at).toLocaleDateString() : 'Today';
      const bpStr = (v.bp_systolic && v.bp_diastolic) ? `${v.bp_systolic}/${v.bp_diastolic}` : '—';
      const hbStr = v.hemoglobin ? `${v.hemoglobin} g/dL` : '';
      const vitals = [bpStr !== '—' ? `BP: ${bpStr}` : '', hbStr ? `Hb: ${hbStr}` : ''].filter(Boolean).join('<br>') || '—';
      
      const dangerBadge = v.has_danger_signs 
        ? `<span class="badge badge-danger">🚨 High Risk (${v.danger_flags.length})</span>`
        : `<span class="badge badge-success">Normal</span>`;

      tr.innerHTML = `
        <td>${dateStr}</td>
        <td><strong>${escapeHtml(v.beneficiary_name || 'Unnamed')}</strong></td>
        <td><span class="badge badge-info">${escapeHtml(v.beneficiary_type)}</span></td>
        <td>${vitals}</td>
        <td>
          <small><strong>Symptoms:</strong> ${(v.symptoms || []).join(', ') || 'None'}</small><br>
          <small><strong>Actions:</strong> ${(v.actions_taken || []).join(', ') || 'None'}</small>
        </td>
        <td>${dangerBadge}</td>
        <td>${v.next_visit_date || '—'}</td>
      `;
      visitsTbody.appendChild(tr);
    });
  }

  function renderFlaggedCases(visits) {
    const flagged = visits.filter(v => v.has_danger_signs);
    flaggedCount.textContent = flagged.length;
    flaggedBadgeCount.textContent = `${flagged.length} Cases Flagged`;

    if (flagged.length === 0) {
      flaggedCardsContainer.innerHTML = `<div class="empty-state">No danger signs flagged so far. All beneficiaries stable.</div>`;
      return;
    }

    flaggedCardsContainer.innerHTML = '';
    flagged.forEach(f => {
      const card = document.createElement('div');
      card.className = 'flagged-card';
      const reasonsHtml = (f.danger_reasons || []).map(r => `<li>${escapeHtml(r)}</li>`).join('');
      
      card.innerHTML = `
        <div class="section-header">
          <h3>Beneficiary: <strong>${escapeHtml(f.beneficiary_name || 'Unnamed')}</strong> (${escapeHtml(f.beneficiary_type)})</h3>
          <span class="badge badge-danger">🚨 URGENT REFERRAL</span>
        </div>
        <p><strong>Vitals:</strong> BP: ${f.bp_systolic || '—'}/${f.bp_diastolic || '—'} mmHg | Hb: ${f.hemoglobin || '—'} g/dL</p>
        <p><strong>Symptoms:</strong> ${(f.symptoms || []).join(', ') || 'None reported'}</p>
        <div class="danger-banner" style="margin: 0.5rem 0;">
          <strong>Triggered Clinical Danger Signs:</strong>
          <ul style="margin: 0.35rem 0 0 1rem;">${reasonsHtml}</ul>
        </div>
        <p><small><strong>Recorded:</strong> ${new Date(f.created_at).toLocaleString()} | <strong>Transcript:</strong> <em>"${escapeHtml(f.raw_transcript)}"</em></small></p>
      `;
      flaggedCardsContainer.appendChild(card);
    });
  }

  if (refreshVisitsBtn) refreshVisitsBtn.addEventListener('click', loadVisits);

  // Helper escape HTML
  function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // Initial runs
  updateNetworkStatus();
  checkHealth();
  loadVisits();
});

/**
 * ASHA Bol - Frontend Application Controller
 */

document.addEventListener('DOMContentLoaded', () => {
  // UI Element References
  const serviceBadge = document.getElementById('service-badge');
  const networkBadge = document.getElementById('network-badge');
  const micBtn = document.getElementById('mic-btn');
  const micStatusLabel = document.getElementById('mic-status-label');
  const languageSelect = document.getElementById('language-select');
  const transcriptInput = document.getElementById('transcript-input');
  const clearBtn = document.getElementById('clear-btn');
  const browserWarning = document.getElementById('browser-warning');
  const extractionEngineLabel = document.getElementById('extraction-engine-label');
  const tabs = document.querySelectorAll('.nav-tab');
  const tabPanes = document.querySelectorAll('.tab-pane');
  const sampleButtons = document.querySelectorAll('.btn-chip');

  // App State
  let speechAdapter = null;
  let serverHealth = null;

  // 1. Fetch backend health & service capabilities
  async function checkHealth() {
    try {
      const res = await fetch('/api/health');
      if (!res.ok) throw new Error('Health check failed');
      const data = await res.json();
      serverHealth = data;

      if (data.services.gemini_configured) {
        serviceBadge.className = 'badge badge-success';
        serviceBadge.textContent = 'Gemini AI Active';
        extractionEngineLabel.textContent = 'Google Gemini (JSON Schema)';
      } else {
        serviceBadge.className = 'badge badge-warning';
        serviceBadge.textContent = 'Gemini key not set, using basic parser';
        extractionEngineLabel.textContent = 'Deterministic Rule-Based Parser (Fallback)';
      }
    } catch (err) {
      console.warn('Backend offline or health error:', err);
      serviceBadge.className = 'badge badge-danger';
      serviceBadge.textContent = 'Server Offline';
      extractionEngineLabel.textContent = 'Offline';
    }
  }

  // 2. Network connectivity status
  function updateNetworkStatus() {
    if (navigator.onLine) {
      networkBadge.className = 'badge badge-success';
      networkBadge.textContent = 'Online';
    } else {
      networkBadge.className = 'badge badge-warning';
      networkBadge.textContent = 'Offline Mode';
    }
  }
  window.addEventListener('online', updateNetworkStatus);
  window.addEventListener('offline', updateNetworkStatus);

  // 3. Tab Navigation
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const targetTabId = tab.getAttribute('data-tab');
      tabs.forEach(t => t.classList.remove('active'));
      tabPanes.forEach(p => p.classList.remove('active'));

      tab.classList.add('active');
      const targetPane = document.getElementById(targetTabId);
      if (targetPane) targetPane.classList.add('active');
    });
  });

  // 4. Initialize Speech Recognition Adapter
  if (!SpeechRecognitionAdapter.isSupported()) {
    browserWarning.classList.remove('hidden');
    micStatusLabel.textContent = 'Mic not supported (Use Text Box)';
    micBtn.disabled = true;
    micBtn.style.opacity = '0.6';
    micBtn.style.cursor = 'not-allowed';
  } else {
    speechAdapter = new SpeechRecognitionAdapter({
      language: languageSelect.value,
      onStart: () => {
        micBtn.classList.add('recording');
        micStatusLabel.textContent = 'Listening... Speak now';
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
        if (err === 'not-allowed') {
          alert('Microphone permission denied. Please allow microphone access in your browser settings.');
        } else if (err !== 'no-speech') {
          console.error('Speech recognition error:', err);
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

  // 5. Clear transcript button
  clearBtn.addEventListener('click', () => {
    transcriptInput.value = '';
    if (speechAdapter) speechAdapter.resetTranscript();
    const reviewCard = document.getElementById('review-card');
    if (reviewCard) reviewCard.classList.add('hidden');
  });

  // 6. Quick test prompt buttons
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

  // Run initial checks
  updateNetworkStatus();
  checkHealth();
});

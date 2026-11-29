/**
 * ASHA Bol - Speech-to-Text Adapter
 *
 * Default implementation wraps Browser Web Speech API (SpeechRecognition).
 * Modular interface allows swapping with other speech providers in future.
 */

class SpeechRecognitionAdapter {
  constructor(options = {}) {
    this.options = {
      language: options.language || 'hi-IN',
      continuous: options.continuous !== false,
      interimResults: options.interimResults !== false,
      processLocally: Boolean(options.processLocally),
      onResult: options.onResult || (() => {}),
      onError: options.onError || (() => {}),
      onStart: options.onStart || (() => {}),
      onEnd: options.onEnd || (() => {}),
    };

    this.recognition = null;
    this.isListening = false;
    this.isStarting = false;
    this.pendingStop = false;
    this.processLocally = Boolean(options.processLocally);
    this.finalTranscript = '';
    this.lastFinalChunk = '';
    this.lastFinalTimestamp = 0;
    this.init();
  }

  /**
   * Returns the active SpeechRecognition constructor if available.
   */
  static getConstructor() {
    if (typeof window === 'undefined') return null;
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
  }

  /**
   * Evaluates whether a duplicate final chunk from mobile WebSpeech should be dropped.
   * Drops only if it exactly equals the previous final chunk and arrives within 1 second.
   */
  static shouldDropChunk(newChunk, prevChunk, newTimestamp, prevTimestamp) {
    if (!newChunk || !prevChunk) return false;
    const isExactMatch = (newChunk.trim() === prevChunk.trim());
    const isWithinOneSecond = (newTimestamp - prevTimestamp < 1000);
    return isExactMatch && isWithinOneSecond;
  }

  /**
   * Check if the browser supports Speech Recognition
   */
  static isSupported() {
    if (typeof window === 'undefined') return false;
    return 'SpeechRecognition' in window || 'webkitSpeechRecognition' in window;
  }

  /**
   * Feature-detect Chrome / Web Speech on-device recognition API.
   */
  static isOnDeviceSupported() {
    const SpeechRecognitionCtor = SpeechRecognitionAdapter.getConstructor();
    return Boolean(SpeechRecognitionCtor && typeof SpeechRecognitionCtor.available === 'function');
  }

  /**
   * Query browser for on-device recognition availability for a language.
   * Returns: 'unsupported' | 'available' | 'downloadable' | 'downloading' | 'unavailable'
   */
  static async checkOnDeviceAvailability(langCode) {
    if (!SpeechRecognitionAdapter.isOnDeviceSupported()) {
      return 'unsupported';
    }
    const SpeechRecognitionCtor = SpeechRecognitionAdapter.getConstructor();
    try {
      const raw = await SpeechRecognitionCtor.available({
        langs: [langCode],
        processLocally: true,
      });
      const val = (typeof raw === 'string') ? raw : (raw && typeof raw.available === 'string' ? raw.available : '');
      if (val === 'available') return 'available';
      if (val === 'downloadable' || val === 'installable') return 'downloadable';
      if (val === 'downloading') return 'downloading';
      return 'unavailable';
    } catch (_) {
      return 'unavailable';
    }
  }

  /**
   * Trigger installation of an on-device language pack when supported.
   * Returns { ok: boolean, error: string | null }
   */
  static async installOnDevicePack(langCode) {
    const SpeechRecognitionCtor = SpeechRecognitionAdapter.getConstructor();
    if (!SpeechRecognitionCtor || typeof SpeechRecognitionCtor.install !== 'function') {
      return { ok: false, error: 'install_unsupported' };
    }
    try {
      const result = await SpeechRecognitionCtor.install({
        langs: [langCode],
        processLocally: true,
      });
      if (result === false) {
        return { ok: false, error: 'install_declined_or_failed' };
      }
      return { ok: true, error: null };
    } catch (err) {
      return { ok: false, error: (err && err.message) ? err.message : 'install_failed' };
    }
  }

  /**
   * Initialize speech recognition instance
   */
  init() {
    if (!SpeechRecognitionAdapter.isSupported()) {
      return;
    }

    const SpeechRecognition = SpeechRecognitionAdapter.getConstructor();
    this.recognition = new SpeechRecognition();
    this.recognition.continuous = this.options.continuous;
    this.recognition.interimResults = this.options.interimResults;
    this.recognition.lang = this.options.language;
    if (this.processLocally || 'processLocally' in this.recognition) {
      this.recognition.processLocally = this.processLocally;
    }

    this.recognition.onstart = () => {
      this.isStarting = false;
      if (this.pendingStop) {
        this.pendingStop = false;
        this.isListening = false;
        try {
          this.recognition.stop();
        } catch (_) {
          // Ignore stop errors during immediate abort
        }
        this.options.onEnd();
        return;
      }
      this.isListening = true;
      this.options.onStart();
    };

    this.recognition.onresult = (event) => {
      let interimTranscript = '';
      const now = Date.now();
      for (let i = event.resultIndex; i < event.results.length; ++i) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          const trimmed = transcript.trim();

          // Drop duplicate chunk if exactly equal to previous and arrived within 1000ms
          if (SpeechRecognitionAdapter.shouldDropChunk(trimmed, this.lastFinalChunk, now, this.lastFinalTimestamp)) {
            continue;
          }

          this.lastFinalChunk = trimmed;
          this.lastFinalTimestamp = now;
          this.finalTranscript += (this.finalTranscript ? ' ' : '') + trimmed;
        } else {
          interimTranscript += transcript;
        }
      }

      this.options.onResult({
        final: this.finalTranscript,
        interim: interimTranscript,
        full: (this.finalTranscript + ' ' + interimTranscript).trim()
      });
    };

    this.recognition.onerror = (event) => {
      this.isListening = false;
      this.isStarting = false;
      this.pendingStop = false;
      this.options.onError(event.error || 'unknown');
    };

    this.recognition.onend = () => {
      this.isListening = false;
      this.isStarting = false;
      this.pendingStop = false;
      this.options.onEnd();
    };
  }

  /**
   * Toggle on-device recognition mode (`processLocally`).
   */
  setProcessLocally(enabled) {
    this.processLocally = Boolean(enabled);
    if (this.recognition && (this.processLocally || 'processLocally' in this.recognition)) {
      this.recognition.processLocally = this.processLocally;
    }
  }

  /**
   * Set spoken language code (e.g. 'hi-IN', 'ta-IN', 'ml-IN', 'en-IN')
   */
  setLanguage(langCode) {
    this.options.language = langCode;
    if (this.recognition) {
      this.recognition.lang = langCode;
    }
  }

  /**
   * Start recording / listening
   */
  start() {
    const isOffline = (typeof navigator !== 'undefined' && navigator.onLine === false);
    if (isOffline && !this.processLocally) {
      this.options.onError('offline');
      return;
    }
    if (!this.recognition) {
      this.init();
    }
    if (!this.recognition) {
      this.options.onError('not_supported');
      return;
    }
    if (this.isListening || this.isStarting) return;

    this.isStarting = true;
    this.pendingStop = false;
    try {
      this.recognition.start();
    } catch (e) {
      this.isStarting = false;
      this.isListening = false;
      this.options.onError(e.message || 'start_failed');
    }
  }

  /**
   * Stop recording / listening (safe under rapid start/stop toggling)
   */
  stop() {
    if (!this.recognition) return;
    if (!this.isListening && !this.isStarting) return;

    if (this.isStarting && !this.isListening) {
      this.pendingStop = true;
    }
    this.isListening = false;
    try {
      this.recognition.stop();
    } catch (_) {
      this.isStarting = false;
      this.pendingStop = false;
      this.options.onEnd();
    }
  }

  /**
   * Reset internal transcript buffer
   */
  resetTranscript() {
    this.finalTranscript = '';
  }

  /**
   * Set existing transcript (e.g. when user edits or loads sample)
   */
  setTranscript(text) {
    this.finalTranscript = text || '';
  }
}

window.SpeechRecognitionAdapter = SpeechRecognitionAdapter;

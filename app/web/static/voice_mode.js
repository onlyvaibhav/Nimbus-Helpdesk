/* Full-screen live voice mode (Phase U3): 4-state orb, live captions, sentence TTS queue. */
(function () {
  const SPEECH_THRESHOLD = 0.02;
  const BARGE_IN_THRESHOLD = 0.06;
  const BARGE_IN_MIN_MS = 250;
  const SILENCE_MS = 1200;
  const MIN_SPEECH_MS = 400;
  const MAX_RECORD_MS = 30000;
  const IDLE_TIMEOUT_MS = 60000;

  const el = {
    openBtn: document.getElementById("voice-mode-btn"),
    overlay: document.getElementById("voice-overlay"),
    endBtn: document.getElementById("voice-end-btn"),
    orb: document.getElementById("voice-orb"),
    stateLabel: document.getElementById("voice-state-label"),
    userCaption: document.getElementById("voice-user-caption"),
    botCaption: document.getElementById("voice-bot-caption"),
    muteBtn: document.getElementById("voice-mute-btn"),
    talkBtn: document.getElementById("voice-talk-btn"),
    hint: document.getElementById("voice-hint"),
  };

  const state = {
    open: false,
    muted: false,
    phase: "idle",
    stream: null,
    audioCtx: null,
    source: null,
    processor: null,
    analyser: null,
    rafId: null,
    chunks: [],
    speechStartedAt: 0,
    lastLoudAt: 0,
    recordStartedAt: 0,
    abortController: null,
    ttsQueue: [],
    playing: false,
    playbackGen: 0,
    currentAudio: null,
    idleTimer: null,
    bargeInStream: null,
    bargeInCtx: null,
    bargeInRaf: null,
    bargeInStartedAt: 0,
  };

  function resetIdleTimer() {
    if (state.idleTimer) clearTimeout(state.idleTimer);
    if (!state.open) return;
    state.idleTimer = setTimeout(() => {
      if (state.open && state.phase === "idle") {
        closeVoiceMode();
      } else if (state.open) {
        resetIdleTimer();
      }
    }, IDLE_TIMEOUT_MS);
  }

  function stopBargeInMonitor() {
    if (state.bargeInRaf) {
      cancelAnimationFrame(state.bargeInRaf);
      state.bargeInRaf = null;
    }
    if (state.bargeInStream) {
      state.bargeInStream.getTracks().forEach((t) => t.stop());
      state.bargeInStream = null;
    }
    if (state.bargeInCtx) {
      state.bargeInCtx.close().catch(() => {});
      state.bargeInCtx = null;
    }
    state.bargeInStartedAt = 0;
  }

  async function startBargeInMonitor() {
    if (state.muted || state.bargeInStream || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (!state.open || !state.playing) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);
      state.bargeInStream = stream;
      state.bargeInCtx = ctx;
      state.bargeInStartedAt = 0;
      const data = new Uint8Array(analyser.frequencyBinCount);
      const check = () => {
        if (!state.open || !state.playing || state.muted) {
          stopBargeInMonitor();
          return;
        }
        analyser.getByteTimeDomainData(data);
        let sumSq = 0;
        for (let i = 0; i < data.length; i += 1) {
          const v = (data[i] - 128) / 128;
          sumSq += v * v;
        }
        const rms = Math.sqrt(sumSq / data.length);
        const now = performance.now();
        if (rms > BARGE_IN_THRESHOLD) {
          if (!state.bargeInStartedAt) state.bargeInStartedAt = now;
          if (now - state.bargeInStartedAt >= BARGE_IN_MIN_MS) {
            // User interrupted: cancel stream, stop audio, listen immediately.
            stopBargeInMonitor();
            if (state.abortController) state.abortController.abort();
            stopPlayback();
            startListening();
            return;
          }
        } else {
          state.bargeInStartedAt = 0;
        }
        state.bargeInRaf = requestAnimationFrame(check);
      };
      state.bargeInRaf = requestAnimationFrame(check);
    } catch (_err) {
      // Ignore if mic isn't available for barge-in.
    }
  }

  function setPhase(phase, label) {
    state.phase = phase;
    el.orb.className = `voice-orb ${phase}`;
    el.stateLabel.textContent = label || phase;
    if (phase === "idle" || phase === "thinking") {
      el.orb.style.setProperty("--orb-scale", "1");
    }
  }

  function downsample(samples, inputRate, targetRate) {
    if (inputRate <= targetRate) return samples;
    const ratio = inputRate / targetRate;
    const length = Math.round(samples.length / ratio);
    const out = new Float32Array(length);
    for (let i = 0; i < length; i += 1) {
      const start = Math.floor(i * ratio);
      const end = Math.min(Math.floor((i + 1) * ratio), samples.length);
      let sum = 0;
      let count = 0;
      for (let j = start; j < end; j += 1) {
        sum += samples[j];
        count += 1;
      }
      out[i] = count ? sum / count : 0;
    }
    return out;
  }

  function encodeWav(samples, sampleRate) {
    const buffer = new ArrayBuffer(44 + samples.length * 2);
    const view = new DataView(buffer);
    const write = (offset, str) => {
      for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i));
    };
    write(0, "RIFF");
    view.setUint32(4, 36 + samples.length * 2, true);
    write(8, "WAVE");
    write(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    write(36, "data");
    view.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i += 1) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  function stopMicCapture() {
    if (state.rafId) {
      cancelAnimationFrame(state.rafId);
      state.rafId = null;
    }
    if (state.processor) {
      state.processor.disconnect();
      state.processor.onaudioprocess = null;
      state.processor = null;
    }
    if (state.source) {
      state.source.disconnect();
      state.source = null;
    }
    if (state.stream) {
      state.stream.getTracks().forEach((t) => t.stop());
      state.stream = null;
    }
    const ctx = state.audioCtx;
    state.audioCtx = null;
    return ctx;
  }

  function stopPlayback() {
    state.playbackGen += 1;
    stopBargeInMonitor();
    state.ttsQueue = [];
    state.playing = false;
    if (state.currentAudio) {
      state.currentAudio.pause();
      state.currentAudio = null;
    }
  }

  async function playNextSentence() {
    if (state.playing) return;
    if (!state.ttsQueue.length) {
      stopBargeInMonitor();
      if (state.open && state.phase === "speaking" && !state.muted) {
        // Hands-free loop: resume listening automatically after speaking finishes.
        resetIdleTimer();
        startListening();
      } else if (state.phase === "speaking") {
        setPhase("idle", "Tap the orb to speak");
      }
      return;
    }
    const myGen = state.playbackGen;
    state.playing = true;
    resetIdleTimer();
    const { text, audioPromise } = state.ttsQueue.shift();
    setPhase("speaking", "Speaking…");
    el.botCaption.textContent = text;
    startBargeInMonitor();
    try {
      const blob = await audioPromise;
      if (!state.open || myGen !== state.playbackGen) return;
      if (!blob) {
        state.playing = false;
        playNextSentence();
        return;
      }
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      state.currentAudio = audio;
      await new Promise((resolve) => {
        audio.onended = resolve;
        audio.onerror = resolve;
        audio.play().catch(resolve);
      });
      URL.revokeObjectURL(url);
    } catch (_err) {
      if (myGen === state.playbackGen) {
        el.hint.textContent = "Audio playback unavailable — showing captions only.";
      }
    } finally {
      if (myGen === state.playbackGen) {
        state.currentAudio = null;
        state.playing = false;
        if (state.open) playNextSentence();
      }
    }
  }

  function enqueueSentence(text) {
    const audioPromise = fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }).then((res) => (res.ok ? res.blob() : null)).catch(() => null);
    state.ttsQueue.push({ text, audioPromise });
    playNextSentence();
  }

  async function processUtterance(wavBlob) {
    setPhase("thinking", "Transcribing…");
    const fd = new FormData();
    fd.append("file", wavBlob, "voice.wav");
    let transcript = "";
    let sttMs = 0;
    try {
      const res = await fetch("/api/voice/transcribe", { method: "POST", body: fd });
      const data = await res.json();
      transcript = (data.text || "").trim();
      sttMs = data.stt_ms || 0;
      if (!transcript) {
        el.userCaption.textContent = "";
        el.botCaption.textContent = `I didn't catch that (${data.reason || "no speech"}). Please try again.`;
        setPhase("idle", "Tap the orb to speak");
        return;
      }
    } catch (_err) {
      el.botCaption.textContent = "Transcription failed. Please try again.";
      setPhase("idle", "Tap the orb to speak");
      return;
    }

    el.userCaption.textContent = transcript;
    el.botCaption.textContent = "";
    setPhase("thinking", "Thinking…");

    const controller = new AbortController();
    state.abortController = controller;
    let finalResult = null;
    let queuedAny = false;

    try {
      const api = window.NimbusChat;
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          text: transcript,
          employee_id: api.getEmployeeId(),
          history: api.getHistory(),
          channel: "voice",
        }),
      });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop() || "";
        for (const block of events) {
          const line = block.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          const event = JSON.parse(line.slice(6));
          if (event.type === "status") {
            el.stateLabel.textContent = event.text;
          } else if (event.type === "sentence") {
            queuedAny = true;
            enqueueSentence(event.text);
          } else if (event.type === "blocked") {
            queuedAny = true;
            enqueueSentence(event.result.spoken || event.result.answer);
          } else if (event.type === "final") {
            finalResult = event.result;
          }
        }
      }
    } catch (err) {
      if (err.name === "AbortError") return;
      el.botCaption.textContent = "I'm having a temporary problem. Please try again.";
      setPhase("idle", "Tap the orb to speak");
      return;
    } finally {
      state.abortController = null;
    }

    if (finalResult) {
      if (finalResult.debug) finalResult.debug.stt_ms = sttMs;
      if (!queuedAny && finalResult.spoken) enqueueSentence(finalResult.spoken);
      window.NimbusChat.appendVoiceTurn(transcript, finalResult);
    }
  }

  async function finishListening() {
    const ctx = stopMicCapture();
    const sampleRate = ctx ? ctx.sampleRate : 16000;
    if (ctx) await ctx.close();
    const total = state.chunks.reduce((s, a) => s + a.length, 0);
    const merged = new Float32Array(total);
    let offset = 0;
    for (const chunk of state.chunks) {
      merged.set(chunk, offset);
      offset += chunk.length;
    }
    state.chunks = [];
    const durationMs = (merged.length / sampleRate) * 1000;
    if (durationMs < MIN_SPEECH_MS) {
      el.botCaption.textContent = "I didn't catch that. Tap the orb and try again.";
      setPhase("idle", "Tap the orb to speak");
      return;
    }
    const resampled = downsample(merged, sampleRate, 16000);
    const wav = encodeWav(resampled, Math.min(sampleRate, 16000));
    await processUtterance(wav);
  }

  async function startListening() {
    if (state.muted || state.phase === "listening") return;
    stopPlayback();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      el.hint.textContent = "Microphone access requires localhost or HTTPS.";
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") await ctx.resume();
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      const processor = ctx.createScriptProcessor(4096, 1, 1);
      state.chunks = [];
      state.speechStartedAt = 0;
      state.lastLoudAt = 0;
      state.recordStartedAt = performance.now();
      processor.onaudioprocess = (event) => {
        if (state.phase !== "listening") return;
        state.chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
      };
      source.connect(analyser);
      source.connect(processor);
      processor.connect(ctx.destination);
      state.stream = stream;
      state.audioCtx = ctx;
      state.source = source;
      state.analyser = analyser;
      state.processor = processor;
      setPhase("listening", "Listening…");

      const data = new Uint8Array(analyser.frequencyBinCount);
      const monitor = () => {
        if (state.phase !== "listening") return;
        analyser.getByteTimeDomainData(data);
        let sumSq = 0;
        for (let i = 0; i < data.length; i += 1) {
          const v = (data[i] - 128) / 128;
          sumSq += v * v;
        }
        const rms = Math.sqrt(sumSq / data.length);
        el.orb.style.setProperty("--orb-scale", String(Math.min(1.22, 1 + rms * 2.2)));
        const now = performance.now();
        if (rms > SPEECH_THRESHOLD) {
          if (!state.speechStartedAt) state.speechStartedAt = now;
          state.lastLoudAt = now;
        }
        const elapsed = now - state.recordStartedAt;
        const silenceDone = state.speechStartedAt && now - state.lastLoudAt >= SILENCE_MS;
        if (silenceDone || elapsed >= MAX_RECORD_MS) {
          finishListening();
          return;
        }
        state.rafId = requestAnimationFrame(monitor);
      };
      state.rafId = requestAnimationFrame(monitor);
    } catch (_err) {
      el.hint.textContent = "Microphone permission was denied. It works on localhost or HTTPS.";
      setPhase("idle", "Mic blocked");
    }
  }

  function openVoiceMode() {
    state.open = true;
    el.overlay.classList.remove("hidden");
    el.userCaption.textContent = "";
    el.botCaption.textContent = "";
    el.hint.textContent = "Use headphones for the best result.";
    resetIdleTimer();
    startListening();
  }

  function closeVoiceMode() {
    state.open = false;
    if (state.idleTimer) {
      clearTimeout(state.idleTimer);
      state.idleTimer = null;
    }
    stopBargeInMonitor();
    if (state.abortController) state.abortController.abort();
    const ctx = stopMicCapture();
    if (ctx) ctx.close().catch(() => {});
    stopPlayback();
    el.overlay.classList.add("hidden");
    setPhase("idle", "Tap the orb to speak");
  }

  if (!el.openBtn || !el.overlay) return;
  el.openBtn.addEventListener("click", openVoiceMode);
  el.endBtn.addEventListener("click", closeVoiceMode);
  el.orb.addEventListener("click", () => {
    if (state.phase === "listening") finishListening();
    else startListening();
  });
  el.talkBtn.addEventListener("click", () => {
    if (state.phase === "listening") finishListening();
    else startListening();
  });
  el.muteBtn.addEventListener("click", () => {
    state.muted = !state.muted;
    el.muteBtn.setAttribute("aria-pressed", String(state.muted));
    el.muteBtn.textContent = state.muted ? "Unmute mic" : "Mute mic";
    if (state.muted && state.phase === "listening") {
      const ctx = stopMicCapture();
      if (ctx) ctx.close().catch(() => {});
      setPhase("idle", "Mic muted");
    }
  });
})();

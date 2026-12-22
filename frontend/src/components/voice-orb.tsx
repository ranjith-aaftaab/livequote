"use client";
import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";

// Plain round button with a live timer and a simple level meter. Records with MediaRecorder.
export function VoiceOrb({ onRecorded }: { onRecorded: (audio: Blob) => void }) {
  const [recording, setRecording] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);
  const raf = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (timer.current) window.clearInterval(timer.current);
      if (raf.current) cancelAnimationFrame(raf.current);
    },
    [],
  );

  async function start() {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext();
      const analyser = ctx.createAnalyser();
      ctx.createMediaStreamSource(stream).connect(analyser);
      const data = new Uint8Array(analyser.frequencyBinCount);
      const loop = () => {
        analyser.getByteFrequencyData(data);
        setLevel(data.reduce((a, b) => a + b, 0) / data.length / 255);
        raf.current = requestAnimationFrame(loop);
      };
      loop();
      const chunks: Blob[] = [];
      const rec = new MediaRecorder(stream);
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        void ctx.close();
        onRecorded(new Blob(chunks, { type: rec.mimeType }));
      };
      rec.start();
      recorder.current = rec;
      setSeconds(0);
      timer.current = window.setInterval(() => setSeconds((s) => s + 1), 1000);
      setRecording(true);
    } catch {
      setError("Microphone not available. Type the note instead.");
    }
  }

  function stop() {
    recorder.current?.stop();
    if (timer.current) window.clearInterval(timer.current);
    if (raf.current) cancelAnimationFrame(raf.current);
    setRecording(false);
    setLevel(0);
  }

  return (
    <div className="flex items-center gap-4">
      <button
        type="button"
        onClick={recording ? stop : start}
        aria-label={recording ? "Stop recording" : "Start recording"}
        className={cn(
          "flex h-16 w-16 items-center justify-center rounded-full border-2",
          recording ? "border-danger bg-danger/10 text-danger" : "border-ink bg-surface text-ink",
        )}
      >
        {recording ? <Square size={22} /> : <Mic size={24} />}
      </button>
      <div className="min-w-[120px]">
        <p className="num text-body" aria-live="polite">
          {recording
            ? `Recording ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
            : "Ready"}
        </p>
        <div className="mt-1 h-1.5 w-32 rounded-full bg-canvas" aria-hidden>
          <div
            className="h-1.5 rounded-full bg-ink"
            style={{ width: `${Math.round(level * 100)}%` }}
          />
        </div>
        {error && <p className="mt-1 text-caption text-danger">{error}</p>}
      </div>
    </div>
  );
}

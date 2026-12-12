// Camera with a guide box (build.md 6.1 step 1, section 8 "Camera"): the user lines the scale's
// display up inside the box; the order card's QR code must be in the frame too. Full photo + box
// coordinates go to the server. A gallery photo works when there is no camera.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useCallback, useEffect, useRef, useState } from "react";
import Magnet from "../../components/bits/Magnet";
import { Icon } from "../../components/Icon";
import type { Box } from "../../lib/api";
import { readQr } from "../../lib/qr";

export interface Capture { blob: Blob; url: string; box: Box; capturedAt: string; qr: string | null }

// guide box as a fraction of the viewfinder: wide and short, like a scale display
const GUIDE = { w: 0.78, aspect: 2.4, cy: 0.42 };

function guideRect(cw: number, ch: number) {
  const w = cw * GUIDE.w, h = w / GUIDE.aspect;
  return { x: (cw - w) / 2, y: ch * GUIDE.cy - h / 2, w, h };
}

async function toBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((res, rej) => canvas.toBlob((b) => (b ? res(b) : rej(new Error("capture failed"))), "image/jpeg", 0.9));
}

export function CameraCapture({ expectedQr, onCapture }: { expectedQr: string; onCapture: (c: Capture) => void }) {
  const root = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const [camera, setCamera] = useState<"starting" | "on" | "off">("starting");
  const [liveQr, setLiveQr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const matched = liveQr === expectedQr;

  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1440 } }, audio: false,
        });
        if (cancelled) return stream.getTracks().forEach((t) => t.stop());
        if (video.current) {
          video.current.srcObject = stream;
          await video.current.play().catch(() => undefined);
        }
        setCamera("on");
      } catch {
        setCamera("off");
      }
    })();
    return () => { cancelled = true; stream?.getTracks().forEach((t) => t.stop()); };
  }, []);

  // look for the order card's QR code a few times a second while the camera is live
  useEffect(() => {
    if (camera !== "on") return;
    const c = document.createElement("canvas");
    const t = window.setInterval(async () => {
      const v = video.current;
      if (!v || !v.videoWidth) return;
      const s = Math.min(1, 640 / v.videoWidth);
      c.width = v.videoWidth * s; c.height = v.videoHeight * s;
      c.getContext("2d")!.drawImage(v, 0, 0, c.width, c.height);
      setLiveQr(await readQr(c));
    }, 450);
    return () => window.clearInterval(t);
  }, [camera]);

  // the guide box corners breathe; they turn solid gold when the right order card is seen
  useGSAP(() => {
    gsap.to(".corner", { scale: 1.08, duration: 0.9, yoyo: true, repeat: -1, ease: "sine.inOut", transformOrigin: "50% 50%" });
  }, { scope: root });
  useGSAP(() => {
    if (matched) gsap.fromTo(".qr-chip", { scale: 0.6 }, { scale: 1, duration: 0.6, ease: "back.out(3)" });
  }, { scope: root, dependencies: [matched] });

  const finish = useCallback(async (canvas: HTMLCanvasElement, box: Box) => {
    const qr = await readQr(canvas);
    const blob = await toBlob(canvas);
    onCapture({ blob, url: URL.createObjectURL(blob), box, capturedAt: new Date().toISOString(), qr });
  }, [onCapture]);

  const shoot = async () => {
    const v = video.current, f = frame.current;
    if (!v || !f || !v.videoWidth) return;
    setBusy(true);
    gsap.fromTo(".flash", { opacity: 0.9 }, { opacity: 0, duration: 0.5 });
    const canvas = document.createElement("canvas");
    canvas.width = v.videoWidth; canvas.height = v.videoHeight;
    canvas.getContext("2d")!.drawImage(v, 0, 0);
    // map the on-screen guide box (video is object-fit: cover) to image pixels
    const cw = f.clientWidth, ch = f.clientHeight;
    const scale = Math.max(cw / v.videoWidth, ch / v.videoHeight);
    const ox = (cw - v.videoWidth * scale) / 2, oy = (ch - v.videoHeight * scale) / 2;
    const g = guideRect(cw, ch);
    const box = {
      x: Math.max(0, Math.round((g.x - ox) / scale)), y: Math.max(0, Math.round((g.y - oy) / scale)),
      w: Math.round(g.w / scale), h: Math.round(g.h / scale),
    };
    box.w = Math.min(box.w, canvas.width - box.x); box.h = Math.min(box.h, canvas.height - box.y);
    await finish(canvas, box).finally(() => setBusy(false));
  };

  const fromGallery = async (fl: File | undefined) => {
    if (!fl) return;
    setBusy(true);
    const img = await createImageBitmap(fl);
    const canvas = document.createElement("canvas");
    canvas.width = img.width; canvas.height = img.height;
    canvas.getContext("2d")!.drawImage(img, 0, 0);
    // no viewfinder for a gallery photo: the box is the whole photo
    await finish(canvas, { x: 0, y: 0, w: img.width, h: img.height }).finally(() => setBusy(false));
  };

  return (
    <div ref={root} className="grid gap-4">
      <div ref={frame} className="relative aspect-[3/4] w-full overflow-hidden rounded-[1.6rem] bg-ink">
        <video ref={video} playsInline muted className="absolute inset-0 size-full object-cover" />
        {camera !== "on" && (
          <div className="absolute inset-0 grid place-items-center p-8 text-center text-cream/80">
            {camera === "starting" ? "Starting the camera…" : "No camera here. Use a photo from the gallery below."}
          </div>
        )}
        {/* guide box: everything outside it is dimmed */}
        <div className="pointer-events-none absolute rounded-xl shadow-[0_0_0_9999px_rgba(28,24,18,0.55)]"
          style={{ left: `${(1 - GUIDE.w) / 2 * 100}%`, width: `${GUIDE.w * 100}%`, top: `${GUIDE.cy * 100}%`, aspectRatio: String(GUIDE.aspect), transform: "translateY(-50%)" }}>
          {(["left-0 top-0 border-l-4 border-t-4 rounded-tl-xl", "right-0 top-0 border-r-4 border-t-4 rounded-tr-xl",
            "left-0 bottom-0 border-l-4 border-b-4 rounded-bl-xl", "right-0 bottom-0 border-r-4 border-b-4 rounded-br-xl"]).map((c) => (
            <span key={c} className={`corner absolute size-7 ${c} ${matched ? "border-gold" : "border-cream/80"}`} />
          ))}
          <span className="absolute -top-8 left-0 right-0 text-center text-sm font-medium text-cream drop-shadow">Scale display inside the box</span>
        </div>
        <div className="absolute left-3 right-3 top-3 flex justify-center">
          <span className={`qr-chip chip ${matched ? "bg-gold text-ink" : liveQr ? "bg-bad text-cream" : "bg-ink/70 text-cream"}`} data-testid="qr-live">
            <Icon name="qr" className="size-4" />
            {matched ? "Order card seen" : liveQr ? "Different order card!" : "Show the order card in the frame"}
          </span>
        </div>
        <div className="flash pointer-events-none absolute inset-0 bg-white opacity-0" />
      </div>

      <div className="flex items-center justify-center gap-4">
        <button className="btn-ghost h-14" onClick={() => file.current?.click()} disabled={busy}>
          <Icon name="image" /> Gallery
        </button>
        <Magnet padding={70} magnetStrength={2.5} maxOffset={16} disabled={camera !== "on"}>
          <button className="grid size-20 place-items-center rounded-full border-4 border-gold bg-ink text-gold shadow-[0_10px_30px_-8px_rgba(217,164,65,0.9)] disabled:opacity-40"
            onClick={shoot} disabled={camera !== "on" || busy} aria-label="Take photo" data-testid="shutter">
            <Icon name="camera" className="size-8" />
          </button>
        </Magnet>
        <input ref={file} type="file" accept="image/*" className="hidden" data-testid="gallery-input"
          onChange={(e) => void fromGallery(e.target.files?.[0])} />
      </div>
    </div>
  );
}

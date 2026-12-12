// Read the order card's QR code on the phone (build.md section 8, "Camera"): the BarcodeDetector
// API where the browser has it, jsQR everywhere else.

type Detector = { detect(src: CanvasImageSource): Promise<Array<{ rawValue: string }>> };
let detector: Detector | null | undefined;

function getDetector(): Detector | null {
  if (detector !== undefined) return detector;
  const BD = (globalThis as unknown as { BarcodeDetector?: new (o: { formats: string[] }) => Detector }).BarcodeDetector;
  try {
    detector = BD ? new BD({ formats: ["qr_code"] }) : null;
  } catch {
    detector = null;
  }
  return detector;
}

/** Decode a QR code from a canvas. Returns the text or null. */
export async function readQr(canvas: HTMLCanvasElement): Promise<string | null> {
  const d = getDetector();
  if (d) {
    try {
      const found = await d.detect(canvas);
      if (found.length) return found[0].rawValue;
    } catch { /* fall back to jsQR */ }
  }
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) return null;
  const { data, width, height } = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const { default: jsQR } = await import("jsqr");   // only loaded when the camera screen needs it
  return jsQR(data, width, height, { inversionAttempts: "attemptBoth" })?.data ?? null;
}

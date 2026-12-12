// Fetch React Bits components (https://github.com/DavidHDev/react-bits) from the public registry
// into src/components/bits/. Same files `npx shadcn@latest add @react-bits/<Name>-TS-TW` writes,
// without needing a shadcn setup. After fetching we edit them to our tokens (build.md 8.1).
//
//   npm run bits -- CountUp DecryptedText
//   npm run bits            (all components the app uses)
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";

const USED = ["CountUp", "DecryptedText", "ShinyText", "GradientText", "SpotlightCard", "Stepper",
  "AnimatedList", "ClickSpark", "Magnet", "AnimatedContent", "Noise", "SplitText", "BlurText", "ScrollReveal",
  "ScrollVelocity", "Counter", "GlareHover", "StarBorder", "TiltedCard"];
const names = process.argv.slice(2).length ? process.argv.slice(2) : USED;
const out = path.resolve("src/components/bits");
await mkdir(out, { recursive: true });

for (const name of names) {
  const url = `https://reactbits.dev/r/${name}-TS-TW.json`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  const item = await res.json();
  for (const f of item.files ?? []) {
    const file = path.join(out, path.basename(f.target || f.path));
    await writeFile(file, `// From React Bits (${url}), MIT + Commons Clause. Edited for SonaSetu.\n` + f.content);
    console.log(`${name}: ${path.relative(process.cwd(), file)}  deps: ${(item.dependencies ?? []).join(", ") || "none"}`);
  }
}

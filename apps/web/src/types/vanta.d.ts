declare module "vanta/dist/vanta.fog.min" {
  const FOG: (options: Record<string, unknown>) => { destroy(): void; resize(): void; setOptions(o: Record<string, unknown>): void };
  export default FOG;
}
declare module "vanta/dist/vanta.net.min" {
  const NET: (options: Record<string, unknown>) => { destroy(): void; resize(): void; setOptions(o: Record<string, unknown>): void };
  export default NET;
}
declare module "vanta/dist/vanta.waves.min" {
  const WAVES: (options: Record<string, unknown>) => { destroy(): void; resize(): void; setOptions(o: Record<string, unknown>): void };
  export default WAVES;
}

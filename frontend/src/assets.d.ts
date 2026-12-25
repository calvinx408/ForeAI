// Lets TypeScript accept image imports such as `import url from "./club-face.svg"`.
declare module "*.svg" {
  const src: string;
  export default src;
}
